"""Explain this shot: the page's shot summary to Gemini (generateContent) through this server, the answer checked and
kept per shot; a local mock stands in for Gemini (BENCHMATE_GEMINI_URL), nothing leaves this computer."""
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

import server
import shot_explain as sx

ANSWER = {'headline': 'A fast, slightly thin shot.', 'what_happened': 'The pressure peaked at 9 bar and the weight target ended it at 38 s.',
          'taste_link': 'The quick main phase fits the sour note.', 'try_next': ['Grind 1 step finer', 'Raise the yield to 40 g', 'Keep 93 °C', 'a fourth'],
          'confidence': 'HIGH', 'caveat': ''}
MOCK = {'status': 200, 'text': json.dumps(ANSWER), 'seen': [], 'busy': {}}  # busy: model -> how many more 503s
sx.RETRY_DELAYS_S = (0, 0)  # no waiting in the test


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append({'path': self.path, 'key': self.headers.get('x-goog-api-key'), 'body': body})
        model = self.path.split('/models/')[-1].split(':')[0]
        status = MOCK['status']
        if MOCK['busy'].get(model, 0) > 0:
            MOCK['busy'][model] -= 1
            status = 503
        if status != 200:
            out = json.dumps({'error': {'code': status, 'message': 'mock refusal'}}).encode()
        else:
            out = json.dumps({'candidates': [{'content': {'parts': [{'text': 'thinking…', 'thought': True}, {'text': MOCK['text']}]}, 'finishReason': 'STOP'}]}).encode()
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


# --- the answer is checked: the keys, plain bounded text, at most three suggestions
a = sx.parse_answer('```json\n' + json.dumps(ANSWER) + '\n```')
assert a['try_next'] == ANSWER['try_next'][:3] and a['confidence'] == 'high' and a['caveat'] == '', a
assert sx.parse_answer(json.dumps({'headline': 'x', 'confidence': 'sure'}))['confidence'] == 'medium'
# the advice by goal: A) if you want more body ..., B) if you want more flavour ... (at most three, each with a goal and advice; a bad element is dropped)
OPTS = {'headline': 'x', 'options': [{'goal': 'more body', 'advice': 'Raise the dose by 1 g'}, {'goal': 'more flavour (blueberry, jasmine)', 'advice': 'Grind a step coarser'},
                                     {'goal': '', 'advice': 'no goal'}, {'goal': 'less bitterness', 'advice': ''}, 'text', {'goal': 'sweeter', 'advice': 'Lower the temperature to 92 °C'}, {'goal': 'a fourth', 'advice': 'x'}],
        'try_next': ['old list']}
o = sx.parse_answer(json.dumps(OPTS))
assert [x['goal'] for x in o['options']] == ['more body', 'more flavour (blueberry, jasmine)', 'sweeter'] and o['try_next'] == [], o
assert sx.parse_answer(json.dumps({'headline': 'x', 'options': 'nope', 'try_next': ['one']}))['options'] == [], 'no options: the plain list stays'
assert sx.parse_answer(json.dumps({'headline': 'x', 'options': 'nope', 'try_next': ['one']}))['try_next'] == ['one']
assert 'by what the user may want' in sx.SYSTEM_INSTRUCTION and 'roaster_tasting_notes' in sx.SYSTEM_INSTRUCTION and '"options"' in sx.SYSTEM_INSTRUCTION
for bad in ('not json', '[1, 2]', json.dumps({'headline': '', 'what_happened': ''})):
    try:
        sx.parse_answer(bad)
        raise AssertionError(f'accepted {bad!r}')
    except sx.ExplainError:
        pass

# --- profile_changes: numbers only, known fields, 1-based phase, clipped, at most four, the first of a phase+field
ch = sx.parse_answer(json.dumps({**ANSWER, 'profile_changes': [
    {'phase': 2, 'field': 'pressure_bar', 'to': 7, 'why': 'More pressure at the end of the infusion.'},
    {'phase': 2.0, 'field': 'temperature_c', 'to': '94', 'why': 'a string value'},          # a string is not a number: dropped
    {'phase': 3, 'field': 'flow_ml_s', 'to': 99, 'why': 'x' * 400},                          # clipped to 10, why cut to 200
    {'phase': 3, 'field': 'flow_ml_s', 'to': 3, 'why': 'the same phase and field again'},    # the first one wins
    {'phase': 1, 'field': 'grind', 'to': 2, 'why': 'not a profile field'},
    {'phase': 0, 'field': 'duration_s', 'to': 5, 'why': 'phases count from 1'},
    {'phase': 17, 'field': 'duration_s', 'to': 5, 'why': 'beyond the 16 phases that are sent'},
    {'phase': True, 'field': 'duration_s', 'to': 5, 'why': 'a bool is no number'},
    {'phase': 1, 'field': 'duration_s', 'to': float('nan'), 'why': 'not finite'},
    'not a dict',
    {'phase': 1, 'field': 'stop_weight_g', 'to': 38, 'why': 'Stop a little later.'},
    {'phase': 4, 'field': 'duration_s', 'to': 12, 'why': 'a fifth valid-looking one'},
]}))['profile_changes']
assert [(c['phase'], c['field'], c['to']) for c in ch] == [(2, 'pressure_bar', 7.0), (3, 'flow_ml_s', 10.0), (1, 'stop_weight_g', 38.0), (4, 'duration_s', 12.0)], ch
assert len(ch[1]['why']) <= 200 and ch[0]['why'].startswith('More pressure'), ch
assert sx.parse_answer(json.dumps(ANSWER))['profile_changes'] == []
for odd in (None, 'text', 5, {'phase': 1}, [None, 3, []]):
    assert sx.parse_answer(json.dumps({**ANSWER, 'profile_changes': odd}))['profile_changes'] == [], odd
assert sx.parse_profile_changes([{'phase': 2.0, 'field': 'duration_s', 'to': 0.2, 'why': ''}])[0]['to'] == 1.0  # clipped up; a whole float is a phase number
big = sx.parse_profile_changes([{'phase': 1, 'field': 'duration_s', 'to': 10 ** 400, 'why': ''}, {'phase': 2, 'field': 'duration_s', 'to': 5, 'why': ''}])
assert big == [{'phase': 2, 'field': 'duration_s', 'to': 5.0, 'why': ''}], big  # an integer too big for a float is dropped, not a crash

# --- a follow-up answer is checked: {"answer": "..."}, plain text, at most 1500 characters
assert sx.parse_followup('```json\n{"answer": "Because the flow ran at 3 ml/s."}\n```') == 'Because the flow ran at 3 ml/s.'
assert len(sx.parse_followup(json.dumps({'answer': 'x' * 3000}))) <= 1500
for bad in ('not json', json.dumps({'answer': ''}), json.dumps({'answer': '   '}), json.dumps({'other': 'x'})):
    try:
        sx.parse_followup(bad)
        raise AssertionError(f'accepted {bad!r}')
    except sx.ExplainError:
        pass
assert 'follow-up' in sx.FOLLOWUP_INSTRUCTION and '"answer"' in sx.FOLLOWUP_INSTRUCTION and 'language of the question' in sx.FOLLOWUP_INSTRUCTION
assert sx.FOLLOWUP_MAX == 8 and sx.MAX_QUESTION == 300

gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('GEMINI_API_KEY', 'BENCHMATE_GEMINI_URL', 'BENCHMATE_GEMINI_KEY_FILE', 'BENCHMATE_GEMINI_MODEL', 'BENCHMATE_GEMINI_FALLBACK_MODEL')}
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.explain_dir = Path(tmp) / 'explanations'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    context = {'shot': {'id': 273, 'duration_s': 38.2}, 'curve': [{'t': 0, 'p': 0.1}], 'rating': {'stars_1_5': 3, 'tasting_notes': 'sour'}}
    try:
        # no key: not set up (503), and nothing is sent
        os.environ.pop('GEMINI_API_KEY', None)
        os.environ['BENCHMATE_GEMINI_KEY_FILE'] = str(Path(tmp) / 'missing-key')
        os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'
        st = call(port, '/api/explain/status')[1]
        assert st['enabled'] is False and 'missing-key' in st['reason'] and st['providers'] == [], st
        status, body = call(port, '/api/shots/explain', {'shot_id': 273, 'shot_ts': '2026-10-16T05:06:47Z', 'context': context})
        assert status == 503 and 'Gemini API key' in body['error'] and not MOCK['seen'], (status, body)

        # the key from its file (as on the Pi: a host file mounted read-only)
        (Path(tmp) / 'missing-key').write_text('file-key\n', encoding='utf-8')
        st = call(port, '/api/explain/status')[1]
        assert st == {'enabled': True, 'providers': ['gemini'], 'model': sx.DEFAULT_MODEL}, st
        assert 'file-key' not in json.dumps(st), 'never the key itself'
        status, rec = call(port, '/api/shots/explain', {'shot_id': 273, 'shot_ts': '2026-10-16T05:06:47Z', 'context': context, 'context_key': 'abc'})
        assert status == 200 and rec['explanation']['headline'] == ANSWER['headline'] and rec['context_key'] == 'abc' and rec['model'] == sx.DEFAULT_MODEL, rec
        assert rec['profile_name'] == '', rec  # no profile in this summary
        seen = MOCK['seen'][-1]
        assert seen['path'] == f'/v1beta/models/{sx.DEFAULT_MODEL}:generateContent' and seen['key'] == 'file-key', seen
        assert seen['body']['generationConfig']['responseMimeType'] == 'application/json'
        assert 'barista' in seen['body']['systemInstruction']['parts'][0]['text']
        assert '"equipment"' in seen['body']['systemInstruction']['parts'][0]['text'] and 'puck screen' in seen['body']['systemInstruction']['parts'][0]['text'], 'the instruction says what the gear block is'
        assert json.loads(seen['body']['contents'][0]['parts'][0]['text']) == context, 'exactly the page summary is sent'
        status, rec2 = call(port, '/api/shots/explain', {'shot_id': 290, 'shot_ts': '2026-10-16T05:06:47Z', 'context': {**context, 'profile': {'name': 'Kirinyaga PB'}}})
        assert status == 200 and rec2['profile_name'] == 'Kirinyaga PB', rec2  # the profile it was asked about: the page only offers its proposal on that one
        assert (Path(tmp) / 'explanations' / '000273.json').is_file()

        # kept: read back for this shot; not for an older shot with the same id
        assert call(port, '/api/shots/explain/273?ts=2026-10-16T05:06:47Z')[1]['explanation']['try_next'][0] == 'Grind 1 step finer'
        assert call(port, '/api/shots/explain/273?ts=2025-01-01T00:00:00Z')[0] == 404
        assert call(port, '/api/shots/explain/274')[0] == 404
        assert call(port, '/api/shots/explain/abc')[0] == 400

        # GEMINI_API_KEY wins over the file; another model by its variable
        os.environ['GEMINI_API_KEY'] = 'env-key'
        os.environ['BENCHMATE_GEMINI_MODEL'] = 'gemini-other'
        call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
        assert MOCK['seen'][-1]['key'] == 'env-key' and MOCK['seen'][-1]['path'].endswith('/models/gemini-other:generateContent')
        os.environ.pop('BENCHMATE_GEMINI_MODEL')

        # Gemini refuses or answers badly: 502 with words, the kept explanation stays
        # busy (503, as Gemini under high demand): asked again, then the fallback model; the answer says which model wrote it
        os.environ.pop('GEMINI_API_KEY')
        n = len(MOCK['seen'])
        MOCK['busy'] = {sx.DEFAULT_MODEL: 2}
        status, rec = call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
        assert status == 200 and rec['model'] == sx.DEFAULT_MODEL and len(MOCK['seen']) - n == 3, (status, rec, len(MOCK['seen']) - n)
        MOCK['busy'] = {sx.DEFAULT_MODEL: 99}
        status, rec = call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
        assert status == 200 and rec['model'] == sx.DEFAULT_FALLBACK_MODEL, rec
        assert MOCK['seen'][-1]['path'].endswith(f'/models/{sx.DEFAULT_FALLBACK_MODEL}:generateContent')
        MOCK['busy'] = {sx.DEFAULT_MODEL: 99, sx.DEFAULT_FALLBACK_MODEL: 99}
        status, body = call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
        assert status == 502 and 'busy right now' in body['error'] and 'try again in a minute' in body['error'] and sx.DEFAULT_FALLBACK_MODEL in body['error'], body
        os.environ['BENCHMATE_GEMINI_FALLBACK_MODEL'] = 'none'  # no fallback: the same model three times
        n = len(MOCK['seen'])
        status, body = call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
        assert status == 502 and len(MOCK['seen']) - n == 3 and sx.DEFAULT_FALLBACK_MODEL not in body['error'], body
        os.environ.pop('BENCHMATE_GEMINI_FALLBACK_MODEL')
        MOCK['busy'] = {}
        assert call(port, '/api/shots/explain/273')[1]['model'] == sx.DEFAULT_FALLBACK_MODEL, 'a failed ask keeps the last answer'

        for code, words in ((401, 'refused the key'), (404, 'does not know the model')):
            MOCK['status'] = code
            status, body = call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
            assert status == 502 and words in body['error'] and 'mock refusal' in body['error'], (code, body)
        MOCK['status'], MOCK['text'] = 200, 'no json at all'
        status, body = call(port, '/api/shots/explain', {'shot_id': 273, 'context': context})
        assert status == 502 and 'expected JSON' in body['error'], body
        assert call(port, '/api/shots/explain/273')[1]['explanation']['headline'] == ANSWER['headline']

        # bad input: no summary, a summary too large, a bad id
        assert call(port, '/api/shots/explain', {'shot_id': 273, 'context': {}})[0] == 400
        assert call(port, '/api/shots/explain', {'shot_id': 273, 'context': {'curve': 'x' * (70 * 1024)}})[0] == 400
        assert call(port, '/api/shots/explain', {'shot_id': 'x', 'context': context})[0] == 400

        # after a new shot numbering the AI gets its own words back with the numbers it was sent; only the page gets the shown ones
        import shot_epoch
        shot_epoch._STATE.update(offset=400, epochs=[{'offset': 400}])
        try:
            MOCK['status'], MOCK['busy'], MOCK['text'] = 200, {}, json.dumps({**ANSWER, 'headline': 'Shot #408 ran fast.'})
            assert call(port, '/api/shots/explain', {'shot_id': 408, 'context': context})[1]['explanation']['headline'] == 'Shot #408 ran fast.'
            assert call(port, '/api/shots/explain/408')[1]['explanation']['headline'] == 'Shot #408 ran fast.'
            MOCK['text'] = json.dumps({'answer': 'Shot #408 again.'})
            for q in ('Why?', 'And?'):
                rec = call(port, '/api/shots/explain/followup', {'shot_id': 408, 'context': context, 'question': q})[1]
                assert rec['followups'][-1]['answer'] == 'Shot #408 again.' and rec['explanation']['headline'] == 'Shot #408 ran fast.', rec
            got = json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])
            assert got['explanation']['headline'] == 'Shot #408 ran fast.' and got['conversation'][0]['answer'] == 'Shot #408 again.', got
        finally:
            shot_epoch._STATE.update(offset=0, epochs=[])

        # --- follow-up questions (Shot viewer, on request): the same summary, the explanation, the conversation so far and the question
        MOCK['status'], MOCK['text'], MOCK['busy'] = 200, json.dumps(ANSWER), {}
        TS = '2026-10-16T05:06:47Z'
        FU = '/api/shots/explain/followup'
        status, rec = call(port, '/api/shots/explain', {'shot_id': 273, 'shot_ts': TS, 'context': context})
        assert status == 200 and 'followups' not in rec, rec
        n = len(MOCK['seen'])
        # no explanation kept (another shot, or the same id of an older shot): 404, nothing sent
        assert call(port, FU, {'shot_id': 275, 'shot_ts': TS, 'context': context, 'question': 'Why?'})[0] == 404
        assert call(port, FU, {'shot_id': 273, 'shot_ts': '2025-01-01T00:00:00Z', 'context': context, 'question': 'Why?'})[0] == 404
        # a bad question or summary: 400, nothing sent
        for q in ('', '   ', 'x' * 301, 5, None, ['Why?']):
            status, body = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': q})
            assert status == 400, (q, status, body)
        assert call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': {}, 'question': 'Why?'})[0] == 400
        assert call(port, FU, {'shot_id': 'x', 'shot_ts': TS, 'context': context, 'question': 'Why?'})[0] == 400
        assert len(MOCK['seen']) == n, 'nothing was sent for a refused question'

        # one question: answered and kept; the AI got exactly the summary (private fields stripped), the explanation, the conversation and the question
        MOCK['text'] = json.dumps({'answer': 'The main phase ran at 3.1 ml/s, fast for 18 g.'})
        priv = {**context, 'coffee': {'name': 'Kirinyaga', 'price': 12, 'bags': [1]}}
        status, rec = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': priv, 'question': '  Why?\n  so fast '})
        assert status == 200 and len(rec['followups']) == 1, rec
        f = rec['followups'][0]
        assert f['question'] == 'Why? so fast' and f['answer'].startswith('The main phase') and f['model'] == sx.DEFAULT_MODEL and f['created_at'], f
        sent = MOCK['seen'][-1]['body']
        assert 'follow-up' in sent['systemInstruction']['parts'][0]['text']
        got = json.loads(sent['contents'][0]['parts'][0]['text'])
        assert got == {'shot': {**context, 'coffee': {'name': 'Kirinyaga'}}, 'explanation': rec['explanation'], 'conversation': [], 'question': 'Why? so fast'}, got
        assert call(port, '/api/shots/explain/273?ts=' + TS)[1]['followups'][0]['question'] == 'Why? so fast', 'kept: read back with the explanation'

        # the second question carries the first pair
        status, rec = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'What should I change first?'})
        got = json.loads(MOCK['seen'][-1]['body']['contents'][0]['parts'][0]['text'])
        assert got['conversation'] == [{'question': 'Why? so fast', 'answer': 'The main phase ran at 3.1 ml/s, fast for 18 g.'}], got

        # a bad answer: 502, the file unchanged; busy: the fallback model answers and is named
        MOCK['text'] = 'no json at all'
        status, body = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'Why?'})
        assert status == 502, (status, body)
        assert len(call(port, '/api/shots/explain/273')[1]['followups']) == 2, 'a failed question keeps the conversation as it was'
        MOCK['text'], MOCK['busy'] = json.dumps({'answer': 'From the fallback.'}), {sx.DEFAULT_MODEL: 99}
        status, rec = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'Grind, dose or profile?'})
        assert status == 200 and rec['followups'][-1]['model'] == sx.DEFAULT_FALLBACK_MODEL, rec
        MOCK['busy'] = {}

        # two questions at once (two tabs): both kept
        MOCK['text'] = json.dumps({'answer': 'ok'})
        results = []
        ts_ = [threading.Thread(target=lambda q=q: results.append(call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': q}))) for q in ('Q4', 'Q5')]
        [t.start() for t in ts_]
        [t.join() for t in ts_]
        assert [r[0] for r in results] == [200, 200], results
        assert {x['question'] for x in call(port, '/api/shots/explain/273')[1]['followups']} >= {'Q4', 'Q5'}

        # the 8th is answered, the 9th refused and not sent
        for i in range(6, 9):
            assert call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': f'Q{i}'})[0] == 200, i
        n = len(MOCK['seen'])
        status, body = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'Q9'})
        assert status == 400 and '8 questions asked' in body['error'] and len(MOCK['seen']) == n, body
        assert len(call(port, '/api/shots/explain/273')[1]['followups']) == 8

        # Ask again: a new explanation, the conversation is cleared
        MOCK['text'] = json.dumps(ANSWER)
        status, rec = call(port, '/api/shots/explain', {'shot_id': 273, 'shot_ts': TS, 'context': context})
        assert status == 200 and not rec.get('followups'), rec
        assert not call(port, '/api/shots/explain/273')[1].get('followups')

        # Ask again while a follow-up waits for the AI: the new explanation wins. No sleeps: events say when each request
        # has got where it must be (the follow-up inside its held AI call, the explanation at the shot's lock).
        slow = {'go': threading.Event(), 'in_ai': threading.Event()}
        orig_generate, orig_lock_for = sx.gemini_client.generate, sx._lock_for
        at_lock = threading.Semaphore(0)

        def held(*a, **k):
            if 'follow-up' in a[0]:
                slow['in_ai'].set()
                slow['go'].wait(5)
            return orig_generate(*a, **k)

        class Watched:  # the shot's lock, telling the test when a request arrives at it
            def __init__(self, lk):
                self.lk = lk

            def __enter__(self):
                at_lock.release()
                self.lk.acquire()

            def __exit__(self, *exc):
                self.lk.release()

        def hold_followups():
            slow['go'].clear(); slow['in_ai'].clear()
            sx.gemini_client.generate = held
            sx._lock_for = lambda sid: Watched(orig_lock_for(sid))

        def restore():
            sx.gemini_client.generate, sx._lock_for = orig_generate, orig_lock_for

        hold_followups()
        try:
            # one mock text valid for both parsers: `headline` for the explanation, `answer` for the follow-up
            MOCK['text'] = json.dumps({**ANSWER, 'headline': 'The new explanation.', 'answer': 'late'})
            late, again = [], []
            fu_thread = threading.Thread(target=lambda: late.append(call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'late one'})))
            fu_thread.start()
            assert slow['in_ai'].wait(5) and at_lock.acquire(timeout=5), 'the follow-up holds the lock, its AI call held'
            ex_thread = threading.Thread(target=lambda: again.append(call(port, '/api/shots/explain', {'shot_id': 273, 'shot_ts': TS, 'context': context})))
            ex_thread.start()
            assert at_lock.acquire(timeout=5), 'the explanation is answered and waits for the lock to write'
            slow['go'].set()
            fu_thread.join(); ex_thread.join()
        finally:
            restore()
        assert late[0][0] == 200 and again[0][0] == 200, (late, again)
        final = call(port, '/api/shots/explain/273')[1]
        assert final['explanation']['headline'] == 'The new explanation.' and not final.get('followups'), final

        # a follow-up waiting for the AI holds only its own shot: another shot's explanation is written meanwhile
        hold_followups()
        try:
            MOCK['text'] = json.dumps({**ANSWER, 'answer': 'slow'})
            late = []
            fu_thread = threading.Thread(target=lambda: late.append(call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'slow one'})))
            fu_thread.start()
            assert slow['in_ai'].wait(5)
            other = call(port, '/api/shots/explain', {'shot_id': 291, 'shot_ts': TS, 'context': context})
            held_still = not slow['go'].is_set()
            slow['go'].set()
            fu_thread.join()
        finally:
            restore()
        assert other[0] == 200 and held_still, (other[0], held_still)  # answered while the follow-up on 273 was still held
        assert late[0][0] == 200, late

        # the shot is removed from BenchMate (its explanation file deleted) while its follow-up waits for the AI: nothing is written back
        hold_followups()
        try:
            MOCK['text'] = json.dumps({'answer': 'too late'})
            late = []
            fu_thread = threading.Thread(target=lambda: late.append(call(port, FU, {'shot_id': 291, 'shot_ts': TS, 'context': context, 'question': 'Why?'})))
            fu_thread.start()
            assert slow['in_ai'].wait(5)
            (Path(tmp) / 'explanations' / '000291.json').unlink()  # what shot_remove does with it
            slow['go'].set()
            fu_thread.join()
        finally:
            restore()
        assert late[0][0] == 404 and 'removed' in late[0][1]['error'], late
        assert not (Path(tmp) / 'explanations' / '000291.json').exists(), 'no orphan explanation for a removed shot'

        # an old or damaged file: no list of followups reads as an empty conversation
        p = Path(tmp) / 'explanations' / '000273.json'
        d = json.loads(p.read_text(encoding='utf-8'))
        d['followups'] = 'damaged'
        p.write_text(json.dumps(d), encoding='utf-8')
        MOCK['text'] = json.dumps({'answer': 'fine'})
        status, rec = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'Why?'})
        assert status == 200 and [x['answer'] for x in rec['followups']] == ['fine'], rec

        # no AI set up: 503, nothing sent
        os.environ.pop('GEMINI_API_KEY', None)
        (Path(tmp) / 'missing-key').unlink()
        n = len(MOCK['seen'])
        status, body = call(port, FU, {'shot_id': 273, 'shot_ts': TS, 'context': context, 'question': 'Why?'})
        assert status == 503 and len(MOCK['seen']) == n, (status, body)
    finally:
        httpd.shutdown()
        gemini.shutdown()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

print('Explain this shot test passed.')
