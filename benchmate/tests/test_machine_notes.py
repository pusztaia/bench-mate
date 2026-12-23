"""GET /api/machine/notes/<id>: a shot's note as the machine has it now (?raw=1: only the
note). HTTP first (no websocket slot), the websocket when HTTP fails, 502 when the machine is unreachable."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import server
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame

# 262 has both files, as on a machine where MATEbot (retired) saved with the padded id too: the unpadded one
# (what the web UI shows and every later save updates) counts, the padded one is a stale copy
NOTES = {'000259.json': {'rating': 4, 'beanType': 'Gakenke'},
         '262.json': {'rating': 5, 'beanType': 'El Salvador Ochupse', 'notes': 'bright'},
         '000262.json': {'rating': 5, 'beanType': 'Ochupse'}}


def machine(http_ok):
    """A stand-in GaggiMate: /api/history/<id>.json over HTTP (or 500), notes:get over /ws."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(8)
    seen = []

    def serve(conn):
        with conn:
            header = bytearray()
            while not header.endswith(b'\r\n\r\n'):
                header.extend(recv_exact(conn, 1))
            path = bytes(header).split(b' ', 2)[1].decode()
            seen.append(path)
            if path == '/ws':
                conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
                req = json.loads(read_client_text_frame(conn))
                send_server_text_frame(conn, json.dumps({'tp': 'res:history:notes:get', 'rid': req['rid'], 'notes': {'rating': 3, 'via': 'ws'}}))
                return
            name = path.rsplit('/', 1)[-1]
            if not http_ok:
                conn.sendall(b'HTTP/1.1 500 Internal Server Error\r\nContent-Length: 0\r\n\r\n')
            elif name in NOTES:
                body = json.dumps(NOTES[name]).encode()
                conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s' % (len(body), body))
            else:
                conn.sendall(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n')

    def accept():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=serve, args=(conn,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return f'127.0.0.1:{listener.getsockname()[1]}', seen, listener


def get(port, path):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
try:
    host, seen, listener = machine(http_ok=True)
    httpd.default_gaggimate = host
    status, body = get(port, '/api/machine/notes/259')
    assert status == 200 and body['notes'] == {'rating': 4, 'beanType': 'Gakenke'} and body['source'] == 'http'
    assert seen == ['/api/history/259.json', '/api/history/000259.json']  # no websocket for a plain read
    seen.clear()
    status, body = get(port, '/api/machine/notes/259?raw=1')
    assert status == 200 and body == {'rating': 4, 'beanType': 'Gakenke'}, body  # only the note, as the machine's file
    seen.clear()
    status, body = get(port, '/api/machine/notes/262')
    assert body['notes']['beanType'] == 'El Salvador Ochupse' and seen == ['/api/history/262.json'], (body, seen)
    status, body = get(port, '/api/machine/notes/260')  # no note on the machine
    assert status == 200 and body['notes'] == {}
    # a shot known to have a note (the synced copy's index row) that HTTP does not serve: not 'no note',
    # the websocket reads it (firmware 1.9.0 serves its web page, or another device answers 404)
    with tempfile.TemporaryDirectory() as tmp:
        httpd.shots_dir = Path(tmp)
        (httpd.shots_dir / 'shot-000260.json').write_text(json.dumps({'shot': {'id': 260}, 'index_entry': {'has_notes': True}, 'notes': {}}), encoding='utf-8')
        seen.clear()
        status, body = get(port, '/api/machine/notes/260')
        assert status == 200 and body['notes'] == {'rating': 3, 'via': 'ws'} and body['source'] == 'websocket', body
        assert seen[-1] == '/ws', seen
        del httpd.shots_dir
    listener.close()

    host, seen, listener = machine(http_ok=False)  # HTTP broken: the websocket answers
    httpd.default_gaggimate = host
    status, body = get(port, '/api/machine/notes/261')
    assert status == 200 and body['notes'] == {'rating': 3, 'via': 'ws'} and body['source'] == 'websocket', body
    assert '/ws' in seen
    listener.close()

    httpd.default_gaggimate = '127.0.0.1:9'  # nothing listens
    status, body = get(port, '/api/machine/notes/259')
    assert status == 502 and 'unreachable' in body['error']
    assert get(port, '/api/machine/notes/../x')[0] in (400, 404)
    assert get(port, '/api/machine/notes/abc')[0] == 400
finally:
    httpd.shutdown()

print('Machine notes test passed.')
