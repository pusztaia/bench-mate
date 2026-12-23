"""A mock GaggiMate with its web interface (for test_gm_proxy.py): HTTP and the /ws websocket on ONE local port, like the firmware.

HTTP: GET / (gzip-labelled body), /api/settings (JSON), /redirect (a 302 to itself), POST /api/upload (answers with the length and the SHA-256 of what it
received, as a chunked body), anything else 404. /ws: an evt:status every 0.1 s; req:ping is answered with the same rid and the request's `n`; req:scan sends
an evt:scan:done without any rid. It counts every websocket opening (`ws_upgrades`) and keeps what it received (`requests`), so a test can prove how many
sockets the machine really saw. Only loopback: nothing here reaches a real machine."""
import hashlib
import json
import socket
import threading
import time

from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame

PAGE = b'\x1f\x8b\x08\x00fake-gzip-body-of-the-original-interface' * 40


class WebMachine:
    def __init__(self):
        self.ws_upgrades = 0
        self.ws_open = 0
        self.requests = []          # websocket requests received, as dicts
        self.http = []              # (method, path, headers) of the plain HTTP requests
        self.conns = []
        self.ws_socks = set()
        self.state = {'m': 1, 'ct': 93.0, 'sys': {'s': 'ready'}}
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(16)
        self.port = self.listener.getsockname()[1]
        self.host = f'127.0.0.1:{self.port}'
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        with_suppress = [self.listener] + list(self.conns)
        for s in with_suppress:
            try:
                s.close()
            except OSError:
                pass

    def drop_websockets(self):
        """The machine closes every websocket (a reboot, a Wi-Fi loss)."""
        for c in list(self.conns):
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _accept(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _head(self, conn):
        data = bytearray()
        while not data.endswith(b'\r\n\r\n'):
            data.extend(recv_exact(conn, 1))
        lines = bytes(data).decode('latin-1').split('\r\n')
        method, path, _ = lines[0].split(' ', 2)
        headers = {}
        for line in lines[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                headers[k.strip().lower()] = v.strip()
        return method, path, headers

    def _reply(self, conn, status, headers, body=b'', chunked=False):
        out = [f'HTTP/1.1 {status}']
        for k, v in headers.items():
            out.append(f'{k}: {v}')
        if chunked:
            out.append('Transfer-Encoding: chunked')
        elif body or status.startswith('200'):
            out.append(f'Content-Length: {len(body)}')
        out.append('Connection: close')
        conn.sendall(('\r\n'.join(out) + '\r\n\r\n').encode('latin-1'))
        if chunked:
            for i in range(0, len(body), 7):
                piece = body[i:i + 7]
                conn.sendall(f'{len(piece):x}\r\n'.encode() + piece + b'\r\n')
            conn.sendall(b'0\r\n\r\n')
        elif body:
            conn.sendall(body)

    def _serve(self, conn):
        try:
            method, path, headers = self._head(conn)
            if headers.get('upgrade', '').lower() == 'websocket':
                return self._websocket(conn)
            self.http.append((method, path, headers))
            length = int(headers.get('content-length') or 0)
            body = recv_exact(conn, length) if length else b''
            route = path.split('?', 1)[0]
            if method in ('GET', 'HEAD') and route == '/':
                self._reply(conn, '200 OK', {'Content-Type': 'text/html', 'Content-Encoding': 'gzip', 'Cache-Control': 'no-store'}, b'' if method == 'HEAD' else PAGE)
            elif method == 'GET' and route == '/api/settings':
                self._reply(conn, '200 OK', {'Content-Type': 'application/json'}, json.dumps({'pid': '30,0.2,340,0.2', 'q': path.partition('?')[2]}).encode())
            elif method == 'GET' and route == '/redirect':
                self._reply(conn, '302 Found', {'Location': f'http://{headers.get("host")}/api/settings'})
            elif method == 'POST' and route == '/api/upload':
                answer = json.dumps({'len': len(body), 'sha': hashlib.sha256(body).hexdigest(), 'ctype': headers.get('content-type')}).encode()
                self._reply(conn, '200 OK', {'Content-Type': 'application/json'}, answer, chunked=True)
            else:
                self._reply(conn, '404 Not Found', {'Content-Type': 'text/plain'}, b'nothing here')
        except Exception:
            pass
        finally:
            if conn not in self.ws_socks:
                try:
                    conn.close()
                except OSError:
                    pass

    def _websocket(self, conn):
        self.ws_socks.add(conn)
        self.ws_upgrades += 1
        self.ws_open += 1
        self.conns.append(conn)
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        lock, alive = threading.Lock(), {'on': True}

        def telemetry():
            while alive['on']:
                try:
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'evt:status', **self.state}))
                except OSError:
                    return
                time.sleep(0.1)

        threading.Thread(target=telemetry, daemon=True).start()
        try:
            while True:
                raw = read_client_text_frame(conn)
                req = json.loads(raw)
                self.requests.append(req)
                if req.get('tp') == 'req:ping':
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'res:ping', 'rid': req.get('rid'), 'n': req.get('n')}))
                elif req.get('tp') == 'req:scan':
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'evt:scan:done'}))
        except Exception:
            pass
        finally:
            alive['on'] = False
            self.ws_open -= 1
            try:
                conn.close()
            except OSError:
                pass
