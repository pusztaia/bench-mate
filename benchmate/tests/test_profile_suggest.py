"""Profile suggestion (Profiles generator): one coffee's summary and the generator's settings to Gemini through this
server, the answer checked and kept per coffee; a local mock stands in for Gemini, nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import re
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
import profile_suggest as ps  # noqa: E402
import server  # noqa: E402

gemini_client.RETRY_DELAYS_S = (0, 0)

# the archetypes and axes are the engine's own (profile-engine.js is the source)
engine = (Path(__file__).resolve().parents[1] / 'web' / 'profile-engine.js').read_text(encoding='utf-8')
assert tuple(re.findall(r"\{ id:'([^']+)', tag:", engine)) == ps.ARCHETYPES, 'archetypes as in profile-engine.js'
assert tuple(re.findall(r"'([A-Za-z]+)'", re.search(r'const AXES\s*=\s*\[([^\]]*)\]', engine).group(1))) == ps.AXES

ANSWER = {'headline': 'Longer bloom for this fruit.', 'reasoning': 'The roaster lists berries and jasmine; a lever shape keeps them.',
          'archetype': 'lever style', 'ratio': '1:2.1', 'dose_g': '18 g',
          'cup_flavour': {'Acidity': 7.04, 'Floral': 11, 'Nonsense': 3, 'Body': '6'},
          'bean_flavour_adjust': {'Fruitiness': 3.5, 'Floral': -0.5, 'Body': 0, 'Nonsense': 1},
          'grind_advice': 'One step finer.', 'based_on_shots': [12, 13, 999], 'confidence': 'High', 'caveat': ''}
MOCK = {'status': 200, 'text': json.dumps(ANSWER), 'seen': [], 'queue': []}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append({'path': self.path, 'body': body})
        status = MOCK['queue'].pop(0) if MOCK['queue'] else MOCK['status']
        if status != 200:
            out = json.dumps({'error': {'message': 'mock refusal'}}).encode()
        else:
            out = json.dumps({'candidates': [{'content': {'parts': [{'text': MOCK['text']}]}}]}).encode()
        self.send_response(status)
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


def cfg_temperature(sent):
    return sent['generationConfig'].get('temperature')


# --- the answer is checked
a = ps.parse_answer(json.dumps(ANSWER), [11, 12, 13], 'shots')
assert a['archetype'] == 'Lever Style', 'case and spacing do not matter'
assert (a['ratio'], a['dose_g']) == (2.1, 18.0), 'numbers from text, the ratio as 1:x'
assert a['cup_flavour'] == {'Acidity': 7.0, 'Body': 6.0}, a['cup_flavour']  # out of range and unknown axes left out
assert a['bean_flavour_adjust'] == {'Fruitiness': 2.0, 'Floral': -0.5}, a['bean_flavour_adjust']  # clipped to ±2, zero dropped
assert a['based_on_shots'] == [12, 13] and a['grind_advice'] == 'One step finer.' and a['confidence'] == 'high'
b = ps.parse_answer(json.dumps(ANSWER), [], 'bean')
assert b['based_on_shots'] == [] and b['grind_advice'] == '', 'from the coffee alone: no shots, no grind advice'
# the grinder advice (rpm in 50s, the setting on the user's scale, one sentence): only when a grinder was sent, bad numbers dropped
G = {'rpm': 640, 'grind_setting': '52,5', 'note': 'A starting point: the roast is light.'}
g = ps.parse_answer(json.dumps({**ANSWER, 'grinder': G}), [], 'bean', grinder=True)['grinder']
assert g == {'rpm': 650, 'grind_setting': 52.5, 'note': 'A starting point: the roast is light.'}, g
assert ps.parse_answer(json.dumps({**ANSWER, 'grinder': G}), [], 'bean')['grinder'] == {}, 'no grinder sent: none kept'
assert ps.parse_answer(json.dumps({**ANSWER, 'grinder': {'rpm': 90000, 'grind_setting': -3, 'note': ''}}), [], 'bean', grinder=True)['grinder'] == {}, 'out of range: nothing left'
assert ps.parse_answer(json.dumps({**ANSWER, 'grinder': {'rpm': 'fast', 'grind_setting': None, 'note': 'x'}}), [], 'bean', grinder=True)['grinder'] == {'note': 'x'}
assert ps.parse_answer(json.dumps({**ANSWER, 'grinder': 'a lot'}), [], 'bean', grinder=True)['grinder'] == {}
BASKET = {'dose_min_g': 16, 'dose_max_g': 22.5}
# the dose comes with its reason (cleaned, cut); no dose, no reason; the instruction asks for both and the schema has the field
d = ps.parse_answer(json.dumps({**ANSWER, 'dose_note': '  A dense light roast: the top of the basket.  '}), [], 'bean', basket=BASKET)
assert d['dose_g'] == 18.0 and d['dose_note'] == 'A dense light roast: the top of the basket.', d
assert len(ps.parse_answer(json.dumps({**ANSWER, 'dose_note': 'x' * 400}), [], 'bean')['dose_note']) <= 160
assert ps.parse_answer(json.dumps({**ANSWER, 'dose_g': 25, 'dose_note': 'too much'}), [], 'bean', basket=BASKET)['dose_note'] == '', 'the dose was left out: so is its reason'
assert ps.parse_answer(json.dumps(ANSWER), [], 'bean')['dose_note'] == ''
assert 'dose_note' in ps.INSTRUCTION + ps._ANSWER_HELP and 'dose_note' in ps.RESPONSE_SCHEMA['properties']
d = ps.parse_answer(json.dumps(ANSWER), [], 'bean', basket=BASKET)
assert d['dose_g'] == 18.0 and not any('dose' in x for x in d['dropped']), d['dropped']
d = ps.parse_answer(json.dumps({**ANSWER, 'dose_g': 25}), [], 'bean', basket=BASKET)
assert d['dose_g'] is None and any(x.startswith('dose_g') and 'basket' in x and '16-22.5' in x for x in d['dropped']), d['dropped']
assert ps.parse_answer(json.dumps({**ANSWER, 'dose_g': 25}), [], 'bean')['dose_g'] == 25.0, 'no basket sent: only the general range'
d = ps.parse_answer(json.dumps({**ANSWER, 'ratio': 9, 'dose_g': 99, 'grinder': {'rpm': 90000, 'grind_setting': 999}}), [], 'bean', grinder=True)
assert d['ratio'] is None and d['dose_g'] is None and [x.split(':')[0] for x in d['dropped'] if x.split(':')[0] in ('ratio', 'dose_g', 'grinder.rpm', 'grinder.grind_setting')] == ['ratio', 'dose_g', 'grinder.rpm', 'grinder.grind_setting'], d['dropped']
assert any(x.startswith('cup_flavour.Floral') for x in ps.parse_answer(json.dumps(ANSWER), [], 'bean')['dropped']), 'Floral 11 is out of 0-10'
assert ps.parse_answer('Here is my suggestion:\n' + json.dumps(ANSWER) + '\nGood luck!', [], 'bean')['archetype'] == 'Lever Style', 'JSON after some words'
c = ps.parse_answer(json.dumps({**ANSWER, 'ratio': 9, 'dose_g': None, 'cup_flavour': None, 'bean_flavour_adjust': [1]}), [], 'bean')
assert (c['ratio'], c['dose_g'], c['cup_flavour'], c['bean_flavour_adjust']) == (None, None, {}, {}), c
for bad in ('not json', '[1]', json.dumps({**ANSWER, 'headline': '', 'reasoning': ''}),
            json.dumps({**ANSWER, 'archetype': 'Rocket Shot'}), json.dumps({**ANSWER, 'archetype': None})):
    try:
        ps.parse_answer(bad, [1], 'shots')
        raise AssertionError(f'accepted {bad!r}')
    except gemini_client.GeminiError:
        pass

gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE',
                                         'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL')}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.suggest_dir = Path(tmp) / 'profile-suggestions'
    httpd.beans_dir = Path(tmp) / 'beans'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    bean = bean_import.save_bean(httpd.beans_dir, {'name': 'Huila', 'bags': [{'weight_g': 250, 'status': 'open'}]})
    current = {'roast': 'Light', 'age': 'Rested', 'base_process': 'Washed', 'fermentation': 'None', 'ratio': 2.3, 'dose_g': 18,
               'archetype': 'Nordic Clarity', 'bean_flavour': {'Acidity': 8}, 'cup_flavour': {'Acidity': 8}}
    shots = [{'id': 11}, {'id': 12}, {'id': 13}]
    context = {'basis': 'shots', 'coffee': {'name': 'Huila'}, 'current': current, 'choices': {}, 'shots': shots}
    ask = {'bean_id': bean['id'], 'context': context, 'context_key': 'k1'}
    try:
        # no key: 503, nothing sent
        for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL'):
            os.environ.pop(k, None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'none')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        status, body = call(port, '/api/profile-suggest', ask)
        assert status == 503 and not MOCK['seen'], (status, body)

        os.environ['GEMINI_API_KEY'] = 'k'
        status, rec = call(port, '/api/profile-suggest', ask)
        assert status == 200, (status, rec)
        assert rec['basis'] == 'shots' and rec['shot_ids'] == [11, 12, 13] and rec['current'] == current, rec
        assert rec['context_key'] == 'k1' and rec['model'] == gemini_client.DEFAULT_MODEL
        assert rec['answer']['archetype'] == 'Lever Style' and rec['answer']['based_on_shots'] == [12, 13]
        sent = MOCK['seen'][-1]['body']
        assert json.loads(sent['contents'][0]['parts'][0]['text']) == context, 'exactly the page summary is sent'
        assert 'profile' in sent['systemInstruction']['parts'][0]['text'].lower()
        assert 'equipment' in sent['systemInstruction']['parts'][0]['text'] and 'ai_notes' in sent['systemInstruction']['parts'][0]['text']
        instruction = sent['systemInstruction']['parts'][0]['text']
        assert all(w in instruction for w in ('burr profile', 'basket', 'roast', 'grind_setting', 'rpm', 'ai_notes', 'puck_screen')), 'the grinder advice rests on the coffee, the basket and the burr'
        assert len(instruction) < 3200, len(instruction)
        assert cfg_temperature(sent) == 0.2, 'a low temperature: a suggestion should repeat'
        cfg = sent['generationConfig']
        assert cfg['responseSchema']['properties']['archetype']['enum'] == list(ps.ARCHETYPES) and cfg['maxOutputTokens'] == 8192
        assert (httpd.suggest_dir / f"{bean['id']}.json").is_file()
        assert call(port, f"/api/profile-suggest/{bean['id']}")[1]['answer']['headline'] == ANSWER['headline']
        # the prompt button: the instruction the AI gets, word for word (the page adds the summary it would send); not taken for a coffee id
        status, shown = call(port, '/api/profile-suggest/prompt')
        assert status == 200 and shown == {'instruction': instruction}, (status, shown)
        assert shown['instruction'] == ps.prompt_instruction() and 'Answer with JSON only' in shown['instruction']

        # from the coffee alone: no shots needed
        bean_ctx = {**context, 'basis': 'bean'}
        bean_ctx.pop('shots')
        status, rec = call(port, '/api/profile-suggest', {**ask, 'context': bean_ctx})
        assert status == 200 and rec['basis'] == 'bean' and rec['shot_ids'] == [] and rec['answer']['grind_advice'] == '', rec

        # Gemini fails: 502 in words, the kept answer stays; an unknown archetype is a failed answer too
        MOCK['status'] = 400
        status, body = call(port, '/api/profile-suggest', ask)
        assert status == 502 and 'refused the request' in body['error'], body
        MOCK['status'] = 200
        MOCK['text'] = json.dumps({**ANSWER, 'archetype': 'Rocket Shot'})
        assert call(port, '/api/profile-suggest', ask)[0] == 502
        MOCK['text'] = json.dumps(ANSWER)
        assert call(port, f"/api/profile-suggest/{bean['id']}")[1]['basis'] == 'bean'

        # too large (413): the newest half of the shots, then the coffee alone; the coffee alone cannot shrink
        six = {**context, 'shots': [{'id': i} for i in range(1, 7)]}
        MOCK['queue'][:] = [413]
        n = len(MOCK['seen'])
        status, rec = call(port, '/api/profile-suggest', {**ask, 'context': six})
        assert status == 200 and rec['shot_ids'] == [4, 5, 6] and rec['basis'] == 'shots', rec
        assert [s['id'] for s in json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])['shots']] == [4, 5, 6] and len(MOCK['seen']) == n + 2
        MOCK['queue'][:] = [413]
        status, rec = call(port, '/api/profile-suggest', ask)  # 3 shots: not enough for a smaller set
        assert status == 200 and rec['basis'] == 'bean' and rec['shot_ids'] == [], rec
        assert 'shots' not in json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])
        MOCK['queue'][:] = [413, 413]
        assert call(port, '/api/profile-suggest', {**ask, 'context': bean_ctx})[0] == 502, 'nothing left to take out'
        MOCK['queue'][:] = []

        # bad input
        assert call(port, '/api/profile-suggest', {**ask, 'bean_id': 'nope-000000'})[0] == 404
        assert call(port, '/api/profile-suggest', {**ask, 'bean_id': '../x'})[0] == 400
        assert call(port, '/api/profile-suggest', {**ask, 'context': {}})[0] == 400
        assert call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'current': None}})[0] == 400, 'no current settings'
        assert call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'basis': 'mood'}})[0] == 400
        assert call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'equipment': 'a grinder'}})[0] == 400, 'equipment must be an object'
        ANSWER_BACK = MOCK['text']
        MOCK['text'] = json.dumps({**ANSWER, 'grinder': G})
        status, rec = call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'equipment': {'grinder': {'name': 'DF64'}}}})
        assert status == 200 and rec['answer']['grinder']['rpm'] == 650, rec['answer'].get('grinder')
        status, rec = call(port, '/api/profile-suggest', ask)
        assert status == 200 and rec['answer']['grinder'] == {}, 'no grinder sent: no grinder advice'
        MOCK['text'] = ANSWER_BACK
        status, rec = call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'equipment': {'grinder': {'name': 'DF64'}}}})
        assert status == 200, (status, rec)
        assert json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])['equipment'] == {'grinder': {'name': 'DF64'}}, 'sent as given'
        assert call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'shots': shots[:2]}})[0] == 400, 'shots: at least 3'
        assert call(port, '/api/profile-suggest', {**ask, 'context': {**context, 'pad': 'x' * (130 * 1024)}})[0] == 400
        assert call(port, '/api/profile-suggest/..%2Fx')[0] == 400
        other = bean_import.save_bean(httpd.beans_dir, {'name': 'Kenya'})
        assert call(port, f"/api/profile-suggest/{other['id']}")[0] == 404, 'none kept'

        # --- follow-up questions: the same summary, the kept suggestion, the conversation and the question
        FU = '/api/profile-suggest/followup'
        fu = {**ask, 'question': '  Why\n a lever? '}
        n = len(MOCK['seen'])
        assert call(port, FU, {**fu, 'bean_id': other['id']})[0] == 404, 'no suggestion kept'
        for q in ('', '   ', 'x' * 301, 5, None):
            assert call(port, FU, {**fu, 'question': q})[0] == 400, q
        assert call(port, FU, {**fu, 'context': {}})[0] == 400
        assert len(MOCK['seen']) == n, 'nothing was sent for a refused question'
        kept = call(port, f"/api/profile-suggest/{bean['id']}")[1]
        # text only: the suggestion and what it was asked against stay
        MOCK['text'] = json.dumps({'answer': 'Berries suit a long decline.', 'suggestion': None})
        status, rec = call(port, FU, {**fu, 'context': {**context, 'coffee': {'name': 'Huila', 'price': 12}}, 'context_key': 'k2'})
        assert status == 200 and rec['answer'] == kept['answer'] and rec['context_key'] == kept['context_key'], rec
        assert rec['followups'][0]['question'] == 'Why a lever?' and rec['followups'][0]['changed'] is False, rec['followups']
        sent = json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])
        assert sent == {'summary': context, 'suggestion': kept['answer'], 'conversation': [], 'question': 'Why a lever?'}, 'private fields stripped'
        assert MOCK['seen'][-1]['body']['generationConfig']['responseSchema']['required'] == ['answer']
        assert 'already in "current"' in json.dumps(MOCK['seen'][-1]['body']['systemInstruction']).replace('\\"', '"'), 'an applied change is not added twice'
        # a change asked for: the new suggestion (checked like the first) replaces the kept one, with the settings now
        now = {**current, 'ratio': 2.1}
        MOCK['text'] = json.dumps({'answer': 'Shorter then.', 'suggestion': {**ANSWER, 'ratio': 1.8}})
        status, rec = call(port, FU, {**fu, 'question': 'Shorter', 'context': {**context, 'current': now}, 'context_key': 'k3'})
        assert status == 200 and rec['answer']['ratio'] == 1.8 and rec['current'] == now and rec['context_key'] == 'k3', rec
        assert rec['followups'][-1]['changed'] is True
        assert json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])['conversation'] == [{'question': 'Why a lever?', 'answer': 'Berries suit a long decline.'}]
        # a broken new suggestion or an empty answer: 502, nothing kept
        for bad in ({'answer': 'x', 'suggestion': {**ANSWER, 'archetype': 'Rocket Shot'}}, {'answer': ''}):
            MOCK['text'] = json.dumps(bad)
            assert call(port, FU, fu)[0] == 502, bad
        assert len(call(port, f"/api/profile-suggest/{bean['id']}")[1]['followups']) == 2
        # too large (413): asked again with fewer shots, the conversation goes along
        MOCK['text'], MOCK['queue'][:] = json.dumps({'answer': 'ok'}), [413]
        assert call(port, FU, {**fu, 'context': six})[0] == 200
        sent = json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])
        assert [s['id'] for s in sent['summary']['shots']] == [4, 5, 6] and len(sent['conversation']) == 2
        # the limit, and Ask again starts over
        for _ in range(ps.FOLLOWUP_MAX - 3):
            assert call(port, FU, fu)[0] == 200
        assert call(port, FU, fu)[0] == 400, 'the limit'
        MOCK['text'] = json.dumps(ANSWER)
        assert 'followups' not in call(port, '/api/profile-suggest', ask)[1]
    finally:
        httpd.shutdown()
        gemini.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

print('Profile suggestion test passed.')
