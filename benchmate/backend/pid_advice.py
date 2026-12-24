"""PID advice, the AI opinion (Diagnose -> PID, on request): what the AI of Settings -> AI says about the PID from the figures the page sends
(web/pid-context.js: heat-ups, rest ripple, shot holding and heater figures, relative times, no names, notes, coffee, dates or address).
This module adds the instruction and a response schema, asks the AI (gemini_client.py), checks the answer and keeps the last one in
data/pid-advice/last.json. It only advises: nothing is ever written to the GaggiMate. Standard library only."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import gemini_client
from gemini_client import GeminiError, clean
from common import write_json

MAX_CONTEXT = 64 * 1024        # bytes: 20 heat-ups and 10 shots of figures are far below this
MAX_OUTPUT_TOKENS = 8192       # the model's thinking counts too
ALLOWED_TOP = ('current_pid', 'pid_since_s', 'heater_w', 'pids', 'observations', 'rule_advice', 'flushes')   # the page sends figures only: nothing else is accepted

INSTRUCTION = """You advise on the PID controller of an espresso machine boiler (a GaggiMate: Kp, Ki, Kd and Kff, the feed-forward). You
get measured figures as JSON: current_pid (Kp,Ki,Kd,Kff the machine has now), heater_w (the heater's watts, or null when not given) and, per PID value, the heat-ups (overshoot past the target in
°C, seconds from the peak to stable, total seconds, whether it started from cold, the heater power hp in percent: average, maximum and the
seconds at full power; rest = the 60 s of temperature ripple after it settled: sd, peak to peak p2p, signed mean_error, heater average) and
the shots under the current PID (the temperature holding after the pump starts: mean_error, sd, max_drop under the target, recover_s,
the heater figures, the water, the seconds since the previous shot). flushes (under the current PID) say how the boiler recovered after a flush or backflush
(no shot): flush_s the flush's length, dip_c under the target, back_in_s seconds until it was first within 1 °C of the target again, settled_in_s until it was within 1 °C and stayed there (null when it overshot and had not settled), overshoot_c above the target
afterwards, hp_saturated_s seconds at full power. Times are seconds ago. rule_advice is what a simple rule-based check
already suggested, and observations are its measurements.

How the controller works (use it): it updates once a second. Kp, Ki and Kd are in output units (0-1000 = the heater's on-time per second, so 10 units = 1 % duty)
per °C of error, per °C·s, per °C/s; the derivative acts on the change of the error. hp is that output as a duty percentage. Kff is NOT a fourth PID term: it is the
flow feed-forward, in output units per watt, applied only while the pump runs, and it should be 1000 / the heater's watts (0 switches it off). So never advise a
percentage change of a coefficient that is 0, and do not tune Kff from the dip alone: compare it with 1000 / heater_w.

Rules:
- Ground every statement in the figures; never invent numbers. Say so when data is missing (no heater figures, few heat-ups, no shots).
- A heater at full power (hp 100 for many seconds) cannot be helped by the PID: say that the heater is at its limit instead of advising gain.
- Suggest at most ONE small change (about 10-15 percent) in ONE coefficient, with the reason and what to look at next. If nothing is
  out of range, say so. You may disagree with rule_advice, and say why.
- You only advise; the owner sets the value on the machine. Plain words, no markdown, English."""
_ANSWER_HELP = """
Answer with JSON only: headline (one short sentence), assessment (2-5 sentences on what the figures show), suggestion (the one change
and what to check next, or that no change is needed), caution (one short sentence on what is uncertain, or empty)."""

RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {'headline': {'type': 'STRING'}, 'assessment': {'type': 'STRING'}, 'suggestion': {'type': 'STRING'}, 'caution': {'type': 'STRING'}},
    'required': ['headline', 'assessment', 'suggestion'],
}


def parse_answer(text):
    """The AI's JSON answer, checked: four bounded plain-text fields, not empty."""
    try:
        data = gemini_client.extract_json(text)
    except ValueError:
        raise GeminiError("The AI's answer was not the expected JSON.") from None
    out = {'headline': clean(data.get('headline'), 200), 'assessment': clean(data.get('assessment'), 1500),
           'suggestion': clean(data.get('suggestion'), 800), 'caution': clean(data.get('caution'), 400)}
    if not out['headline'] and not out['assessment']:
        raise GeminiError('The AI gave an empty answer.')
    return out


def _check(context):
    if not isinstance(context, dict) or not context:
        raise ValueError('no summary to send')
    extra = sorted(set(context) - set(ALLOWED_TOP))
    if extra:
        raise ValueError(f'the summary has a field that is not sent ({extra[0]})')
    if not isinstance(context.get('pids'), list):
        raise ValueError('the summary has no list of PID values')
    body = json.dumps(context, ensure_ascii=False, separators=(',', ':'))
    size = len(body.encode('utf-8'))
    if size > MAX_CONTEXT:
        raise ValueError(f'the summary is too large ({size // 1024} KB, at most {MAX_CONTEXT // 1024} KB)')
    return body


def _path(dir_):
    return Path(dir_) / 'last.json'


def load(dir_):
    """The last answer kept, or None."""
    try:
        return json.loads(_path(dir_).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def ask(dir_, context, context_key=''):
    """Ask the AI about the PID (the page's summary) and keep the checked answer."""
    body = _check(context)
    text, model = gemini_client.generate(INSTRUCTION + _ANSWER_HELP, body, max_output_tokens=MAX_OUTPUT_TOKENS, response_schema=RESPONSE_SCHEMA,
                                         validate=parse_answer, temperature=0.2)
    rec = {'context_key': str(context_key or '')[:80], 'model': model, 'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'answer': parse_answer(text)}
    path = _path(dir_)
    write_json(path, rec)
    return rec
