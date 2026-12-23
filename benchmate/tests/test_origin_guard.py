"""Cross-site request checks (origin_guard.py): a page from another site may not POST to BenchMate or open its proxy's websocket; the pages' own requests,
a reverse proxy that keeps the Host header, scripts without an Origin and a listed origin pass. Also over the real HTTP handler (every POST route)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from email.message import Message
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import origin_guard as og
import server


def h(**fields):
    m = Message()
    for k, v in fields.items():
        m[k.replace('_', '-')] = v
    return m


# the page's own requests pass: the origin names the host and port the request was addressed to
assert og.refuse_cross_site(h(Origin='http://192.168.1.30:8765', Host='192.168.1.30:8765', Sec_Fetch_Site='same-origin')) is None
assert og.refuse_cross_site(h(Origin='http://benchmate.box', Host='benchmate.box')) is None, 'a name behind nginx-proxy-manager (Host kept, port 80)'
assert og.refuse_cross_site(h(Origin='https://benchmate.box.myhome', Host='benchmate.box.myhome')) is None, 'https: the port left out is 443'
assert og.refuse_cross_site(h(Origin='http://[::1]:8765', Host='[::1]:8765')) is None
assert og.refuse_cross_site(h(Origin='HTTP://BenchMate.BOX', Host='benchmate.box.')) is None, 'case and a trailing dot do not matter'
# no Origin: curl, a script, the bot, a plain navigation
assert og.refuse_cross_site(h(Host='192.168.1.30:8765')) is None
assert og.refuse_cross_site(h(Host='192.168.1.30:8765', Sec_Fetch_Site='none')) is None
# another site, another port, another scheme's default port, null, not a web page, junk
for bad in (dict(Origin='http://evil.example', Host='192.168.1.30:8765'),
            dict(Origin='http://192.168.1.30:8764', Host='192.168.1.30:8765'),          # the proxy's page is not BenchMate's page
            dict(Origin='https://benchmate.box', Host='benchmate.box:8765'),
            dict(Origin='http://benchmate.box', Host='benchmate.box:8765'),
            dict(Origin='null', Host='192.168.1.30:8765'),
            dict(Origin='file://', Host='192.168.1.30:8765'),
            dict(Origin='chrome-extension://abc', Host='192.168.1.30:8765'),
            dict(Origin='http://192.168.1.30:8765', Host=''),
            dict(Origin='http://[bad', Host='192.168.1.30:8765'),
            dict(Host='192.168.1.30:8765', Sec_Fetch_Site='cross-site'),
            dict(Host='192.168.1.30:8765', Sec_Fetch_Site='same-site'),
            dict(Origin='http://192.168.1.30:8765', Host='192.168.1.30:8765', Sec_Fetch_Site='cross-site')):
    why = og.refuse_cross_site(h(**bad))
    assert why and why.startswith('cross-site request refused'), (bad, why)
# a listed origin (a name that does not reach this host as Host) passes
os.environ[og.ENV_ALLOWED] = 'https://benchmate.example/, http://other.test:81'
try:
    assert og.refuse_cross_site(h(Origin='https://benchmate.example', Host='10.0.0.5:8765', Sec_Fetch_Site='cross-site')) is None
    assert og.refuse_cross_site(h(Origin='http://other.test:81', Host='10.0.0.5:8765')) is None
    assert og.refuse_cross_site(h(Origin='http://evil.example', Host='10.0.0.5:8765')) is not None
finally:
    del os.environ[og.ENV_ALLOWED]

# the Host header (DNS rebinding): an address, localhost, a name without a dot and the home-network endings pass; a name from the internet needs the list
os.environ.pop(og.ENV_HOSTS, None)
for ok in ('192.168.1.30:8765', '127.0.0.1', '[::1]:8765', 'localhost:8765', 'benchmate', 'benchmate:8765', 'pi.local', 'pi.home.arpa:8765', 'nas.lan', 'x.localdomain', 'LOCALHOST.', ''):
    assert og.refuse_host(h(Host=ok) if ok else h()) is None, ok
for bad in ('evil.example', 'evil.example:8765', 'benchmate.box', 'a.b.box:80', '192.168.1.30.evil.example', 'localhost.evil.example', 'x.local.evil.example'):
    assert og.refuse_host(h(Host=bad)) is not None, bad
os.environ[og.ENV_HOSTS] = 'benchmate.box, .myhome'
assert og.refuse_host(h(Host='benchmate.box')) is None and og.refuse_host(h(Host='BenchMate.box.')) is None
assert og.refuse_host(h(Host='benchmate.box:8765')) is None and og.refuse_host(h(Host='a.box.myhome')) is None
assert og.refuse_host(h(Host='other.box')) is not None and og.refuse_host(h(Host='evil.example')) is not None and og.refuse_host(h(Host='myhome.evil.example')) is not None
os.environ.pop(og.ENV_HOSTS)

# a body must be JSON (the empty POSTs of the pages have none)
assert og.refuse_body_type(h(Content_Length='20', Content_Type='application/json')) is None
assert og.refuse_body_type(h(Content_Length='20', Content_Type='application/json; charset=utf-8')) is None
assert og.refuse_body_type(h(Content_Length='0')) is None and og.refuse_body_type(h()) is None
assert og.refuse_body_type(h(Content_Length='20', Content_Type='text/plain')) is not None
assert og.refuse_body_type(h(Content_Length='20')) is not None, 'no type: text/plain, a CORS simple request'
assert og.refuse_body_type(h(Content_Length='20', Content_Type='application/x-www-form-urlencoded')) is not None
assert og.refuse_body_type(h(Content_Length='x')) is None


# over the real handler: every POST goes through the same guard
def call(port, path, body=b'{"currency": "EUR"}', headers=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=body, headers=headers or {}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = data
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    own = f'http://127.0.0.1:{port}'
    try:
        js = {'Content-Type': 'application/json'}
        status, body = call(port, '/api/settings', headers={**js, 'Origin': own})
        assert status == 200 and server.load_settings(data).get('currency') == 'EUR', (status, body)   # the page's own request
        status, body = call(port, '/api/settings', body=b'{"currency": "USD"}', headers=js)
        assert status == 200 and server.load_settings(data)['currency'] == 'USD', 'a script without an Origin'
        # another site: refused, nothing changes (a text/plain POST is what a page can send with no preflight)
        status, body = call(port, '/api/settings', body=b'{"currency": "XXX"}', headers={'Content-Type': 'text/plain', 'Origin': 'http://evil.example'})
        assert status == 403 and 'cross-site' in body['error'] and server.load_settings(data)['currency'] == 'USD', (status, body)
        status, body = call(port, '/api/settings', body=b'{"currency": "XXX"}', headers={**js, 'Origin': 'http://evil.example'})
        assert status == 403 and server.load_settings(data)['currency'] == 'USD'
        status, body = call(port, '/api/proxy', body=b'{"enabled": true}', headers={**js, 'Origin': 'http://evil.example'})
        assert status == 403 and 'gaggimate_proxy' not in server.load_settings(data), 'the switch that opens the proxy port is guarded too'
        status, body = call(port, '/api/settings', body=b'{"currency": "XXX"}', headers={**js, 'Sec-Fetch-Site': 'cross-site'})
        assert status == 403
        # a body that is not JSON
        status, body = call(port, '/api/settings', body=b'{"currency": "XXX"}', headers={'Content-Type': 'text/plain'})
        assert status == 415 and server.load_settings(data)['currency'] == 'USD', (status, body)
        status, body = call(port, '/api/settings', body=b'currency=XXX', headers={'Content-Type': 'application/x-www-form-urlencoded'})
        assert status == 415
        # a DELETE from another site is refused as well
        req = urllib.request.Request(f'http://127.0.0.1:{port}/api/beans/x', headers={'Origin': 'http://evil.example'}, method='DELETE')
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError('a cross-site DELETE should be refused')
        except urllib.error.HTTPError as e:
            assert e.code == 403, e.code
        # an empty POST of a page (no body, no type) still gets through the guard (here: an unknown route answers 404 from the router)
        status, body = call(port, '/api/no-such-route', body=b'', headers={'Origin': own})
        assert status == 404, (status, body)
        # DNS rebinding: the request names an internet host (what the browser sends after an attacker's name resolves here): GET, HEAD, POST and DELETE all refused
        import http.client
        for method, path, body in (('GET', '/api/status', None), ('GET', '/index.html', None), ('HEAD', '/index.html', None), ('POST', '/api/settings', b'{"currency": "XXX"}'), ('DELETE', '/api/beans/x', None)):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            conn.request(method, path, body=body, headers={'Host': 'evil.example', 'Content-Type': 'application/json'})
            r = conn.getresponse()
            r.read()
            conn.close()
            assert r.status == 403, (method, path, r.status)
        assert server.load_settings(data)['currency'] == 'USD', 'nothing changed'
        os.environ[og.ENV_HOSTS] = 'evil.example'
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        conn.request('GET', '/index.html', headers={'Host': 'evil.example'})
        r = conn.getresponse()
        r.read()
        conn.close()
        os.environ.pop(og.ENV_HOSTS)
        assert r.status == 200, 'a listed name passes'
    finally:
        httpd.shutdown()
        httpd.server_close()
src = (Path(__file__).resolve().parents[1] / 'backend' / 'server.py').read_text(encoding='utf-8')
assert 'origin_guard.refuse_cross_site(self.headers)' in src and 'origin_guard.refuse_host(self.headers)' in src and 'origin_guard.refuse_body_type(self.headers)' in src
print('cross-site requests are refused; the pages, scripts and a reverse proxy pass')
