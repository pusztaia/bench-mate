"""The GaggiMate's own interface through BenchMate (gm_proxy.py): the HTTP pass-through, and the websocket sharing ONE upstream socket however many browsers
are open (rids kept apart, events to all, BenchMate's own answers kept off the browsers, the state snapshot, the drop and the reconnect), plus the switch.
Everything runs against a local mock machine (tests/mock_gaggimate_web.py); nothing reaches a real machine."""
import testmode  # noqa: F401  (first: no connection off this computer)
import hashlib
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import app_settings
import server  # noqa: E402
import gm_proxy
import machine_ws
import net_guard
from machine_ws import MachineLink, _ws_connect, _ws_recv_frame, _ws_send_frame
from mock_gaggimate_web import PAGE, WebMachine


def wait(cond, secs=5.0, what='condition'):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError(f'timed out waiting for {what}')


class Browser:
    """One browser tab's websocket to the proxy."""

    def __init__(self, port):
        self.sock = _ws_connect(f'127.0.0.1:{port}', 5)
        self.sock.settimeout(0.3)
        self.got = []

    def send(self, msg):
        _ws_send_frame(self.sock, 0x1, json.dumps(msg))

    def pump(self, secs):
        """Read for a while; closed when the proxy closed the socket."""
        end = time.monotonic() + secs
        closed = False
        while time.monotonic() < end and not closed:
            try:
                fin, opcode, payload = _ws_recv_frame(self.sock)
            except (TimeoutError, socket.timeout):
                continue
            except (RuntimeError, OSError):
                closed = True
                break
            if opcode == 0x8:
                closed = True
            elif opcode == 0x1:
                self.got.append(json.loads(payload))
        return closed

    def of(self, tp):
        return [m for m in self.got if m.get('tp') == tp]


# a fragmented message is cut off at the limit, not collected without end
_real_recv = machine_ws._ws_recv_frame
_frames = [(False, 0x1, b'x' * 600), (False, 0x0, b'x' * 600)]
machine_ws._ws_recv_frame = lambda s: _frames.pop(0)
_state = {}
assert machine_ws._frame_text(None, _state, limit=1000) == ''
assert machine_ws._frame_text(None, _state, limit=1000) is None and not _state
# a control frame is at most 125 bytes: a bigger ping is not echoed (and queued), the sender is cut off
_frames = [(True, 0x9, b'x' * 126), (True, 0x9, b'x' * 125)]
assert machine_ws._frame_text(None, {}, limit=1000) is None
assert machine_ws._frame_text(None, {}, limit=1000) == ('ping', b'x' * 125)
machine_ws._ws_recv_frame = _real_recv


def http_get(port, path, method='GET', body=None, headers=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    data = r.read()
    out = (r.status, dict((k.lower(), v) for k, v in r.getheaders()), data)
    c.close()
    return out


machine = WebMachine()
state = {'host': machine.host}
link = MachineLink(lambda: state['host'])
machine_ws._LINK = link
link.keep_open()
assert gm_proxy.ProxyHandler.timeout == server.Handler.timeout == 30   # a stalled client frees its thread on both ports
proxy = gm_proxy.ProxyServer(link, lambda: state['host'], '127.0.0.1', 0)

try:
    # -- off until switched on: nothing listens
    assert proxy.status() == {'enabled': False, 'running': False, 'port': 0, 'clients': 0, 'error': None, 'target_error': None}
    proxy.set_enabled(True)
    port = proxy.httpd.server_address[1]
    assert proxy.status()['running'] is True and proxy.status()['enabled'] is True

    # -- HTTP: the page, JSON, a query string, a 404, a redirect, HEAD: all as the machine sent them
    status, h, body = http_get(port, '/')
    assert status == 200 and body == PAGE and h['content-encoding'] == 'gzip' and h['content-length'] == str(len(PAGE)) and h['cache-control'] == 'no-store', (status, h)
    status, h, body = http_get(port, '/api/settings?a=1&b=two')
    assert status == 200 and json.loads(body) == {'pid': '30,0.2,340,0.2', 'q': 'a=1&b=two'}
    assert machine.http[-1][2]['host'] == machine.host, 'the machine sees its own address as Host'
    assert http_get(port, '/nothing-here')[0] == 404 and http_get(port, '/nothing-here')[2] == b'nothing here'
    status, h, _ = http_get(port, '/redirect')
    assert status == 302 and h['location'] == f'http://127.0.0.1:{port}/api/settings', h   # a redirect to the machine's address stays on the proxy
    assert http_get(port, '/', method='HEAD')[2] == b''
    # an https machine: the connection goes to the address that was checked, the certificate to the name
    seen, saved_host = [], state['host']

    def pinned(host, ip, hport, timeout):
        seen.append((host, ip, hport))
        raise OSError('stub')
    real_pinned, gm_proxy._PinnedHTTPSConnection = getattr(gm_proxy, '_PinnedHTTPSConnection', None), pinned
    state['host'] = 'https://localhost:9'
    assert http_get(port, '/')[0] == 502
    assert len(seen) == 1 and seen[0][0] == 'localhost' and seen[0][1] in ('127.0.0.1', '::1') and seen[0][2] == 9, seen
    gm_proxy._PinnedHTTPSConnection, state['host'] = real_pinned, saved_host
    # an upload (a firmware update goes this way): the machine receives every byte, the chunked answer comes back whole
    blob = bytes(range(256)) * 6000   # 1.5 MB
    status, h, body = http_get(port, '/api/upload', method='POST', body=blob, headers={'Content-Type': 'application/octet-stream'})
    ans = json.loads(body)
    assert status == 200 and ans['len'] == len(blob) and ans['sha'] == hashlib.sha256(blob).hexdigest() and ans['ctype'] == 'application/octet-stream', ans
    assert 'transfer-encoding' not in h, 'a hop-by-hop header is not passed on'
    # a chunked request is refused in words, not mangled
    s = socket.create_connection(('127.0.0.1', port))
    s.sendall(b'POST /api/upload HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n')
    assert s.recv(200).startswith(b'HTTP/1.0 411'), 'chunked upload refused'
    s.close()

    # -- from another site: a write and a websocket are refused, a read, the page's own request and a script without an Origin pass
    evil = {'Origin': 'http://evil.example'}
    status, _, body = http_get(port, '/api/upload', method='POST', body=b'x', headers=evil)
    assert status == 403 and b'cross-site' in body
    assert http_get(port, '/api/upload', method='POST', body=b'x', headers={'Sec-Fetch-Site': 'cross-site'})[0] == 403
    assert http_get(port, '/api/upload', method='POST', body=b'x', headers={'Origin': f'http://127.0.0.1:{port}'})[0] == 200
    assert http_get(port, '/api/upload', method='POST', body=b'x')[0] == 200, 'a script without an Origin'
    assert http_get(port, '/api/settings', headers=evil)[0] == 200, 'a read changes nothing (the browser keeps a foreign page from reading it)'
    # DNS rebinding: an internet name as Host is refused, a read as well (an address or a home name passes)
    assert http_get(port, '/api/settings', headers={'Host': 'evil.example'})[0] == 403
    assert http_get(port, '/api/settings', headers={'Host': 'pi.local:8764'})[0] == 200

    def ws_status(origin=None):
        s = socket.create_connection(('127.0.0.1', port), timeout=3)
        req = (f'GET /ws HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
               'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n' + (f'Origin: {origin}\r\n' if origin else '') + '\r\n')
        s.sendall(req.encode())
        line = s.recv(400).split(b'\r\n')[0]
        s.close()
        return line

    assert b' 403 ' in ws_status('http://evil.example'), 'a websocket from another site is refused'
    assert b' 403 ' in ws_status('null')
    assert b' 101 ' in ws_status(f'http://127.0.0.1:{port}') and b' 101 ' in ws_status(), 'the proxy page itself and a script open one'
    wait(lambda: proxy.status()['clients'] == 0, what='the test sockets gone')

    # -- the machine address the proxy may reach: only the allowed networks (resolved once, the checked address is the one used)
    assert [str(n) for n in gm_proxy.nets_from('')] == ['192.168.0.0/16'] and [str(n) for n in gm_proxy.nets_from('bad')] == ['192.168.0.0/16']
    assert [str(n) for n in gm_proxy.nets_from(' 10.0.0.0/8, bad ,172.16.0.0/12')] == ['10.0.0.0/8', '172.16.0.0/12']
    assert gm_proxy.resolve_target('127.0.0.1', 80) == ('127.0.0.1', None), 'test mode: loopback only, like net_guard'
    ip, why = gm_proxy.resolve_target('192.168.1.50', 80)
    assert ip is None and 'outside the networks' in why and gm_proxy.ENV_NETS in why
    real_active, saved_env = net_guard.active, os.environ.get(gm_proxy.ENV_NETS)
    net_guard.active = lambda: False   # what a real run does: no test mode
    try:
        os.environ.pop(gm_proxy.ENV_NETS, None)
        assert gm_proxy.resolve_target('192.168.1.50', 80) == ('192.168.1.50', None), 'the home LAN'
        for no in ('127.0.0.1', '169.254.169.254', '10.89.0.5', '172.18.0.3', '8.8.8.8', '100.64.0.1', '::1'):
            ip, why = gm_proxy.resolve_target(no, 80)
            assert ip is None and 'outside the networks' in why, (no, ip, why)
        os.environ[gm_proxy.ENV_NETS] = '10.89.0.0/16'
        assert gm_proxy.resolve_target('10.89.0.5', 80)[1] is None and gm_proxy.resolve_target('192.168.1.50', 80)[1] is not None, 'the variable replaces the default'
    finally:
        net_guard.active = real_active
        if saved_env is None:
            os.environ.pop(gm_proxy.ENV_NETS, None)
        else:
            os.environ[gm_proxy.ENV_NETS] = saved_env
    assert proxy.target_error() is None and proxy.status()['target_error'] is None

    # -- the websocket: three browsers, ONE socket on the machine
    wait(lambda: machine.ws_open == 1 and link.status.get('tp') == 'evt:status', what='the shared link up')
    assert machine.ws_upgrades == 1
    tabs = [Browser(port) for _ in range(3)]
    wait(lambda: proxy.status()['clients'] == 3, what='three browsers registered')
    for t in tabs:
        t.pump(0.5)
        assert t.got and t.got[0]['tp'] == 'evt:status' and t.got[0].get('m') == 1, 'a new browser first gets the machine\'s state'
    assert machine.ws_upgrades == 1 and machine.ws_open == 1, f'one socket on the machine, not {machine.ws_upgrades}'

    # the same rid from every browser: each gets its own answer, once, with its rid as it sent it
    for i, t in enumerate(tabs):
        t.got.clear()
        t.send({'tp': 'req:ping', 'rid': 'same', 'n': i})
    for t in tabs:
        t.pump(0.8)
    for i, t in enumerate(tabs):
        res = t.of('res:ping')
        assert len(res) == 1 and res[0]['rid'] == 'same' and res[0]['n'] == i, (i, res)
    seen = [r['rid'] for r in machine.requests if r.get('tp') == 'req:ping']
    assert sorted(seen) == sorted(f'px{t_id}.same' for t_id in (1, 2, 3)) or len(set(seen)) == 3, seen   # the machine saw three different rids

    # BenchMate's own request through the same link: it gets its answer, the browsers do not see it
    for t in tabs:
        t.got.clear()
    mine = link.request({'tp': 'req:ping', 'n': 99}, 'res:ping')
    assert mine['n'] == 99
    for t in tabs:
        t.pump(0.4)
        assert not t.of('res:ping'), 'BenchMate\'s own answer never reaches a browser'

    # a message without a rid (an event) goes to everybody
    for t in tabs:
        t.got.clear()
    tabs[0].send({'tp': 'req:scan'})
    for t in tabs:
        t.pump(0.6)
        assert t.of('evt:scan:done'), 'an event without a rid reaches every browser'
        assert t.of('evt:status'), 'the telemetry reaches every browser'
    assert machine.ws_upgrades == 1

    # a message that is not a request is dropped quietly
    tabs[1].sock.sendall(b'\x81\x80\x00\x00\x00\x00')   # an empty masked text frame
    tabs[1].send(['not', 'a', 'dict'])
    tabs[1].send({'no': 'tp'})
    tabs[1].pump(0.4)
    assert machine.ws_upgrades == 1

    # a browser leaves: the others stay
    tabs[0].sock.close()
    wait(lambda: proxy.status()['clients'] == 2, what='a closed tab removed')
    tabs[2].got.clear(); tabs[2].send({'tp': 'req:ping', 'rid': 'x', 'n': 7}); tabs[2].pump(0.8)
    assert tabs[2].of('res:ping')[0]['n'] == 7

    # the machine drops the socket: the browsers are closed (their interface reconnects), the link comes back, a new browser works
    machine.drop_websockets()
    for t in tabs[1:]:
        assert t.pump(3.0) is True, 'browsers are closed when the machine link drops'
    wait(lambda: proxy.status()['clients'] == 0, what='no browsers left')
    wait(lambda: machine.ws_upgrades == 2 and link.status.get('tp') == 'evt:status', 15, 'the link back up')
    again = Browser(port)
    again.pump(0.6)
    assert again.of('evt:status') and machine.ws_upgrades == 2
    again.sock.close()
    wait(lambda: proxy.status()['clients'] == 0, what='the closed browser removed')   # else it still counts against MAX_CLIENTS = 1 below (a CI race)

    # too many browsers: a clear refusal, the others unharmed
    old = gm_proxy.MAX_CLIENTS
    gm_proxy.MAX_CLIENTS = 1
    first = Browser(port)
    wait(lambda: proxy.status()['clients'] == 1)
    try:
        _ws_connect(f'127.0.0.1:{port}', 3)
        raise AssertionError('the second browser should be refused')
    except RuntimeError as e:
        assert '503' in str(e), e
    gm_proxy.MAX_CLIENTS = old
    first.sock.close()
    wait(lambda: proxy.status()['clients'] == 0)

    # a browser that does not read: its queue is bounded and it is closed, the hub carries on
    a, b = socket.socketpair()
    hub = gm_proxy.Hub(MachineLink(lambda: None))
    slow = hub.add(a)
    for i in range(gm_proxy.QUEUE_MAX + 5):
        slow.offer(json.dumps({'tp': 'evt:status', 'i': i}))
    assert slow.closed.is_set() and hub.count() == 0, 'a full queue closes the browser'
    hub.detach()
    a.close(); b.close()

    # ... and with its socket full and the writer stuck in a send, closing it must not hold the caller: that is the machine's one reader
    srv = socket.create_server(('127.0.0.1', 0))
    b = socket.socket()
    b.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    b.connect(srv.getsockname())
    a, _ = srv.accept()
    hub = gm_proxy.Hub(MachineLink(lambda: None))
    stuck = hub.add(a)
    threading.Thread(target=stuck.writer, daemon=True).start()
    def feed():
        while not stuck.closed.is_set():
            stuck.offer('x' * 4000)
            time.sleep(0.001)
    reader = threading.Thread(target=feed, daemon=True)
    reader.start()
    reader.join(15)
    assert not reader.is_alive() and hub.count() == 0, 'a browser that does not read held up the caller'
    hub.detach()
    a.close(); b.close(); srv.close()

    # the machine cannot be reached: words, not a hang
    state['host'] = '127.0.0.1:1'
    status, h, body = http_get(port, '/')
    assert status == 502 and b'could not reach the GaggiMate' in body and h['content-type'].startswith('text/html'), (status, body[:200])
    state['host'] = None
    status, _, body = http_get(port, '/')
    assert status == 503 and b'No GaggiMate address' in body
    state['host'] = machine.host

    # off again: the port is closed
    proxy.set_enabled(False)
    assert proxy.status()['running'] is False and proxy.httpd is None
    try:
        socket.create_connection(('127.0.0.1', port), timeout=1).close()
        raise AssertionError('the port should be closed')
    except OSError:
        pass
    # a busy port is reported, not raised
    blocker = socket.socket(); blocker.bind(('127.0.0.1', 0)); blocker.listen(1)
    busy = gm_proxy.ProxyServer(link, lambda: state['host'], '127.0.0.1', blocker.getsockname()[1])
    busy.set_enabled(True)
    assert busy.status()['running'] is False and 'not available' in busy.status()['error'], busy.status()
    busy.set_enabled(False); blocker.close()
finally:
    proxy.set_enabled(False)
    link.stop_keeping()
    link.close()
    machine.close()

# the saved switch: off by default, true / false only
with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    assert app_settings.proxy_enabled(d) is False
    assert app_settings.save_proxy(d, True) is True and app_settings.proxy_enabled(d) is True
    assert app_settings.save_proxy(d, False) is False and app_settings.proxy_enabled(d) is False
    for bad in ('yes', 1, None, {'enabled': True}):
        try:
            app_settings.save_proxy(d, bad)
            raise AssertionError(f'{bad!r} should be refused')
        except ValueError:
            pass
    (d / 'settings.json').write_text(json.dumps({'gaggimate_proxy': {'enabled': 'true'}}), encoding='utf-8')
    assert app_settings.proxy_enabled(d) is False, 'only a real true switches it on'

import serversrc
src = serversrc.read()
assert "('/api/proxy', 'get_proxy')" in src and "('/api/proxy', 'post_proxy')" in src and 'server.gm_proxy.set_enabled(proxy_enabled(server.data_dir))' in src
assert 'server.gm_proxy.stop()' in src, 'the second port is closed when the server stops'
# the Settings switch and the Diagnose link: read and switch only through /api/proxy, off until switched on
web = Path(__file__).resolve().parents[1] / 'web'
shell, diag, info = (web / 'shell.js').read_text(encoding='utf-8'), __import__('shellbar').read_source('diagnose.html'), (web / 'info.html').read_text(encoding='utf-8')
assert 'id="gmProxyOn"' in shell and "post('/api/proxy',{enabled:on})" in shell and "fetch('/api/proxy'" in shell and "'gm-proxy-changed'" in shell
assert 'id="fwOwnUi"' in diag and 'data-machine-link' in diag and 'hidden' in diag.split('id="fwOwnUi"')[1].split('>')[0]   # a machine link with a lamp, filled in by shell.js
assert "fetch('/api/proxy'" in shell and "document.addEventListener('gm-proxy-changed'" in shell and "'[data-machine-link]'" in shell, 'the top lamp and every machine link follow the proxy and the machine state'
assert 'no login' in info and "own interface" in info, 'the Info page says what the proxy passes through and that it has no login'
assert 'EXPOSE 8765 8764' in (Path(__file__).resolve().parents[1] / 'Dockerfile').read_text(encoding='utf-8')
print('the GaggiMate interface through BenchMate: one socket on the machine for every browser')
