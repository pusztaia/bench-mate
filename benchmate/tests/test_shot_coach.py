"""AI coach: a coffee's shot summary to Gemini (generateContent with a response schema) through this server, the
answer checked and kept per coffee and mode; a local mock stands in for Gemini, nothing leaves this computer."""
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
import server  # noqa: E402
import shot_coach as sc  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)
ANSWER = {'headline': 'Getting closer.', 'what_happened': 'Finer grind slowed the shot from 24 s to 29 s and the sourness went.',
          'try_next': ['Keep the grind', 'Yield 40 g', 'Try 94 °C', 'a fourth'],
          'recipe': {'grind': '11', 'dose_g': '18', 'yield_g': 40, 'ratio': '1:2.2', 'temperature_c': 120,
                     'changed': 'yield', 'based_on_shots': [12, 13, 999]},
          'confidence': 'High', 'caveat': ''}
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


# --- the answer is checked: ranges, numbers from text, the ratio as 1:x, only the shots that were sent
a = sc.parse_answer(json.dumps(ANSWER), [11, 12, 13])
assert a['try_next'] == ANSWER['try_next'][:3] and a['confidence'] == 'high', a
r = a['recipe']
assert r == {'grind': '11', 'dose_g': 18.0, 'yield_g': 40.0, 'ratio': 2.2, 'temperature_c': None, 'changed': 'yield',
             'based_on_shots': [12, 13]}, r
assert sc.parse_answer(json.dumps({**ANSWER, 'recipe': {'changed': 'everything', 'dose_g': 3}}), [1])['recipe']['changed'] == 'none'
assert sc.parse_answer(json.dumps({**ANSWER, 'recipe': None}), [1])['recipe'] == {'grind': '', 'dose_g': None, 'yield_g': None,
                                                                                'ratio': None, 'temperature_c': None,
                                                                                'changed': 'none', 'based_on_shots': []}
for bad in ('not json', '[1]', json.dumps({'headline': '', 'what_happened': ''})):
    try:
        sc.parse_answer(bad, [1])
        raise AssertionError(f'accepted {bad!r}')
    except gemini_client.GeminiError:
        pass

gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE',
                                         'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL')}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.coach_dir = Path(tmp) / 'coaching'
    httpd.beans_dir = Path(tmp) / 'beans'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    bean = bean_import.save_bean(httpd.beans_dir, {'name': 'Huila', 'bags': [{'weight_g': 250, 'status': 'open'}]})
    shots = [{'id': 11, 'stars_1_5': 2}, {'id': 12, 'stars_1_5': 3}, {'id': 13, 'stars_1_5': 4}]
    context = {'mode': 'dial_in', 'coffee': {'name': 'Huila'}, 'shots': shots}
    ask = {'bean_id': bean['id'], 'mode': 'dial_in', 'context': context, 'context_key': 'k1'}
    try:
        # no key: 503, nothing sent
        os.environ.pop('GEMINI_API_KEY', None)
        os.environ.pop('BENCHMATE_GEMINI_MODEL', None)
        os.environ.pop('BENCHMATE_GEMINI_FALLBACK_MODEL', None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        status, body = call(port, '/api/coach', ask)
        assert status == 503 and not MOCK['seen'], (status, body)

        os.environ['GEMINI_API_KEY'] = 'k'
        status, rec = call(port, '/api/coach', ask)
        assert status == 200 and rec['answer']['recipe']['based_on_shots'] == [12, 13] and rec['shot_ids'] == [11, 12, 13], rec
        assert rec['context_key'] == 'k1' and rec['mode'] == 'dial_in' and rec['model'] == gemini_client.DEFAULT_MODEL
        sent = MOCK['seen'][-1]['body']
        assert json.loads(sent['contents'][0]['parts'][0]['text']) == context, 'exactly the page summary is sent'
        assert 'dial in this bag' in sent['systemInstruction']['parts'][0]['text'].lower()
        assert sent['generationConfig']['responseSchema']['type'] == 'OBJECT' and sent['generationConfig']['maxOutputTokens'] == 8192
        assert (httpd.coach_dir / f"{bean['id']}-dial_in.json").is_file()

        # kept per coffee and mode
        assert call(port, f"/api/coach/{bean['id']}?mode=dial_in")[1]['answer']['headline'] == 'Getting closer.'
        assert call(port, f"/api/coach/{bean['id']}?mode=review")[0] == 404
        review = {**ask, 'mode': 'review', 'context': {**context, 'mode': 'review'}}
        assert call(port, '/api/coach', review)[0] == 200
        assert 'review this coffee' in MOCK['seen'][-1]['body']['systemInstruction']['parts'][0]['text'].lower()
        assert call(port, f"/api/coach/{bean['id']}?mode=review")[0] == 200

        # the list of kept answers: one line each, the newest first, an unreadable file left out
        (httpd.coach_dir / 'broken-review.json').write_text('{', encoding='utf-8')
        kept = call(port, '/api/coach')[1]['answers']
        assert [k['mode'] for k in kept] and {k['mode'] for k in kept} == {'dial_in', 'review'} and all(k['bean_id'] == bean['id'] and k['headline'] == 'Getting closer.' for k in kept), kept
        assert [k['created_at'] for k in kept] == sorted((k['created_at'] for k in kept), reverse=True) and set(kept[0]) == {'bean_id', 'mode', 'created_at', 'headline'}

        # Gemini fails: 502 in words, the kept answer stays
        MOCK['status'] = 400
        status, body = call(port, '/api/coach', ask)
        assert status == 502 and 'refused the request' in body['error'], body
        MOCK['status'] = 200
        assert call(port, f"/api/coach/{bean['id']}?mode=dial_in")[1]['context_key'] == 'k1'

        # bad input
        assert call(port, '/api/coach', {**ask, 'bean_id': 'nope-000000'})[0] == 404
        assert call(port, '/api/coach', {**ask, 'bean_id': '../x'})[0] == 400
        assert call(port, '/api/coach', {**ask, 'mode': 'brew'})[0] == 400
        assert call(port, '/api/coach', {**ask, 'context': {}})[0] == 400
        assert call(port, '/api/coach', {**ask, 'context': {**context, 'shots': shots[:2]}})[0] == 400, 'at least 3 shots'
        assert call(port, '/api/coach', {**ask, 'context': {**context, 'pad': 'x' * (130 * 1024)}})[0] == 400
        assert call(port, f"/api/coach/{bean['id']}?mode=brew")[0] == 400
        assert call(port, '/api/coach/..%2Fx?mode=review')[0] == 400
    finally:
        httpd.shutdown()
        gemini.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

print('AI coach test passed.')
