"""Profile suggestion (Profiles generator): the generator's settings Google Gemini suggests for one library coffee.

The generator builds the summary (profile-suggest.js) only when *Suggest with Gemini* is pressed: the coffee, the
generator's current settings and choices, and with 3 or more shots of the coffee the newest 3-6 of them (phase figures,
diagnosis). This module adds the instruction and a response schema, asks Gemini (gemini_client.py), checks the answer
and keeps it in data/profile-suggestions/<bean_id>.json. The profile itself is built by profile-engine.js in the page
from the applied settings. It never reaches the GaggiMate. Standard library only.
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
from gemini_client import GeminiError, clean, extract_json

# profile-engine.js ARCHETYPES ids and AXES (tests/test_profile_suggest.py checks they match)
ARCHETYPES = ('Traditional Italian', 'Modern Sweet', 'Lever Style', 'Nordic Clarity', 'Turbo Shot', 'Syrupy Body',
              'Cafe Allrounder', 'Adaptive Dynamic', 'Bloom & Decline')
AXES = ('Acidity', 'Sweetness', 'Bitterness', 'Body', 'Clarity', 'Fruitiness', 'Chocolate', 'Roastiness', 'Crema', 'Floral')
BASES = ('bean', 'shots')
MIN_SHOTS = 3
MAX_CONTEXT = 128 * 1024
MAX_OUTPUT_TOKENS = 8192  # the model's thinking counts too
MAX_BEAN_ADJUST = 2.0
TEMPERATURE = 0.2  # a suggestion should repeat
MAX_DROPPED = 8
RANGES = {'ratio': (1, 5), 'dose_g': (5, 30), 'rpm': (100, 3000), 'grind_setting': (0, 200)}

INSTRUCTION = """You are an expert espresso barista and profile designer for the GaggiMate (a pressure/flow-profiling espresso
controller). A profile generator builds the brew profile from a few settings; you choose those settings for ONE
coffee and, when a grinder is listed, recommend how to run it.

Input (JSON): basis ("bean" = the coffee alone; "shots" = also its newest shots, oldest first), coffee (origin,
process, roast, days since roast, the roaster's notes and recipe), current settings (ratio, dose, archetype, bean
flavour and intended cup on 10 axes, 0-10), choices (archetypes, the generator's ranking, axes), shots (dose, yield,
grind, the user's stars 1-5, balance, tasting notes, technical score 0-100 = how well the machine followed the profile,
not taste, phase figures, diagnosis), and optional equipment: the user's own grinder, basket, puck_screen and scale with
properties and "ai_notes". Treat equipment as facts about THIS setup.

Rules:
- Use only the data; never invent measurements or equipment; say what is missing. Stars and tasting notes are the
  taste; they outrank the technical score and any inference from equipment.
- Prefer the generator's top-ranked archetypes unless the data says otherwise. With shots keep the archetype unless
  they point to another shape. Change as little as the data supports.
- bean_flavour_adjust: -2..2 per axis from the roaster's text; cup_flavour: the cup you want. Omit axes that stay.
- dose_g: always a number, chosen for THIS coffee and basket, not copied from the current settings: inside the basket's dose
  range, higher for a light, dense or washed coffee, lower for a dark one; with shots keep a dose that worked. dose_note: one
  short reason (the coffee, the basket). Follow the ai_notes of every item (fit, limits, tamper).
  The puck screen belongs in the reasoning (pre-infusion, flow), never in the ratio. A scale only limits how finely a
  weight stop or yield can be read (its resolution and response time).
- Grinder (only if listed, else omit "grinder"): rpm (a multiple of 50), grind_setting (on THE GRINDER'S OWN scale; see
  grind_scale and espresso_range), note (one short reason). Base them on the coffee (light, young, washed: finer grind,
  low RPM for clarity; darker or older: coarser; body-focused: higher RPM), the basket (many fine holes or a larger
  dose resist more: coarser) and the burr profile (low-fines burr: faster flow, finer grind; unseasoned burrs: unstable,
  say so in caveat). With shots refine from the grinds used and the results; without shots give a starting point and
  say so in caveat.
- Nothing unsafe for the machine. Plain words, no markdown, English.
"""
_ANSWER_HELP = """
Answer with JSON only: headline, reasoning (2-5 sentences), archetype, ratio, dose_g, dose_note, cup_flavour, bean_flavour_adjust,
grind_advice (one sentence in the grinder's scale; empty without shots), grinder {rpm, grind_setting, note},
based_on_shots (ids), confidence (low/medium/high), caveat (one short sentence or empty)."""

def prompt_instruction():
    """The instruction the AI gets with the page's summary (system text); the prompt button shows it."""
    return INSTRUCTION + _ANSWER_HELP


_AXES_OBJECT = {'type': 'OBJECT', 'properties': {a: {'type': 'NUMBER'} for a in AXES}}
RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'headline': {'type': 'STRING'},
        'reasoning': {'type': 'STRING'},
        'archetype': {'type': 'STRING', 'enum': list(ARCHETYPES)},
        'ratio': {'type': 'NUMBER', 'nullable': True},
        'dose_g': {'type': 'NUMBER', 'nullable': True},
        'dose_note': {'type': 'STRING'},
        'cup_flavour': _AXES_OBJECT,
        'bean_flavour_adjust': _AXES_OBJECT,
        'grind_advice': {'type': 'STRING'},
        'grinder': {'type': 'OBJECT', 'properties': {'rpm': {'type': 'NUMBER', 'nullable': True}, 'grind_setting': {'type': 'NUMBER', 'nullable': True}, 'note': {'type': 'STRING'}}},
        'based_on_shots': {'type': 'ARRAY', 'items': {'type': 'INTEGER'}},
        'confidence': {'type': 'STRING', 'enum': ['low', 'medium', 'high']},
        'caveat': {'type': 'STRING'},
    },
    'required': ['headline', 'reasoning', 'archetype', 'cup_flavour', 'confidence'],
}

_FOLD = {re.sub(r'\s+', ' ', a).strip().lower(): a for a in ARCHETYPES}


def _num(v):
    """A number, or a numeric text ("18 g", "1:2.2", "7,5"); else None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        m = re.fullmatch(r'\s*(?:1\s*[:/]\s*)?(-?\d+(?:[.,]\d+)?)\s*(?:g)?\s*', v, re.I)
        v = float(m.group(1).replace(',', '.')) if m else None
    return float(v) if isinstance(v, (int, float)) else None


def _ranged(v, key):
    v = _num(v)
    lo, hi = RANGES[key]
    return round(v, 2) if v is not None and lo <= v <= hi else None


def _obj(raw):
    return raw if isinstance(raw, dict) else {}


def _left_out(dropped, field, value, why):
    """Say what was left out of the answer (the page shows it): `field: value why`."""
    if len(dropped) < MAX_DROPPED:
        dropped.append(f'{field}: {clean(value, 30)} {why}')


def _grinder(raw, dropped):
    """The grinder advice: rpm (rounded to 50) and the setting in range, a short note; {} when nothing is left."""
    raw, out = _obj(raw), {}
    rpm = _ranged(raw.get('rpm'), 'rpm')
    if rpm is not None:
        out['rpm'] = int(round(rpm / 50.0) * 50)
    elif raw.get('rpm') is not None:
        _left_out(dropped, 'grinder.rpm', raw.get('rpm'), f'is not {RANGES["rpm"][0]}-{RANGES["rpm"][1]}')
    setting = _ranged(raw.get('grind_setting'), 'grind_setting')
    if setting is not None:
        out['grind_setting'] = round(setting * 2) / 2
    elif raw.get('grind_setting') is not None:
        _left_out(dropped, 'grinder.grind_setting', raw.get('grind_setting'), 'is out of range')
    note = clean(raw.get('note'), 200)
    if note:
        out['note'] = note
    return out


def parse_answer(text, shot_ids, basis, grinder=False, basket=None):
    """Gemini's JSON answer, checked: a known archetype (else GeminiError), ratio and dose in range else None, only
    known axes (cup 0-10, bean adjustment clipped to +-2, zero left out), based_on_shots only among the shots sent,
    no grind advice without shots, the grinder advice only when a grinder was sent, bounded plain text. `basket`
    ({dose_min_g, dose_max_g} of the basket in use): a dose outside it is left out. What was left out is listed in `dropped`."""
    try:
        data = extract_json(text)  # the first JSON object, also after some words or in a fenced block
    except ValueError:
        raise GeminiError("The AI's answer was not the expected JSON.") from None
    dropped = []
    arch = _FOLD.get(re.sub(r'\s+', ' ', str(data.get('archetype') or '')).strip().lower())
    if not arch:
        raise GeminiError(f"Gemini suggested an unknown archetype ({clean(data.get('archetype'), 40) or 'none'}).")
    cup = {}
    for axis, raw_v in _obj(data.get('cup_flavour')).items():
        v = _num(raw_v)
        if axis in AXES and v is not None and 0 <= v <= 10:
            cup[axis] = round(v, 1)
        else:
            _left_out(dropped, f'cup_flavour.{clean(axis, 20)}', raw_v, 'is not an axis' if axis not in AXES else 'is not 0-10')
    adjust = {}
    for axis, raw_v in _obj(data.get('bean_flavour_adjust')).items():
        v = _num(raw_v)
        if axis in AXES and v is not None:
            v = round(max(-MAX_BEAN_ADJUST, min(MAX_BEAN_ADJUST, v)), 1)
            if v:
                adjust[axis] = v
        else:
            _left_out(dropped, f'bean_flavour_adjust.{clean(axis, 20)}', raw_v, 'is not an axis' if axis not in AXES else 'is not a number')
    sent = {int(i) for i in shot_ids}
    based = []
    for i in data.get('based_on_shots') if isinstance(data.get('based_on_shots'), list) else []:
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        if i in sent and i not in based:
            based.append(i)
    confidence = str(data.get('confidence') or '').strip().lower()
    ratio, dose = _ranged(data.get('ratio'), 'ratio'), _ranged(data.get('dose_g'), 'dose_g')
    if ratio is None and data.get('ratio') is not None:
        _left_out(dropped, 'ratio', data.get('ratio'), f'is not {RANGES["ratio"][0]}-{RANGES["ratio"][1]}')
    if dose is None and data.get('dose_g') is not None:
        _left_out(dropped, 'dose_g', data.get('dose_g'), f'is not {RANGES["dose_g"][0]}-{RANGES["dose_g"][1]} g')
    lo, hi = _num(_obj(basket).get('dose_min_g')), _num(_obj(basket).get('dose_max_g'))
    if dose is not None and lo is not None and hi is not None and not lo <= dose <= hi:
        _left_out(dropped, 'dose_g', f'{dose:g} g', f"is outside the basket's {lo:g}-{hi:g} g")
        dose = None
    out = {
        'headline': clean(data.get('headline'), 200),
        'reasoning': clean(data.get('reasoning'), 1500),
        'archetype': arch,
        'ratio': ratio,
        'dose_g': dose,
        'dose_note': clean(data.get('dose_note'), 160) if dose is not None else '',
        'cup_flavour': cup,
        'bean_flavour_adjust': adjust,
        'grind_advice': clean(data.get('grind_advice'), 300) if basis == 'shots' else '',
        'grinder': _grinder(data.get('grinder'), dropped) if grinder else {},
        'based_on_shots': based if basis == 'shots' else [],
        'confidence': confidence if confidence in ('low', 'medium', 'high') else 'medium',
        'caveat': clean(data.get('caveat'), 400),
        'dropped': dropped,
    }
    if not out['headline'] and not out['reasoning']:
        raise GeminiError('Gemini gave an empty answer.')
    return out


def _path(dir_, bean_id):
    bean_import._bean_path(Path(dir_), bean_id)  # the library's id check (ValueError): no path out of the folder
    return Path(dir_) / f'{bean_id}.json'


def load(dir_, bean_id):
    """The suggestion kept for this coffee, or None."""
    path = _path(dir_, bean_id)  # ValueError: a bad id (400)
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _shrink(context):
    """A smaller summary for a service that found the request too large: the newest half of the shots (at least
    MIN_SHOTS), then the coffee alone. None when there is nothing left to take out."""
    if context.get('basis') != 'shots':
        return None
    shots = context.get('shots') if isinstance(context.get('shots'), list) else []
    smaller = {k: v for k, v in context.items() if k not in ('shots', 'profiles')}
    if len(shots) // 2 >= MIN_SHOTS:
        keep = shots[-(len(shots) // 2):]
        used = {s.get('profile') for s in keep if isinstance(s, dict)}
        profiles = {k: v for k, v in _obj(context.get('profiles')).items() if k in used}
        return {**smaller, 'shots': keep, **({'profiles': profiles} if profiles else {})}
    return {**smaller, 'basis': 'bean'}


def _shot_ids(context):
    shots = context.get('shots') if isinstance(context.get('shots'), list) else []
    return [s.get('id') for s in shots if isinstance(s, dict) and isinstance(s.get('id'), int) and not isinstance(s.get('id'), bool)]


def suggest(dir_, beans_dir, bean_id, context, context_key=''):
    """Ask the AI for the generator's settings for one coffee (the page's summary) and keep the checked answer."""
    bean_import.load_bean(Path(beans_dir), bean_id)  # ValueError bad id, FileNotFoundError not in the library
    if not isinstance(context, dict) or not context:
        raise ValueError('no summary to send')
    if not isinstance(context.get('current'), dict):
        raise ValueError("the summary has no current settings")
    if context.get('basis') not in BASES:
        raise ValueError(f'basis must be one of {", ".join(BASES)}')
    if context.get('equipment') is not None and not isinstance(context['equipment'], dict):
        raise ValueError('equipment must be an object')
    if context['basis'] == 'shots' and len(_shot_ids(context)) < MIN_SHOTS:
        raise ValueError(f'at least {MIN_SHOTS} shots are needed, {len(_shot_ids(context))} given')
    equipment = _obj(context.get('equipment'))
    grinder = isinstance(equipment.get('grinder'), dict)  # the grinder advice only when a grinder goes along
    basket = equipment.get('basket') if isinstance(equipment.get('basket'), dict) else None
    sent = context
    for _ in range(3):  # a request the service finds too large is asked again smaller, twice at most
        basis = sent['basis']
        ids = _shot_ids(sent) if basis == 'shots' else []
        body = json.dumps(sent, ensure_ascii=False, separators=(',', ':'))
        size = len(body.encode('utf-8'))
        if size > MAX_CONTEXT:
            raise ValueError(f'the summary is too large ({size // 1024} KB, at most {MAX_CONTEXT // 1024} KB)')
        try:
            text, model = gemini_client.generate(prompt_instruction(), body, max_output_tokens=MAX_OUTPUT_TOKENS,
                                                 response_schema=RESPONSE_SCHEMA, temperature=TEMPERATURE,
                                                 validate=lambda t: parse_answer(t, ids, basis, grinder, basket))  # noqa: B023 (used within this iteration)
            break
        except GeminiError as e:
            smaller = _shrink(sent) if getattr(e, 'http', None) == 413 else None
            if smaller is None:
                raise
            sent = smaller
    else:
        raise ValueError('the summary was still too large after shrinking it twice')
    rec = {'bean_id': bean_id, 'basis': basis, 'shot_ids': ids, 'context_key': str(context_key or '')[:80],
           'current': context['current'], 'model': model,
           'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'), 'answer': shot_epoch.shown_text(parse_answer(text, ids, basis, grinder, basket))}
    path = _path(dir_, bean_id)
    write_json(path, rec)
    return rec
