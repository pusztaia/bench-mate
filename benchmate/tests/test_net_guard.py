"""Test mode (net_guard.py): every way the app opens a connection refuses anything but this computer, before a
socket is opened, and a local mock still answers. Nothing here sends a packet off this computer."""
import testmode  # noqa: F401  (first: test mode on)

import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bean_import  # noqa: E402
import server  # noqa: E402,F401
import net_guard  # noqa: E402
import netio
import machine_ws
import machine_control

REAL = '192.0.2.68'  # the GaggiMate: must never be reached from a test

# No socket may be created for a refused destination: count every create_connection.
opened = []
_create = socket.create_connection
socket.create_connection = lambda address, *a, **k: opened.append(address) or _create(address, *a, **k)


def refused(call, host):
    before = len(net_guard.blocked)
    try:
        call()
    except net_guard.TestModeBlocked:
        pass
    else:
        raise AssertionError(f'{call} reached {host}')
    assert net_guard.blocked[before:] == [host], net_guard.blocked
    assert not any(addr[0] == host for addr in opened), opened


refused(lambda: netio.http_get(f'http://{REAL}/api/history/index.bin', retries=3), REAL)
refused(lambda: machine_ws._ws_connect(REAL, timeout=1), REAL)
refused(lambda: machine_ws._ws_connect(f'https://{REAL}:8443', timeout=1), REAL)
refused(lambda: netio.http_get('http://192.0.2.3:9443/api/stacks', retries=1), '192.0.2.3')  # the Pi
refused(lambda: netio.http_get('http://gaggimate.local/api/settings', retries=1), 'gaggimate.local')  # a name: not resolved
refused(lambda: bean_import._PinnedHTTPConnection('example.com', '93.184.215.14', 80, 2).connect(), '93.184.215.14')
refused(lambda: bean_import._PinnedHTTPSConnection('example.com', '93.184.215.14', 443, 2).connect(), '93.184.215.14')

# machine_reachable answers False instead of raising, but still opens nothing and is recorded
machine_control._REACHABLE.clear()
before = len(net_guard.blocked)
assert machine_control.machine_reachable(REAL) is False
assert net_guard.blocked[before:] == [REAL] and not opened

# loopback is allowed: a local mock answers
class Mock(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'mock'
        self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(('127.0.0.1', 0), Mock)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
assert netio.http_get(f'http://127.0.0.1:{port}/x', retries=1) == b'mock'
assert netio.http_get(f'http://localhost:{port}/x', retries=1) == b'mock'
assert all(net_guard.is_loopback(h) for h in ('127.0.0.1', '127.8.0.1', 'localhost', '::1', '[::1]'))
assert not any(net_guard.is_loopback(h) for h in (REAL, '0.0.0.0', '10.0.0.1', 'gaggimate.local', '', None))
httpd.shutdown()

# outside test mode the guard is silent (only checked, no connection made here)
import os  # noqa: E402
os.environ.pop(net_guard.ENV)
net_guard.check(REAL)
os.environ[net_guard.ENV] = '1'

net_guard.blocked.clear()  # every refusal above was expected: do not fail the run on them
print('Test mode (no connection off this computer) test passed.')
