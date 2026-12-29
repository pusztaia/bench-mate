"""Shared helpers of BenchMate (Tools for GaggiMate): the version, time and text helpers, atomic writes, NotFound and the unreachable-machine message."""
from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import traceback
from datetime import UTC, datetime


# The app's version (the source directory is benchmate-v<major.minor>; the image tag in podman/benchmate.env
# matches the deployed one).
APP_VERSION = '1.6.39'


def image_tag():
    """The image tag the stack runs (BENCHMATE_VERSION), or None when started by hand. A stack that follows `latest` has no version in
    its tag: the app's own version then stands for it."""
    tag = os.environ.get('BENCHMATE_VERSION') or None
    return APP_VERSION if tag == 'latest' else tag


_LOGGED = set()
_LOGGED_LOCK = threading.Lock()


def failure_place(exc):
    """file:line where an exception was raised ('?' when it has no traceback)."""
    try:
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        return f'{frame.filename.replace(chr(92), "/").rsplit("/", 1)[-1]}:{frame.lineno}'
    except Exception:  # noqa: BLE001  (the log line must never raise)
        return '?'


def log_failure(tag, exc, once=True):
    """One log line for an error that is deliberately not passed on (a callback that is a bonus, a file skipped in a list, a reader that stopped): the
    tag, the error's type and where it was raised (file:line), never its text (it may hold an address or a token). With `once` the same tag, type and
    place is printed once per run, so a failure that repeats on every sample does not fill the log."""
    where = failure_place(exc)
    key = (tag, type(exc).__name__, where)
    if once:
        with _LOGGED_LOCK:
            if key in _LOGGED:
                return
            _LOGGED.add(key)
    print(f'[{tag}] {type(exc).__name__} at {where}', flush=True)


def cstr(raw):
    return raw.split(b'\x00', 1)[0].decode('utf-8', errors='replace')


def iso(epoch):
    try:
        return datetime.fromtimestamp(epoch, tz=UTC).isoformat().replace('+00:00', 'Z') if epoch else None
    except Exception:
        return None


def utc_now():
    """Now as an ISO 8601 UTC string ending in 'Z', the format of every *_utc field."""
    return datetime.now(UTC).isoformat().replace('+00:00', 'Z')


def base_url(host):
    host = host.strip().rstrip('/')
    if not host.startswith(('http://', 'https://')):
        host = 'http://' + host
    return host + '/'


def _atomic_write(path, data, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'{path.name}.{os.getpid()}.{threading.get_ident()}.part')   # its own temp file: two writers of one path must not share it
    try:
        if mode is None:
            tmp.write_bytes(data)
        else:   # a secret: the file has its mode from the first byte
            with open(tmp, 'wb', opener=lambda p, flags: os.open(p, flags, mode)) as f:
                f.write(data)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()   # a failed write leaves no temp file behind
        raise


def keep_aside(path):
    """An unreadable data file is kept as <name>.bad (then .bad2, .bad3, ...): the next save must not replace it with an empty one, and a later
    bad file never replaces an earlier one (it may be the only copy of the old history). Never raises."""
    with contextlib.suppress(OSError):
        bad, n = path.with_name(path.name + '.bad'), 1
        while bad.exists():
            n += 1
            bad = path.with_name(f'{path.name}.bad{n}')
        os.replace(path, bad)


def write_json(path, obj, indent=2, ensure_ascii=False, separators=None, mode=None):
    """JSON to `path` in one step (temp file, then replace): a power cut leaves the old file, never half of a new one."""
    _atomic_write(path, (json.dumps(obj, ensure_ascii=ensure_ascii, indent=indent, separators=separators) +'\n').encode('utf-8'), mode)


class NotFound(Exception):
    """A route's resource does not exist (404)."""


_UNREACHABLE_RE = re.compile(r'errno -?\d+|winerror \d+|actively refused|no route to host|connection refused|timed out|network is unreachable|'
                             r'name or service not known|getaddrinfo|nodename nor servname|host is down|connection reset', re.I)


def looks_unreachable(exc):
    """A network failure on the way to the machine (as opposed to a bad request or a machine answer)."""
    return isinstance(exc, (OSError, TimeoutError)) or bool(_UNREACHABLE_RE.search(str(exc)))


def unreachable_message(host):
    """What the pages show instead of "[Errno 113] No route to host"."""
    shown = base_url(str(host or '')).rstrip('/').removeprefix('http://')
    return f'The GaggiMate at {shown} cannot be reached. Is it switched on and on the same network?'


def _json_file(path):
    if not path.is_file():
        raise NotFound('not found')
    return json.loads(path.read_text(encoding='utf-8'))
