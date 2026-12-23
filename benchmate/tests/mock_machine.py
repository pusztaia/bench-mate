"""The mock machine of the mode tests (shared with test_telegram_server.py): evt:status every 0.1 s, req:change-mode,
process activate/deactivate, the profile requests and the cleaning start, over a /ws handshake."""
import json
import socket
import threading
import time

from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame


class ModeMachine:
    """Sends evt:status every 0.1 s with its mode; req:change-mode works like the firmware's handler."""

    def __init__(self):
        self.state = {'m': 0, 'process': None, 'sys': {'s': 'ready'}}
        self.selected = 'p9bar'
        self.has_flush = True
        self.extra = []  # (id, label) of the user's own profiles
        self.requests = []
        # the over-the-air update (res:ota-settings; req:ota-start only answers with evt:ota-progress, as the firmware does)
        # as the firmware sends it: its own versions with a 'v' (git describe), the newest without (the release tag's 'v' cut off, GitHubOTA.cpp)
        self.ota = {'displayVersion': 'v1.10.0', 'controllerVersion': 'v1.10.0', 'latestVersion': '1.11.0',
                    'displayUpdateAvailable': True, 'controllerUpdateAvailable': True, 'channel': 'latest', 'updating': False}
        self.silent = False  # True: sends no evt:status but keeps the connection open (a silence of the machine, as the connection log sees it)
        self.conns = []
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(4)
        self.host = f'127.0.0.1:{self.listener.getsockname()[1]}'
        threading.Thread(target=self.accept, daemon=True).start()

    def drop(self):
        """Close every connection from this side (the machine went away or restarted)."""
        for conn in self.conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
                conn.close()
            except OSError:
                pass
        self.conns.clear()

    def accept(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            self.conns.append(conn)
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        header = bytearray()
        while not header.endswith(b'\r\n\r\n'):
            header.extend(recv_exact(conn, 1))
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        lock, alive = threading.Lock(), {'on': True}

        def telemetry():
            while alive['on']:
                try:
                    with lock:
                        if not self.silent:
                            send_server_text_frame(conn, json.dumps({'tp': 'evt:status', 'ct': 93.0, **self.state}))
                except OSError:
                    return
                time.sleep(0.1)

        threading.Thread(target=telemetry, daemon=True).start()
        try:
            while True:
                raw = read_client_text_frame(conn)
                if not raw:
                    break
                req = json.loads(raw)
                self.requests.append(req)
                if req['tp'] == 'req:change-mode' and self.state['sys']['s'] == 'ready':
                    self.state['m'] = req['mode']
                blocking = any(int(w.get('l') or 0) >= 2 for w in self.state.get('warn') or [])  # error-level only
                if req['tp'] == 'req:process:activate' and self.state['m'] == 1 and not blocking:
                    utility = self.selected == 'flush'
                    self.state['process'] = {'a': 1, 's': 'brew' if utility else 'infusion', 'l': 'Pressurize' if utility else 'Bloom',
                                             'e': 100, 'u': 1 if utility else 0}
                if req['tp'] == 'req:process:deactivate':
                    self.state['process'] = None
                if req['tp'] == 'req:profiles:list':
                    names = ((('p9bar', '9 Bar'), ('flush', '[Utility] Backflush')) if self.has_flush else (('p9bar', '9 Bar'),)) + tuple(self.extra)
                    profiles = [{'id': i, 'label': n, 'selected': i == self.selected} for i, n in names]
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'res:profiles:list', 'rid': req['rid'], 'profiles': profiles}))
                if req['tp'] == 'req:profiles:load':  # the v1.9.0 backflush profile: 9 phases of 10 s
                    flush = {'id': 'flush', 'phases': [{'name': 'Pressurize', 'duration': 10}] * 9}
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'res:profiles:load', 'rid': req['rid'], 'profile': flush}))
                if req['tp'] == 'req:profiles:select':
                    self.selected = req['id']
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'res:profiles:select', 'rid': req['rid']}))
                if req['tp'] == 'req:ota-settings':  # WebUIPlugin::handleOTASettings: update + channel stores the channel
                    if req.get('update') and req.get('channel'):
                        self.ota['channel'] = 'latest' if req['channel'] == 'latest' else 'nightly'
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'res:ota-settings', 'rid': req.get('rid'), **self.ota}))
                if req['tp'] == 'req:ota-start':  # WebUIPlugin::handleOTAStart: no answer, only the progress events
                    with lock:
                        for phase, progress in ((1, 50), (4, 100)):
                            send_server_text_frame(conn, json.dumps({'tp': 'evt:ota-progress', 'phase': phase, 'progress': progress}))
                if req['tp'] == 'req:cleaning:backflush:start':  # CleaningSchedulePlugin::startCleaning
                    ok = not (self.state.get('process') or {}).get('a')
                    if ok:
                        self.selected, self.state['m'] = 'flush', 1
                        self.state['process'] = {'a': 1, 's': 'brew', 'l': 'Pressurize', 'u': 1}
                    with lock:
                        send_server_text_frame(conn, json.dumps({'tp': 'res:cleaning:backflush:start', 'rid': req['rid'], 'success': ok}))
        except Exception:
            pass
        finally:
            alive['on'] = False
            conn.close()
