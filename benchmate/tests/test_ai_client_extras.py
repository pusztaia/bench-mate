"""gemini_client, the parts added for the OmniRoute spec: the first JSON object out of a text, a timeout per service,
a low temperature, one repeat with the reason when an answer fails the check, up to two repeats when a service is busy,
a log line per call (service, model, time, tokens: never the content or a key) and the shots-per-suggestion setting.
Against a local OpenAI-style mock standing in for OmniRoute; nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import contextlib
import io
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import gemini_client as gc  # noqa: E402

gc.RETRY_DELAYS_S = (0, 0)
OMNI = {'seen': [], 'status': [], 'texts': [], 'model': 'gemini-3.8-flash'}


class Omni(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        OMNI['seen'].append(body)
        status = OMNI['status'].pop(0) if OMNI['status'] else 200
        text = OMNI['texts'].pop(0) if OMNI['texts'] else '{"ok": true}'
        out = json.dumps({'model': OMNI['model'], 'usage': {'prompt_tokens': 1234, 'completion_tokens': 56},
                          'choices': [{'message': {'role': 'assistant', 'content': text, 'reasoning': 'SECRET THOUGHTS'}, 'finish_reason': 'stop'}]}
                         if status == 200 else {'error': {'message': 'nope'}}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


omni = ThreadingHTTPServer(('127.0.0.1', 0), Omni)
threading.Thread(target=omni.serve_forever, daemon=True).start()
saved = {k: os.environ.get(k) for k in ('OMNIROUTE_API_KEY', 'BENCHMATE_OMNIROUTE_URL', 'BENCHMATE_OMNIROUTE_MODEL',
                                         'BENCHMATE_OMNIROUTE_TIMEOUT', 'GEMINI_API_KEY', 'GROQ_API_KEY',
                                         'BENCHMATE_GEMINI_KEY_FILE', 'BENCHMATE_GROQ_KEY_FILE')}
try:
    for k in ('GEMINI_API_KEY', 'GROQ_API_KEY'):
        os.environ.pop(k, None)
    os.environ['BENCHMATE_GEMINI_KEY_FILE'] = os.environ['BENCHMATE_GROQ_KEY_FILE'] = str(Path(__file__).parent / 'no-such-key')
    os.environ['OMNIROUTE_API_KEY'] = 'sk-test-secret'
    os.environ['BENCHMATE_OMNIROUTE_URL'] = f'http://127.0.0.1:{omni.server_address[1]}/v1'
    os.environ['BENCHMATE_OMNIROUTE_MODEL'] = 'benchmate'
    gc.set_settings({'order': ['omniroute'], 'off': ['gemini', 'groq']})
    assert gc.usable() == ['omniroute'], gc.usable()

    # --- the first JSON object out of a text -------------------------------------------------------------------------
    assert gc.extract_json('{"a": 1}') == {'a': 1}
    assert gc.extract_json('```json\n{"a": 1}\n```') == {'a': 1}
    assert gc.extract_json('Here is the JSON you asked for:\n{"a": {"b": "}{"}, "c": [1, 2]}\nHope it helps!') == {'a': {'b': '}{'}, 'c': [1, 2]}
    assert gc.extract_json('  \n{"a": "x"} {"a": "second"}') == {'a': 'x'}, 'the first object'
    for bad in ('', 'no json here', '[1, 2]', '{broken', None, '"string"'):
        try:
            gc.extract_json(bad)
            raise AssertionError(f'accepted {bad!r}')
        except ValueError:
            pass

    # --- a timeout per service ----------------------------------------------------------------------------------------
    assert gc.timeout_for('omniroute') == 300 and gc.timeout_for('gemini') == 60 and gc.timeout_for('groq') == 60
    os.environ['BENCHMATE_OMNIROUTE_TIMEOUT'] = '200'
    assert gc.timeout_for('omniroute') == 200
    os.environ['BENCHMATE_OMNIROUTE_TIMEOUT'] = 'soon'
    assert gc.timeout_for('omniroute') == 300, 'a bad value: the default'
    del os.environ['BENCHMATE_OMNIROUTE_TIMEOUT']
    seen_timeout = []
    real_urlopen = gc.urlopen
    gc.urlopen = lambda req, timeout=None: (seen_timeout.append(timeout), real_urlopen(req, timeout=timeout))[1]
    OMNI['seen'].clear()
    gc.generate('sys', 'user', max_output_tokens=100)
    gc.urlopen = real_urlopen
    assert seen_timeout == [300], seen_timeout

    # --- a low temperature when asked, the reasoning field never read, the answer's model kept --------------------------------
    OMNI['seen'].clear()
    text, name = gc.generate('sys', 'user', max_output_tokens=100, temperature=0.2)
    assert OMNI['seen'][0]['temperature'] == 0.2 and text == '{"ok": true}' and 'SECRET' not in text
    assert name == 'benchmate → gemini-3.8-flash (OmniRoute)', name
    OMNI['seen'].clear()
    gc.generate('sys', 'user', max_output_tokens=100)
    assert 'temperature' not in OMNI['seen'][0], 'not asked: not sent'

    # --- the gateway gets at least OMNIROUTE_MIN_OUTPUT_TOKENS: its thinking models spend the budget on thinking first --
    assert OMNI['seen'][0]['max_completion_tokens'] == gc.OMNIROUTE_MIN_OUTPUT_TOKENS, OMNI['seen'][0]
    OMNI['seen'].clear()
    gc.generate('sys', 'user', max_output_tokens=gc.OMNIROUTE_MIN_OUTPUT_TOKENS + 1)
    assert OMNI['seen'][0]['max_completion_tokens'] == gc.OMNIROUTE_MIN_OUTPUT_TOKENS + 1, 'a bigger cap stays'

    # --- one repeat with the reason when the answer fails the check ----------------------------------------------------
    def check(t):
        if 'good' not in json.loads(t):
            raise ValueError('the field "good" is missing')
    OMNI['seen'].clear()
    OMNI['texts'][:] = ['{"bad": 1}', '{"good": 1}']
    text, name = gc.generate('sys', 'user', max_output_tokens=100, validate=check)
    assert json.loads(text) == {'good': 1} and len(OMNI['seen']) == 2, OMNI['seen']
    second = OMNI['seen'][1]['messages'][-1]['content']
    assert second.startswith('user') and 'the field "good" is missing' in second and 'only the corrected JSON' in second, second
    OMNI['seen'].clear()
    OMNI['texts'][:] = ['{"bad": 1}', '{"bad": 2}']
    try:
        gc.generate('sys', 'user', max_output_tokens=100, validate=check)
        raise AssertionError('a second bad answer was accepted')
    except gc.GeminiError as e:
        assert 'the field "good" is missing' in str(e) and len(OMNI['seen']) == 2, (str(e), len(OMNI['seen']))

    # --- busy: up to two repeats, then the message ---------------------------------------------------------------------
    OMNI['seen'].clear()
    OMNI['status'][:] = [429, 503]
    assert gc.generate('sys', 'user', max_output_tokens=100)[0] == '{"ok": true}' and len(OMNI['seen']) == 3
    OMNI['seen'].clear()
    OMNI['status'][:] = [429, 429, 429]
    try:
        gc.generate('sys', 'user', max_output_tokens=100)
        raise AssertionError('three busy answers were accepted')
    except gc.GeminiError as e:
        assert 'busy' in str(e) and len(OMNI['seen']) == 3, (str(e), len(OMNI['seen']))
    OMNI['status'][:] = []

    # --- a too large request (413) carries its status for the caller ---------------------------------------------------
    OMNI['status'][:] = [413]
    try:
        gc.generate('sys', 'user', max_output_tokens=100)
        raise AssertionError('413 was accepted')
    except gc.GeminiError as e:
        assert getattr(e, 'http', None) == 413, e.__dict__
    OMNI['status'][:] = []

    # --- a log line per call: the service, the model, the time, the tokens; never the content or the key ----------------------
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        gc.generate('sys', 'PRIVATE USER DATA', max_output_tokens=100)
        OMNI['status'][:] = [401]
        try:
            gc.generate('sys', 'user', max_output_tokens=100)
        except gc.GeminiError:
            pass
    lines = [ln for ln in buf.getvalue().splitlines() if ln.startswith('[ai]')]
    assert len(lines) == 2, buf.getvalue()
    assert 'omniroute' in lines[0] and 'benchmate' in lines[0] and 'in=1234' in lines[0] and 'out=56' in lines[0] and 'ok' in lines[0], lines[0]
    assert 'failed' in lines[1] and 'omniroute' in lines[1], lines[1]
    assert 'PRIVATE' not in buf.getvalue() and 'sk-test-secret' not in buf.getvalue() and 'SECRET THOUGHTS' not in buf.getvalue()
    OMNI['status'][:] = []

    # --- the shots in a suggestion (Settings -> AI): 3 to 6, 6 when not set ------------------------------------------------
    assert gc.sanitise_settings({})['suggest_shots'] == 6
    assert gc.sanitise_settings({'suggest_shots': '4'})['suggest_shots'] == 4
    assert gc.sanitise_settings({'suggest_shots': 3})['suggest_shots'] == 3
    for bad in (2, 7, 'many', None, True):
        assert gc.sanitise_settings({'suggest_shots': bad})['suggest_shots'] == 6, bad
    gc.set_settings({'order': ['omniroute'], 'suggest_shots': 5})
    assert gc.overview()['suggest_shots'] == 5
finally:
    gc.urlopen = gc.urlopen
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    gc.set_settings({})
print('AI client extras test passed.')
