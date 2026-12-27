"""Explain this shot: a few sentences from Google Gemini on why a shot came out as it did and what to try next.

The Shot viewer sends a shot's summary (its diagnosis, phase figures, a thinned curve, the rating and notes, the
coffee; built by shot-explain.js) only when *Explain this shot* is pressed. This module passes it to Gemini's
generateContent with a fixed instruction, checks the JSON that comes back and keeps it in data/explanations/<id>.json,
so the next visit shows it without asking again. It never reaches the GaggiMate, and nothing is sent without a key.
A follow-up question (ask_followup) sends the same summary, the kept explanation, the conversation so far and the
question; the pair is kept in the same file.

The Gemini call itself (the key, the model and its fallback, retries, net_guard) is gemini_client.py, shared with the
AI coach. Standard library only.
"""
from __future__ import annotations

import json
import math
import threading
from datetime import UTC, datetime
from pathlib import Path

import gemini_client
import shot_epoch
from common import NotFound, write_json
from gemini_client import DEFAULT_FALLBACK_MODEL, DEFAULT_MODEL  # noqa: F401  (names the tests and docs use)

MAX_CONTEXT = 64 * 1024  # bytes of the shot summary: a thinned curve and the figures fit easily
RETRY_DELAYS_S = gemini_client.RETRY_DELAYS_S  # the tests set this to (0, 0)
ExplainError = gemini_client.GeminiError
status = gemini_client.status
_clean = gemini_client.clean
FOLLOWUP_MAX = 8      # follow-up questions per shot; Ask again (a new explanation) starts a fresh conversation
MAX_QUESTION = 300    # characters of one question
_locks_guard = threading.Lock()
_locks = {}  # shot id -> lock: one writer of a shot's file at a time (a follow-up and Ask again never lose each other's write); other shots never wait


def _lock_for(sid):
    with _locks_guard:
        return _locks.setdefault(int(sid), threading.Lock())

SYSTEM_INSTRUCTION = """You are an experienced espresso barista and coach. You get one espresso shot pulled on a GaggiMate
(a controlled espresso machine), as JSON: the shot (time, weight, how it stopped), the profile's phases with their measured
figures, a thinned curve (one point a second: t s, pressure p bar, pump flow f ml/s, weight w g, temperature c °C), the
app's own technical diagnosis (score 0-100 of how well the machine followed the profile, its findings and the one change it
recommends), the user's rating and notes (stars 1-5, balance, dose in and out, grind, grinder RPM, tasting notes), the coffee and, when
the user keeps them, "equipment" (the grinder, basket, puck screen and scale with their properties and notes: the basket and the puck screen this shot was pulled with when they were saved with it, see "rating", otherwise the ones in use now; the grinder and the scale are those in use now).

Explain to the user, plainly and briefly, what happened in this shot and how it links to how it tasted, then what to try
next. Rules:
- Ground every statement in the data given; do not invent measurements. Say so when something is missing (no rating, no
  tasting notes, no scale).
- The execution score (technical_score_0_100) is about the machine following the profile, not about taste; the stars are the taste.
- The equipment is what is in use now: an older shot may have been pulled with other gear, so use it for advice (grind on the
  grinder's own scale, the basket's dose range, RPM within the grinder's range) and do not blame it for the shot on weak evidence.
- Give the advice by what the user may want from the cup, so they can pick: at most three options, each a goal and what to do
  for it, e.g. A) if you want more body, B) if you want more flavour, C) if you want less bitterness. Choose the goals this shot
  makes relevant (its balance and tasting notes, the curve, the diagnosis), the most useful first. For a flavour goal use the
  coffee's own tasting notes ("coffee.roaster_tasting_notes") and the user's tasting notes: name the notes to bring out. Each
  option changes one variable at a time (grind, dose, ratio/yield, temperature, or a profile phase), with a concrete amount
  where the data supports one. Agree with the app's recommendation unless the data clearly says otherwise, and then say why.
- Never suggest anything unsafe for the machine. Plain words, no markdown, English.

Profile changes: only when the data clearly supports one, you may also propose changes to the numbers of the profile's own
phases (the phases are listed in "profile.phases", counted from 1): at most 4, at most one per phase and variable, never a new
phase. Allowed fields: "pressure_bar" (a pressure phase), "flow_ml_s" (a flow phase), "duration_s", "temperature_c",
"stop_weight_g" / "stop_volume_ml" (only when that stop target is already in the phase's stop_when). Leave the list empty when
your advice is about grind, dose or ratio.

Answer with JSON only, exactly these keys:
{"headline": "one short sentence", "what_happened": "2-4 sentences", "taste_link": "1-3 sentences linking the curve to the
taste (or saying the taste is not recorded)", "options": [{"goal": "what the user may want, after 'If you want', e.g. more body", "advice": "what to do for it, short and concrete"}], "profile_changes":
[{"phase": 2, "field": "pressure_bar", "to": 7, "why": "one short sentence"}], "confidence": "low" | "medium" | "high",
"caveat": "one short sentence, or an empty string"}"""


# the profile's numbers the AI may propose to change: field -> (lowest, highest); the limits are this app's, not the model's
CHANGE_FIELDS = {'pressure_bar': (0, 12), 'flow_ml_s': (0, 10), 'duration_s': (1, 120), 'temperature_c': (80, 100),
                 'stop_weight_g': (1, 200), 'stop_volume_ml': (1, 200)}
MAX_PROFILE_CHANGES = 4
MAX_PHASE = 16  # profileOf (shot-explain.js) sends at most 16 phases


def parse_profile_changes(raw):
    """The proposed profile changes, checked: a known field, a 1-based phase number (a whole float is fine), a finite number
    clipped to the field's limits, a short plain reason; the first change of a phase and field only, at most four. Anything
    else is dropped, so a bad element never costs the whole explanation."""
    out, seen = [], set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        field, phase, to = item.get('field'), item.get('phase'), item.get('to')
        if field not in CHANGE_FIELDS or isinstance(phase, bool) or isinstance(to, bool):
            continue
        if isinstance(phase, float) and phase.is_integer():
            phase = int(phase)
        if not isinstance(phase, int) or not 1 <= phase <= MAX_PHASE:
            continue
        if not isinstance(to, (int, float)) or (phase, field) in seen:
            continue
        try:
            to = float(to)  # an integer too big for a float is not a usable number
        except OverflowError:
            continue
        if not math.isfinite(to):
            continue
        seen.add((phase, field))
        low, high = CHANGE_FIELDS[field]
        out.append({'phase': phase, 'field': field, 'to': round(min(max(float(to), low), high), 2), 'why': _clean(item.get('why'), 200)})
        if len(out) == MAX_PROFILE_CHANGES:
            break
    return out


def parse_answer(text):
    """Gemini's JSON answer, checked: the six keys, plain text of bounded length, at most three suggestions."""
    try:
        data = gemini_client.extract_json(text)  # the first JSON object, also in a fenced block or after some words
    except ValueError:
        raise ExplainError("Gemini's answer was not the expected JSON.") from None
    tries = data.get('try_next')
    tries = [_clean(t, 300) for t in (tries if isinstance(tries, list) else [tries] if tries else []) if _clean(t, 300)][:3]
    options = []
    for item in data.get('options') if isinstance(data.get('options'), list) else []:
        goal, advice = (_clean(item.get('goal'), 80), _clean(item.get('advice'), 400)) if isinstance(item, dict) else ('', '')
        if goal and advice:
            options.append({'goal': goal, 'advice': advice})
    options = options[:3]
    confidence = str(data.get('confidence') or '').strip().lower()
    out = {
        'headline': _clean(data.get('headline'), 200),
        'what_happened': _clean(data.get('what_happened'), 1200),
        'taste_link': _clean(data.get('taste_link'), 800),
        'options': options,
        'try_next': [] if options else tries,   # an answer written before the options (or one that gave none) keeps its plain list
        'confidence': confidence if confidence in ('low', 'medium', 'high') else 'medium',
        'caveat': _clean(data.get('caveat'), 400),
        'profile_changes': parse_profile_changes(data.get('profile_changes')),
    }
    if not out['headline'] and not out['what_happened']:
        raise ExplainError('Gemini gave an empty explanation.')
    return out


def ask_gemini(context):
    """Send one shot summary to Gemini and return the checked explanation and the model that wrote it."""
    if not gemini_client.available():
        raise ExplainError(status()['reason'], 503)
    body = json.dumps(context, ensure_ascii=False, separators=(',', ':'))
    if len(body.encode('utf-8')) > MAX_CONTEXT:
        raise ValueError(f'the shot summary is too large ({len(body.encode("utf-8")) // 1024} KB, at most {MAX_CONTEXT // 1024} KB)')
    # an answer that does not pass the check is asked of Groq (when it has a key)
    text, model = gemini_client.generate(SYSTEM_INSTRUCTION, body, max_output_tokens=2048, delays=RETRY_DELAYS_S,
                                         validate=parse_answer, temperature=0.2)
    return parse_answer(text), model


# --- kept per shot: data/explanations/<id>.json --------------------------------------------------------------------

def _path(dir_, sid):
    return Path(dir_) / f'{int(sid):06d}.json'


def _shown(rec):
    """A kept record as the pages and the bot get it: the AI's texts name the shots as shown. The file keeps the AI's own words,
    with the numbers it was sent, for the follow-up questions."""
    out = {**rec, 'explanation': shot_epoch.shown_text(rec.get('explanation'))}
    if isinstance(rec.get('followups'), list):
        out['followups'] = [{**f, 'answer': shot_epoch.shown_text(f.get('answer'))} if isinstance(f, dict) else f for f in rec['followups']]
    return out


def load(dir_, sid, shot_ts=''):
    """The explanation kept for this shot, with its shots named as shown."""
    rec = _read(dir_, sid, shot_ts)
    return None if rec is None else _shown(rec)


def _read(dir_, sid, shot_ts=''):
    """The explanation kept for this shot (None when there is none, or it was for an older shot with the same id)."""
    try:
        rec = json.loads(_path(dir_, sid).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if shot_ts and rec.get('shot_ts') and rec['shot_ts'] != shot_ts:
        return None  # a wiped machine history reuses ids
    return rec


def explain_shot(dir_, sid, shot_ts, context, context_key=''):
    """Ask Gemini about one shot and keep the answer with the key of the summary it was given (so the page can say
    when the notes changed since)."""
    if not isinstance(context, dict) or not context:
        raise ValueError('no shot summary to explain')
    sid = int(sid)
    explanation, model = ask_gemini(context)
    rec = {'shot_id': sid, 'shot_ts': str(shot_ts or '')[:40], 'context_key': str(context_key or '')[:80],
           'model': model, 'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'), 'explanation': explanation,
           # the profile it was asked about: its proposed changes are for that profile's phases only
           'profile_name': _clean((context.get('profile') or {}).get('name'), 120) if isinstance(context.get('profile'), dict) else ''}
    with _lock_for(sid):  # after a follow-up that was waiting: the new explanation (without its conversation) is written last
        write_json(_path(dir_, sid), rec)
    return _shown(rec)


# --- follow-up questions about an explained shot (kept in the same file, `followups`) ------------------------------

FOLLOWUP_INSTRUCTION = """You are an experienced espresso barista and coach. You already explained one espresso shot pulled
on a GaggiMate (a controlled espresso machine); now the user asks a follow-up question about that same shot. You get JSON:
"shot" (the same summary as before: the shot, its phases' figures, a thinned curve, the app's diagnosis, the rating and
notes, the coffee, the profile and the gear in use), "explanation" (your earlier explanation), "conversation" (the
questions and answers so far, oldest first) and "question" (the new one).
Answer the new question about this one shot, building on the explanation and the conversation. Reason from the measured
figures (pressure, flow, time, weight, temperature) and the user's notes; never invent figures that are not in the
summary, and say so when the summary cannot answer it. At most about 150 words, plain text, no markdown. Answer in the
language of the question.
Reply only with JSON: {"answer": "..."}"""


def parse_followup(text):
    """The AI's follow-up answer, checked: {"answer": "..."}, plain text of at most 1500 characters."""
    try:
        data = gemini_client.extract_json(text)
    except ValueError:
        raise ExplainError("The AI's answer was not the expected JSON.") from None
    answer = _clean(data.get('answer'), 1500)
    if not answer:
        raise ExplainError('The AI gave an empty answer.')
    return answer


def ask_followup(dir_, sid, shot_ts, context, question):
    """Ask the AI one follow-up question about an explained shot and keep the pair with the explanation; the whole record
    is returned. Refused (nothing sent): a bad question or summary, no explanation kept, FOLLOWUP_MAX questions asked."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError('no question to ask')
    question = ' '.join(question.split())
    if len(question) > MAX_QUESTION:
        raise ValueError(f'the question is too long (at most {MAX_QUESTION} characters)')
    if not isinstance(context, dict) or not context:
        raise ValueError('no shot summary to ask about')
    sid = int(sid)
    with _lock_for(sid):  # held across the AI call: two tabs on this shot are answered one after the other, both pairs kept
        rec = _read(dir_, sid, shot_ts)
        if rec is None:
            raise NotFound('no explanation kept for this shot: Explain this shot first')
        followups = [f for f in rec['followups'] if isinstance(f, dict)] if isinstance(rec.get('followups'), list) else []
        if len(followups) >= FOLLOWUP_MAX:
            raise ValueError(f'{FOLLOWUP_MAX} questions asked: Ask again starts a fresh explanation')
        body = json.dumps({'shot': context, 'explanation': rec.get('explanation') or {},
                           'conversation': [{'question': f.get('question', ''), 'answer': f.get('answer', '')} for f in followups],
                           'question': question}, ensure_ascii=False, separators=(',', ':'))
        if len(body.encode('utf-8')) > MAX_CONTEXT:
            raise ValueError(f'the shot summary and the conversation are too large (at most {MAX_CONTEXT // 1024} KB)')
        if not gemini_client.available():
            raise ExplainError(status()['reason'], 503)
        text, model = gemini_client.generate(FOLLOWUP_INSTRUCTION, body, max_output_tokens=1024, delays=RETRY_DELAYS_S,
                                             validate=parse_followup, temperature=0.2)
        followups.append({'question': question, 'answer': parse_followup(text), 'model': model,
                          'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')})
        if not _path(dir_, sid).exists():  # the shot was removed from BenchMate while the AI answered (shot_remove deletes the file)
            raise NotFound('the shot was removed while the AI answered: nothing was kept')
        rec['followups'] = followups
        write_json(_path(dir_, sid), rec)
        return _shown(rec)
