"""Shot ratings for GaggiMate Diagnostics: local notes, coffee-library usage, machine notes.

- The rating form on the Diagnose page is stored per shot in `data/notes/<id>.json`
  (the app's own copy) and laid over the shot's machine notes whenever a shot is served.
- The ground coffee of a rated shot is taken from the chosen bean's bags in the coffee
  library. Every usage row carries the shot id, so saving the same shot again (other
  dose, other bean) first gives the earlier amount back: one shot is counted once.
- Writing to the GaggiMate is a separate, explicit step (see server.write_shot_notes_to_machine).
- Each saved rating remembers what the machine's note held at that moment (`machine_base`). A field
  the machine changed since (the machine's web UI) is shown from the
  machine and reported in `local_notes.changed_on_machine`; the others show the app's values.

Field names follow the firmware's shot notes (`req:history:notes:save`, web UI ShotNotesCard):
rating (0-5 int), beanType, doseIn, doseOut, ratio, grindSetting, balanceTaste, notes.
grindRpm (the grinder's speed, whole rpm), basket and puckScreen (the names of the basket and the puck screen the shot was pulled with, from Inventory -> Gear)
are BenchMate's own additions: the firmware keeps unknown note fields.
"""
import json
import re
from datetime import UTC, datetime

import threading

import bean_import
from common import write_json
import equipment_store

# Firmware note fields this app edits; everything else in a machine note is left alone.
MACHINE_FIELDS = ('rating', 'beanType', 'doseIn', 'doseOut', 'ratio', 'grindSetting', 'grindRpm', 'basket', 'puckScreen', 'balanceTaste', 'notes')
BALANCE_VALUES = ('balanced', 'sour', 'bitter', 'sweet', 'thin', 'dry')
_NUM_RE = re.compile(r'^\d{1,3}(?:\.\d{1,2})?$')


class NotesError(ValueError):
    pass


def _now_iso():
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def shot_id(value):
    try:
        sid = int(str(value).strip())
    except (TypeError, ValueError):
        raise NotesError('invalid shot id') from None
    if not 0 <= sid < 1_000_000:
        raise NotesError('invalid shot id')
    return sid


def _grams(value, field):
    if value in (None, ''):
        return ''
    text = str(value).strip().replace(',', '.')
    if not _NUM_RE.match(text):
        raise NotesError(f'{field} must be a number of grams')
    grams = float(text)
    if not 0 < grams <= 200:
        raise NotesError(f'{field} must be between 0 and 200 g')
    return f'{grams:g}'


def _rpm(value):
    if value in (None, ''):
        return ''
    text = str(value).strip().replace(',', '.')
    if text.lower().endswith('rpm'):
        text = text[:-3].strip()
    if not re.match(r'^\d{1,5}(?:\.0+)?$', text):
        raise NotesError('grinder rpm must be a whole number')
    rpm = int(float(text))
    if not 0 < rpm <= 20000:
        raise NotesError('grinder rpm must be between 1 and 20000')
    return str(rpm)


def sanitise(data):
    """The rating form -> a clean notes dict (firmware field names + bean_id)."""
    if not isinstance(data, dict):
        raise NotesError('notes are required')
    rating = data.get('rating')
    try:
        rating = int(rating or 0)
    except (TypeError, ValueError):
        raise NotesError('rating must be 0-5') from None
    if not 0 <= rating <= 5:
        raise NotesError('rating must be 0-5')
    balance = str(data.get('balanceTaste') or '').strip().lower()
    if balance and balance not in BALANCE_VALUES:
        raise NotesError('unknown taste balance')
    notes = {
        'rating': rating,
        'balanceTaste': balance,
        'doseIn': _grams(data.get('doseIn'), 'dose in'),
        'doseOut': _grams(data.get('doseOut'), 'yield'),
        'grindSetting': str(data.get('grindSetting') or '').strip()[:40],
        'grindRpm': _rpm(data.get('grindRpm')),
        'basket': str(data.get('basket') or '').strip()[:40],
        'puckScreen': str(data.get('puckScreen') or '').strip()[:40],
        'beanType': str(data.get('beanType') or '').strip()[:120],
        'notes': str(data.get('notes') or '').strip()[:1000],
        'bean_id': str(data.get('bean_id') or '').strip()[:80],
    }
    if notes['doseIn'] and notes['doseOut']:
        notes['ratio'] = f"{float(notes['doseOut']) / float(notes['doseIn']):.2f}"
    else:
        notes['ratio'] = ''
    return notes


def merge_form(current, form):
    """Batch rating: the fields filled in on the form replace a shot's current values, the others
    stay. A current value this app can't accept (another app's "18.333", an unknown balance) is left
    out of the app's copy; the machine keeps it, since only filled-in fields are written there."""
    form = sanitise(form)
    current = current if isinstance(current, dict) else {}
    merged = {}
    for key in ('rating', 'balanceTaste', 'doseIn', 'doseOut', 'grindSetting', 'grindRpm', 'basket', 'puckScreen', 'beanType', 'notes', 'bean_id'):
        value = current.get(key)
        if value in (None, ''):
            continue
        try:
            merged[key] = sanitise({key: value})[key]
        except NotesError:
            continue
    for key, value in form.items():
        if key == 'ratio' or value in (None, '', 0):
            continue
        merged[key] = value
    if form.get('bean_id') or form.get('beanType'):
        merged['bean_id'] = form.get('bean_id', '')  # another coffee: the old library link no longer applies
    return sanitise(merged)


def with_default_gear(form, data_dir, notes_dir, sid):
    """A shot rated for the first time by a client that did not say which gear it used (the Telegram bot, an API call) gets the basket and the puck screen
    in use now. The rating editor always sends both, so its choice, even an empty one, stands; a shot that already has a saved note is left as it is."""
    if not isinstance(form, dict) or 'basket' in form or 'puckScreen' in form or data_dir is None:
        return form
    try:
        if load_local(notes_dir, sid) is not None:
            return form
    except NotesError:
        return form
    return {**form, **equipment_store.active_names(data_dir)}


def _path(notes_dir, sid):
    return notes_dir / f'{shot_id(sid):06d}.json'


def load_local(notes_dir, sid):
    path = _path(notes_dir, sid)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _norm(key, value):
    if value in (None, ''):
        return ''
    if key == 'rating':
        try:
            return str(int(float(value)))
        except (TypeError, ValueError):
            return ''
    return str(value).strip()


def machine_fields(notes):
    """The firmware note fields this app edits, normalised for comparison."""
    notes = notes if isinstance(notes, dict) else {}
    return {k: _norm(k, notes.get(k)) for k in MACHINE_FIELDS}


def changed_on_machine(local, machine_notes):
    """Fields the machine's note changed since the app saved its rating (empty if unknown)."""
    base = (local or {}).get('machine_base')
    if not isinstance(base, dict):
        return set()
    now = machine_fields(machine_notes)
    # changed since the save, and not simply to the value the app saved
    return {k for k in MACHINE_FIELDS if now[k] != base.get(k, '') and now[k] != _norm(k, local.get(k))}


def effective_rating(local, machine_notes):
    """The rating to show in lists: the app's, unless the machine's changed after it was saved."""
    machine = int(_norm('rating', (machine_notes or {}).get('rating')) or 0) if isinstance(machine_notes, dict) else 0
    if local and local.get('rating') and 'rating' not in changed_on_machine(local, machine_notes):
        return int(local['rating'])
    return machine


def effective_field(local, machine_notes, key):
    """A note field to show in lists (e.g. the coffee): the app's, unless the machine's changed after it was saved."""
    machine = machine_fields(machine_notes)[key] if isinstance(machine_notes, dict) else ''
    if local and local.get(key) and key not in changed_on_machine(local, machine_notes):
        return _norm(key, local[key])
    return machine


_NOTES_LOCK = threading.Lock()


def save_local(notes_dir, sid, notes, shot_ts='', machine=None):
    """`machine`: the machine's note right now (None when it could not be read)."""
    notes_dir.mkdir(parents=True, exist_ok=True)
    record = {**notes, 'shot_id': shot_id(sid), 'shot_ts': str(shot_ts or '')[:40], 'saved_at': _now_iso(),
              'machine_base': machine_fields(machine) if machine is not None else None}
    with _NOTES_LOCK:
        write_json(_path(notes_dir, sid), record)
    return record


def overlay(parsed, notes_dir, detect_changes=True):
    """Lay the app's saved rating over a served shot's machine notes (in place).
    `detect_changes=False`: the notes may be older than the save (the machine could not be read), so
    the app's values stand and nothing is reported as changed on the machine."""
    shot = parsed.get('shot') or {}
    sid = shot.get('id')
    if sid is None:
        return parsed
    try:
        local = load_local(notes_dir, sid)
    except NotesError:
        return parsed
    # a wiped machine history reuses ids: only a note saved for this very shot applies
    if not local or (local.get('shot_ts') and shot.get('timestamp_iso_utc') and local['shot_ts'] != shot['timestamp_iso_utc']):
        return parsed
    machine = parsed.get('notes') if isinstance(parsed.get('notes'), dict) else {}
    changed = changed_on_machine(local, machine) if detect_changes else set()
    merged = {k: v for k, v in machine.items() if not str(k).startswith('_')}
    for key in (*MACHINE_FIELDS, 'bean_id'):
        if key in changed or (key == 'bean_id' and 'beanType' in changed):
            continue  # the machine's newer value stands
        if local.get(key) not in (None, ''):
            merged[key] = local[key]
    parsed['notes'] = merged
    parsed['local_notes'] = {'saved_at': local.get('saved_at'), 'machine_written_at': local.get('machine_written_at'),
                             'changed_on_machine': sorted(changed)}
    return parsed


def mark_written(notes_dir, sid, written=None):
    """After a write to the machine: what was written is the machine's note now."""
    with _NOTES_LOCK:   # read and write as one step: a save made meanwhile (the bot, the Viewer) must not be overwritten by this older copy
        local = load_local(notes_dir, sid)
        if local is not None:
            local['machine_written_at'] = _now_iso()
            if written is not None:
                local['machine_base'] = machine_fields(written)
            write_json(_path(notes_dir, sid), local)
    return local


# ---------------------------------------------------------------- coffee library usage

def _used(bag):
    return max(0.0, sum(float(u.get('g') or 0) for u in bag.get('usage') or []))


def _left(bag):
    if bag.get('status') == 'empty':
        return 0.0
    return max(0.0, float(bag.get('weight_g') or 0) - _used(bag))


def _stock(bean):
    return round(sum(_left(b) for b in bean.get('bags') or [] if b.get('status') != 'empty'), 1)


def _give_back(beans_dir, sid):
    """Remove this shot's earlier usage rows from every bean; returns the grams given back."""
    returned = 0.0
    for bean in bean_import.list_beans(beans_dir):
        changed = False
        for bag in bean.get('bags') or []:
            keep = [u for u in bag.get('usage') or [] if u.get('shot') != sid]
            if len(keep) != len(bag.get('usage') or []):
                returned += sum(float(u.get('g') or 0) for u in bag['usage'] if u.get('shot') == sid)
                bag['usage'] = keep
                changed = True
                if bag.get('status') == 'empty' and float(bag.get('weight_g') or 0) - _used(bag) > 0.05:
                    bag['status'] = 'open'
        if changed:
            bean_import.save_bean(beans_dir, bean)
    return round(returned, 1)


def record_usage(beans_dir, sid, bean_id, dose_g):
    with bean_import.BEANS_LOCK:   # the give-back and the new take are one step: a Beans save or another shot must not slip between them
        return _record_usage(beans_dir, sid, bean_id, dose_g)


def _record_usage(beans_dir, sid, bean_id, dose_g):
    """Take one shot's dose from a bean's bags (open bag first), replacing any earlier
    usage of the same shot. Without a bean or dose only the earlier usage is given back."""
    sid = shot_id(sid)
    dose = float(dose_g or 0)
    take = bool(bean_id) and dose > 0
    if take:
        try:   # before the give-back: a coffee deleted meanwhile is refused with nothing written
            bean_import.load_bean(beans_dir, bean_id)
        except (ValueError, FileNotFoundError):
            raise NotesError('the chosen coffee is not in the library any more') from None
    returned = _give_back(beans_dir, sid)
    result = {'returned_g': returned, 'taken_g': 0.0, 'shortfall_g': 0.0, 'bean_id': '', 'bean_name': '', 'left_g': None}
    if not take:
        return result
    bean = bean_import.load_bean(beans_dir, bean_id)   # again: the give-back may have changed this very coffee
    result.update(bean_id=bean['id'], bean_name=bean.get('name', ''))
    need = dose
    stamp = _now_iso()
    bags = [b for b in bean.get('bags') or [] if b.get('status') != 'empty']
    bags.sort(key=lambda b: b.get('status') != 'open')  # the open bag first, then the waiting ones in order
    for bag in bags:
        if need <= 0.05:
            break
        if bag.get('status') == 'unopened':
            bag['status'] = 'open'
            bag['opened_at'] = bag.get('opened_at') or stamp[:10]
        take = min(need, _left(bag))
        if take > 0:
            bag.setdefault('usage', []).append({'at': stamp[:19] + 'Z', 'g': round(take, 1), 'shot': sid})
            need -= take
        if _left(bag) <= 0.05:
            bag['status'] = 'empty'
    result['taken_g'] = round(dose - max(need, 0), 1)
    result['shortfall_g'] = round(max(need, 0), 1) if bean.get('bags') else 0.0
    if bean.get('bags'):
        bean = bean_import.save_bean(beans_dir, bean)
    result['left_g'] = _stock(bean) if bean.get('bags') else None
    return result


def machine_payload(sid, existing, notes):
    """Merge the form into the machine's current note: only fields filled in here replace
    what is there, everything else (fields this app doesn't know) is kept."""
    merged = {k: v for k, v in (existing or {}).items() if isinstance(k, str) and not k.startswith('_')}
    for key in MACHINE_FIELDS:
        value = notes.get(key)
        if key == 'rating':
            if value:
                merged['rating'] = int(value)
            continue
        if value not in (None, ''):
            merged[key] = str(value)
    merged['id'] = str(shot_id(sid))
    merged['rating'] = int(merged.get('rating') or 0)
    return merged
