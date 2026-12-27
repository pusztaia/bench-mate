"""Where to set the grinder (Profiles): the AI's first setting for a coffee without shots, through this server, checked and kept
per coffee, profile, grinder, basket and puck screen; a local mock stands in for Gemini, nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bean_import  # noqa: E402
import gemini_client  # noqa: E402
import grind_start  # noqa: E402
import server  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)
GOOD = {'grind_setting': '11.3', 'rpm': 820, 'dose_g': 18, 'why': 'Close to Huila.', 'caveat': ''}
MOCK = {'text': json.dumps(GOOD), 'seen': []}

# the answer's check: half steps, 50 rpm, what is out of range left out; no setting is no answer
assert grind_start.parse_answer(json.dumps(GOOD)) == {'grind_setting': 11.5, 'rpm': 800, 'dose_g': 18.0, 'why': 'Close to Huila.', 'caveat': ''}
a = grind_start.parse_answer(json.dumps({'grind_setting': 9, 'rpm': 9, 'dose_g': 99}))
assert (a['grind_setting'], a['rpm'], a['dose_g'], a['why']) == (9, None, None, ''), a
for bad in ('no', '[]', '{}', json.dumps({**GOOD, 'grind_setting': 900}), json.dumps({**GOOD, 'grind_setting': None})):
    try:
        grind_start.parse_answer(bad)
        raise AssertionError(f'accepted {bad!r}')
    except gemini_client.GeminiError:
        pass


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        MOCK['seen'].append(self.rfile.read(int(self.headers['Content-Length'])).decode())
        out = json.dumps({'candidates': [{'content': {'parts': [{'text': MOCK['text']}]}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


def call(port, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/grind-start', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
KEYS = ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE', 'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL')
saved = {k: os.environ.pop(k, None) for k in KEYS}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir, httpd.beans_dir, httpd.default_gaggimate = Path(tmp), Path(tmp) / 'beans', '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    bean = bean_import.save_bean(httpd.beans_dir, {'name': 'New one', 'bags': []})
    body = {'bean_id': bean['id'], 'profile': 'Nine', 'grinder': 'Mill', 'basket': 'Wide', 'screen': 'Mesh',
            'context': {'coffee': {'name': 'New one', 'price': 'PRIVATE'}, 'profile': {'name': 'Nine'}, 'equipment': {'grinder': {'name': 'Mill', 'ai_notes': 'fresh burrs'}}, 'this_coffee': [{'profile': {'name': 'Late bloom'}, 'grind_setting': 9}], 'other_coffees': []}}
    try:
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}'
        assert call(port) == (200, {'answers': []}), 'none kept yet'
        assert call(port, body)[0] == 503 and not MOCK['seen'], 'no key: nothing is sent'
        os.environ['GEMINI_API_KEY'] = 'test-key'
        status, rec = call(port, body)
        assert status == 200 and rec['answer']['grind_setting'] == 11.5 and (rec['profile'], rec['grinder'], rec['basket'], rec['screen']) == ('Nine', 'Mill', 'Wide', 'Mesh'), rec
        assert 'fresh burrs' in MOCK['seen'][-1] and 'Late bloom' in MOCK['seen'][-1] and 'PRIVATE' not in MOCK['seen'][-1], 'the notes go, a price never'
        assert call(port, {**body, 'basket': 'Small'})[0] == 200 and call(port, {**body, 'screen': None})[0] == 200 and call(port, {**body, 'grinder': 'Hand'})[0] == 200
        MOCK['text'] = json.dumps({**GOOD, 'grind_setting': 14})
        assert call(port, body)[0] == 200
        kept = call(port)[1]['answers']
        assert [(k['grinder'], k['basket'], k['screen'], k['answer']['grind_setting']) for k in kept] == [('Mill', 'Wide', 'Mesh', 14), ('Hand', 'Wide', 'Mesh', 11.5), ('Mill', 'Wide', '', 11.5), ('Mill', 'Small', 'Mesh', 11.5)], kept
        MOCK['text'] = '{"why": "no idea"}'
        assert call(port, body)[0] == 502 and call(port)[1]['answers'] == kept, 'a bad answer keeps the old one'
        n = len(MOCK['seen'])
        assert call(port, {**body, 'bean_id': 'nope-000000'})[0] == 404 and call(port, {**body, 'bean_id': '../x'})[0] == 400
        assert call(port, {**body, 'profile': ''})[0] == 400 and call(port, {**body, 'context': {}})[0] == 400 and call(port, {**body, 'context': 'x'})[0] == 400
        assert call(port, {**body, 'context': {**body['context'], 'pad': 'x' * 40000}})[0] == 400
        assert len(MOCK['seen']) == n, 'a refused request sends nothing'
        (Path(tmp) / 'grind-starts.json').write_text('{broken', encoding='utf-8')
        assert call(port) == (200, {'answers': []}), 'a broken file is no answer'
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        httpd.shutdown()
        gemini.shutdown()
print('grind start: checked, kept per coffee, profile, grinder, basket and puck screen')
