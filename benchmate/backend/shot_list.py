"""The shot list's rows (cached by file mtime/size, also on disk) and Shots -> Insights: rows with the note and the technical score kept per score key."""
from __future__ import annotations

import hashlib
import json
import math
import threading
from pathlib import Path

import shot_notes
from common import log_failure
import profile_versions
from profile_cache import is_backflush_profile, list_machine_profiles, match_shot_profile
from common import write_json


_SHOT_ROWS = {}  # file path -> ((mtime_ns, size), list row): the shot list re-reads only changed files
_SHOT_ROWS_FILE = '.shot-list-cache.json'  # the same rows on disk, so a restarted server need not parse every shot


def _load_shot_rows_cache(shots_dir):
    try:
        data = json.loads((shots_dir / _SHOT_ROWS_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return
    for name, entry in (data if isinstance(data, dict) else {}).items():
        if not isinstance(entry, list) or len(entry) < 2:
            continue
        key, row, fields = entry[0], entry[1], (entry[2] if len(entry) > 2 else None)
        path = str(shots_dir / Path(name).name)
        if path not in _SHOT_ROWS and isinstance(row, dict) and isinstance(key, list) and len(key) == 2:
            _SHOT_ROWS[path] = (tuple(key), row, fields if isinstance(fields, dict) else {'rating': row.get('rating')})


def _save_shot_rows_cache(shots_dir, files):
    data = {f.name: [list(_SHOT_ROWS[str(f)][0]), *_SHOT_ROWS[str(f)][1:]] for f in files if str(f) in _SHOT_ROWS}
    try:
        write_json(shots_dir / _SHOT_ROWS_FILE, data, indent=None)
    except OSError:
        pass  # only a speed-up


CURVE_POINTS = 32


def _curve(samples):
    """The shot's shape for the lists: pressure (bar) and yield (g) at up to CURVE_POINTS even steps, or None. The weight is the
    scale's when it read anything, else the machine's estimate (as viewer/chart.js)."""
    rows = [s for s in samples if isinstance(s, dict)] if isinstance(samples, list) else []
    if len(rows) < 2:
        return None

    def num(v):
        return round(max(0.0, float(v)), 1) if isinstance(v, (int, float)) and math.isfinite(v) else 0.0
    weight = 'scale_weight_g' if any(num(s.get('scale_weight_g')) > 0 for s in rows) else 'estimated_weight_g'
    n = min(CURVE_POINTS, len(rows))
    picked = [rows[round(i * (len(rows) - 1) / (n - 1))] for i in range(n)]
    return {'p': [num(s.get('pressure_bar')) for s in picked], 'w': [num(s.get(weight)) for s in picked]}


def shot_list_rows(shots_dir, notes_dir):
    """One small row per cached shot for the shot lists (no samples); parsed files are cached by mtime/size,
    in memory and in data/shots/.shot-list-cache.json."""
    if not _SHOT_ROWS:
        _load_shot_rows_cache(shots_dir)
    files = sorted(shots_dir.glob('shot-*.json'))
    parsed_any = False
    rows = []
    for f in files:
        try:
            st = f.stat()
            key = (st.st_mtime_ns, st.st_size)
            cached = _SHOT_ROWS.get(str(f))
            if cached and cached[0] == key and 'by_weight' in cached[1]:   # a cache written before 1.6.22 does not have it: read once more
                row = dict(cached[1])
            else:
                d = json.loads(f.read_text(encoding='utf-8'))
                s = d.get('shot', {})
                notes = d.get('notes') if isinstance(d.get('notes'), dict) else {}
                machine_rating = notes.get('rating') or (d.get('index_entry') or {}).get('rating') or 0
                row = {'file': f.name, 'id': s.get('id'), 'profile_id': s.get('profile_id'), 'profile_name': s.get('profile_name'),
                       'timestamp_iso_utc': s.get('timestamp_iso_utc'), 'duration_s': s.get('duration_s'),
                       'final_weight_g': s.get('final_weight_g'), 'rating': int(machine_rating or 0),
                       'deleted': bool((d.get('index_entry') or {}).get('deleted')), 'curve': _curve(d.get('samples')),
                       'by_weight': s.get('final_exit_reason_name') == 'target_volumetric'}
                _SHOT_ROWS[str(f)] = (key, dict(row), shot_notes.machine_fields(notes))
                parsed_any = True
        except Exception as e:
            log_failure('shot-list', e)   # a shot file that cannot be read is left out of the list: say so once
            continue
        # the app's own saved rating and coffee win (same rule as shot_notes.overlay)
        try:
            local = shot_notes.load_local(notes_dir, row['id']) if row.get('id') is not None else None
        except shot_notes.NotesError:
            local = None
        if local and not (not local.get('shot_ts') or not row.get('timestamp_iso_utc') or local['shot_ts'] == row['timestamp_iso_utc']):
            local = None  # saved for an older shot with the same id
        cached = _SHOT_ROWS.get(str(f))
        machine = cached[2] if cached and len(cached) > 2 else {'rating': row['rating']}
        if local:
            row['rating'] = shot_notes.effective_rating(local, machine)
        row['coffee'] = shot_notes.effective_field(local, machine, 'beanType') or None
        # the table of the Shots pages (2026-11-27): dose, grind, balance and taste by the same rule as the coffee
        dose = shot_notes.effective_field(local, machine, 'doseIn')
        try:
            row['dose_g'] = float(dose) if dose else None
        except ValueError:
            row['dose_g'] = None
        if row['dose_g'] is not None and not math.isfinite(row['dose_g']):
            row['dose_g'] = None  # 'nan' / 'inf' would make the JSON invalid
        row['grind'] = shot_notes.effective_field(local, machine, 'grindSetting') or None
        row['balance'] = shot_notes.effective_field(local, machine, 'balanceTaste') or None
        row['taste'] = shot_notes.effective_field(local, machine, 'notes') or None
        rows.append(row)
    if parsed_any:
        _save_shot_rows_cache(shots_dir, files)
    # by start time, not by number: after a reset of the machine the numbers start again (the last row is the newest shot)
    rows.sort(key=lambda x: (x.get('timestamp_iso_utc') or '', x.get('id') or -1))
    return rows


# --- Shots -> Insights --------------------------------------------------------------------------
# The rows of shot-insights.html: the list rows plus the shot's note (the app's saved rating over the
# machine's) and its technical score. That score is the diagnosis' (diagnostic-engine.js, run in the
# browser); the page posts it back once per shot, kept in data/shots/.insights-scores.json under a key
# of the shot file, the matched profile's content and the engine files, so a change to any of them
# scores the shot again. Nothing here reaches the machine.

INSIGHTS_SCORES_FILE = '.insights-scores.json'
INSIGHTS_ENGINE_FILES = ('diagnostic-engine.js', 'execution-score.js', 'shot-parser.js', 'profile-analyzer.js')
INSIGHTS_NOTE_FIELDS = ('beanType', 'bean_id', 'doseIn', 'doseOut', 'ratio', 'grindSetting', 'balanceTaste', 'notes', 'basket', 'puckScreen', 'grindRpm')
_DIGESTS = {}  # path -> ((mtime_ns, size), sha1 hex)
_INSIGHTS_LOCK = threading.Lock()


def _file_digest(path):
    try:
        st = path.stat()
    except OSError:
        return ''
    key = (st.st_mtime_ns, st.st_size)
    cached = _DIGESTS.get(str(path))
    if cached and cached[0] == key:
        return cached[1]
    try:
        digest = hashlib.sha1(path.read_bytes()).hexdigest()[:12]
    except OSError:
        return ''
    _DIGESTS[str(path)] = (key, digest)
    return digest


def _insights_engine_key():
    root = Path(__file__).resolve().parents[1] / 'web'
    return hashlib.sha1(''.join(_file_digest(root / n) for n in INSIGHTS_ENGINE_FILES).encode()).hexdigest()[:12]


def _load_insights_scores(shots_dir):
    try:
        data = json.loads((shots_dir / INSIGHTS_SCORES_FILE).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def shot_score_rows(shots_dir, notes_dir, profiles_dir):
    """shot_list_rows plus each shot's technical score: `profile_file` (the matched cached profile), `tech_score`
    (None: not worked out yet, or too short to evaluate; see `scored`) and `score_key`. GET /api/shots (Viewer)."""
    profiles = list_machine_profiles(profiles_dir)
    engine = _insights_engine_key()
    scores = _load_insights_scores(shots_dir)
    rows = shot_list_rows(shots_dir, notes_dir)
    gone = profile_versions.deleted_indexes(profiles_dir)   # once for the list: for every shot it was a walk over all the profile folders
    for row in rows:
        profile = match_shot_profile(profiles_dir, profiles, row.get('profile_id'), row.get('profile_name'),
                                     profile_versions.shot_end_iso(row.get('timestamp_iso_utc'), row.get('duration_s')), gone)
        cached = _SHOT_ROWS.get(str(shots_dir / row['file']))
        shot_key = f"{cached[0][0]}-{cached[0][1]}" if cached else ''
        row['profile_file'] = profile['file'] if profile else None
        row['profile_ref'] = {k: profile.get(k) for k in ('file', 'version', 'current', 'deleted')} if profile else None
        content = profile['version'][:12] if profile and profile.get('version') else (_file_digest(profiles_dir / profile['file']) if profile else 'none')
        row['score_key'] = f"{shot_key}:{content}:{engine}"
        saved = scores.get(row['file'])
        row['scored'] = isinstance(saved, dict) and saved.get('key') == row['score_key']
        row['tech_score'] = saved.get('score') if row['scored'] else None
        row['_backflush'] = is_backflush_profile(profile) or is_backflush_profile({'id': row.get('profile_id'), 'label': row.get('profile_name')})
    return rows


def shot_profile_ref(profiles_dir, shot_json):
    """{file, version, current, deleted} of the profile a parsed shot (the shot file's JSON) was pulled with, or None."""
    s = shot_json.get('shot') if isinstance(shot_json, dict) else None
    s = s if isinstance(s, dict) else {}
    match = match_shot_profile(profiles_dir, list_machine_profiles(profiles_dir), s.get('profile_id'), s.get('profile_name'),
                               profile_versions.shot_end_iso(s.get('timestamp_iso_utc'), s.get('duration_s')))
    return {k: match.get(k) for k in ('file', 'version', 'current', 'deleted')} if match else None


def _target_weight(profile):
    """The weight (g) a profile stops at, as profile-analyzer.js' getFinalVolumetricTarget: the largest weight stop, a ratio stop times the profile's dose; else None."""
    def num(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else 0.0
    values = []
    for phase in (profile.get('phases') if isinstance(profile, dict) else None) or []:
        for t in (phase.get('targets') if isinstance(phase, dict) else None) or []:
            if isinstance(t, dict) and t.get('type') in ('volumetric', 'ratio'):
                values.append(num(t.get('value')) * (num(profile.get('dose')) if t['type'] == 'ratio' else 1))
    return round(max(values), 1) if values and max(values) > 0 else None


def insights_rows(shots_dir, notes_dir, profiles_dir, tests=()):
    """{'shots': rows oldest first, 'engine': key}: shot_score_rows without backflush runs (no coffee), the shots
    marked as a test (`tests`: their file names, shot_favorites' 'tests' list) and shots deleted on the machine,
    each with its `notes` (INSIGHTS_NOTE_FIELDS: the app's saved rating over the machine's note) and `target_g`: the
    weight its profile (the version it was pulled with) asks for, None unless the shot stopped by weight."""
    tests = set(tests)
    out, targets = [], {}
    for row in shot_score_rows(shots_dir, notes_dir, profiles_dir):
        if row.pop('_backflush') or row.get('deleted') or row['file'] in tests:
            continue
        cached = _SHOT_ROWS.get(str(shots_dir / row['file']))
        machine = dict(cached[2]) if cached and len(cached) > 2 and isinstance(cached[2], dict) else {}
        parsed = shot_notes.overlay({'shot': {'id': row.get('id'), 'timestamp_iso_utc': row.get('timestamp_iso_utc')},
                                     'notes': machine}, notes_dir)
        notes = parsed.get('notes') or {}
        file = row.get('profile_file') if row.get('by_weight') else None
        if file and file not in targets:
            try:
                targets[file] = _target_weight(json.loads((profiles_dir / file).read_text(encoding='utf-8')))
            except (OSError, ValueError):
                targets[file] = None
        row['target_g'] = targets.get(file)
        row['notes'] = {k: notes.get(k) for k in INSIGHTS_NOTE_FIELDS if notes.get(k) not in (None, '')}
        out.append(row)
    out.sort(key=lambda r: (r.get('timestamp_iso_utc') or '', r.get('id') or -1))
    return {'shots': out, 'engine': _insights_engine_key()}


def save_insights_scores(shots_dir, notes_dir, profiles_dir, items):
    """Technical scores worked out by a page (Insights, Viewer): [{file, key, score}] (score None = too short to
    evaluate). Kept only when the key is still the shot's current one. Returns {'saved': n, 'stale': n}."""
    if not isinstance(items, list) or len(items) > 200:
        raise ValueError('scores must be a list of at most 200 items')
    current = {r['file']: r['score_key'] for r in shot_score_rows(shots_dir, notes_dir, profiles_dir)}
    saved = stale = 0
    with _INSIGHTS_LOCK:
        scores = _load_insights_scores(shots_dir)
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('each score must be an object')
            file, key, score = item.get('file'), item.get('key'), item.get('score')
            if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100):
                raise ValueError('score must be 0-100 or null')
            if not isinstance(file, str) or current.get(file) != key:
                stale += 1
                continue
            scores[file] = {'key': key, 'score': None if score is None else round(float(score))}
            saved += 1
        scores = {f: v for f, v in scores.items() if f in current}  # shots gone from the list
        write_json(shots_dir / INSIGHTS_SCORES_FILE, scores, indent=None)
    return {'saved': saved, 'stale': stale}
