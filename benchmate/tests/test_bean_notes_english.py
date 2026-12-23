"""Translate to English (Beans editor, 1.4): only the coffee's tasting-note texts go to the AI (never the name, the user's notes, the bags), the answer must have the
same number of notes (else an error, the notes stay as they were), a failing AI is an error and not a silent no-change, no key means nothing is sent, and the
route refuses an empty, wrong or oversized list before any call. A local mock stands in for Gemini, nothing leaves this computer."""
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

import bean_ai  # noqa: E402
import gemini_client  # noqa: E402
import server  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)
EN = {'fekete ribizli': 'Blackcurrant', 'nádcukor': 'Cane sugar', 'Fekete ribizli': 'Blackcurrant', 'cukor': 'Cane sugar'}
MOCK = {'seen': [], 'fail': False, 'answer': None}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append(body)
        notes = json.loads(body['contents'][0]['parts'][0]['text'])['notes']
        status, text = (503, '') if MOCK['fail'] else (200, json.dumps({'notes': MOCK['answer'] if MOCK['answer'] is not None else [EN.get(n, n) for n in notes]}))
        out = json.dumps({'candidates': [{'content': {'parts': [{'text': text}]}}]} if status == 200 else {'error': {'message': 'busy'}}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


def call(port, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/beans/notes-english', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE')}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        os.environ.pop('GEMINI_API_KEY', None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'

        # no AI set up: 503, nothing sent
        status, body = call(port, {'notes': ['fekete ribizli']})
        assert status == 503 and not MOCK['seen'], (status, body)

        os.environ['GEMINI_API_KEY'] = 'k'
        # the list is checked before any call
        for bad in ({}, {'notes': 'x'}, {'notes': []}, {'notes': ['', '   ', 5, None]}, {'notes': ['a'] * (bean_ai.MAX_NOTES + 1)}):
            status, body = call(port, bad)
            assert status == 400 and not MOCK['seen'], (bad, status, body)

        # a translation: only the note texts go, nothing else of the coffee
        status, body = call(port, {'notes': ['fekete ribizli', 'Grapefruit', 'nádcukor'], 'bean': {'name': 'SECRET-NAME', 'notes': 'MY-PRIVATE-NOTE', 'bags': [{'weight_g': 250}]}, 'name': 'SECRET-NAME'})
        assert status == 200 and body['notes'] == ['Blackcurrant', 'Grapefruit', 'Cane sugar'] and body['changed'] is True and body['model'], (status, body)
        sent = MOCK['seen'][-1]
        assert json.loads(sent['contents'][0]['parts'][0]['text']) == {'notes': ['fekete ribizli', 'Grapefruit', 'nádcukor']}
        assert 'SECRET-NAME' not in json.dumps(sent) and 'MY-PRIVATE-NOTE' not in json.dumps(sent)
        assert sent['generationConfig']['responseSchema'] == bean_ai.NOTES_SCHEMA and 'tools' not in sent   # no web search for a translation

        # already English: nothing changed
        status, body = call(port, {'notes': ['Blackcurrant', 'Cane sugar']})
        assert status == 200 and body['notes'] == ['Blackcurrant', 'Cane sugar'] and body['changed'] is False, body

        # two notes that come out the same are one (case-blind), the order kept
        status, body = call(port, {'notes': ['nádcukor', 'cukor', 'Grapefruit']})
        assert status == 200 and body['notes'] == ['Cane sugar', 'Grapefruit'] and body['changed'] is True, body

        # long notes are cut before they go
        call(port, {'notes': ['x' * 500]})
        assert len(json.loads(MOCK['seen'][-1]['contents'][0]['parts'][0]['text'])['notes'][0]) <= bean_ai.MAX_NOTE_CHARS

        # an answer of another length is an error, not a quiet no-change
        MOCK['answer'] = ['Blackcurrant']
        status, body = call(port, {'notes': ['fekete ribizli', 'nádcukor']})
        assert status == 502 and 'nothing was changed' in body['error'], (status, body)
        MOCK['answer'] = ['Blackcurrant', '']
        status, body = call(port, {'notes': ['fekete ribizli', 'nádcukor']})
        assert status == 502, (status, body)
        MOCK['answer'] = None

        # the AI failing is an error too
        MOCK['fail'] = True
        status, body = call(port, {'notes': ['fekete ribizli']})
        assert status >= 500 and body.get('error'), (status, body)
        MOCK['fail'] = False

        # the old quiet helper (used by the readings) still keeps the notes when the AI fails
        MOCK['fail'] = True
        assert bean_ai.english_notes(['fekete ribizli']) == ['fekete ribizli']
        MOCK['fail'] = False
    finally:
        httpd.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
gemini.shutdown()
print('bean notes english ok')
