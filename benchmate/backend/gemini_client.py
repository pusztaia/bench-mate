"""The one AI call of this app (Explain this shot, the AI coach, the profile suggestion, the Beans page's readings):
the AI services in the order set in Settings -> AI, the first that answers wins. Standard library only.

Three services (PROVIDERS):
- Google Gemini: generateContent with a JSON answer, a busy model asked again, then its fallback model, thought parts
  left out; the only one with web search (Google Search, the Beans readings), whose sources come back with the answer.
  Key: GEMINI_API_KEY, else the file BENCHMATE_GEMINI_KEY_FILE. Model: Settings, else
  BENCHMATE_GEMINI_MODEL; its fallback BENCHMATE_GEMINI_FALLBACK_MODEL ('none' off).
- Groq (OpenAI-compatible chat completions). Key: GROQ_API_KEY, else the file BENCHMATE_GROQ_KEY_FILE. Model:
  Settings, else BENCHMATE_GROQ_MODEL (default openai/gpt-oss-120b: strict JSON schema).
- OmniRoute, an AI gateway on the home network (OpenAI-compatible, http://<host>:20128/v1). Address and model: Settings,
  else BENCHMATE_OMNIROUTE_URL / _MODEL (no default: off until both are set). Key (optional, the gateway's
  own): OMNIROUTE_API_KEY, else the file BENCHMATE_OMNIROUTE_KEY_FILE.
Keys are only ever read from the environment or host files (never from Settings, never returned).

A service is skipped when it is off in Settings or not set up; the next one is asked when one fails (busy after its
retries, refused, unreachable, no answer) or its text does not pass the caller's check (`validate`). For the
OpenAI-compatible ones the schema goes as a strict JSON schema, then best effort, then JSON mode, each after a 400;
without a schema JSON mode. They have no web search with a JSON answer: `plain_instruction` / `plain_schema` stand in
for the instruction and schema there. A model name from them ends in ' (Groq)' / ' (OmniRoute)' (`provider_of`).

BENCHMATE_GEMINI_URL / _GROQ_URL point the calls elsewhere (the tests' local mocks). net_guard.check runs
before every call.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import net_guard

DEFAULT_MODEL = 'gemini-3.8-flash'
DEFAULT_FALLBACK_MODEL = 'gemini-3.5-flash-lite'
DEFAULT_URL = 'https://generativelanguage.googleapis.com/v1beta'
DEFAULT_KEY_FILE = '/app/secrets/gemini-api-key'
TIMEOUT_S = 60
OMNIROUTE_TIMEOUT_RANGE = (10, 600)  # seconds; Settings -> AI sets it (the field is left out of the settings when it is the default)
OMNIROUTE_TIMEOUT_S = 300  # the gateway's models answer slowly (a big request, a thinking model): wait up to five minutes (BENCHMATE_<SERVICE>_TIMEOUT sets any of them)
OMNIROUTE_MIN_OUTPUT_TOKENS = 16384  # the gateway's thinking models (Gemini 4 Hydrogen) spend the output budget on thinking first: a 2048 cap left nothing for the answer
SUGGEST_SHOTS = (3, 6)  # Settings -> AI: how many shots a profile suggestion sends at most
RETRY_DELAYS_S = (2, 5)  # busy (503) or over the limit (429): wait and ask the same model again, then the fallback

GROQ_DEFAULT_MODEL = 'openai/gpt-oss-120b'  # strict JSON schema on Groq: the gpt-oss and a few other models
GROQ_DEFAULT_URL = 'https://api.groq.com/openai/v1'
GROQ_DEFAULT_KEY_FILE = '/app/secrets/groq-api-key'
OMNIROUTE_DEFAULT_KEY_FILE = '/app/secrets/omniroute-api-key'
USER_AGENT = 'BenchMate'

PROVIDERS = ('gemini', 'groq', 'omniroute')
LABELS = {'gemini': 'Gemini', 'groq': 'Groq', 'omniroute': 'OmniRoute'}
GROQ_SUFFIX = ' (Groq)'
SUFFIX = {'groq': GROQ_SUFFIX, 'omniroute': ' (OmniRoute)'}

# Settings -> AI (data/settings.json 'ai', set by the server at start and on save): {order, off, models, omniroute_url, suggest_shots, omniroute_timeout_s?}
_SETTINGS = {}


class GeminiError(RuntimeError):
    """The AI could not answer; `status` is the HTTP status for the page (503 not set up, 502 failed)."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class _Busy(GeminiError):
    """The service is overloaded (503) or over the limit (429): worth asking again a little later, or another one."""


def clean(text, limit):
    return re.sub(r'\s+', ' ', str(text or '')).strip()[:limit]


def extract_json(text):
    """The first JSON object in an answer: a fenced block, or one after or before some words. ValueError when there is none."""
    raw = re.sub(r'^```(?:json)?\s*|\s*```$', '', str(text or '').strip())
    decoder, start = json.JSONDecoder(), raw.find('{')
    while start != -1:
        try:
            obj, _ = decoder.raw_decode(raw, start)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            pass
        start = raw.find('{', start + 1)
    raise ValueError('there is no JSON object in the answer')


def timeout_for(p):
    """Seconds to wait for a service: OmniRoute 300, the others 60. OmniRoute's can be set in Settings -> AI (`omniroute_timeout_s`);
    else BENCHMATE_<SERVICE>_TIMEOUT (10-600) overrides the default."""
    if p == 'omniroute' and _SETTINGS.get('omniroute_timeout_s'):
        return _SETTINGS['omniroute_timeout_s']
    try:
        v = int(os.environ.get(f'BENCHMATE_{p.upper()}_TIMEOUT') or 0)
        if 10 <= v <= 600:
            return v
    except ValueError:
        pass
    return OMNIROUTE_TIMEOUT_S if p == 'omniroute' else TIMEOUT_S


# --- Settings -> AI ------------------------------------------------------------------------------------------------

_MODEL_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}$')
_URL_RE = re.compile(r'^https?://[A-Za-z0-9.-]+(?::\d{1,5})?(?:/[A-Za-z0-9._~/-]*)?$')


def sanitise_settings(ai):
    """Settings -> AI checked: {order: every provider once, off: [...], models: {provider: name}, omniroute_url, suggest_shots,
    omniroute_timeout_s (only when set: 10-600)}.
    A model name or address that is not one raises ValueError; empty means the default."""
    ai = ai if isinstance(ai, dict) else {}
    order = [p for p in ai.get('order') or [] if p in PROVIDERS]
    order = list(dict.fromkeys(order)) + [p for p in PROVIDERS if p not in order]
    off = sorted({p for p in ai.get('off') or [] if p in PROVIDERS})
    models = {}
    for p, name in (ai.get('models') or {}).items() if isinstance(ai.get('models'), dict) else []:
        name = str(name or '').strip()
        if p not in PROVIDERS or not name:
            continue
        if not _MODEL_RE.match(name):
            raise ValueError(f'"{clean(name, 60)}" is not a model name ({LABELS[p]})')
        models[p] = name
    shots = ai.get('suggest_shots')
    shots = int(shots) if isinstance(shots, (int, str)) and not isinstance(shots, bool) and str(shots).isdigit() else SUGGEST_SHOTS[1]
    shots = shots if SUGGEST_SHOTS[0] <= shots <= SUGGEST_SHOTS[1] else SUGGEST_SHOTS[1]
    wait = ai.get('omniroute_timeout_s')
    wait = int(wait) if isinstance(wait, (int, str)) and not isinstance(wait, bool) and str(wait).strip().isdigit() else None
    url = str(ai.get('omniroute_url') or '').strip().rstrip('/')
    if url and not _URL_RE.match(url):
        raise ValueError('enter the OmniRoute address as http://<host>:<port>/v1, e.g. http://192.168.1.10:20128/v1')
    out = {'order': order, 'off': off, 'models': models, 'omniroute_url': url, 'suggest_shots': shots}
    if wait is not None and OMNIROUTE_TIMEOUT_RANGE[0] <= wait <= OMNIROUTE_TIMEOUT_RANGE[1]:
        out['omniroute_timeout_s'] = wait   # only when it is set: no key means the variable or the default
    return out


def set_settings(ai):
    """Use these Settings -> AI (the server calls it at start and after a save); a broken saved value: defaults."""
    global _SETTINGS
    try:
        _SETTINGS = sanitise_settings(ai)
    except ValueError:
        _SETTINGS = sanitise_settings({})
    return _SETTINGS


def _setting_model(p):
    return (_SETTINGS.get('models') or {}).get(p) or ''


def _file_key(env, file_env, default_file):
    key = (os.environ.get(env) or '').strip()
    if key:
        return key
    path = Path(os.environ.get(file_env) or default_file)
    try:
        return path.read_text(encoding='utf-8').strip()
    except OSError:
        return ''


def default_model(p):
    """The model without Settings: the stack's variable, else the built-in default (OmniRoute: none)."""
    if p == 'gemini':
        return (os.environ.get('BENCHMATE_GEMINI_MODEL') or DEFAULT_MODEL).strip()
    if p == 'groq':
        return (os.environ.get('BENCHMATE_GROQ_MODEL') or GROQ_DEFAULT_MODEL).strip()
    return (os.environ.get('BENCHMATE_OMNIROUTE_MODEL') or '').strip()


def model():
    return _setting_model('gemini') or default_model('gemini')


def groq_model():
    return _setting_model('groq') or default_model('groq')


def omniroute_model():
    return _setting_model('omniroute') or default_model('omniroute')


def omniroute_url():
    return (_SETTINGS.get('omniroute_url') or os.environ.get('BENCHMATE_OMNIROUTE_URL') or '').strip().rstrip('/')


def fallback_model():
    name = os.environ.get('BENCHMATE_GEMINI_FALLBACK_MODEL')
    name = DEFAULT_FALLBACK_MODEL if name is None else name.strip()
    return '' if name.lower() in ('', 'none', 'off') else name


def api_key():
    return _file_key('GEMINI_API_KEY', 'BENCHMATE_GEMINI_KEY_FILE', DEFAULT_KEY_FILE)


def groq_key():
    return _file_key('GROQ_API_KEY', 'BENCHMATE_GROQ_KEY_FILE', GROQ_DEFAULT_KEY_FILE)


def omniroute_key():
    return _file_key('OMNIROUTE_API_KEY', 'BENCHMATE_OMNIROUTE_KEY_FILE', OMNIROUTE_DEFAULT_KEY_FILE)


def _key_file(p):
    env, default = {'gemini': ('BENCHMATE_GEMINI_KEY_FILE', DEFAULT_KEY_FILE),
                    'groq': ('BENCHMATE_GROQ_KEY_FILE', GROQ_DEFAULT_KEY_FILE),
                    'omniroute': ('BENCHMATE_OMNIROUTE_KEY_FILE', OMNIROUTE_DEFAULT_KEY_FILE)}[p]
    return os.environ.get(env) or default


def provider(p):
    """One service as Settings shows it: {id, label, on, key, key_file, model, default_model, url, ready, missing}.
    `ready`: it can be asked (Gemini, Groq: a key; OmniRoute: an address and a model, its key optional). Never a key."""
    key = {'gemini': api_key, 'groq': groq_key, 'omniroute': omniroute_key}[p]()
    name = {'gemini': model, 'groq': groq_model, 'omniroute': omniroute_model}[p]()
    out = {'id': p, 'label': LABELS[p], 'on': p not in (_SETTINGS.get('off') or []), 'key': bool(key),
           'key_file': _key_file(p), 'model': name, 'default_model': default_model(p), 'search': p == 'gemini'}
    if p == 'omniroute':
        out['url'] = omniroute_url()
        missing = [w for w, ok in (('address', out['url']), ('model', name)) if not ok]
    else:
        missing = [] if key else ['key']
    out['missing'] = missing
    out['ready'] = not missing
    return out


def order():
    return list(_SETTINGS.get('order') or PROVIDERS)


def usable():
    """The services to ask, in order: on in Settings and set up."""
    return [p for p in order() if provider(p)['on'] and provider(p)['ready']]


def available():
    """An AI can be asked: at least one service is on and set up."""
    return bool(usable())


def provider_of(model_name):
    """The service of a model name returned by generate(): 'gemini', 'groq' or 'omniroute'."""
    name = str(model_name or '')
    return next((p for p, s in SUFFIX.items() if name.endswith(s)), 'gemini')


def is_groq(model_name):
    return provider_of(model_name) == 'groq'


def status():
    """Whether an AI can be asked, which services in which order and the first one's model; never a key."""
    ps = usable()
    if ps:
        first = provider(ps[0])
        return {'enabled': True, 'providers': ps, 'model': first['model'] + SUFFIX.get(ps[0], '')}
    return {'enabled': False, 'providers': [], 'model': model(),
            'reason': 'No Gemini API key: set GEMINI_API_KEY, or put the key in the file '
                      f'{_key_file("gemini")} (or a Groq API key: GROQ_API_KEY, or the file {_key_file("groq")}; '
                      'or OmniRoute in Settings -> AI), and switch it on in Settings -> AI.'}


def overview():
    """Settings -> AI: every service in order, with what it needs; never a key."""
    return {'order': order(), 'providers': [provider(p) for p in order()], 'usable': usable(),
            'suggest_shots': _SETTINGS.get('suggest_shots', SUGGEST_SHOTS[1]),
            'omniroute_timeout_s': timeout_for('omniroute'), 'omniroute_timeout_default': OMNIROUTE_TIMEOUT_S,
            'models_fixed': {'gemini_fallback': fallback_model()}}


# --- the calls -----------------------------------------------------------------------------------------------------

PRIVATE_KEYS = frozenset({'price', 'prices', 'currency', 'bags', 'usage', 'stock', 'cost', 'url', 'website', 'host', 'address', 'ip', 'email',
                           'api_key', 'token', 'password', 'secret'})


def strip_private(value):
    """A copy of an AI summary without the fields that must not leave (prices, bags, usage, addresses, keys): the page builds the summary without them,
    and this keeps a later change or an old cached page from sending them (nested keys too)."""
    if isinstance(value, dict):
        return {k: strip_private(v) for k, v in value.items() if str(k).lower() not in PRIVATE_KEYS}
    if isinstance(value, list):
        return [strip_private(v) for v in value]
    return value


def _post(url, payload, headers, who, name, timeout=None):
    """One JSON POST to an AI service; the parsed JSON answer. Busy answers raise _Busy, other failures GeminiError
    (`who` names the service in the message; `http` carries the status of a refused request)."""
    net_guard.check(urlparse(url).hostname)  # test mode: only a local mock
    # our own User-Agent: Cloudflare in front of Groq refuses Python's default one (403, error code 1010) before the
    # key is even looked at
    req = Request(url, data=json.dumps(payload).encode('utf-8'), method='POST',
                  headers={'Content-Type': 'application/json', 'User-Agent': USER_AGENT, **headers})
    try:
        with urlopen(req, timeout=timeout or TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            if not isinstance(data, dict):
                raise ValueError('not an object')
            return data
    except HTTPError as e:
        detail = ''
        try:
            err = json.loads(e.read().decode('utf-8')).get('error', {})
            detail = err.get('message', '') if isinstance(err, dict) else str(err)
        except Exception:
            pass
        detail = f' ({clean(detail, 300)})' if detail else ''
        if e.code in (429, 503):
            raise _Busy(f'{who} is busy right now{detail}.') from None
        if e.code == 403 and not detail:  # no JSON error: a proxy or firewall in front of the service, not the key
            err = GeminiError(f'{who} blocked the request before checking the key (HTTP 403).')
            err.http = e.code
            raise err from None
        what = {400: 'refused the request', 401: 'refused the key', 403: 'refused the key',
                404: f'does not know the model {name}'}.get(e.code, f'answered HTTP {e.code}')
        err = GeminiError(f'{who} {what}.{detail}')
        err.http = e.code
        raise err from None
    except (URLError, OSError, TimeoutError) as e:
        raise GeminiError(f'{who} cannot be reached ({clean(getattr(e, "reason", e), 200)}).') from None
    except ValueError:
        raise GeminiError(f'{who} answered something that is not JSON.') from None


def _call(name, payload, key):
    """One generateContent request to Gemini."""
    base = (os.environ.get('BENCHMATE_GEMINI_URL') or DEFAULT_URL).rstrip('/')
    return _post(f'{base}/models/{name}:generateContent', payload, {'x-goog-api-key': key}, 'Gemini', name, timeout_for('gemini'))


def _answer_text(answer, name):
    """The text of a generateContent answer (thought parts left out)."""
    candidate = (answer.get('candidates') or [{}])[0]
    if candidate.get('finishReason') == 'MAX_TOKENS':  # thinking counts too: a cut-off answer is not the JSON asked for
        raise GeminiError(f"Gemini's answer ({name}) was cut off before it was complete: try again.")
    parts = (candidate.get('content') or {}).get('parts') or []
    text = ''.join(p.get('text', '') for p in parts if isinstance(p, dict) and not p.get('thought'))
    if not text:
        reason = candidate.get('finishReason') or (answer.get('promptFeedback') or {}).get('blockReason')
        raise GeminiError(f'Gemini ({name}) gave no answer{f" ({reason})" if reason else ""}.')
    return text


_USAGE = threading.local()  # the tokens of the last answer on this thread, for the log line


def _note_usage(tokens_in, tokens_out):
    _USAGE.value = (tokens_in, tokens_out)


MAX_WEB_SOURCES = 12


def _web_sources(answer):
    """The pages a Google Search grounded answer rests on: [{title, url}] (http(s) only, each once, at most
    MAX_WEB_SOURCES). The url is Google's redirect to the page; the title is usually the site's name."""
    meta = ((answer.get('candidates') or [{}])[0]).get('groundingMetadata') or {}
    out = []
    for chunk in meta.get('groundingChunks') or []:
        web = chunk.get('web') if isinstance(chunk, dict) else None
        url = str((web or {}).get('uri') or '')
        if not url.startswith(('https://', 'http://')) or any(s['url'] == url for s in out):
            continue
        out.append({'title': clean(web.get('title') or urlparse(url).hostname, 120), 'url': url[:2000]})
    return out[:MAX_WEB_SOURCES]


def _gemini(system_instruction, user_text, max_output_tokens, response_schema, delays, search, temperature=None):
    """Gemini: (text, model, web sources). A busy model is asked again after `delays`, then the fallback model once."""
    key = api_key()
    config = {'responseMimeType': 'application/json', 'maxOutputTokens': max_output_tokens}
    if response_schema:
        config['responseSchema'] = response_schema
    if temperature is not None:
        config['temperature'] = temperature
    payload = {
        'systemInstruction': {'parts': [{'text': system_instruction}]},
        'contents': [{'role': 'user', 'parts': [{'text': user_text}]}],
        'generationConfig': config,
    }
    if search:
        payload['tools'] = [{'google_search': {}}]
    first, fallback = model(), fallback_model()
    waits = RETRY_DELAYS_S if delays is None else delays
    tries = [(first, 0)] + [(first, d) for d in waits] + ([(fallback, 0)] if fallback and fallback != first else [])
    busy = None
    for name, delay in tries:
        if delay:
            time.sleep(delay)
        try:
            answer = _call(name, payload, key)
            usage = answer.get('usageMetadata') or {}
            _note_usage(usage.get('promptTokenCount'), usage.get('candidatesTokenCount'))
            return _answer_text(answer, name), name, _web_sources(answer)
        except _Busy as e:
            busy = e
    models = f'{first}{f" and {fallback}" if fallback and fallback != first else ""}'
    raise GeminiError(f'{busy} Asked {models} {len(tries)} times: try again in a minute.')


_TYPES = {'OBJECT': 'object', 'STRING': 'string', 'NUMBER': 'number', 'INTEGER': 'integer', 'BOOLEAN': 'boolean',
          'ARRAY': 'array'}


def json_schema(node):
    """A Gemini response schema (OpenAPI style: upper-case types, `nullable`) as a strict JSON schema for the
    OpenAI-compatible services: every property required (a value the model does not know is null or empty), no
    other properties, `nullable` as a union with null (and null among an enum's values)."""
    if not isinstance(node, dict):
        return node
    kind = _TYPES.get(str(node.get('type', '')).upper(), str(node.get('type') or 'string').lower())
    out = {'type': [kind, 'null'] if node.get('nullable') else kind}
    if 'enum' in node:
        out['enum'] = list(node['enum']) + ([None] if node.get('nullable') else [])
    if kind == 'object':
        props = node.get('properties') or {}
        out['properties'] = {k: json_schema(v) for k, v in props.items()}
        out['required'] = list(props)
        out['additionalProperties'] = False
    if kind == 'array':
        out['items'] = json_schema(node.get('items') or {'type': 'STRING'})
    return out


def _openai(p, system_instruction, user_text, max_output_tokens, response_schema, delays, temperature=None):
    """Groq or OmniRoute (OpenAI-compatible chat completions): (text, model + ' (Groq)' / ' (OmniRoute)'). A strict
    JSON schema, then best effort, then JSON mode, each after a 400 (JSON mode alone without a schema). Busy: asked
    again once after the first delay."""
    who = LABELS[p]
    if p == 'groq':
        name, key = groq_model(), groq_key()
        base = (os.environ.get('BENCHMATE_GROQ_URL') or GROQ_DEFAULT_URL).rstrip('/')
    else:
        name, key, base = omniroute_model(), omniroute_key(), omniroute_url()
    # Groq keeps the caller's cap: its free tier counts the requested output tokens against the per-minute limit
    cap = max(max_output_tokens, OMNIROUTE_MIN_OUTPUT_TOKENS) if p == 'omniroute' else max_output_tokens
    payload = {'model': name, 'max_completion_tokens': cap,
               'messages': [{'role': 'system', 'content': system_instruction},
                            {'role': 'user', 'content': user_text}]}
    if temperature is not None:
        payload['temperature'] = temperature
    formats = [{'type': 'json_object'}]
    if response_schema:
        schema = json_schema(response_schema)
        formats = [{'type': 'json_schema', 'json_schema': {'name': 'answer', 'strict': strict, 'schema': schema}}
                   for strict in (True, False)] + formats
    headers = {'Authorization': f'Bearer {key}'} if key else {}
    waits = list(RETRY_DELAYS_S if delays is None else delays)[:2]  # busy: up to two repeats, each after a longer wait
    answer, busy = None, None
    for i, fmt in enumerate(formats):
        refused = False
        for delay in [0] + waits:
            if delay:
                time.sleep(delay)
            try:
                answer = _post(f'{base}/chat/completions', {**payload, 'response_format': fmt}, headers, who, name, timeout_for(p))
                break
            except _Busy as e:
                busy = e
            except GeminiError as e:
                if getattr(e, 'http', None) == 400 and i + 1 < len(formats):
                    refused = True  # this answer format refused: the next, looser one
                    break
                raise
        if answer is not None:
            break
        if not refused:
            raise GeminiError(f'{busy} Try again in a minute.')
    usage = answer.get('usage') or {}
    _note_usage(usage.get('prompt_tokens'), usage.get('completion_tokens'))
    choice = (answer.get('choices') or [{}])[0]
    if choice.get('finish_reason') == 'length':
        raise GeminiError(f"{who}'s answer ({name}) was cut off before it was complete: try again.")
    text = str((choice.get('message') or {}).get('content') or '')
    if not text.strip():
        raise GeminiError(f'{who} ({name}) gave no answer.')
    # the model that actually answered (the answer's `model`): through a gateway's combo it may be another one
    actual = clean(answer.get('model'), 100)
    return text, (f'{name} → {actual}' if actual and actual != name else name) + SUFFIX[p]


def _ask(p, system_instruction, user_text, max_output_tokens, response_schema, delays, search, plain_instruction,
         plain_schema, temperature=None):
    """One service: (text, model, web sources)."""
    if p == 'gemini':
        return _gemini(system_instruction, user_text, max_output_tokens, response_schema, delays, search, temperature)
    text, name = _openai(p, plain_instruction or system_instruction, user_text, max_output_tokens,
                         plain_schema if plain_schema is not None else response_schema, delays, temperature)
    return text, name, []


def _log(p, started, name='', outcome='ok'):
    """One line per call in the server's log: the service, the model that answered, the time, the tokens and how it went.
    Never the question, the answer or a key."""
    usage = getattr(_USAGE, 'value', None) or (None, None)
    tokens = ''.join(f' {k}={v}' for k, v in zip(('in', 'out'), usage) if v is not None)
    line = f'[ai] {p} {(name or "-").replace(chr(8594), "->")} {round((time.monotonic() - started) * 1000)} ms{tokens} {clean(outcome, 120)}'
    print(line.encode('ascii', 'replace').decode('ascii'))  # a console that is not UTF-8 must not fail the call


def generate(system_instruction, user_text, *, max_output_tokens, response_schema=None, delays=None, search=False,
             validate=None, plain_instruction=None, plain_schema=None, temperature=None, first=None):
    """Ask for a JSON answer: (its text, the model that wrote it) - the services of Settings -> AI in order (on and set
    up), the next one when one fails or its text does not pass `validate(text)` (raising GeminiError or ValueError); a
    service whose text fails the check is asked once more first, with the reason. None set up: GeminiError 503, nothing
    sent. `search`: Gemini may use Google Search; the answer is then (text, model, the web sources it rests on), []
    from the others, which have no search: `plain_instruction` / `plain_schema` stand in for the instruction and the
    schema there (e.g. without the search rules). `temperature`: low for answers that should repeat. All failing: one
    message naming each. `first`: a service to ask before the others when it is usable (a request only it can answer fully,
    e.g. the web search), whatever the order of Settings -> AI."""
    ps = usable()
    if first in ps:
        ps = [first] + [p for p in ps if p != first]
    if not ps:
        raise GeminiError(status()['reason'], 503)
    message = ''
    for i, p in enumerate(ps):
        started, asked = time.monotonic(), user_text
        try:
            for attempt in (1, 2):
                _USAGE.value = None
                text, name, web = _ask(p, system_instruction, asked, max_output_tokens, response_schema, delays, search,
                                       plain_instruction, plain_schema, temperature)
                if not validate:
                    break
                try:
                    validate(text)
                    break
                except (GeminiError, ValueError) as bad:
                    _log(p, started, name, f'invalid: {type(bad).__name__}')   # never the validator's text: it may quote the AI's answer
                    if attempt == 2:
                        raise
                    started = time.monotonic()
                    asked = f'{user_text}\n\nYour previous answer was rejected: {clean(bad, 300)}. Answer again with only the corrected JSON.'
            _log(p, started, name)
            return (text, name, web) if search else (text, name)
        except (GeminiError, ValueError) as e:
            _log(p, started, '', f'failed: {e}')
            if len(ps) == 1:
                raise e if isinstance(e, GeminiError) else GeminiError(str(e)) from None
            message += f'{e}' if not i else f' {LABELS[p]} could not answer either: {e}'
    raise GeminiError(message)


def test(p):
    """Settings -> AI -> Test: one small request to this service only (on or off in Settings, but set up):
    {ok, model, ms}. Not set up: GeminiError 400 saying what is missing."""
    if p not in PROVIDERS:
        raise ValueError(f'provider must be one of {", ".join(PROVIDERS)}')
    info = provider(p)
    if not info['ready']:
        raise GeminiError(f'{LABELS[p]} is not set up: no {" and no ".join(info["missing"])}.', 400)
    schema = {'type': 'OBJECT', 'properties': {'ok': {'type': 'BOOLEAN'}}, 'required': ['ok']}
    started = time.monotonic()
    text, name, _ = _ask(p, 'You check a connection. Answer with JSON only: {"ok": true}.', 'Are you there?', 1024,
                         schema, (), False, None, None)
    try:
        data = json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip()))
    except ValueError:
        raise GeminiError(f'{LABELS[p]} answered, but not with JSON.') from None
    if not isinstance(data, dict):
        raise GeminiError(f'{LABELS[p]} answered, but not with the JSON asked for.')
    return {'ok': True, 'provider': p, 'model': name, 'ms': round((time.monotonic() - started) * 1000)}
