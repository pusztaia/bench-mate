"""Settings -> AI: the services' order, on/off, models and OmniRoute's address saved in data/settings.json and used
by gemini_client (the order asked, an off service skipped, OmniRoute as a third OpenAI-compatible service with an
optional key), the Test button (one service only), and never a key in an answer. Local mocks stand in for Gemini and
the OpenAI-compatible services; nothing leaves this computer."""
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

import gemini_client as gc  # noqa: E402
import server  # noqa: E402

gc.RETRY_DELAYS_S = (0, 0)
SEEN = []  # (service, path, Authorization, body)


def mock(service, answer):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            SEEN.append((service, self.path, self.headers.get('Authorization'), body))
            out = json.dumps(answer(body)).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


ANSWERED = {}  # requested model -> the model the mock says answered (a gateway's combo)
chat = lambda text: lambda body: {'model': ANSWERED.get(body['model'], body['model']),  # noqa: E731
                                  'choices': [{'message': {'content': text}, 'finish_reason': 'stop'}]}
gemini = mock('gemini', lambda body: {'candidates': [{'content': {'parts': [{'text': '{"ok": "gemini"}'}]}}]})
groq = mock('groq', chat('{"ok": "groq"}'))
omni = mock('omniroute', chat('{"ok": true}'))


def call(port, path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=None if body is None else json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='GET' if body is None else 'POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


ENV = ('GEMINI_API_KEY', 'GROQ_API_KEY', 'OMNIROUTE_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GROQ_URL',
       'BENCHMATE_GEMINI_KEY_FILE', 'BENCHMATE_GROQ_KEY_FILE', 'BENCHMATE_OMNIROUTE_KEY_FILE',
       'BENCHMATE_OMNIROUTE_URL', 'BENCHMATE_OMNIROUTE_MODEL', 'BENCHMATE_GEMINI_MODEL',
       'BENCHMATE_GROQ_MODEL')
saved = {k: os.environ.get(k) for k in ENV}
with tempfile.TemporaryDirectory() as tmp:
    try:
        for k in ENV:
            os.environ.pop(k, None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'gemini-api-key')
        os.environ['BENCHMATE_GROQ_KEY_FILE'] = str(Path(tmp) / 'groq-api-key')
        os.environ['BENCHMATE_OMNIROUTE_KEY_FILE'] = str(Path(tmp) / 'omniroute-api-key')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        os.environ['BENCHMATE_GROQ_URL'] = f'http://127.0.0.1:{groq.server_address[1]}/openai/v1'
        omni_url = f'http://127.0.0.1:{omni.server_address[1]}/v1'
        gc.set_settings(None)

        # --- the checks: every service once in the order, known names only, a model name and an address or nothing
        s = gc.sanitise_settings({'order': ['omniroute', 'bogus', 'omniroute'], 'off': ['groq', 'x'],
                                  'models': {'groq': ' llama-3.3 ', 'gemini': '', 'nope': 'm'}, 'omniroute_url': 'http://10.0.0.5:20128/v1/'})
        assert s == {'order': ['omniroute', 'gemini', 'groq'], 'off': ['groq'], 'models': {'groq': 'llama-3.3'},
                     'omniroute_url': 'http://10.0.0.5:20128/v1', 'suggest_shots': 6}, s
        for bad in ({'models': {'groq': 'a b'}}, {'omniroute_url': 'ftp://x'}, {'omniroute_url': 'http://x/<script>'}):
            try:
                gc.sanitise_settings(bad)
                raise AssertionError(f'accepted {bad}')
            except ValueError:
                pass
        assert gc.set_settings({'omniroute_url': 'javascript:x'}) == gc.sanitise_settings({}), 'a broken saved value: defaults'

        data = Path(tmp) / 'data'
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        httpd.data_dir = data
        httpd.default_gaggimate = '127.0.0.1:9'
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]

        # nothing set up: not enabled, nothing sent
        st, ov = call(port, '/api/ai')
        assert st == 200 and ov['order'] == ['gemini', 'groq', 'omniroute'] and ov['usable'] == [], ov
        assert [p['missing'] for p in ov['providers']] == [['key'], ['key'], ['address', 'model']], ov
        assert call(port, '/api/explain/status')[1]['enabled'] is False
        st, body = call(port, '/api/ai/test', {'provider': 'groq'})
        assert st == 400 and 'not set up' in body['error'] and not SEEN, (st, body)

        # keys as files (as on the Pi), OmniRoute's address and model in Settings
        (Path(tmp) / 'gemini-api-key').write_text('GEMINI-SECRET\n', encoding='utf-8')
        (Path(tmp) / 'groq-api-key').write_text('GROQ-SECRET\n', encoding='utf-8')
        st, out = call(port, '/api/settings', {'ai': {'order': ['omniroute', 'groq', 'gemini'], 'off': [],
                                                      'models': {'omniroute': 'combo/coffee'}, 'omniroute_url': omni_url}})
        assert st == 200 and out['ai']['usable'] == ['omniroute', 'groq', 'gemini'], out
        assert json.loads((data / 'settings.json').read_text(encoding='utf-8'))['ai']['omniroute_url'] == omni_url
        assert 'SECRET' not in json.dumps(out) and 'SECRET' not in json.dumps(call(port, '/api/ai')[1]), 'never a key'
        st, out = call(port, '/api/settings', {'ai': {'models': {'groq': 'bad name!'}}})
        assert st == 400 and 'model name' in out['error'], out
        assert gc.usable() == ['omniroute', 'groq', 'gemini'], 'a refused save changes nothing'

        # the order is asked: OmniRoute first (no key file: no Authorization), its strict schema, model ' (OmniRoute)'
        text, name = gc.generate('sys', 'hi', max_output_tokens=50, response_schema={'type': 'OBJECT', 'properties': {}})
        assert text == '{"ok": true}' and name == 'combo/coffee (OmniRoute)' and gc.provider_of(name) == 'omniroute', name
        svc, path, auth, body = SEEN[-1]
        assert svc == 'omniroute' and path == '/v1/chat/completions' and auth is None and body['model'] == 'combo/coffee', SEEN[-1]
        assert body['response_format']['json_schema']['strict'] is True
        # through a combo another model answers: both are named
        ANSWERED['combo/coffee'] = 'google/gemini-2.5-flash'
        assert gc.generate('s', 'u', max_output_tokens=10)[1] == 'combo/coffee → google/gemini-2.5-flash (OmniRoute)'
        assert gc.provider_of('combo/coffee → google/gemini-2.5-flash (OmniRoute)') == 'omniroute'
        ANSWERED.clear()
        (Path(tmp) / 'omniroute-api-key').write_text('OMNI-KEY\n', encoding='utf-8')
        gc.generate('sys', 'hi', max_output_tokens=50)
        assert SEEN[-1][2] == 'Bearer OMNI-KEY' and SEEN[-1][3]['response_format'] == {'type': 'json_object'}

        # its answer failing the check: the next one (Groq); OmniRoute off: Groq first; only Gemini on: Gemini
        def not_omni(t):
            if '"ok": true' in t:
                raise gc.GeminiError('not the expected JSON')
        assert gc.generate('s', 'u', max_output_tokens=10, validate=not_omni)[1] == gc.GROQ_DEFAULT_MODEL + ' (Groq)'
        call(port, '/api/settings', {'ai': {'order': ['omniroute', 'groq', 'gemini'], 'off': ['omniroute'],
                                            'models': {'omniroute': 'combo/coffee'}, 'omniroute_url': omni_url}})
        n = len(SEEN)
        assert gc.generate('s', 'u', max_output_tokens=10)[1].endswith('(Groq)') and SEEN[n][0] == 'groq'
        call(port, '/api/settings', {'ai': {'order': ['gemini', 'groq', 'omniroute'], 'off': ['groq', 'omniroute'],
                                            'models': {'gemini': 'gemini-test'}}})
        text, name, web = gc.generate('s', 'u', max_output_tokens=10, search=True)
        assert name == 'gemini-test' and SEEN[-1][0] == 'gemini' and 'gemini-test' in SEEN[-1][1] and web == [], SEEN[-1][1]
        assert call(port, '/api/explain/status')[1] == {'enabled': True, 'providers': ['gemini'], 'model': 'gemini-test'}

        # Test: one service only, also when it is off in Settings
        n = len(SEEN)
        st, body = call(port, '/api/ai/test', {'provider': 'groq'})
        assert st == 200 and body['ok'] and body['model'].endswith('(Groq)') and isinstance(body['ms'], int), body
        assert [x[0] for x in SEEN[n:]] == ['groq'], 'only the one service'
        assert call(port, '/api/ai/test', {'provider': 'nope'})[0] == 400
        st, body = call(port, '/api/ai/test', {'provider': 'omniroute'})
        assert st == 400 and 'no address' in body['error'], body  # its address was removed with the last save

        # a fresh start reads the saved settings
        gc.set_settings(None)
        gc.set_settings(server.load_settings(data).get('ai'))
        assert gc.usable() == ['gemini'] and gc.model() == 'gemini-test'
        httpd.shutdown()
    finally:
        gc.set_settings(None)
        for srv in (gemini, groq, omni):
            srv.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

print('AI settings test passed.')
