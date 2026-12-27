"""Where to set the grinder (Profiles): the AI's setting for a coffee, profile and gear, on request.

The page builds the summary (grind-start.js) only when *Ask AI for a setting* is pressed: the coffee, the profile, the grinder, basket
and puck screen, the last setting of this coffee with each other profile and of each other coffee; never the coffee's shots with this
very profile, which the page shows itself. This module adds the instruction, asks the AI of Settings -> AI (gemini_client.py), checks
the answer and keeps it in data/grind-starts.json, one per coffee, profile, grinder, basket and puck screen. The coffee's own last setting stands above it on the page. It never reaches the GaggiMate. Standard library only.
"""
from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

import bean_import
import gemini_client
import profile_suggest
from common import write_json
from gemini_client import GeminiError, clean, extract_json

KEY = ('bean_id', 'profile', 'grinder', 'basket', 'screen')  # what one estimate is for
MAX_KEPT = 100
MAX_CONTEXT = 32 * 1024
_LOCK = threading.Lock()

INSTRUCTION = """You are an expert espresso barista. Give ONE grind setting to start from for this coffee, profile and equipment.

Input (JSON): coffee (origin, process, roast, days since roast, the roaster's notes and recipe), profile (the brew profile it will be
brewed with: temperature, phases with pressure or flow and when they stop), equipment (the user's own grinder, basket and puck screen
with properties and "ai_notes"; facts about THIS setup), this_coffee (the last setting of
THIS coffee with each of the user's other profiles, on the same grinder, the newest first: the profile, how many shots, grind_setting,
rpm, dose_g, ratio, basket, puck_screen; empty when it was never brewed with another one), other_coffees (where the user's other coffees ended on the same grinder:
grind_setting, rpm, dose_g, ratio, with the profile and the roast).

Rules:
- grind_setting is a number on THE USER'S OWN grinder scale.
- this_coffee counts most: when it is not empty, start from its setting (the profile most like this one, the more shots the better) and
  correct only for what differs between the two profiles (pressure, flow, pre-infusion, temperature, ratio), the basket and the dose:
  usually a small step, not a jump. Name that profile in why. Then other_coffees only confirms.
- other_coffees shows that scale in use: go by the ones closest in roast, process and profile, and stay inside or close to their range.
  Without any, go by grind_scale and espresso_range.
- Which way is finer: from grind_scale or ai_notes; when nothing says so, assume a lower number is finer and say it in caveat.
- Lighter, younger or washed coffee: finer; darker or older: coarser. A long pre-infusion or a lower peak pressure allows a finer grind.
  A basket with many fine holes or a larger dose resists more: coarser. A puck screen has a small effect: a fine or thick one, a touch
  coarser; without puck_screen none is used.
- rpm (a multiple of 50) only when the grinder has a variable speed or this_coffee or other_coffees name one; else null.
- dose_g: a number inside the basket's dose range.
- why: one or two short sentences naming the profiles, coffees or facts you went by. caveat: one short sentence, or empty.
- Use only the data; never invent measurements. Plain words, no markdown, English.

Answer with JSON only: grind_setting, rpm, dose_g, why, caveat."""

_NUMBER = {'type': 'NUMBER', 'nullable': True}
RESPONSE_SCHEMA = {'type': 'OBJECT', 'required': ['grind_setting', 'why'], 'properties': {
    'grind_setting': {'type': 'NUMBER'}, 'rpm': _NUMBER, 'dose_g': _NUMBER, 'why': {'type': 'STRING'}, 'caveat': {'type': 'STRING'}}}


def parse_answer(text):
    """The AI's JSON answer, checked: a grind setting in range (else GeminiError), rpm and dose in range else None, plain bounded text."""
    try:
        data = extract_json(text)
    except ValueError:
        raise GeminiError("The AI's answer was not the expected JSON.") from None
    grinder = profile_suggest._grinder(data, [])
    if 'grind_setting' not in grinder:
        raise GeminiError('The AI gave no usable grind setting.')
    return {'grind_setting': grinder['grind_setting'], 'rpm': grinder.get('rpm'), 'dose_g': profile_suggest._ranged(data.get('dose_g'), 'dose_g'),
            'why': clean(data.get('why'), 400), 'caveat': clean(data.get('caveat'), 200)}


def kept(data_dir):
    """The estimates kept so far, the newest first."""
    try:
        answers = json.loads((Path(data_dir) / 'grind-starts.json').read_text(encoding='utf-8'))['answers']
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [a for a in answers if isinstance(a, dict)] if isinstance(answers, list) else []


def ask(data_dir, beans_dir, choice, context):
    """Ask the AI for the first setting of one coffee, profile and gear (`choice`: the KEY fields; `context`: the page's summary) and keep the checked answer."""
    key = {k: str(choice.get(k) or '')[:200] for k in KEY}
    bean_import.load_bean(Path(beans_dir), key['bean_id'])  # ValueError bad id, FileNotFoundError not in the library
    if not key['profile']:
        raise ValueError('no profile given')
    if not isinstance(context, dict) or not isinstance(context.get('coffee'), dict) or not isinstance(context.get('profile'), dict):
        raise ValueError('no summary to send')
    body = json.dumps(context, ensure_ascii=False, separators=(',', ':'))
    if len(body.encode('utf-8')) > MAX_CONTEXT:
        raise ValueError(f'the summary is too large (at most {MAX_CONTEXT // 1024} KB)')
    text, model = gemini_client.generate(INSTRUCTION, body, max_output_tokens=profile_suggest.MAX_OUTPUT_TOKENS, response_schema=RESPONSE_SCHEMA,
                                         temperature=profile_suggest.TEMPERATURE, validate=parse_answer)
    rec = {**key, 'model': model, 'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'answer': parse_answer(text)}
    with _LOCK:
        rest = [a for a in kept(data_dir) if any(a.get(k) != key[k] for k in KEY)]
        write_json(Path(data_dir) / 'grind-starts.json', {'answers': [rec, *rest][:MAX_KEPT]})
    return rec
