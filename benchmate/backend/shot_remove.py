"""Removing shots (Shots -> Viewer, POST /api/shots/delete): the files a shot leaves in this app, the removal list that keeps the sync from
fetching it again, and, only when the user asks for it in the confirmation, req:history:delete to the GaggiMate (a write to the machine,
so only on that explicit, confirmed action). The beans and milk a shot used are not given back: the coffee was ground and the milk was
steamed whatever the record says."""
import json
import threading
from pathlib import Path

import shot_epoch
from common import _atomic_write, iso, utc_now
from machine_notes import check_same_shot
from machine_ws import _ws_request

MAX_SHOTS = 50
REMOVED_FILE = 'removed.json'   # in the archive folder: {"removed": [{"id", "ts", "at"}]}
_LOCK = threading.RLock()


def _key(shot_id, ts):
    return f'{int(shot_id)}|{ts}'


def entry_key(entry):
    """The key of a shot of the machine's index: its id and its time (a wiped machine reuses ids)."""
    return _key(entry.id, iso(entry.timestamp))


def _removed_path(archive_dir):
    return Path(archive_dir) / REMOVED_FILE


def removed_keys(archive_dir):
    """The shots removed here, as {'id|iso time'}; unreadable file: none."""
    try:
        rows = json.loads(_removed_path(archive_dir).read_text(encoding='utf-8')).get('removed', [])
        return {_key(r['id'], r['ts']) for r in rows if isinstance(r, dict) and 'id' in r and 'ts' in r}
    except (OSError, ValueError, TypeError, KeyError):
        return set()


def _mark_removed(archive_dir, shot_id, ts):
    with _LOCK:
        path = _removed_path(archive_dir)
        try:
            rows = json.loads(path.read_text(encoding='utf-8')).get('removed', [])
        except (OSError, ValueError, AttributeError):
            rows = []
        if _key(shot_id, ts) not in {_key(r['id'], r['ts']) for r in rows if isinstance(r, dict) and 'id' in r and 'ts' in r}:
            rows.append({'id': int(shot_id), 'ts': ts, 'at': utc_now()})
        _atomic_write(path, (json.dumps({'removed': rows}, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))


def _paths(srv, shot_id):
    sid = f'{int(shot_id):06d}'
    slog_dir, arch_notes = Path(srv.archive_dir) / 'shots', Path(srv.archive_dir) / 'notes'
    return [Path(srv.shots_dir) / f'shot-{sid}.json', slog_dir / f'{sid}.slog', arch_notes / f'{sid}.json',
            Path(srv.notes_dir) / f'{sid}.json', Path(srv.explain_dir) / f'{sid}.json']


def _clean_items(items):
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_SHOTS:
        raise ValueError(f'give 1 to {MAX_SHOTS} shots')
    out = []
    for it in items:
        if not isinstance(it, dict) or isinstance(it.get('id'), bool) or not isinstance(it.get('id'), int) or it['id'] < 0 \
                or not isinstance(it.get('ts'), str) or not it['ts'].strip():
            raise ValueError('every shot needs its id (a number) and its time')
        out.append((it['id'], it['ts'].strip()[:40]))
    return out


def remove_shots(srv, host, items, machine=False):
    """Remove the shots {id, ts} here and, when `machine`, on the GaggiMate first (a shot the machine could not delete stays here too: one
    state, not two). A shot whose file has another time than `ts` is another shot with a reused id: refused."""
    shots = _clean_items(items)
    removed, on_machine, errors = [], [], []
    for sid, ts in shots:
        try:
            held = Path(srv.shots_dir) / f'shot-{sid:06d}.json'
            if machine and not held.exists():
                raise ValueError('no copy of this shot here to check its time against: sync the shots first')   # the id on the machine may be another shot
            if held.exists():
                try:
                    have = (json.loads(held.read_text(encoding='utf-8')).get('shot') or {}).get('timestamp_iso_utc') or ''
                except (OSError, ValueError):
                    have = ''
                if have and have != ts:
                    raise ValueError('this is another shot than the one asked for (the id was used again)')
            mid = shot_epoch.to_machine(sid)
            if machine and mid is not None:   # a shot of an older numbering is not on the machine: its number there is another shot, which must not be deleted
                check_same_shot(host, sid, srv.shots_dir)
                _ws_request(host, {'tp': 'req:history:delete', 'id': str(mid)}, 'res:history:delete', timeout=8)
                on_machine.append(sid)
            for path in _paths(srv, sid):
                path.unlink(missing_ok=True)
            _mark_removed(srv.archive_dir, sid, ts)
            removed.append(sid)
        except Exception as exc:
            errors.append({'id': sid, 'error': str(exc) or type(exc).__name__})
    # a machine delete that went through but whose files could not be removed here is still reported as done on the machine
    return {'removed': removed, 'machine': on_machine, 'errors': errors}
