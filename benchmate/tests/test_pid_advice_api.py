"""PID advice, AI opinion on request: the page's figures to the AI of Settings -> AI (here a local Gemini mock, nothing leaves this computer),
the checked answer kept in data/pid-advice/last.json. Read only: nothing reaches the GaggiMate."""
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

import gemini_client  # noqa: E402
import pid_advice as pa  # noqa: E402
import server  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)
ANSWER = {'headline': 'Overshoot is the issue.', 'assessment': 'The boiler overshoots by 2.4 degrees on every heat-up.',
          'suggestion': 'Lower Kp by about 10 percent and look at the next heat-up.', 'caution': 'Few heat-ups so far.'}
MOCK = {'status': 200, 'text': json.dumps(ANSWER), 'seen': []}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append({'path': self.path, 'body': body})
        if MOCK['status'] != 200:
            out = json.dumps({'error': {'message': 'mock refusal'}}).encode()
        else:
            out = json.dumps({'candidates': [{'content': {'parts': [{'text': MOCK['text']}]}}]}).encode()
        self.send_response(MOCK['status'])
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


def call(port, path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# --- the answer is checked: bounded plain text, the four fields
a = pa.parse_answer(json.dumps({**ANSWER, 'assessment': 'x' * 5000, 'extra': 'ignored'}))
assert set(a) == {'headline', 'assessment', 'suggestion', 'caution'} and len(a['assessment']) <= 1500, a
assert pa.parse_answer(json.dumps({'headline': 'h', 'assessment': ''}))['caution'] == ''
for bad in ('not json', '[1]', json.dumps({'headline': '', 'assessment': ''})):
    try:
        pa.parse_answer(bad)
        raise AssertionError(f'accepted {bad!r}')
    except gemini_client.GeminiError:
        pass

gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE',
                                         'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL')}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.pid_advice_dir = Path(tmp) / 'pid-advice'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    context = {'current_pid': '58.397,1.027,249.055,0', 'pid_since_s': 3600, 'heater_w': 1200,
               'pids': [{'pid': '58.397,1.027,249.055,0', 'heatups': [{'ago_s': 100, 'overshoot_c': 2.4}], 'shots': []}],
               'observations': ['Overshoot 2.4 C'], 'rule_advice': {'status': 'ok', 'coefficient': 'kp', 'direction': 'down', 'step_pct': 10, 'reason': 'r'}}
    ask = {'context': context, 'context_key': 'abc123'}
    try:
        assert call(port, '/api/pid/advice')[0] == 404                       # nothing kept yet
        # no key: 503, nothing sent
        os.environ.pop('GEMINI_API_KEY', None)
        os.environ.pop('BENCHMATE_GEMINI_MODEL', None)
        os.environ.pop('BENCHMATE_GEMINI_FALLBACK_MODEL', None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        status, body = call(port, '/api/pid/advice', ask)
        assert status == 503 and not MOCK['seen'], (status, body)

        os.environ['GEMINI_API_KEY'] = 'k'
        status, rec = call(port, '/api/pid/advice', ask)
        assert status == 200 and rec['answer']['headline'] == 'Overshoot is the issue.' and rec['context_key'] == 'abc123', rec
        assert rec['model'] == gemini_client.DEFAULT_MODEL and rec['created_at'].endswith('Z'), rec
        sent = MOCK['seen'][-1]['body']
        assert json.loads(sent['contents'][0]['parts'][0]['text']) == context, 'exactly the page summary is sent'
        instruction = sent['systemInstruction']['parts'][0]['text'].lower()
        assert 'pid' in instruction and 'never invent' in instruction and 'at its limit' in instruction
        assert 'feed-forward' in instruction and '1000 / the heater' in instruction and 'duty' in instruction, 'the AI is told what Kff and hp are'
        assert sent['generationConfig']['responseSchema']['type'] == 'OBJECT'
        assert (httpd.pid_advice_dir / 'last.json').is_file()
        kept = call(port, '/api/pid/advice')
        assert kept[0] == 200 and kept[1]['answer']['suggestion'].startswith('Lower Kp'), kept

        # the AI fails: 502 in words, the kept answer stays
        MOCK['status'] = 400
        status, body = call(port, '/api/pid/advice', {**ask, 'context_key': 'other'})
        assert status == 502 and 'refused the request' in body['error'], body
        MOCK['status'] = 200
        assert call(port, '/api/pid/advice')[1]['context_key'] == 'abc123'
        # a malformed answer: 502, the kept answer stays
        MOCK['text'] = 'not json at all'
        assert call(port, '/api/pid/advice', {**ask, 'context_key': 'other'})[0] == 502
        MOCK['text'] = json.dumps(ANSWER)
        assert call(port, '/api/pid/advice')[1]['context_key'] == 'abc123'

        # bad input: empty, not a dict, an unexpected field (the page sends only the figures), too large
        n = len(MOCK['seen'])
        assert call(port, '/api/pid/advice', {**ask, 'context': {}})[0] == 400
        assert call(port, '/api/pid/advice', {**ask, 'context': 'x'})[0] == 400
        assert call(port, '/api/pid/advice', {**ask, 'context': {**context, 'profile_name': 'Secret'}})[0] == 400
        assert call(port, '/api/pid/advice', {**ask, 'context': {**context, 'pids': 'x'}})[0] == 400
        assert call(port, '/api/pid/advice', {**ask, 'context': {**context, 'observations': ['x' * (70 * 1024)]}})[0] == 400
        assert len(MOCK['seen']) == n, 'a refused summary is never sent'
    finally:
        httpd.shutdown()
        gemini.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

# room for a thinking model behind OmniRoute: its reasoning counts against the limit (4096 ran out: "cut off before it was complete")
assert pa.MAX_OUTPUT_TOKENS >= 8192, pa.MAX_OUTPUT_TOKENS
print('PID advice API test passed.')
