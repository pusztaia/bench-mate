"""Milk logos: stored per milk name (checked by the picture's first bytes, size, count), shown in GET /api/milk; the AI finder
(milk_logo.py): only the milk's name goes to a mock Gemini, the answer's website is fetched (here a local mock shop: the
public-address check is lifted for it), the logo pictures it points to come back as candidates, bad pictures are skipped;
no AI set up: nothing sent. Nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import base64
import json
import os
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import page_fetch  # noqa: E402
import gemini_client  # noqa: E402
import milk_logo  # noqa: E402
import milk_store as ms  # noqa: E402
import server  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)

PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 60
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>'
BAD_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
png_url = 'data:image/png;base64,' + base64.b64encode(PNG).decode()


def raises(fn, *args):
    try:
        fn(*args)
    except (ValueError, ms.NotFound):
        return True
    return False


# --- what is a picture: by the first bytes, never by what is claimed
assert ms.sniff_image(PNG) == 'image/png' and ms.sniff_image(SVG) == 'image/svg+xml' and ms.sniff_image(b'\xff\xd8\xff\xe0abc') == 'image/jpeg'
assert ms.sniff_image(b'RIFF\x00\x00\x00\x00WEBPxx') == 'image/webp' and ms.sniff_image(b'GIF89a123') == 'image/gif'
assert ms.sniff_image(BAD_SVG) is None and ms.sniff_image(b'<html><body>hi</body></html>') is None and ms.sniff_image(b'') is None
assert ms.sniff_image(b'<svg onload="x()"></svg>') is None and ms.sniff_image(b'<svg><a href="javascript:x()"/></svg>') is None

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    assert ms.load_logos(data) == {}
    r = ms.save_logo(data, '  Molk ', png_url)
    assert r['name'] == 'molk' and ms.load_logos(data) == {'molk': png_url}, r
    assert ms.overview(data)['logos'] == {'molk': png_url}
    # the claimed type does not count: an HTML page sent as image/png is refused; a script SVG too
    for bad in ('data:image/png;base64,' + base64.b64encode(b'<html>x</html>').decode(), 'data:image/svg+xml;base64,' + base64.b64encode(BAD_SVG).decode(),
                'data:image/png;base64,' + base64.b64encode(PNG + b'0' * ms.LOGO_MAX_BYTES).decode(), 'http://x/y.png', '', 'data:image/png;base64,@@@'):
        assert raises(ms.save_logo, data, 'Molk', bad), bad[:40]
    assert raises(ms.save_logo, data, '  ', png_url)
    for i in range(ms.LOGO_MAX_COUNT - 1):
        ms.save_logo(data, f'milk {i}', png_url)
    assert raises(ms.save_logo, data, 'one too many', png_url) and ms.save_logo(data, 'MOLK', png_url)['name'] == 'molk'   # a replacement is not a new one
    assert ms.delete_logo(data, 'Molk') == {'deleted': 'molk'} and raises(ms.delete_logo, data, 'Molk')

# --- the finder's pure parts
assert milk_logo.parse_website(json.dumps({'website': 'https://www.molk.example/about'})) == 'https://www.molk.example/'
assert milk_logo.parse_website(json.dumps({'website': 'molk.example'})) == 'https://molk.example/'
for bad in ('', 'ftp://molk.example', 'https://user:pw@molk.example/', 'localhost', 'javascript:alert(1)'):
    assert milk_logo.parse_website(json.dumps({'website': bad})) == '', bad
assert raises(milk_logo.parse_website, 'not json')
HOME = '''<html><head><link rel="icon" href="/fav.ico"><link rel="apple-touch-icon" href="/touch.png"><meta property="og:image" content="https://cdn.example/og.jpg">
<script type="application/ld+json">{"@type":"Organization","logo":"/ld.png"}</script></head>
<body><img src="/img/logo.svg" alt="Molk"><img src="/hero.jpg"><img src="data:image/png;base64,AAAA" class="logo"></body></html>'''
assert milk_logo.candidate_urls(HOME, 'https://molk.example/') == [
    'https://molk.example/ld.png', 'https://molk.example/img/logo.svg', 'https://molk.example/touch.png', 'https://molk.example/fav.ico', 'https://cdn.example/og.jpg']


# --- the finder against a mock Gemini and a mock shop
MOCK = {'website': '', 'seen': []}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append(body)
        out = json.dumps({'candidates': [{'content': {'parts': [{'text': json.dumps({'website': MOCK['website']})}]}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        pages = {
            '/': ('text/html', b'<html><head><link rel="apple-touch-icon" href="/touch.png"><meta property="og:image" content="/big.png"></head>'
                               b'<body><img src="/logo.svg"><img class="logo" src="/fake.png"><img class="logo" src="/missing.png"></body></html>'),
            '/product': ('text/html', b'<html><head><meta property="og:image" content="/big.png"><script type="application/ld+json">{"@graph":[{"@type":"Product","image":["/touch.png"],"logo":"/logo.svg"}]}</script></head><body></body></html>'),
            '/logo.svg': ('image/svg+xml', SVG), '/touch.png': ('image/png', PNG),
            '/fake.png': ('image/png', b'<html>not a picture</html>'),
            '/big.png': ('image/png', PNG + b'0' * (ms.LOGO_MAX_BYTES + 10)),
        }
        if self.path not in pages:
            self.send_response(404)
            self.end_headers()
            return
        ctype, body = pages[self.path]
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def call(port, path, body=None, method=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method=method or ('POST' if body is not None else 'GET'))
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
shop = ThreadingHTTPServer(('127.0.0.1', 0), Shop)
for s in (gemini, shop):
    threading.Thread(target=s.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE')}
original_check = page_fetch._check_public_host
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = Path(tmp)
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        os.environ.pop('GEMINI_API_KEY', None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        # no AI set up: 503, nothing sent
        status, body = call(port, '/api/milk/logo/find', {'name': 'Molk'})
        assert status == 503 and not MOCK['seen'], (status, body)
        os.environ['GEMINI_API_KEY'] = 'k'
        assert call(port, '/api/milk/logo/find', {'name': '  '})[0] == 400 and not MOCK['seen']

        # an answer with no website: no candidates, a message
        status, body = call(port, '/api/milk/logo/find', {'name': 'Molk'})
        assert status == 200 and body['candidates'] == [] and 'Molk' in body['message'], body
        sent = MOCK['seen'][-1]
        assert json.loads(sent['contents'][0]['parts'][0]['text']) == {'brand': 'Molk'} and sent['tools'] == [{'google_search': {}}], sent   # only the name goes out

        # the website's pictures: the SVG, the touch icon and the (large) og:image are good, a fake picture and a missing one are skipped
        page_fetch._check_public_host = lambda host, port: '127.0.0.1'
        MOCK['website'] = f'http://127.0.0.1:{shop.server_address[1]}/some/page'
        status, body = call(port, '/api/milk/logo/find', {'name': 'Molk'})
        assert status == 200 and [c['url'].rsplit('/', 1)[1] for c in body['candidates']] == ['logo.svg', 'touch.png', 'big.png'], body
        assert body['candidates'][0]['image'].startswith('data:image/svg+xml;base64,') and body['candidates'][1]['image'].startswith('data:image/png;base64,')
        assert body['website'].endswith('/') and ms.load_logos(Path(tmp)) == {}, body   # finding stores nothing

        # a product page typed by the user: no AI is asked; its product picture (og:image, JSON-LD) first, then its logos
        n = len(MOCK['seen'])
        status, body = call(port, '/api/milk/logo/find', {'name': 'Molk', 'url': f'http://127.0.0.1:{shop.server_address[1]}/product'})
        assert status == 200 and len(MOCK['seen']) == n, (status, body)
        assert [c['url'].rsplit('/', 1)[1] for c in body['candidates']] == ['big.png', 'touch.png', 'logo.svg'], body
        assert call(port, '/api/milk/logo/find', {'name': 'Molk', 'url': 'ftp://x/y'})[0] == 400 and call(port, '/api/milk/logo/find', {'url': f'http://127.0.0.1:{shop.server_address[1]}/blocked'})[1]['candidates'] == []
        # a candidate too large to store is refused (the browser shrinks the picked one first)
        assert call(port, '/api/milk/logo', {'name': 'Molk', 'image': body['candidates'][0]['image']})[0] == 400
        # a carton keeps its website
        status, carton = call(port, '/api/milk/cartons', {'name': 'Molk', 'volume_ml': 1000, 'website': 'https://shop.moelk.co/products/oat'})
        assert status == 200 and carton['website'] == 'https://shop.moelk.co/products/oat', carton
        assert call(port, '/api/milk/cartons', {'name': 'Molk', 'volume_ml': 1000, 'website': 'javascript:alert(1)'})[0] == 400
        assert call(port, '/api/milk/cartons', {'name': 'Molk', 'volume_ml': 1000})[1]['website'] == ''

        # a website that cannot be read
        dead = socket.socket(); dead.bind(('127.0.0.1', 0)); dead_port = dead.getsockname()[1]; dead.close()   # nothing listens there
        MOCK['website'] = f'http://127.0.0.1:{dead_port}/'
        status, body = call(port, '/api/milk/logo/find', {'name': 'Molk'})
        assert status == 200 and body['candidates'] == [] and 'could not be read' in body['message'], body

        # choosing one stores it; GET /api/milk shows it; delete removes it
        pick = ms.to_data_url(SVG)
        status, body = call(port, '/api/milk/logo', {'name': 'Molk', 'image': pick})
        assert status == 200 and body['name'] == 'molk', body
        assert call(port, '/api/milk')[1]['logos'] == {'molk': pick}
        assert call(port, '/api/milk/logo', {'name': 'Molk', 'image': 'data:image/png;base64,' + base64.b64encode(b'<html>').decode()})[0] == 400
        assert call(port, '/api/milk/logo/Molk', method='DELETE')[0] == 200 and call(port, '/api/milk')[1]['logos'] == {}
        assert call(port, '/api/milk/logo/Molk', method='DELETE')[0] == 404
    finally:
        page_fetch._check_public_host = original_check
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        httpd.shutdown()
        gemini.shutdown()
        shop.shutdown()

print('Milk logo test passed.')
