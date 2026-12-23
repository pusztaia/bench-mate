"""gemini_client: the one AI call (key, model, busy retry, fallback, thought parts left out, response schema
passed on), and Groq when Gemini cannot answer (no key, busy, an answer that fails the check; the schema as a strict
JSON schema, best effort when refused; no web search) against local mocks; nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import gemini_client as gc  # noqa: E402

gc.RETRY_DELAYS_S = (0, 0)
MOCK = {'seen': [], 'busy': {}, 'text': '{"ok": true}', 'parts': None, 'finish': 'STOP'}
GROQ = {'seen': [], 'status': [], 'text': '{"ok": "groq"}', 'finish': 'stop'}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        model = self.path.split('/models/')[-1].split(':')[0]
        MOCK['seen'].append({'model': model, 'body': body})
        if MOCK['busy'].get(model, 0) > 0:
            MOCK['busy'][model] -= 1
            out, status = json.dumps({'error': {'message': 'high demand'}}).encode(), 503
        else:
            parts = MOCK['parts'] if MOCK['parts'] is not None else [{'text': 'hmm', 'thought': True}, {'text': MOCK['text']}]
            out, status = json.dumps({'candidates': [{'content': {'parts': parts}, 'finishReason': MOCK['finish']}]}).encode(), 200
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


class Groq(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        GROQ['seen'].append({'path': self.path, 'auth': self.headers.get('Authorization'), 'ua': self.headers.get('User-Agent'), 'body': body})
        status = GROQ['status'].pop(0) if GROQ['status'] else 200
        if status == 1010:  # Cloudflare's refusal: 403 with a plain-text body, no JSON error
            out = b'error code: 1010'
            self.send_response(403)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return
        answer = {'choices': [{'message': {'role': 'assistant', 'content': GROQ['text']}, 'finish_reason': GROQ['finish']}]}
        out = json.dumps(answer if status == 200 else {'error': {'message': 'nope'}}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


groq = ThreadingHTTPServer(('127.0.0.1', 0), Groq)
threading.Thread(target=groq.serve_forever, daemon=True).start()
gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE',
                                         'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL',
                                         'GROQ_API_KEY', 'BENCHMATE_GROQ_URL', 'BENCHMATE_GROQ_KEY_FILE',
                                         'BENCHMATE_GROQ_MODEL')}
try:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.pop('GEMINI_API_KEY', None)
        os.environ.pop('BENCHMATE_GEMINI_MODEL', None)
        os.environ.pop('BENCHMATE_GEMINI_FALLBACK_MODEL', None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        for k in ('GROQ_API_KEY', 'BENCHMATE_GROQ_MODEL'):
            os.environ.pop(k, None)
        os.environ['BENCHMATE_GROQ_KEY_FILE'] = str(Path(tmp) / 'no-groq')
        os.environ['BENCHMATE_GROQ_URL'] = f'http://127.0.0.1:{groq.server_address[1]}/openai/v1'
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        assert gc.status()['enabled'] is False
        try:
            gc.generate('sys', 'hello', max_output_tokens=100)
            raise AssertionError('no key: must not send')
        except gc.GeminiError as e:
            assert e.status == 503 and not MOCK['seen'], e

        os.environ['GEMINI_API_KEY'] = 'k'
        text, model = gc.generate('sys', 'hello', max_output_tokens=100, response_schema={'type': 'OBJECT'})
        assert text == '{"ok": true}' and model == gc.DEFAULT_MODEL, (text, model)
        body = MOCK['seen'][-1]['body']
        assert body['generationConfig'] == {'responseMimeType': 'application/json', 'maxOutputTokens': 100, 'responseSchema': {'type': 'OBJECT'}}
        assert body['systemInstruction']['parts'][0]['text'] == 'sys' and body['contents'][0]['parts'][0]['text'] == 'hello'
        gc.generate('sys', 'hello', max_output_tokens=100)
        assert 'responseSchema' not in MOCK['seen'][-1]['body']['generationConfig'], 'no schema: none sent'

        MOCK['busy'] = {gc.DEFAULT_MODEL: 99}
        assert gc.generate('s', 'u', max_output_tokens=10)[1] == gc.DEFAULT_FALLBACK_MODEL
        MOCK['busy'] = {}

        MOCK['parts'] = [{'text': 'only a thought', 'thought': True}]
        try:
            gc.generate('s', 'u', max_output_tokens=10)
            raise AssertionError('an answer of thoughts only is no answer')
        except gc.GeminiError as e:
            assert 'gave no answer' in str(e) and e.status == 502, e
        MOCK['parts'] = None
        MOCK['parts'], MOCK['finish'] = [{'text': '{"headline": "cut'}], 'MAX_TOKENS'
        try:
            gc.generate('s', 'u', max_output_tokens=10)
            raise AssertionError('a cut-off answer must say so')
        except gc.GeminiError as e:
            assert 'cut off' in str(e) and e.status == 502, e
        MOCK['finish'] = 'STOP'

        # --- Groq when Gemini cannot answer
        schema = {'type': 'OBJECT', 'properties': {'name': {'type': 'STRING'}, 'level': {'type': 'INTEGER', 'nullable': True},
                  'kind': {'type': 'STRING', 'enum': ['a', 'b'], 'nullable': True},
                  'tags': {'type': 'ARRAY', 'items': {'type': 'STRING'}}}, 'required': ['name']}
        assert gc.json_schema(schema) == {'type': 'object', 'properties': {
            'name': {'type': 'string'}, 'level': {'type': ['integer', 'null']},
            'kind': {'type': ['string', 'null'], 'enum': ['a', 'b', None]},
            'tags': {'type': 'array', 'items': {'type': 'string'}}},
            'required': ['name', 'level', 'kind', 'tags'], 'additionalProperties': False}
        (Path(tmp) / 'no-groq').write_text('groq-file-key\n', encoding='utf-8')  # the key from its file
        st = gc.status()
        assert st['providers'] == ['gemini', 'groq'] and gc.provider('groq')['model'] == gc.GROQ_DEFAULT_MODEL, st
        assert 'groq-file-key' not in json.dumps(st), 'never the key itself'

        MOCK['busy'] = {gc.DEFAULT_MODEL: 99, gc.DEFAULT_FALLBACK_MODEL: 99}  # Gemini busy after every try: Groq
        n = len(MOCK['seen'])
        text, model = gc.generate('sys', 'hello', max_output_tokens=300, response_schema=schema)
        assert text == '{"ok": "groq"}' and model == gc.GROQ_DEFAULT_MODEL + ' (Groq)' and gc.is_groq(model), (text, model)
        assert len(MOCK['seen']) - n == 4, 'Gemini tried first (3 times, then its fallback)'
        g = GROQ['seen'][-1]
        assert g['path'] == '/openai/v1/chat/completions' and g['auth'] == 'Bearer groq-file-key', g
        assert g['ua'] == gc.USER_AGENT and 'Python-urllib' not in g['ua'], 'not the default User-Agent Cloudflare refuses'
        assert g['body']['model'] == gc.GROQ_DEFAULT_MODEL and g['body']['max_completion_tokens'] == 300
        assert g['body']['messages'] == [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'hello'}]
        assert g['body']['response_format'] == {'type': 'json_schema', 'json_schema': {
            'name': 'answer', 'strict': True, 'schema': gc.json_schema(schema)}}
        MOCK['busy'] = {}

        # no Gemini key: Groq straight away; a strict schema Groq refuses (400) is asked again best effort
        os.environ.pop('GEMINI_API_KEY')
        os.environ['BENCHMATE_GROQ_MODEL'] = 'qwen/qwen3.8-27b'
        GROQ['status'] = [400]
        n, m = len(GROQ['seen']), len(MOCK['seen'])
        assert gc.generate('s', 'u', max_output_tokens=10, response_schema=schema)[1] == 'qwen/qwen3.8-27b (Groq)'
        assert [x['body']['response_format']['json_schema']['strict'] for x in GROQ['seen'][n:]] == [True, False]
        assert len(MOCK['seen']) == m, 'no Gemini key: Gemini is not asked'
        os.environ.pop('BENCHMATE_GROQ_MODEL')
        gc.generate('s', 'u', max_output_tokens=10)
        assert GROQ['seen'][-1]['body']['response_format'] == {'type': 'json_object'}, 'no schema: JSON mode'

        # an answer that fails the caller's check goes to Groq; web search: Gemini's sources, none from Groq
        os.environ['GEMINI_API_KEY'] = 'k'

        def only_groq(t):
            if 'groq' not in t:
                raise gc.GeminiError("Gemini's answer was not the expected JSON.")
        text, model, web = gc.generate('with search', 'u', max_output_tokens=10, response_schema=schema, search=True,
                                       validate=only_groq, plain_instruction='no search',
                                       plain_schema={'type': 'OBJECT', 'properties': {}})
        assert gc.is_groq(model) and web == [] and 'tools' in MOCK['seen'][-1]['body'], (model, web)
        g = GROQ['seen'][-1]['body']
        assert g['messages'][0]['content'] == 'no search' and 'tools' not in g, g
        assert g['response_format']['json_schema']['schema']['properties'] == {}, g
        assert gc.generate('s', 'u', max_output_tokens=10, search=True)[1] == gc.DEFAULT_MODEL, 'Gemini answers: Gemini'

        # both fail: both said
        MOCK['busy'] = {gc.DEFAULT_MODEL: 99, gc.DEFAULT_FALLBACK_MODEL: 99}
        GROQ['status'] = [401]
        try:
            gc.generate('s', 'u', max_output_tokens=10)
            raise AssertionError('both failed')
        except gc.GeminiError as e:
            assert 'Gemini is busy' in str(e) and 'Groq could not answer either: Groq refused the key' in str(e), e
        MOCK['busy'] = {}
        # a 403 without a JSON error (Cloudflare in front of Groq) is not "refused the key"
        os.environ.pop('GEMINI_API_KEY')
        GROQ['status'] = [1010]
        try:
            gc.generate('s', 'u', max_output_tokens=10)
            raise AssertionError('blocked')
        except gc.GeminiError as e:
            assert 'blocked the request before checking the key (HTTP 403)' in str(e) and 'refused the key' not in str(e), e
        os.environ['GEMINI_API_KEY'] = 'k'
        GROQ['finish'] = 'length'
        os.environ.pop('GEMINI_API_KEY')
        try:
            gc.generate('s', 'u', max_output_tokens=10)
            raise AssertionError('cut off')
        except gc.GeminiError as e:
            assert 'cut off' in str(e), e
        assert gc.clean('  a \n b ', 2) == 'a '
finally:
    gemini.shutdown()
    groq.shutdown()
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v

print('AI client (Gemini, Groq) test passed.')
