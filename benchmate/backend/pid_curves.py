"""The raw curves behind the PID tuning data (1.4): for each shot and each heat-up the heater power, temperature, target, pump power, flow and
pressure over time, kept so a better PID can be worked out from them later (a boiler model needs the curves, not their summaries).

One small JSON file per record under data/pid-curves/: shot-<start>.json (about every 0.5 s while the shot runs) and heatup-<start>.json (about
every 1 s from the start to settled; its rest curve, the 60 s window and the idle after it up to 30 min, is added as `rest_samples`). `samples` rows follow `columns`: [t_s, ct, tt, hp, pw, fl, pr].
The newest MAX_KEPT of each kind are kept. Read only for the app: nothing here is written to the GaggiMate."""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from common import write_json

KINDS = ('shot', 'heatup')
MAX_KEPT = {'shot': 200, 'heatup': 300}
DIR = 'pid-curves'
FILE_RE = re.compile(r'^(shot|heatup)-\d{8}T\d{6}Z\.json$')
_LOCK = threading.RLock()


def _stamp(iso):
    try:
        t = datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def _name(kind, iso):
    stamp = _stamp(iso)
    return f'{kind}-{stamp}.json' if kind in KINDS and stamp else None


def _read(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _write(path, data):
    write_json(path, data, indent=None, separators=(',', ':'))   # up to 1800 rows: compact


def save(data_dir, kind, started_at_utc, record):
    """Keep one curve record (a dict with `samples`); False when the kind, the time or the record is bad. Prunes the oldest of this kind."""
    name = _name(kind, started_at_utc)
    if not name or not isinstance(record, dict):
        return False
    with _LOCK:
        _write(data_dir / DIR / name, {**record, 'kind': kind, 'started_at_utc': started_at_utc})
        mine = sorted(p for p in (data_dir / DIR).glob(f'{kind}-*.json') if FILE_RE.match(p.name))
        for old in mine[:-MAX_KEPT.get(kind, 200)]:
            try:
                old.unlink()
            except OSError:
                pass
    return True


def attach_rest(data_dir, started_at_utc, samples):
    """Add (or replace) a heat-up's rest curve to its file as `rest_samples`; False when there is no such file or the samples are not a list."""
    name = _name('heatup', started_at_utc)
    if not name or not isinstance(samples, list):
        return False
    with _LOCK:
        path = data_dir / DIR / name
        rec = _read(path)
        if rec is None:
            return False
        rec['rest_samples'] = samples
        _write(path, rec)
    return True


def load(data_dir, kind, started_at_utc):
    name = _name(kind, started_at_utc)
    return _read(data_dir / DIR / name) if name else None


def load_file(data_dir, file):
    """One curve file by its name (only names this module writes); None when it is not there or damaged."""
    return _read(data_dir / DIR / file) if FILE_RE.match(str(file)) else None


def listing(data_dir, kind=None, limit=None):
    """The kept curves without their samples, newest first: {file, kind, started_at_utc, n, pid, target_c}."""
    rows = []
    for path in (data_dir / DIR).glob('*.json'):
        if not FILE_RE.match(path.name) or (kind and not path.name.startswith(kind + '-')):
            continue
        rec = _read(path)
        if rec is None:
            continue
        rows.append({'file': path.name, 'kind': rec.get('kind'), 'started_at_utc': rec.get('started_at_utc'),
                     'n': len(rec.get('samples') or []), 'pid': rec.get('pid'), 'target_c': rec.get('target_c')})
    rows.sort(key=lambda r: r['file'].split('-', 1)[1], reverse=True)
    return rows[:limit] if limit else rows
