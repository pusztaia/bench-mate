"""The machine's crash dump (1.5.31).

When the controller or the display firmware crashes, the machine keeps a core dump in a flash partition and serves it at `GET /api/core-dump` (404 when it has none). It is what the
GaggiMate project asks for in a bug report. This module reads it (a read only request, started from the Diagnose button) and keeps a copy in data/support/ so it survives the
next crash overwriting it. Nothing is written to the machine."""
from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin

import netio
from common import NotFound, _atomic_write, base_url, utc_now

SUBDIR = 'support'
NAME_RE = re.compile(r'core-dump-\d{8}-\d{6}(?:-\d+)?\.bin')   # used with fullmatch: $ would let a trailing newline through
MAX_BYTES = 8 * 1024 * 1024
MAX_KEEP = 10


def dumps_dir(data_dir):
    return Path(data_dir) / SUBDIR


def _age_key(name):
    m = re.match(r'^core-dump-(\d{8}-\d{6})(?:-(\d+))?\.bin$', name)
    return (m.group(1), int(m.group(2) or 1)) if m else ('', 0)


def list_dumps(data_dir):
    """The kept dumps, newest first: [{name, size_bytes, saved_at_utc}]."""
    folder = dumps_dir(data_dir)
    rows = []
    for path in sorted(folder.glob('core-dump-*.bin'), key=lambda p: _age_key(p.name), reverse=True) if folder.is_dir() else []:
        if NAME_RE.fullmatch(path.name):
            stat = path.stat()
            rows.append({'name': path.name, 'size_bytes': stat.st_size, 'saved_at_utc': datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat().replace('+00:00', 'Z')})
    return rows


def safe_path(data_dir, name):
    """The file of a kept dump by its name; ValueError for a name this module did not make, NotFound for one that is gone."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ValueError('not a crash dump name')
    path = dumps_dir(data_dir) / name
    if not path.is_file():
        raise NotFound(f'crash dump {name} not found')
    return path


def fetch_dump(host, data_dir):
    """Read the crash dump from the machine and keep a copy. {'available': False, ...} when the machine has none; raises when it cannot be reached or answers an error."""
    raw = netio.http_get(urljoin(base_url(host), 'api/core-dump'), timeout=60, retries=1, allow_404=True)
    if raw is None or not raw:
        return {'available': False, 'message': 'The machine has no crash dump: it has not crashed since the last one was cleared.'}
    if raw[:1] == b'<' or raw[:5].lower() == b'no co':   # a page or the firmware's text instead of a dump
        return {'available': False, 'message': 'The machine has no crash dump: it has not crashed since the last one was cleared.'}
    if len(raw) > MAX_BYTES:
        raise ValueError(f'the crash dump is larger than {MAX_BYTES // 1048576} MB: not kept')
    folder = dumps_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime('%Y%m%d-%H%M%S')
    taken = [_age_key(p.name)[1] for p in folder.glob(f'core-dump-{stamp}*.bin') if NAME_RE.fullmatch(p.name)]
    n = max(taken) + 1 if taken else 1   # above every number of this second, also after the older ones were pruned: a new dump is never the oldest
    name = f'core-dump-{stamp}.bin' if n == 1 else f'core-dump-{stamp}-{n}.bin'
    _atomic_write(folder / name, raw)
    for old in sorted(folder.glob('core-dump-*.bin'), key=lambda p: _age_key(p.name))[:-MAX_KEEP]:
        old.unlink(missing_ok=True)
    return {'available': True, 'name': name, 'size_bytes': len(raw), 'saved_at_utc': utc_now()}


def delete_dump(data_dir, name):
    safe_path(data_dir, name).unlink()
    return {'ok': True, 'name': name}
