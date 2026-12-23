"""Coffee rating advice (coffee_advice.py, POST /api/coffee-advice): the owner's ratings and the coffees' properties to Gemini
through this server, the answer checked and kept; a local mock stands in for Gemini, nothing leaves this computer."""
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
import coffee_advice as ca  # noqa: E402
import gemini_client  # noqa: E402
import server  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)

ANSWER = {'headline': 'Washed East Africans, light.', 'summary': 'You rate fruit-forward washed coffees highest.',
          'look_for': [{'trait': 'Washed Kenyan or Ethiopian, light roast', 'why': 'Your 9s and 10s are those.'}],
          'avoid': [{'trait': 'Dark roasts', 'why': 'Both 3s are dark.'}],
          'products': [{'name': 'Kenya Gatomboya', 'roaster': 'Bagira Coffee', 'url': 'https://bagira.example/gatomboya', 'why': 'Black currant, washed.'},
                       {'name': 'Unknown roaster coffee', 'roaster': 'Nobody', 'url': 'https://nobody.example/x', 'why': 'x'},
                       {'name': 'No link', 'roaster': 'Bagira Coffee', 'url': 'javascript:alert(1)', 'why': 'x'}],
          'search_for': {'countries': ['Ethiopia', ' Kenya ', 'ethiopia', 7, '', 'x' * 200], 'regions': ['Yirgacheffe', 'Kirinyaga'],
                         'processes': ['Washed', 'Natural'], 'fermentations': [], 'varieties': ['Heirloom', 'SL28', 'SL34', 'Bourbon', 'Typica', 'Catuai', 'Gesha'],
                         'roasts': ['Light', 'Omni'], 'altitude': '1700-2000 m', 'notes': ['apricot', 'toffee'], 'avoid': ['Anaerobic', 'rosehip'],
                         'nonsense': ['x']},
          'confidence': 'Medium', 'caveat': 'Check the roaster pages: stock changes.'}
MOCK = {'status': 200, 'text': json.dumps(ANSWER), 'seen': []}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append({'path': self.path, 'body': body})
        out = json.dumps({'candidates': [{'content': {'parts': [{'text': MOCK['text']}]}}]}).encode() if MOCK['status'] == 200 \
            else json.dumps({'error': {'message': 'mock refusal'}}).encode()
        self.send_response(MOCK['status'])
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


OMNI = {'seen': [], 'text': json.dumps({**ANSWER, 'products': []})}


class Omni(BaseHTTPRequestHandler):
    def do_POST(self):
        OMNI['seen'].append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        out = json.dumps({'model': 'gemini-3.8-flash-high', 'usage': {'prompt_tokens': 10, 'completion_tokens': 5},
                          'choices': [{'message': {'role': 'assistant', 'content': OMNI['text']}, 'finish_reason': 'stop'}]}).encode()
        self.send_response(200)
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


# --- the roaster list: cleaned, limited
rs = ca.clean_roasters([{'name': ' Bagira Coffee ', 'url': 'https://bagira.example'}, {'name': 'No site'},
                        {'name': 'Bad', 'url': 'ftp://x'}, {'name': '', 'url': 'https://x'}, 'junk', {'name': 'Bagira Coffee', 'url': 'https://again'}])
assert rs == [{'name': 'Bagira Coffee', 'url': 'https://bagira.example'}, {'name': 'No site', 'url': ''}, {'name': 'Bad', 'url': ''}], rs
assert len(ca.clean_roasters([{'name': f'R{i}', 'url': ''} for i in range(40)])) == ca.MAX_ROASTERS


# --- the context: ratings and properties only
def bean(name, rating=None, **kw):
    return {**bean_import.empty_bean(), 'name': name, 'roaster': 'Bagira Coffee', 'my_rating': rating,
            'origins': [{'country': 'Kenya', 'percent': None}], 'tasting_notes': ['black currant'], 'roast_level': 1,
            'price': 4200, 'pack_weight_g': 250, 'bags': [{'id': 'b', 'weight_g': 250, 'usage': [{'at': '2026-10-20', 'g': 90}]}], **kw}


beans = [bean('A', 9, my_aspects={**{k: None for k in bean_import.ASPECTS}, 'acidity': 9}), bean('B', 3), bean('C', 8), bean('Unrated')]
ctx = ca.build_context(beans, [{'name': 'Bagira Coffee', 'url': 'https://bagira.example'}])
text = json.dumps(ctx)
for secret in ('4200', '250', 'usage', 'bags', '192.168'):
    assert secret not in text, secret
assert [c['rating'] for c in ctx['rated']] == [9, 8, 3], 'best first'
assert ctx['rated'][0]['aspects'] == {'acidity': 9}, 'only the filled aspects, no zeros for the others'
assert 'aspects' not in ctx['rated'][1], 'none filled: none sent'
assert ctx['rated'][0]['origins'] == ['Kenya'] and ctx['rated'][0]['roast'] == 'Light'
assert ctx['unrated'] == [{'name': 'Unrated', 'roaster': 'Bagira Coffee'}]
assert ctx['roasters'] == [{'name': 'Bagira Coffee', 'url': 'https://bagira.example'}]
assert ca.ratings_key(beans) != ca.ratings_key([bean('A', 8)] + beans[1:]), 'a changed rating changes the key'
assert ca.ratings_key([{'id': 'A', 'my_rating': 9, 'my_aspects': {'acidity': 7, 'body': None}}, {'id': 'B', 'my_rating': 3}, {'id': 'C'}]) \
    == '[["A",9,{"acidity":7}],["B",3,{}]]', 'the page computes the same string'
many = [bean(f'N{i}', 5) for i in range(70)]
assert len(ca.build_context(many, [])['rated']) == ca.MAX_BEANS

# --- the answer is checked
a = ca.parse_answer(json.dumps(ANSWER), ['Bagira Coffee'])
assert [p['name'] for p in a['products']] == ['Kenya Gatomboya'], 'a roaster not in the list and a non-http link are dropped'
assert a['look_for'][0]['trait'].startswith('Washed') and a['avoid'][0]['trait'] == 'Dark roasts' and a['confidence'] == 'medium'
assert ca.parse_answer(json.dumps(ANSWER), [])['products'] == [], 'no roasters typed: no products'
# what to search for: lists of short values, cleaned, no duplicates, at most 6, only the known fields, empty ones left out
sf = a['search_for']
assert sf['countries'][:2] == ['Ethiopia', 'Kenya'] and len(sf['countries']) == 3 and len(sf['countries'][2]) <= 60, sf['countries']  # a duplicate (any case), a number and an empty string are gone; a long one is cut
assert sf['regions'] == ['Yirgacheffe', 'Kirinyaga'] and sf['processes'] == ['Washed', 'Natural'] and sf['roasts'] == ['Light', 'Omni']
assert len(sf['varieties']) == ca.MAX_SEARCH_VALUES == 6 and sf['varieties'][0] == 'Heirloom'
assert sf['altitude'] == '1700-2000 m' and sf['notes'] == ['apricot', 'toffee'] and sf['avoid'] == ['Anaerobic', 'rosehip']
assert 'fermentations' not in sf and 'nonsense' not in sf, 'an empty field and an unknown field are left out'
assert ca.parse_answer(json.dumps({**ANSWER, 'search_for': 'Kenya'}), [])['search_for'] == {}, 'not an object: nothing'
assert ca.parse_answer(json.dumps({k: v for k, v in ANSWER.items() if k != 'search_for'}), [])['search_for'] == {}, 'an older answer: none'
assert ca.parse_answer(json.dumps({**ANSWER, 'search_for': {'altitude': ['1700']}}), [])['search_for'] == {}, 'a wrong type is dropped'
assert 'search_for' in ca.INSTRUCTION + ca._ANSWER_HELP and 'search_for' in ca.RESPONSE_SCHEMA['properties'], 'asked for and in the schema'
assert 'countries' in ca.RESPONSE_SCHEMA['properties']['search_for']['properties']
assert len(ca.parse_answer(json.dumps({**ANSWER, 'products': ANSWER['products'][:1] * 9}), ['Bagira Coffee'])['products']) == ca.MAX_PRODUCTS
for bad in ('not json', '[1]', json.dumps({**ANSWER, 'headline': '', 'summary': '', 'look_for': [], 'search_for': {}})):
    try:
        ca.parse_answer(bad, [])
        raise AssertionError(f'accepted {bad!r}')
    except (gemini_client.GeminiError, ValueError):
        pass
assert 'little to go on' in ca.INSTRUCTION and 'unfilled' in ca.INSTRUCTION, 'the instruction covers a thin rating set and missing aspects'

# --- the product's link against the roaster's own website: shown either way, with a mark
def prod(url, roaster='Bagira Coffee'):
    return json.dumps({**ANSWER, 'products': [{'name': 'P', 'roaster': roaster, 'url': url, 'why': ''}]})


SITE = [{'name': 'Bagira Coffee', 'url': 'https://www.Bagira.coffee/'}, {'name': 'No Site', 'url': ''}]
for url, mark in (('https://bagira.coffee/products/a', 'ok'), ('https://www.bagira.coffee/x', 'ok'), ('https://SHOP.bagira.coffee:8443/x', 'ok'),
                  ('http://bagira.coffee', 'ok'), ('https://bagira.coffee.evil.example/x', 'other'), ('https://notbagira.coffee/x', 'other'),
                  ('https://evil.example/bagira.coffee', 'other'), ('https://bagira.coffee@evil.example/x', 'other'),
                  ('https://kereskedo.example/bagira', 'other')):
    got = ca.parse_answer(prod(url), SITE)['products']
    assert [p['site'] for p in got] == [mark], (url, got)
assert ca.parse_answer(prod('https://anything.example/x', 'No Site'), SITE)['products'][0]['site'] == 'unchecked', 'no website listed: not checked'
assert ca.parse_answer(prod('https://bagira.coffee/x'), ['Bagira Coffee'])['products'][0]['site'] == 'unchecked', 'names only (older callers): not checked'
assert ca.parse_answer(prod('https://bagira.coffee/x', 'Nobody'), SITE)['products'] == [], 'a roaster not listed is still left out'
assert 'website' in ca.INSTRUCTION and 'address' in ca.INSTRUCTION, 'the instruction asks for a link on the roaster own website'

gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
omni = ThreadingHTTPServer(('127.0.0.1', 0), Omni)
threading.Thread(target=omni.serve_forever, daemon=True).start()
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE',
                                         'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL')}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.advice_dir = Path(tmp) / 'coffee-advice'
    httpd.beans_dir = Path(tmp) / 'beans'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL'):
            os.environ.pop(k, None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'

        assert call(port, '/api/coffee-advice') == (200, {'roasters': [], 'last': None})
        status, body = call(port, '/api/coffee-advice/roasters', {'roasters': [{'name': 'Bagira Coffee', 'url': 'https://bagira.example'}]})
        assert status == 200 and body['roasters'][0]['name'] == 'Bagira Coffee', body
        assert call(port, '/api/coffee-advice/roasters', {'roasters': 'x'})[0] == 400

        # not enough rated coffees, or no AI set up: nothing is sent
        for name, rating in (('A', 9), ('B', 3)):
            bean_import.save_bean(httpd.beans_dir, {'name': name, 'roaster': 'Bagira Coffee', 'my_rating': rating})
        status, body = call(port, '/api/coffee-advice', {})
        assert status == 400 and '3' in body['error'] and not MOCK['seen'], body
        bean_import.save_bean(httpd.beans_dir, {'name': 'C', 'roaster': 'Bagira Coffee', 'my_rating': 8, 'price': 4200,
                                                'bags': [{'weight_g': 250, 'status': 'open', 'usage': [{'at': '2026-10-20', 'g': 90}]}]})
        status, body = call(port, '/api/coffee-advice', {})
        assert status == 503 and not MOCK['seen'], (status, body)

        os.environ['GEMINI_API_KEY'] = 'k'
        status, body = call(port, '/api/coffee-advice', {})
        assert status == 200 and [p['name'] for p in body['answer']['products']] == ['Kenya Gatomboya'], body
        sent = json.dumps(MOCK['seen'][-1]['body'])
        assert '4200' not in sent and 'usage' not in sent and 'Bagira Coffee' in sent, 'only properties, ratings and the roaster list go out'
        assert MOCK['seen'][-1]['body'].get('tools') == [{'google_search': {}}], 'products need the search'
        assert body['answer']['products'][0]['site'] == 'ok', body['answer']['products']
        assert body['service'] == 'gemini' and body['searched'] is True, (body.get('service'), body.get('searched'))
        kept = call(port, '/api/coffee-advice')[1]
        assert kept['last']['ratings_key'] == ca.ratings_key(bean_import.list_beans(httpd.beans_dir)) and kept['roasters'], kept

        # OmniRoute first in Settings -> AI: with roasters listed Gemini is still asked first (only it can search the web) ...
        gemini_client.set_settings({'order': ['omniroute', 'gemini'], 'omniroute_url': f'http://127.0.0.1:{omni.server_address[1]}/v1',
                                    'models': {'omniroute': 'gemini-3.8-flash-high'}})
        seen_g, seen_o = len(MOCK['seen']), len(OMNI['seen'])
        status, body = call(port, '/api/coffee-advice', {})
        assert status == 200 and body['service'] == 'gemini' and body['searched'] is True, body
        assert len(MOCK['seen']) == seen_g + 1 and len(OMNI['seen']) == seen_o, 'Gemini asked, OmniRoute not'
        # ... without a roaster nothing needs a search, so the order of Settings counts
        call(port, '/api/coffee-advice/roasters', {'roasters': []})
        status, body = call(port, '/api/coffee-advice', {})
        assert status == 200 and body['service'] == 'omniroute' and body['searched'] is False and body['answer']['products'] == [], body
        assert body['roasters_listed'] is False
        # ... and when Gemini cannot answer, the next service does, and the record says it could not search
        call(port, '/api/coffee-advice/roasters', {'roasters': [{'name': 'Bagira Coffee', 'url': 'https://bagira.example'}]})
        MOCK['status'] = 500
        status, body = call(port, '/api/coffee-advice', {})
        assert status == 200 and body['service'] == 'omniroute' and body['searched'] is False and body['roasters_listed'] is True, body
        assert 'No web search' in json.dumps(OMNI['seen'][-1]), 'the plain instruction went to the service that cannot search'
        MOCK['status'] = 200
        gemini_client.set_settings({})

        # the AI fails: a plain error, the last good answer stays
        MOCK['status'] = 500
        assert call(port, '/api/coffee-advice', {})[0] in (502, 503)
        assert call(port, '/api/coffee-advice')[1]['last']['answer']['headline'] == ANSWER['headline']
    finally:
        httpd.shutdown()
        gemini.shutdown()
        omni.shutdown()
        gemini_client.set_settings({})
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
print('coffee advice ok')
