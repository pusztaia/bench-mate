"""Shot notes and ratings: reading the machine's note files (HTTP, websocket fallback), the synced copy in data/shots, saving a rating here and the confirmed merged write to the machine."""
from __future__ import annotations

import contextlib
import json
import time
from urllib.parse import urljoin

import netio
import shot_epoch
import shot_notes
from common import _atomic_write, base_url, write_json
from machine_ws import _ws_request
from shot_log import parse_index


class NotOnMachine(ValueError):
    """The shot is from an older numbering of the machine (shot_epoch.py): its number means another shot on the machine now, so nothing is read, written or deleted there."""


def machine_shot_id(sid):
    """The machine's number of a shot (BenchMate keeps its own, shot_epoch.py); NotOnMachine for a shot of an older numbering, and for every shot while the numbers clash."""
    if shot_epoch.clash():
        raise NotOnMachine("The machine's shot numbering restarted, so a number on it may be another shot: start a new numbering first (Diagnose -> Update and backup -> Shot numbering).")
    mid = shot_epoch.to_machine(sid)
    if mid is None:
        raise NotOnMachine("This shot is from before the machine's shot numbering restarted: it is not on the machine, so there is nothing to read or write there.")
    return mid


def check_same_shot(host, sid, shots_dir):
    """Before a write or a delete on the machine: its index is asked whether the number still means the shot held here. NotOnMachine when the machine's
    counter has not reached it, or the number has another start time (it restarted and no sync has seen it yet). An unreadable index raises: nothing is written."""
    mid = machine_shot_id(sid)
    header, entries = parse_index(netio.http_get(urljoin(base_url(host), 'api/history/index.bin'), timeout=15, retries=2))
    held = ((_shot_file_json(shots_dir, sid) or {}).get('index_entry') or {}).get('timestamp')
    entry = next((e for e in entries if e.id == mid), None)
    if header['next_id'] <= mid or (held and entry and entry.timestamp and entry.timestamp != held):
        raise NotOnMachine(f"Shot #{mid} on the machine is another shot than this one (its numbering restarted), so nothing was changed there.")


def _note_files(sid):
    """The machine's note file names for a shot, the one that counts first. Notes saved with the
    unpadded id ("259", what this app and the web UI send) live in /h/259.json; MATEbot (retired) also
    saved with the padded id for older builds, which left a /h/000259.json that is not updated by the
    others. The web UI shows the unpadded one, and firmware 1.9.0 moves it over the padded one
    (ShotHistoryPlugin::resolveNotesPath), so it wins; the padded one is only a fallback."""
    mid = machine_shot_id(sid)
    return (f'{mid}.json', f'{mid:06d}.json')


def _is_note_body(raw):
    """A note file's body: JSON. The firmware has no 404 for a note it cannot serve: /api/history/ is a static
    folder, and a file it does not find (or cannot open) falls through to the web UI's index.html, sent with 200
    (WebUIPlugin::serveWebAsset)."""
    return raw is not None and raw.lstrip()[:1] == b'{'


def fetch_notes_raw(base, sid):
    try:
        names = _note_files(sid)
    except NotOnMachine:
        return None
    for name in names:
        raw = netio.http_get(urljoin(base, 'api/history/' + name), allow_404=True)
        if _is_note_body(raw):
            return raw
    return None


_NOTES_CACHE = {}               # (host, sid) -> (monotonic time, the machine's note or {})
_NOTES_OFFLINE = {'until': 0.0}  # after a failed read, don't wait on an unreachable machine again for a while


def fresh_machine_notes(host, sid, max_age=5.0, expect_note=False):
    """The shot's note as the machine has it now, over HTTP (no websocket slot): {} when it has
    none, None when the machine can't be reached (then callers fall back to the synced copy).
    `expect_note`: the shot is known to have a note (`_holds_note`). Then finding none means the note
    could not be read — another device at the address, a file the machine could not open — not that it
    is gone: None, so a missing note never empties the synced copy or hides the rating saved here."""
    key, now = (str(host), int(sid)), time.monotonic()
    hit = _NOTES_CACHE.get(key)
    if hit and now - hit[0] < max_age:
        return None if expect_note and not hit[1] else hit[1]
    if now < _NOTES_OFFLINE['until']:
        return None
    base = base_url(host)
    try:
        names = _note_files(sid)
    except NotOnMachine:
        return None   # a shot of an older numbering is not on the machine: the synced copy is its note
    try:
        raw = None
        for name in names:
            raw = netio.http_get(urljoin(base, 'api/history/' + name), timeout=2, retries=1, allow_404=True)
            if _is_note_body(raw):
                break
            raw = None  # missing, or the web UI's page served instead
        notes = json.loads(raw.decode('utf-8')) if raw else {}
        notes = notes if isinstance(notes, dict) else {}
    except Exception:
        _NOTES_OFFLINE['until'] = now + 30
        return None
    _NOTES_CACHE[key] = (now, notes)
    return None if expect_note and not notes else notes


def read_machine_note(host, sid, shots_dir=None):
    """A shot's note as the machine has it right now (GET /api/machine/notes/<id>).

    HTTP first (/api/history/<id>.json: no websocket slot); if the machine doesn't answer that, or has
    no note there for a shot known to have one, the shared websocket (`req:history:notes:get`).
    Raises RuntimeError when neither works.
    """
    sid = shot_notes.shot_id(sid)
    mid = machine_shot_id(sid)   # NotOnMachine for a shot of an older numbering
    _NOTES_OFFLINE['until'] = 0.0  # an explicit read: don't skip the machine because of an earlier failure
    notes = fresh_machine_notes(host, sid, max_age=0, expect_note=_holds_note(_shot_file_json(shots_dir, sid)))
    source = 'http'
    if notes is None:
        try:
            msg = _ws_request(host, {'tp': 'req:history:notes:get', 'id': str(mid)}, 'res:history:notes:get', timeout=6)
        except Exception as e:
            raise RuntimeError(f'GaggiMate unreachable: {e}') from None
        notes = msg.get('notes')
        if isinstance(notes, str):
            try:
                notes = json.loads(notes) if notes.strip() else {}
            except ValueError:
                notes = {}
        notes = notes if isinstance(notes, dict) else {}
        source = 'websocket'
        _NOTES_CACHE[(str(host), sid)] = (time.monotonic(), notes)
    return {'shot_id': sid, 'notes': notes, 'source': source, 'host': base_url(host).rstrip('/')}


def _shot_file_json(shots_dir, sid):
    if shots_dir is None:
        return None
    try:
        return json.loads((shots_dir / f'shot-{int(sid):06d}.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _shot_file_notes(shots_dir, sid):
    d = _shot_file_json(shots_dir, sid)
    if d is None:
        return None
    return d.get('notes') if isinstance(d.get('notes'), dict) else {}


def _holds_note(parsed):
    """Whether a shot held here is known to have a note on the machine: its index row says so (has_notes),
    or its copy holds one. The firmware removes a note only with its shot, so such a note that cannot be
    found now could not be read."""
    if not isinstance(parsed, dict):
        return False
    notes = parsed.get('notes')
    held = isinstance(notes, dict) and any(not str(k).startswith('_') and v not in (None, '') for k, v in notes.items())
    return held or bool((parsed.get('index_entry') or {}).get('has_notes'))


def refresh_shot_notes(parsed, host, shots_dir=None, file_name=None):
    """Put the machine's current note into a served shot; also into its data/shots copy when it changed,
    so lists (and the list cache) see ratings saved later on the machine's web UI."""
    sid = (parsed.get('shot') or {}).get('id')
    if sid is None:
        return parsed
    fresh = fresh_machine_notes(host, sid, expect_note=_holds_note(parsed))
    if fresh is None or fresh == (parsed.get('notes') or {}):
        return parsed
    parsed['notes'] = fresh
    if shots_dir is not None and file_name:
        _write_shot_file(shots_dir / file_name, parsed)
    return parsed


def _write_shot_file(path, parsed):
    write_json(path, parsed)


def store_shot_file_notes(shots_dir, sid, notes, written=False):
    """Keep the synced data/shots copy's note equal to what the machine holds now (after a read or a
    write). When the machine can't be read later, that copy stands in for it, and a stale copy would
    make the app's own saved values look "changed on GaggiMate".
    `written`: the note was just saved on the machine, which also copies its rating and yield
    (doseOut) into the shot's index row; the list shows them at once."""
    if shots_dir is None or not isinstance(notes, dict):
        return
    path = shots_dir / f'shot-{int(sid):06d}.json'
    try:
        parsed = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return
    before = json.dumps([parsed.get('notes'), parsed.get('index_entry')], sort_keys=True)
    parsed['notes'] = notes
    entry = parsed.get('index_entry')
    if written and isinstance(entry, dict):
        with contextlib.suppress(TypeError, ValueError):
            entry['rating'] = int(notes.get('rating') or 0)
        try:
            if float(notes.get('doseOut') or 0) > 0:
                entry['final_weight_g'] = round(float(notes['doseOut']), 1)
        except (TypeError, ValueError):
            pass
    if json.dumps([parsed.get('notes'), parsed.get('index_entry')], sort_keys=True) != before:
        _write_shot_file(path, parsed)


def write_shot_notes_to_machine(host, sid, notes, timeout=8, shots_dir=None):
    """Write a shot's rating/notes onto the physical GaggiMate via `req:history:notes:save`.

    Only reached from the explicit, confirmed "Save & write to GaggiMate" action on the
    Diagnose page. The firmware replaces the whole note file, so the current note is read
    first (`req:history:notes:get`) and only the fields filled in on the page replace it.
    The firmware also copies `rating` (and `doseOut` as the shot weight) into its index.
    """
    sid = shot_notes.shot_id(sid)
    mid = machine_shot_id(sid)   # the machine's number: BenchMate's own differs after a new numbering, and an older shot is refused
    check_same_shot(host, sid, shots_dir)
    current = _ws_request(host, {'tp': 'req:history:notes:get', 'id': str(mid)}, 'res:history:notes:get', timeout=timeout)
    existing = current.get('notes')
    if isinstance(existing, str):
        try:
            existing = json.loads(existing) if existing.strip() else {}
        except ValueError:
            raise RuntimeError('the note on the machine could not be read, so it is not overwritten') from None
    payload = shot_notes.machine_payload(sid, existing if isinstance(existing, dict) else {}, notes)
    _ws_request(host, {'tp': 'req:history:notes:save', 'id': str(mid), 'notes': payload}, 'res:history:notes:save', timeout=timeout)
    return {'ok': True, 'id': sid, 'notes': payload, 'host': base_url(host).rstrip('/')}


def save_shot_rating(srv, host, sid, shot_ts, notes, write_machine=False):
    """One shot's rating: coffee library usage, the local note, and (explicit, confirmed) the machine.
    Raises shot_notes.NotesError for bad input; a failed machine write is returned as machine_error."""
    inventory = shot_notes.record_usage(srv.beans_dir, sid, notes['bean_id'], notes['doseIn'])
    if inventory['bean_name']:
        notes['beanType'] = inventory['bean_name']  # the machine shows the library name
    _NOTES_CACHE.pop((str(host), sid), None)
    shots_dir = getattr(srv, 'shots_dir', None)
    machine_now = fresh_machine_notes(host, sid, expect_note=_holds_note(_shot_file_json(shots_dir, sid)))
    if machine_now is None:
        machine_now = _shot_file_notes(shots_dir, sid)
    else:
        store_shot_file_notes(shots_dir, sid, machine_now)
    record = shot_notes.save_local(srv.notes_dir, sid, notes, shot_ts, machine_now)
    result = {'ok': True, 'shot_id': sid, 'notes': record, 'inventory': inventory, 'machine': None}
    if write_machine:
        try:
            result['machine'] = write_shot_notes_to_machine(host, sid, notes, shots_dir=shots_dir)
            written = result['machine']['notes']
            result['notes'] = shot_notes.mark_written(srv.notes_dir, sid, written) or record
            _NOTES_CACHE[(str(host), sid)] = (time.monotonic(), written)
            store_shot_file_notes(shots_dir, sid, written, written=True)
            archive_dir = getattr(srv, 'archive_dir', None)
            if archive_dir is not None and (archive_dir / 'notes').is_dir():
                _atomic_write(archive_dir / 'notes' / f'{sid:06d}.json',
                              json.dumps(written, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
        except Exception as e:
            result['machine_error'] = str(e)
    return result


BATCH_MAX_SHOTS = 50


def save_shot_ratings_batch(srv, host, shots, form, write_machine=False):
    """Rate several shots with one form: per shot, the fields filled in replace that shot's current
    values (app's note over the machine's), the rest stays. Shots are done one after the other."""
    if not isinstance(shots, list) or not shots:
        raise shot_notes.NotesError('choose at least one shot')
    if len(shots) > BATCH_MAX_SHOTS:
        raise shot_notes.NotesError(f'at most {BATCH_MAX_SHOTS} shots at once')
    shot_notes.sanitise(form)  # bad input fails before anything is saved
    targets = []
    for item in shots:
        item = item if isinstance(item, dict) else {'shot_id': item}
        targets.append((shot_notes.shot_id(item.get('shot_id')), str(item.get('shot_ts') or '')))
    results = []
    for sid, shot_ts in targets:
        try:
            notes = shot_notes.merge_form(_current_shot_notes(srv, sid, shot_ts), form)
            results.append(save_shot_rating(srv, host, sid, shot_ts, notes, write_machine))
        except shot_notes.NotesError as e:
            results.append({'ok': False, 'shot_id': sid, 'error': str(e)})
    return {'ok': all(r.get('ok') and not r.get('machine_error') for r in results), 'results': results}


def _current_shot_notes(srv, sid, shot_ts):
    """The note a shot shows now (the app's saved values over the synced machine note)."""
    shots_dir = getattr(srv, 'shots_dir', None)
    parsed = None
    if shots_dir is not None:
        try:
            parsed = json.loads((shots_dir / f'shot-{sid:06d}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            parsed = None
    if not isinstance(parsed, dict):
        parsed = {'shot': {'id': sid, 'timestamp_iso_utc': shot_ts}, 'notes': {}}
    if not isinstance(parsed.get('notes'), dict):
        parsed['notes'] = {}
    return shot_notes.overlay(parsed, srv.notes_dir).get('notes') or {}
