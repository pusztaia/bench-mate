"""AI coach (Shots -> Insights): what Google Gemini says about one coffee across several shots.

The Insights page builds the summary (coach-context.js) only when *Ask Gemini* is pressed: Dial in this bag (3-6 shots
of the bag in use, each with its phase figures and diagnosis) or Review this coffee (up to 60 shot summaries). This
module adds the coach's instruction for the mode and a response schema, asks Gemini (gemini_client.py), checks the
answer and keeps it in data/coaching/<bean_id>-<mode>.json. It never reaches the GaggiMate. Standard library only.
"""
from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import bean_import
import gemini_client
import shot_epoch
from common import write_json
from gemini_client import GeminiError, clean

MODES = ('dial_in', 'review')
MIN_SHOTS = 3
MAX_CONTEXT = 128 * 1024  # bytes: 60 shot summaries, or 6 shots with their phases and diagnosis
MAX_OUTPUT_TOKENS = 8192  # the model's thinking counts too; a review of 60 shots needs room
CHANGED = ('grind', 'dose', 'yield', 'ratio', 'temperature', 'profile', 'none')
RANGES = {'dose_g': (5, 30), 'yield_g': (10, 120), 'ratio': (1, 5), 'temperature_c': (80, 100)}

_COMMON = """You are an experienced espresso barista and coach. You get several espresso shots of ONE coffee pulled on a
GaggiMate (a controlled espresso machine), as JSON: the coffee (origin, process, roast, days since roast, the roaster's
notes and recipe), the profiles used (their phases), and the shots oldest first - each with time, length, dose in, yield
(yield_measured true: weighed by the scale, not entered), ratio, grind setting, the user's stars (1-5), balance, tasting
notes and the app's technical score (0-100: how well the machine followed the profile, not taste).

Rules:
- Ground every statement in the data given; do not invent measurements. Say so when something is missing (unrated
  shots, no tasting notes, no grind settings).
- The stars and tasting notes are the taste; the technical score is the machine.
- Change one variable at a time, with a concrete amount where the data supports one.
- Never suggest anything unsafe for the machine. Plain words, no markdown, English.
"""

INSTRUCTIONS = {
    'dial_in': _COMMON + """
Mode: DIAL IN THIS BAG. These are the newest shots of the bag in use; each also has its phase figures and the app's
diagnosis (score, findings, the one change it recommends). Read the shots in order: what changed from shot to shot and
what it did to the cup. Then give the recipe for the NEXT shot: start from the newest shot's recipe and change exactly
one variable (name it in recipe.changed); based_on_shots lists the shots that support it.""",
    'review': _COMMON + """
Mode: REVIEW THIS COFFEE. These are all the shots of this coffee (summaries only). Say which recipe gave the best cups and
what hurt them, and what to watch with this coffee. The recipe is the best one so far, with the shots it rests on in
based_on_shots; recipe.changed is "none" unless the data clearly supports one improvement on it, then name that one.""",
}
_ANSWER_HELP = """
Answer with JSON only: headline (one short sentence), what_happened (2-5 sentences), try_next (up to 3 short concrete
suggestions), recipe {grind (text, the user's grinder scale), dose_g, yield_g, ratio (yield / dose, a number like 2.2),
temperature_c, changed (one of grind, dose, yield, ratio, temperature, profile, none), based_on_shots (shot ids)},
confidence (low, medium or high), caveat (one short sentence, or empty)."""

RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'headline': {'type': 'STRING'},
        'what_happened': {'type': 'STRING'},
        'try_next': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'recipe': {'type': 'OBJECT', 'properties': {
            'grind': {'type': 'STRING'}, 'dose_g': {'type': 'NUMBER', 'nullable': True},
            'yield_g': {'type': 'NUMBER', 'nullable': True}, 'ratio': {'type': 'NUMBER', 'nullable': True},
            'temperature_c': {'type': 'NUMBER', 'nullable': True},
            'changed': {'type': 'STRING', 'enum': list(CHANGED)},
            'based_on_shots': {'type': 'ARRAY', 'items': {'type': 'INTEGER'}},
        }, 'required': ['changed', 'based_on_shots']},
        'confidence': {'type': 'STRING', 'enum': ['low', 'medium', 'high']},
        'caveat': {'type': 'STRING'},
    },
    'required': ['headline', 'what_happened', 'try_next', 'recipe', 'confidence'],
}


def _number(v, key):
    """A recipe figure in its range (a number, a numeric text, a ratio written 1:x), else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        m = re.fullmatch(r'\s*(?:1\s*[:/]\s*)?(\d+(?:[.,]\d+)?)\s*(?:g|°?c)?\s*', v, re.I)
        v = float(m.group(1).replace(',', '.')) if m else None
    if not isinstance(v, (int, float)):
        return None
    lo, hi = RANGES[key]
    return round(float(v), 2) if lo <= v <= hi else None


def parse_answer(text, shot_ids):
    """Gemini's JSON answer, checked: bounded plain text, at most three suggestions, recipe figures in range,
    `changed` from the list, based_on_shots only among the shots that were sent."""
    try:
        data = gemini_client.extract_json(text)  # the first JSON object, also in a fenced block or after some words
    except ValueError:
        raise GeminiError("Gemini's answer was not the expected JSON.") from None
    tries = data.get('try_next')
    tries = [clean(t, 300) for t in (tries if isinstance(tries, list) else [tries] if tries else []) if clean(t, 300)][:3]
    rec = data.get('recipe') if isinstance(data.get('recipe'), dict) else {}
    changed = str(rec.get('changed') or '').strip().lower()
    sent = {int(i) for i in shot_ids}
    based = []
    for i in rec.get('based_on_shots') if isinstance(rec.get('based_on_shots'), list) else []:
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        if i in sent and i not in based:
            based.append(i)
    confidence = str(data.get('confidence') or '').strip().lower()
    out = {
        'headline': clean(data.get('headline'), 200),
        'what_happened': clean(data.get('what_happened'), 1500),
        'try_next': tries,
        'recipe': {'grind': clean(rec.get('grind'), 40), 'dose_g': _number(rec.get('dose_g'), 'dose_g'),
                   'yield_g': _number(rec.get('yield_g'), 'yield_g'), 'ratio': _number(rec.get('ratio'), 'ratio'),
                   'temperature_c': _number(rec.get('temperature_c'), 'temperature_c'),
                   'changed': changed if changed in CHANGED else 'none', 'based_on_shots': based},
        'confidence': confidence if confidence in ('low', 'medium', 'high') else 'medium',
        'caveat': clean(data.get('caveat'), 400),
    }
    if not out['headline'] and not out['what_happened']:
        raise GeminiError('Gemini gave an empty answer.')
    return out


def _mode(mode):
    if mode not in MODES:
        raise ValueError(f'mode must be one of {", ".join(MODES)}')
    return mode


def _path(dir_, bean_id, mode):
    bean_import._bean_path(Path(dir_), bean_id)  # the library's id check (ValueError): no path out of the folder
    return Path(dir_) / f'{bean_id}-{_mode(mode)}.json'


def load(dir_, bean_id, mode):
    """The answer kept for this coffee and mode, or None."""
    path = _path(dir_, bean_id, mode)
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def kept(dir_):
    """Every answer kept, newest first, as one line each: {bean_id, mode, created_at, headline}."""
    out = []
    for path in Path(dir_).glob('*.json'):
        bean_id, _, mode = path.stem.rpartition('-')
        try:
            rec = json.loads(path.read_text(encoding='utf-8'))
            if bean_id and mode in MODES:
                out.append({'bean_id': bean_id, 'mode': mode, 'created_at': str(rec.get('created_at') or ''), 'headline': str(rec['answer'].get('headline') or '')})
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            continue   # an unreadable file is only left out of the list
    return sorted(out, key=lambda r: r['created_at'], reverse=True)


def coach(dir_, beans_dir, bean_id, mode, context, context_key=''):
    """Ask Gemini about one coffee's shots (the page's summary) and keep the checked answer."""
    _mode(mode)
    bean_import.load_bean(Path(beans_dir), bean_id)  # ValueError bad id, FileNotFoundError not in the library
    if not isinstance(context, dict) or not context:
        raise ValueError('no summary to send')
    shots = context.get('shots') if isinstance(context.get('shots'), list) else []
    ids = [s.get('id') for s in shots if isinstance(s, dict) and isinstance(s.get('id'), int) and not isinstance(s.get('id'), bool)]
    if len(ids) < MIN_SHOTS:
        raise ValueError(f'at least {MIN_SHOTS} shots are needed, {len(ids)} given')
    body = json.dumps(context, ensure_ascii=False, separators=(',', ':'))
    size = len(body.encode('utf-8'))
    if size > MAX_CONTEXT:
        raise ValueError(f'the summary is too large ({size // 1024} KB, at most {MAX_CONTEXT // 1024} KB)')
    text, model = gemini_client.generate(INSTRUCTIONS[mode] + _ANSWER_HELP, body, max_output_tokens=MAX_OUTPUT_TOKENS,
                                         response_schema=RESPONSE_SCHEMA, validate=lambda t: parse_answer(t, ids),
                                         temperature=0.2)
    rec = {'bean_id': bean_id, 'mode': mode, 'shot_ids': ids, 'context_key': str(context_key or '')[:80], 'model': model,
           'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'), 'answer': shot_epoch.shown_text(parse_answer(text, ids))}
    path = _path(dir_, bean_id, mode)
    write_json(path, rec)
    return rec
