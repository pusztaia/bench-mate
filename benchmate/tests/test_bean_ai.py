"""Re-read with Gemini (a saved coffee, in English): the page's
visible text (no HTML or scripts) and, for a re-read, the coffee's details (not the user's notes or stock) to a mock
Gemini with the response schema; the answer checked (countries, enums, ranges) into a draft marked 'gemini'; no key
nothing sent; the routes. A local mock stands in for Gemini, nothing leaves this computer."""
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

PAGE = """<html><head><title>Kenya Kirinyaga PB | Example Roasters</title>
<meta name="description" content="A juicy Kenyan peaberry.">
<script>var tracking = 'secret-script-text';</script>
<style>.x{color:red}</style></head>
<body><nav>Shop  Cart</nav><h1>Kenya Kirinyaga PB</h1>
<p>Fekete ribizli, grapefruit és nádcukor ízjegyek. Mosott feldolgozás, 1700-1900 méter.</p>
<p>250 g · 6900 Ft</p></body></html>"""

ANSWER = {
    'name': 'Kenya Kirinyaga PB', 'roaster': 'Example Roasters',
    'origins': [{'country': 'Kenya', 'percent': None}, {'country': 'Atlantis', 'percent': 50}, {'country': 'kenya'}],
    'region': 'Kirinyaga', 'altitude': '1700-1900 m', 'altitude_min_m': 1700, 'altitude_max_m': 1900,
    'species': 'Arabica', 'variety': 'SL28, SL34', 'process': 'Mosott', 'base_process': 'Washed', 'fermentation': 'Sour',
    'roast': '', 'roast_level': 9, 'roast_profile': 'espresso',
    'tasting_notes': ['Blackcurrant', 'Grapefruit', 'Cane sugar', ''],
    'roast_date': '2026-10-02', 'pack_weight_g': 250, 'price': '6900', 'currency': 'huf', 'decaf': False,
    'brew': {'dose_g': 18, 'yield_g': 40, 'ratio': None, 'temperature_c': 250, 'time_s': 28},
}
MOCK = {'text': json.dumps(ANSWER), 'seen': [], 'notes_seen': [], 'notes_fail': False, 'grounding': None}
EN = {'fekete ribizli': 'Blackcurrant', 'Fekete ribizli': 'Blackcurrant', 'nádcukor': 'Cane sugar'}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        status, text = 200, MOCK['text']
        if 'Translate each coffee tasting note' in body['systemInstruction']['parts'][0]['text']:
            MOCK['notes_seen'].append(body)  # the second, small call: the tasting notes in English
            notes = json.loads(body['contents'][0]['parts'][0]['text'])['notes']
            status, text = (503, '') if MOCK['notes_fail'] else (200, json.dumps({'notes': [EN.get(n, n) for n in notes]}))
        else:
            MOCK['seen'].append(body)
        candidate = {'content': {'parts': [{'text': text}]}}
        if MOCK['grounding'] and 'tools' in body:
            candidate['groundingMetadata'] = MOCK['grounding']
        out = json.dumps({'candidates': [candidate]} if status == 200 else {'error': {'message': 'busy'}}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


def call(port, path, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# --- the schema as Gemini takes it: no empty string among enum values (HTTP 400 "enum[0]: cannot be empty")
def enums(node):
    if isinstance(node, dict):
        if 'enum' in node:
            yield node['enum']
        for v in node.values():
            yield from enums(v)
for values in enums(bean_ai.RESPONSE_SCHEMA):
    assert values and all(isinstance(v, str) and v.strip() for v in values), values

# --- what goes out: the visible text, title, description; never scripts, styles or HTML
p = bean_ai.page_payload(text=PAGE, url='https://roaster.example/kenya')
assert p['title'].startswith('Kenya Kirinyaga PB') and p['description'] == 'A juicy Kenyan peaberry.', p
assert 'Fekete ribizli' in p['text'] and '6900 Ft' in p['text'], p['text']
assert 'secret-script-text' not in json.dumps(p) and '<p>' not in p['text'] and 'color:red' not in p['text'], p
assert bean_ai.page_payload(text='Kenya AA\nWashed\nNotes: lime')['text'] == 'Kenya AA\nWashed\nNotes: lime'
long_page = bean_ai.page_payload(text='\n'.join(['x' * 99] * 1000))
assert len(long_page['text']) <= bean_ai.MAX_PAGE_CHARS, len(long_page['text'])

# --- the answer, checked
b = bean_ai.parse_answer(json.dumps(ANSWER), 'https://roaster.example/kenya')
assert b['origins'] == [{'country': 'Kenya', 'percent': None}], b['origins']  # unknown and repeated countries left out
assert b['base_process'] == 'Washed' and b['fermentation'] is None and b['roast_level'] is None, b  # bad enum / range out
assert b['tasting_notes'] == ['Blackcurrant', 'Grapefruit', 'Cane sugar'] and b['currency'] == 'HUF' and b['price'] == 6900
assert b['brew']['dose_g'] == 18 and b['brew']['temperature_c'] is None and b['brew']['ratio'] is not None, b['brew']
assert b['altitude_min_m'] == 1700 and b['altitude_max_m'] == 1900 and b['url'] == 'https://roaster.example/kenya'
assert b['sources']['origins'] == 'gemini' and b['sources']['brew'] == 'gemini' and 'roast' not in b['sources'], b['sources']
assert bean_ai.parse_answer(json.dumps({'name': '', 'origins': [{'country': 'Ethiopia'}]}))['name'] == ''
nulls = bean_ai.parse_answer(json.dumps({'name': 'X', 'process': 'Washed', 'species': None, 'base_process': None,
                                         'fermentation': None, 'roast_profile': None}))
assert nulls['species'] == '' and nulls['base_process'] is None and nulls['roast_profile'] == '', nulls
# --- fields from the web search: marked 'gemini-search' (a field's companions too); only SEARCH_FIELDS count
web = bean_ai.parse_answer(json.dumps({**ANSWER, 'farm': 'Kiamugumo', 'importer': 'Example Imports', 'certification': 'Organic',
                                       'from_search': ['farm', 'importer', 'altitude', 'tasting_notes', 'producer']}))
assert web['importer'] == 'Example Imports' and web['certification'] == 'Organic', web
assert web['sources']['farm'] == web['sources']['importer'] == 'gemini-search', web['sources']
assert web['sources']['altitude'] == 'gemini-search' and web['sources']['certification'] == 'gemini', web['sources']
assert web['sources']['tasting_notes'] == 'gemini' and 'producer' not in web['sources'], web['sources']  # not searchable / empty
assert 'importer' in bean_ai.SEARCH_FIELDS and 'price' not in bean_ai.SEARCH_FIELDS and 'tasting_notes' not in bean_ai.SEARCH_FIELDS
assert set(bean_ai.RESPONSE_SCHEMA['properties']['from_search']['items']['enum']) == set(bean_ai.SEARCH_FIELDS)
# read by Groq (when Gemini cannot answer): no web search, so no search rules, no from_search, every field 'groq'
grq = bean_ai.parse_answer(json.dumps({**ANSWER, 'farm': 'Kiamugumo', 'from_search': ['farm']}), provider='groq')
assert grq['sources']['farm'] == 'groq' and set(grq['sources'].values()) == {'groq'}, grq['sources']
assert 'from_search' not in bean_ai.PLAIN_SCHEMA['properties'] and 'Web search' not in bean_ai.PLAIN_REREAD_INSTRUCTION
assert 'Web search' not in bean_ai.PLAIN_REREAD_INSTRUCTION and 'Web search' in bean_ai.REREAD_INSTRUCTION
for bad in ('not json', '[1]', json.dumps({'name': ''})):
    try:
        bean_ai.parse_answer(bad)
        raise AssertionError(f'accepted {bad!r}')
    except gemini_client.GeminiError:
        pass

# --- the route: no key nothing sent; with a key the schema goes along and a draft comes back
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
        # a page read for a coffee that has only a name so far (the editor's Read with AI on a new coffee)
        def read():
            return call(port, '/api/beans/reread', {'bean': {'name': 'Kenya', 'url': 'https://roaster.example/kenya'}, 'text': PAGE})
        status, body = read()
        assert status == 503 and 'Gemini API key' in body['error'] and not MOCK['seen'], (status, body)

        os.environ['GEMINI_API_KEY'] = 'k'
        status, body = read()
        assert status == 200 and body['bean']['name'] == 'Kenya Kirinyaga PB' and body['model'] and body['sent_chars'] > 100, body
        sent = MOCK['seen'][-1]
        assert sent['generationConfig']['responseSchema'] == bean_ai.RESPONSE_SCHEMA
        user = json.loads(sent['contents'][0]['parts'][0]['text'])['page']
        assert user['url'] == 'https://roaster.example/kenya' and 'Fekete ribizli' in user['text'] and 'secret-script-text' not in json.dumps(user)
        assert 'never guess' in sent['systemInstruction']['parts'][0]['text']
        # Google Search on for the reading (not for the notes' translation), its pages back as web_sources
        assert sent['tools'] == [{'google_search': {}}] and 'Web search' in sent['systemInstruction']['parts'][0]['text'], sent.get('tools')
        assert 'tools' not in MOCK['notes_seen'][-1] and body['web_sources'] == [], body
        MOCK['grounding'] = {'webSearchQueries': ['Kiamugumo Kenya PB'], 'groundingChunks': [
            {'web': {'uri': 'https://vertexaisearch.example/redirect/1', 'title': 'importer.example'}},
            {'web': {'uri': 'https://vertexaisearch.example/redirect/1', 'title': 'importer.example'}},
            {'web': {'uri': 'javascript:alert(1)', 'title': 'bad'}}, {'retrievedContext': {}}]}
        status, body = read()
        assert status == 200 and body['web_sources'] == [{'title': 'importer.example', 'url': 'https://vertexaisearch.example/redirect/1'}], body
        MOCK['grounding'] = None

        MOCK['text'] = json.dumps({'name': '', 'origins': []})
        status, body = read()
        assert status == 502 and 'no coffee details' in body['error'], (status, body)

        # --- the tasting notes always end in English: a second call translates what the main answer left Hungarian
        MOCK['text'] = json.dumps({**ANSWER, 'tasting_notes': ['Fekete ribizli', 'Grapefruit', 'nádcukor']})
        status, body = read()
        assert status == 200 and body['bean']['tasting_notes'] == ['Blackcurrant', 'Grapefruit', 'Cane sugar'], body['bean']
        assert json.loads(MOCK['notes_seen'][-1]['contents'][0]['parts'][0]['text']) == {'notes': ['Fekete ribizli', 'Grapefruit', 'nádcukor']}
        assert MOCK['notes_seen'][-1]['generationConfig']['responseSchema'] == bean_ai.NOTES_SCHEMA
        MOCK['notes_fail'] = True  # that call failing keeps the notes as they came; the reading itself stands
        status, body = read()
        assert status == 200 and body['bean']['tasting_notes'] == ['Fekete ribizli', 'Grapefruit', 'nádcukor'], body
        MOCK['notes_fail'] = False

        # --- Re-read a saved coffee: its details (not the user's notes, bags or usage) and its page, the coffee in English
        MOCK['text'] = json.dumps({**ANSWER, 'process': 'Washed', 'description': 'A juicy Kenyan peaberry.',
                                   'brew': {'dose_g': 18, 'yield_g': 40, 'note': 'Grind a little finer.'}})
        coffee = {'id': 'kenya-abc123', 'name': 'Kenya Kirinyaga PB', 'roaster': 'Example Roasters', 'process': 'Mosott',
                 'tasting_notes': ['fekete ribizli'], 'notes': 'MY-PRIVATE-NOTE', 'url': '',
                 'bags': [{'id': 'b1', 'weight_g': 250, 'status': 'open', 'usage': [{'at': '2026-10-01', 'g': 18}]}]}
        n = len(MOCK['seen'])
        status, body = call(port, '/api/beans/reread', {'bean': coffee})
        assert status == 200 and body['source'] == 'saved' and body['page_error'] == '', body
        assert body['bean']['process'] == 'Washed' and body['bean']['description'] == 'A juicy Kenyan peaberry.', body['bean']
        assert body['bean']['brew']['note'] == 'Grind a little finer.' and body['bean']['sources']['description'] == 'gemini'
        sent = json.loads(MOCK['seen'][n]['contents'][0]['parts'][0]['text'])
        assert sent['page'] is None and sent['saved']['process'] == 'Mosott' and sent['saved']['tasting_notes'] == ['fekete ribizli'], sent
        assert 'MY-PRIVATE-NOTE' not in json.dumps(sent) and 'bags' not in sent['saved'] and 'usage' not in json.dumps(sent), sent
        assert 'put it in English' in MOCK['seen'][n]['systemInstruction']['parts'][0]['text']
        assert MOCK['seen'][n]['tools'] == [{'google_search': {}}] and body['web_sources'] == [], body

        # with pasted page text: the page goes along
        status, body = call(port, '/api/beans/reread', {'bean': coffee, 'text': PAGE})
        sent = json.loads(MOCK['seen'][-1]['contents'][0]['parts'][0]['text'])
        assert status == 200 and body['source'] == 'page' and 'Fekete ribizli' in sent['page']['text'], body

        # a product page that cannot be read: the saved details are translated, and it says why
        status, body = call(port, '/api/beans/reread', {'bean': {**coffee, 'url': 'http://127.0.0.1:9/kenya'}})
        sent = json.loads(MOCK['seen'][-1]['contents'][0]['parts'][0]['text'])
        assert status == 200 and body['source'] == 'saved' and body['page_error'] and sent['page'] is None, body

        # no name: refused before anything is sent; no key: 503, nothing sent
        n = len(MOCK['seen'])
        assert call(port, '/api/beans/reread', {'bean': {'name': ''}})[0] == 400 and len(MOCK['seen']) == n
        os.environ.pop('GEMINI_API_KEY')
        status, body = call(port, '/api/beans/reread', {'bean': coffee})
        assert status == 503 and len(MOCK['seen']) == n, (status, body)
    finally:
        httpd.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

print('bean ai ok')
