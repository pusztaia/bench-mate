"""The one shot sync (index.bin diff: new shots, changed notes, deleted marks), BrewEndSync, the background archive job and the archived shots. Callers write history_sync.sync_history / .start_archive_job / ._archive_job_snapshot: the tests replace them there."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import struct
import threading
import time
from pathlib import Path
from urllib.parse import urljoin

import machine_notes
import netio
import shot_epoch
import shot_remove
import shot_renumber
from common import _atomic_write, write_json, base_url, log_failure, looks_unreachable, unreachable_message, utc_now
from machine_control import sync_profiles
from machine_notes import _shot_file_notes, _write_shot_file, fetch_notes_raw
from shot_log import (
    PARSER_REVISION, SHOT_FLAG_COMPLETED, SHOT_FLAG_HAS_NOTES, SHOT_LOG_MAGIC, iso, parse_index, parse_slog,
)


# ---------------------------------------------------------------------------------------------
# Shot history sync: ONE pipeline for "Sync shots & profiles", "Archive all shot logs" and the
# automatic sync after a brew. index.bin (one small file) says what changed since the last run and
# only that is downloaded:
# - a new shot: its .slog (once, into the raw archive) and its note;
# - a shot whose index row changed (rating, weight, flags: the machine's web UI saved a
#   note, extended recording finished): its note, and the .slog again only when it was unfinished;
# - a shot deleted on the machine: marked in data/shots, nothing is deleted here.
# data/shots/shot-<id>.json is parsed from the archived .slog, so nothing is downloaded twice.
# A note changed without a rating/weight change does not show in the index; opening the shot
# reads it fresh (refresh_shot_notes).
# ---------------------------------------------------------------------------------------------

def _archive_dirs(archive_dir):
    archive_dir.mkdir(parents=True, exist_ok=True)
    slog_dir = archive_dir / 'shots'
    notes_dir = archive_dir / 'notes'
    slog_dir.mkdir(parents=True, exist_ok=True)
    notes_dir.mkdir(parents=True, exist_ok=True)
    return slog_dir, notes_dir


_SYNC_LOCK = threading.Lock()  # one sync at a time (button, archive job, automatic)


class NumberingReset(RuntimeError):
    """The machine's shot numbers no longer match the archive (a firmware flash that erased the machine starts the numbering again): nothing is synced."""


def numbering_clashes(previous, latest):
    """The ids that mean another shot on the machine than in the archive: the index of the last run has the id with another start time."""
    return sorted(i for i, e in latest.items() if i in previous and previous[i].timestamp and e.timestamp and previous[i].timestamp != e.timestamp)


def archive_clashes(previous, latest, shots_dir):
    """The ids the last run did not see whose shot file here is another shot (another start time): after a restart the machine reaches an archived number
    that the previous index, which holds only the machine's own shots, cannot tell."""
    if shots_dir is None:
        return []
    out = []
    for i, e in latest.items():
        if i in previous or not e.timestamp:
            continue
        try:
            held = json.loads((Path(shots_dir) / f'shot-{i:06d}.json').read_text(encoding='utf-8'))['index_entry']['timestamp']
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if held and held != e.timestamp:
            out.append(i)
    return sorted(out)


def _index_sig(e):
    return (e.rating, e.flags, round(e.final_weight_g, 1), e.duration_ms, e.timestamp)


def _local_entries(entries):
    """The machine's index entries under BenchMate's own shot numbers (shot_epoch.py: local = machine + offset)."""
    off = shot_epoch.offset()
    return [dataclasses.replace(e, id=e.id + off) for e in entries] if off else list(entries)


def _previous_index(archive_dir):
    """The index.bin of the last run ({} before the first one)."""
    try:
        _, entries = parse_index((archive_dir / 'index.bin').read_bytes())
    except (OSError, RuntimeError, struct.error):
        return {}
    return {e.id: e for e in _local_entries(entries)}


def _previous_hashes(archive_dir):
    try:
        manifest = json.loads((archive_dir / 'manifest.json').read_text(encoding='utf-8'))
        return {int(x['id']): (x.get('size_bytes'), x.get('sha256')) for x in manifest.get('entries', []) if x.get('sha256')}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


PARSER_REVISION_FILE = '.parser-revision'


def _parser_revision(shots_dir):
    """The parser revision data/shots was last (re)built with; 1 before the marker existed."""
    try:
        return int((shots_dir / PARSER_REVISION_FILE).read_text(encoding='utf-8').strip())
    except (OSError, ValueError):
        return 1


def _read_notes_file(path):
    if not path.exists():
        return None
    try:
        notes = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'_parse_error': 'invalid notes JSON'}
    return notes if isinstance(notes, dict) else {}


def _build_shot_file(shot_path, raw, entry, notes, base):
    parsed = parse_slog(raw, entry.id)
    sid = f'{entry.id:06d}'
    msid = f'{shot_epoch.to_machine(entry.id) or 0:06d}'   # the number the machine knows it by
    parsed['source'] = {'gaggimate': base.rstrip('/'), 'slog_endpoint': f'/api/history/{msid}.slog',
                        'notes_endpoint': f'/api/history/{msid}.json', 'archive': f'shots/{sid}.slog',
                        'downloaded_at_utc': utc_now()}
    parsed['index_entry'] = entry.as_json()
    parsed['notes'] = notes
    _write_shot_file(shot_path, parsed)


def _update_shot_file(shot_path, entry=None, notes=None):
    """Put a newer index row and/or note into an existing data/shots file; True when it changed."""
    try:
        parsed = json.loads(shot_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    before = json.dumps([parsed.get('index_entry'), parsed.get('notes')], sort_keys=True)
    if entry is not None:
        parsed['index_entry'] = entry.as_json()
    if notes is not None:
        parsed['notes'] = notes
    if json.dumps([parsed.get('index_entry'), parsed.get('notes')], sort_keys=True) == before:
        return False
    _write_shot_file(shot_path, parsed)
    return True


def archived_max_id(archive_dir, shots_dir=None):
    """The highest shot number BenchMate holds (archived logs and parsed shot files); -1 when it holds none."""
    ids = [int(p.stem) for p in (archive_dir / 'shots').glob('*.slog') if p.stem.isdigit()] if (archive_dir / 'shots').is_dir() else []
    if shots_dir is not None and Path(shots_dir).is_dir():
        ids += [int(p.stem[5:]) for p in Path(shots_dir).glob('shot-*.json') if p.stem[5:].isdigit()]
    return max(ids) if ids else -1


def numbering_status(host, archive_dir, shots_dir=None):
    """Did the machine's shot numbering restart (shot_epoch.py)? Reads the machine's index (one file); writes nothing.
    restarted: a number on the machine is another shot than the archived one, or the machine's next number is not above the highest archived one."""
    header, machine_entries = parse_index(netio.http_get(urljoin(base_url(host), 'api/history/index.bin'), timeout=15, retries=2))
    latest = {e.id: e for e in _local_entries(machine_entries)}
    previous = _previous_index(archive_dir)
    clashes = sorted({*numbering_clashes(previous, latest), *archive_clashes(previous, latest, shots_dir)})
    top = archived_max_id(archive_dir, shots_dir)
    next_local = header['next_id'] + shot_epoch.offset()
    restarted = bool(clashes) or (top >= 0 and next_local <= top)
    proposed = shot_epoch.proposed_offset(top)
    machine_ids = [e.id - shot_epoch.offset() for e in latest.values()]
    to_move = shot_renumber.after_restart(shots_dir, shot_epoch.offset())[0] if restarted and shots_dir is not None else []
    return {'to_move': to_move, 'restarted': restarted, 'offset': shot_epoch.offset(), 'epochs': shot_epoch.epochs(), 'machine_next_id': header['next_id'], 'machine_shots': len([e for e in latest.values() if not e.deleted]),
            'archive_max_id': top, 'clashes': clashes[:10], 'clash_count': len(clashes), 'proposed_offset': proposed,
            'first_new_id': proposed + (min(machine_ids) if machine_ids else header['next_id'])}


def start_new_numbering(host, archive_dir, shots_dir=None, store=None):
    """The owner's decision after a restart of the machine's numbering: BenchMate keeps its own numbers from now on (local = machine + offset). Only when the numbering did restart;
    the shots of before the restart are not touched, the ones saved since move
    to the new numbers (shot_renumber.py; `store` is the server, needed for that). The index of the last sync belongs to the old numbering and is set aside, so the next sync starts from the machine's index."""
    if not _SYNC_LOCK.acquire(timeout=60):
        raise RuntimeError('A sync is running: try again when it is done.')
    try:
        status = numbering_status(host, archive_dir, shots_dir)
        if not status['restarted']:
            raise ValueError("The machine's shot numbering did not restart: there is nothing to start.")
        moved = 0
        if status['to_move']:   # before the offset: a failure leaves the old numbering in force
            since = iso(shot_renumber.after_restart(shots_dir, shot_epoch.offset())[1])
            moved = shot_renumber.move(store, status['to_move'], status['proposed_offset'] - shot_epoch.offset(), since)
        epoch = shot_epoch.start(status['proposed_offset'], status['archive_max_id'], status['machine_next_id'])
        index = archive_dir / 'index.bin'
        if index.exists():
            os.replace(index, archive_dir / f"index.bin.before-{epoch['offset']}")
        return {'ok': True, 'moved': moved, 'offset': epoch['offset'], 'epoch': epoch, 'archive_max_id': status['archive_max_id'], 'machine_next_id': status['machine_next_id']}
    finally:
        _SYNC_LOCK.release()


def sync_history(host, archive_dir, delay_ms=200, progress_cb=None, shots_dir=None, profiles_dir=None):
    """Read-only, sequential, incremental sync of the machine's shot history (see above).

    The .slog bytes are archived unchanged; the archived note follows the machine's current note.
    With `shots_dir` the parsed data/shots files are kept in step too. With `profiles_dir` the machine's profiles are read first
    (so a profile edited or deleted since the last shot is seen when the next shot ends, profile_versions.py); a failure there
    is reported as `profiles_error` and the shot sync goes on.
    """
    with _SYNC_LOCK:
        profiles_error = None
        if profiles_dir is not None:
            try:
                sync_profiles(host, profiles_dir, via='shots')  # the version a shot ends under is seen right now
            except Exception as err:  # the machine away or a bad answer: the shots are still worth syncing
                profiles_error = str(err) or type(err).__name__
        result = _sync_history(host, archive_dir, delay_ms, progress_cb, shots_dir)
        if profiles_error:
            result['profiles_error'] = profiles_error
        return result


def _sync_history(host, archive_dir, delay_ms, progress_cb, shots_dir):
    base = base_url(host)
    delay_ms = max(0, min(int(delay_ms), 5000))
    slog_dir, notes_dir = _archive_dirs(archive_dir)
    if shots_dir is not None:
        shots_dir.mkdir(parents=True, exist_ok=True)
    idx_raw = netio.http_get(urljoin(base, 'api/history/index.bin'))
    header, machine_entries = parse_index(idx_raw)
    all_entries = _local_entries(machine_entries)
    latest = {e.id: e for e in all_entries}
    gone = shot_remove.removed_keys(archive_dir)  # shots the user removed in the Shot viewer: not fetched again
    active = sorted((e for e in latest.values() if not e.deleted and shot_remove.entry_key(e) not in gone), key=lambda e: e.id)
    deleted = [e for e in latest.values() if e.deleted]
    previous = _previous_index(archive_dir)
    clashes = sorted({*numbering_clashes(previous, latest), *archive_clashes(previous, latest, shots_dir)})
    shot_epoch.set_clash(bool(clashes))   # while it clashes, nothing of the machine is read, written or deleted by number (machine_notes.machine_shot_id)
    if clashes:   # before anything is fetched or written: an archived shot is never overwritten by another shot that got its number
        more = f', and {len(clashes) - 1} more' if len(clashes) > 1 else ''
        raise NumberingReset(f"The machine's shot numbering restarted (shot #{shot_epoch.to_machine(clashes[0])} on the machine is not the archived #{clashes[0]}{more}). "
                             'Nothing was synced, so no archived shot is overwritten. Diagnose -> Update and backup -> Shot numbering lets you start a new numbering.')
    # data/shots written by an older parser: rebuilt once from the archive (no download)
    reparse = shots_dir is not None and _parser_revision(shots_dir) < PARSER_REVISION

    counts = {'created': 0, 'redownloaded': 0, 'skipped': 0, 'notes_created': 0, 'notes_updated': 0,
              'index_changed': 0, 'shots_parsed': 0, 'shots_updated': 0, 'deleted_marked': 0}
    errors, downloaded_ids = [], set()

    def report(phase, processed, current=None):
        if progress_cb:
            progress_cb({'state': 'running', 'phase': phase, 'processed': processed, 'total': len(active),
                         'created': counts['created'], 'skipped': counts['skipped'], 'errors_count': len(errors),
                         'current_id': current})

    report('downloading', 0)
    for position, e in enumerate(active, start=1):
        report('downloading', position - 1, e.id)
        try:
            slog_downloaded, downloaded = _sync_shot(host, base, e, previous.get(e.id), slog_dir, notes_dir, shots_dir, counts,
                                                     reparse)
        except Exception as exc:
            errors.append({'id': e.id, 'error': str(exc)})
            slog_downloaded = downloaded = True  # it may have got this far: hash it again, keep the pause
        if slog_downloaded:
            downloaded_ids.add(e.id)
        report('downloading', position, e.id)
        if downloaded and delay_ms:
            time.sleep(delay_ms / 1000.0)

    if shots_dir is not None:
        for e in deleted:
            shot_path = shots_dir / f'shot-{e.id:06d}.json'
            slog_path = slog_dir / f'{e.id:06d}.slog'
            if not shot_path.exists():
                continue
            if reparse and slog_path.exists():  # its row carries the deleted flag, so it stays marked
                try:
                    _build_shot_file(shot_path, slog_path.read_bytes(), e, _shot_file_notes(shots_dir, e.id), base)
                    counts['shots_parsed'] += 1
                except Exception as exc:
                    errors.append({'id': e.id, 'error': str(exc)})
            elif _update_shot_file(shot_path, e):
                counts['deleted_marked'] += 1
        index_json = {'source': {'gaggimate': base.rstrip('/'), 'endpoint': '/api/history/index.bin', 'downloaded_at_utc': utc_now()},
                      'index': header, 'entries': [e.as_json() for e in all_entries]}
        write_json(shots_dir / 'index.json', index_json)
        if reparse and not errors:
            (shots_dir / PARSER_REVISION_FILE).write_text(f'{PARSER_REVISION}\n', encoding='utf-8')

    report('finalizing', len(active))
    manifest = {
        'source': {
            'gaggimate': base.rstrip('/'),
            'index_endpoint': '/api/history/index.bin',
            'shot_endpoint_pattern': '/api/history/000123.slog',
            'notes_endpoint_pattern': '/api/history/000123.json',
            'archived_at_utc': utc_now(),
            'read_only': True,
            'delay_ms': delay_ms,
        },
        'index': header,
        'active_count': len(active),
        'deleted_index_entries': len(deleted),
        'entries': _manifest_rows(active, slog_dir, notes_dir, _previous_hashes(archive_dir), downloaded_ids),
        'errors': errors,
    }
    write_json(archive_dir / 'manifest.json', manifest)
    _atomic_write(archive_dir / 'index.bin', idx_raw)  # last: the next run compares against this one
    return {
        **counts,
        'total_active': len(active),
        'deleted_index_entries': len(deleted),
        'errors': errors,
        'delay_ms': delay_ms,
        'host': base.rstrip('/'),
        'archive_dir': str(archive_dir),
    }


def _sync_shot(host, base, e, old, slog_dir, notes_dir, shots_dir, counts, reparse=False):
    """Bring one active shot up to date (see the pipeline above). Returns (the .slog was downloaded,
    anything was downloaded). `old` is its index row at the last run (None for a new shot); `counts`
    is updated in place. `reparse`: rebuild the data/shots file from the archive even if it exists."""
    sid = f'{e.id:06d}'
    slog_path, notes_path = slog_dir / f'{sid}.slog', notes_dir / f'{sid}.json'
    changed = old is not None and _index_sig(old) != _index_sig(e)
    if changed:
        counts['index_changed'] += 1
    # an unfinished recording (extended recording still running at the last sync) is fetched again
    unfinished = changed and not (old.flags & SHOT_FLAG_COMPLETED)
    downloaded = False

    raw = None
    had_slog = slog_path.exists()
    if not had_slog or unfinished:
        raw = netio.http_get(urljoin(base, f'api/history/{shot_epoch.to_machine(e.id):06d}.slog'))   # (the machine's number of it, not the local one)
        # Archive independently of the current parser version. Only verify
        # the stable SHOT magic, then keep the original bytes unchanged.
        if len(raw) < 4 or struct.unpack_from('<I', raw, 0)[0] != SHOT_LOG_MAGIC:
            raise RuntimeError('downloaded payload is not a GaggiMate SHOT log')
        _atomic_write(slog_path, raw)
        counts['redownloaded' if had_slog else 'created'] += 1
        downloaded = True
    else:
        counts['skipped'] += 1

    notes = None  # None: the archived note is still current
    if e.flags & SHOT_FLAG_HAS_NOTES and (not notes_path.exists() or changed):
        notes_raw = fetch_notes_raw(base, e.id)
        if notes_raw is not None:
            existed = notes_path.exists()
            if not existed or notes_path.read_bytes() != notes_raw:
                _atomic_write(notes_path, notes_raw)
                counts['notes_updated' if existed else 'notes_created'] += 1
            notes = _read_notes_file(notes_path)
            machine_notes._NOTES_CACHE[(str(host), e.id)] = (time.monotonic(), notes if isinstance(notes, dict) else {})
            downloaded = True

    if shots_dir is not None:
        shot_path = shots_dir / f'shot-{sid}.json'
        if raw is not None or not shot_path.exists() or reparse:
            if notes is None:  # the synced copy's note is the newest one (it follows reads and writes)
                notes = _shot_file_notes(shots_dir, e.id) if shot_path.exists() else _read_notes_file(notes_path)
            _build_shot_file(shot_path, raw if raw is not None else slog_path.read_bytes(), e, notes, base)
            counts['shots_parsed'] += 1
        elif (changed or notes is not None) and _update_shot_file(shot_path, e, notes):
            counts['shots_updated'] += 1
    return raw is not None, downloaded


def _manifest_rows(active, slog_dir, notes_dir, hashes, downloaded_ids):
    """manifest.json rows; an unchanged archived file keeps its stored SHA-256 (no re-read)."""
    rows = []
    for e in active:
        sid = f'{e.id:06d}'
        slog_path = slog_dir / f'{sid}.slog'
        archived = slog_path.exists()
        raw_hash = size_bytes = None
        if archived:
            size_bytes = slog_path.stat().st_size
            known = hashes.get(e.id)
            if known and known[0] == size_bytes and e.id not in downloaded_ids:
                raw_hash = known[1]
            else:
                raw_hash = hashlib.sha256(slog_path.read_bytes()).hexdigest()
        rows.append({
            **e.as_json(),
            'slog_file': f'shots/{sid}.slog',
            'notes_file': f'notes/{sid}.json' if (notes_dir / f'{sid}.json').exists() else None,
            'archived': archived,
            'size_bytes': size_bytes,
            'sha256': raw_hash,
        })
    return rows


archive_shot_logs = sync_history  # the old name (Archive button, tests)


class BrewEndSync:
    """Sync the new shot shortly after a brew ends on the machine.

    It watches the shared link's status (a link *watcher*: it never keeps the link open itself; the server's
    keep_open() does). Firmware 1.10.0 says when a shot is persisted (`evt:history-shot-saved`, sent right after its index row is written, with the
    shot's id): the sync starts at once and the timers below stand down. An older firmware does not, and the firmware finishes the index row only after
    extended recording (up to ~1 min), so then it tries a few times, after DELAYS_S seconds, until a new shot arrived.
    """

    DELAYS_S = (20, 45, 90, 150)

    def __init__(self, server, link):
        self.server, self.link = server, link
        self.active = False
        self.gen = None
        self.running = threading.Lock()
        self.on_synced = []  # callables(result) after a sync that brought a shot (the Telegram bot)
        self.saved_running = threading.Lock()   # the sync an `evt:history-shot-saved` started
        self.saved_again = False                # another shot was saved while that sync ran: once more
        self.saved_synced_at = 0.0              # monotonic time of the last sync that an event brought a shot with (the timers of the same brew stand down)

    def __call__(self, msg):
        if msg.get('tp') == 'evt:history-shot-saved':   # firmware 1.10.0: the shot is in the index now
            if self.saved_running.acquire(blocking=False):
                threading.Thread(target=self._run_saved, daemon=True, name='gaggimate-saved-sync').start()
            else:
                self.saved_again = True
            return
        if msg.get('tp') != 'evt:status':
            return
        with self.link.cond:
            status, gen = dict(self.link.status), self.link.gen
        if gen != self.gen:
            self.gen, self.active = gen, False
        process = status.get('process') if isinstance(status.get('process'), dict) else {}
        brewing = process.get('a') == 1 and status.get('m') == 1 and process.get('u') != 1
        if self.active and process.get('a') == 0:
            self.active = False
            if self.running.acquire(blocking=False):
                threading.Thread(target=self._run, daemon=True, name='gaggimate-brew-sync').start()
        elif brewing:
            self.active = True

    def _notify(self, result):
        for fn in list(self.on_synced):
            try:
                fn(result)
            except Exception as e:
                print(f'[brew-sync] a listener failed: {type(e).__name__}')

    def _sync_once(self):
        """One sync through the archive job; (started, the result dict of the finished job)."""
        ok, _ = start_archive_job(self.server, self.server.default_gaggimate, delay_ms=200)
        if not ok:
            return False, {}   # another sync is running
        end = time.monotonic() + 180
        while time.monotonic() < end:
            job = _archive_job_snapshot(self.server)
            if job.get('state') in ('done', 'failed'):
                break
            time.sleep(0.5)
        return True, job.get('result') or {}

    def _run_saved(self):
        """The machine said a shot is saved: sync now (a sync that is running when it says so is waited for a moment), and once more when another shot was saved meanwhile."""
        try:
            while True:
                self.saved_again = False
                for _ in range(10):
                    started, result = self._sync_once()
                    if started:
                        break
                    time.sleep(1.0)
                if started and (result.get('created') or result.get('redownloaded')):
                    self.saved_synced_at = time.monotonic()
                    self._notify(result)
                if not self.saved_again:
                    return
        finally:
            self.saved_running.release()

    def _run(self):
        try:
            started = time.monotonic()
            for delay in self.DELAYS_S:
                time.sleep(max(0.0, delay - (time.monotonic() - started)))
                if self.saved_synced_at >= started:
                    return   # the machine's own "saved" event already brought this shot
                ran, result = self._sync_once()
                if not ran:
                    continue  # another sync is running; look again at the next step
                if result.get('created') or result.get('redownloaded'):
                    self._notify(result)
                    return
        finally:
            self.running.release()


def _archive_job_snapshot(server):
    with server.archive_job_lock:
        return dict(server.archive_job)


def _archive_job_update(server, patch):
    with server.archive_job_lock:
        server.archive_job.update(patch)
        server.archive_job['updated_at_utc'] = utc_now()


def _run_archive_job(server, host, delay_ms):
    try:
        def progress(event):
            total = int(event.get('total') or 0)
            processed = int(event.get('processed') or 0)
            pct = 100.0 if total == 0 and event.get('phase') == 'finalizing' else ((processed / total * 100.0) if total else 0.0)
            _archive_job_update(server, {**event, 'percent': round(max(0.0, min(100.0, pct)), 1)})

        result = sync_history(host, server.archive_dir, delay_ms=delay_ms, progress_cb=progress,
                              shots_dir=getattr(server, 'shots_dir', None), profiles_dir=getattr(server, 'profiles_dir', None))
        _archive_job_update(server, {
            'state': 'done',
            'phase': 'complete',
            'processed': result.get('total_active', 0),
            'total': result.get('total_active', 0),
            'created': result.get('created', 0),
            'skipped': result.get('skipped', 0),
            'errors_count': len(result.get('errors') or []),
            'current_id': None,
            'percent': 100.0,
            'result': result,
            'error': None,
        })
        # every successful sync, whoever started it (Viewer, Diagnose, BrewEndSync): the Telegram bot looks for new shots
        for fn in list(getattr(server, 'sync_listeners', None) or []):
            try:
                fn(result)
            except Exception as e:
                print(f'[shot-sync] a listener failed: {type(e).__name__}')
    except Exception as exc:
        away = looks_unreachable(exc)
        error = unreachable_message(host) if away else str(exc)
        _archive_job_update(server, {'state': 'failed', 'phase': 'failed', 'current_id': None, 'error': error,
                                     'error_kind': 'unreachable' if away else None})


def start_archive_job(server, host, delay_ms=200):
    with server.archive_job_lock:
        if server.archive_job.get('state') in ('starting', 'running'):
            return False, dict(server.archive_job)
        server.archive_job = {
            'state': 'starting', 'phase': 'index', 'processed': 0, 'total': 0,
            'created': 0, 'skipped': 0, 'errors_count': 0, 'current_id': None,
            'percent': 0.0, 'error': None, 'error_kind': None, 'result': None,
            'started_at_utc': utc_now(),
            'updated_at_utc': utc_now(),
        }
        snapshot = dict(server.archive_job)
    thread = threading.Thread(target=_run_archive_job, args=(server, host, delay_ms), name='gaggimate-shot-archive', daemon=True)
    thread.start()
    return True, snapshot


def list_archived_shots(archive_dir):
    slog_dir, notes_dir = _archive_dirs(archive_dir)
    manifest_path = archive_dir / 'manifest.json'
    by_id = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            by_id = {int(x['id']): x for x in manifest.get('entries', []) if x.get('id') is not None}
        except Exception as e:
            log_failure('archive', e)   # an unreadable manifest: the archive is listed without its entries
            by_id = {}
    rows = []
    for f in sorted(slog_dir.glob('*.slog')):
        try:
            sid = int(f.stem)
            meta = by_id.get(sid, {})
            if not meta:
                parsed = parse_slog(f.read_bytes(), sid)
                sh = parsed.get('shot', {})
                meta = {
                    'id': sid,
                    'profile_id': sh.get('profile_id'),
                    'profile_name': sh.get('profile_name'),
                    'timestamp_iso_utc': sh.get('timestamp_iso_utc'),
                    'duration_s': sh.get('duration_s'),
                    'final_weight_g': sh.get('final_weight_g'),
                }
            rows.append({
                'id': sid,
                'file': f.name,
                'profile_id': meta.get('profile_id'),
                'profile_name': meta.get('profile_name'),
                'timestamp_iso_utc': meta.get('timestamp_iso_utc'),
                'duration_s': meta.get('duration_s'),
                'final_weight_g': meta.get('final_weight_g'),
                'has_notes': (notes_dir / f'{sid:06d}.json').exists(),
                'size_bytes': f.stat().st_size,
            })
        except Exception as e:
            log_failure('archive', e)   # an archived shot that cannot be read is left out of the list
            continue
    rows.sort(key=lambda x: (x.get('id') or -1, x.get('timestamp_iso_utc') or ''))
    return rows


def load_archived_shot(archive_dir, shot_id):
    slog_dir, notes_dir = _archive_dirs(archive_dir)
    sid = int(shot_id)
    path = slog_dir / f'{sid:06d}.slog'
    if not path.exists():
        raise FileNotFoundError(f'Archived shot {sid:06d} not found')
    parsed = parse_slog(path.read_bytes(), sid)
    notes_path = notes_dir / f'{sid:06d}.json'
    if notes_path.exists():
        try:
            parsed['notes'] = json.loads(notes_path.read_text(encoding='utf-8'))
        except Exception:
            parsed['notes'] = {'_parse_error': 'invalid archived notes JSON'}
    else:
        parsed['notes'] = None
    parsed['source'] = {
        'archive': str(path),
        'original_format': 'GaggiMate .slog v5',
        'original_bytes_preserved': True,
    }
    return parsed
