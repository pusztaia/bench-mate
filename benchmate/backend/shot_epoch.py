"""Shot numbering after the machine started counting again (1.5.29).

The machine numbers its shots with a counter in its settings. A firmware flash that erases the machine's settings starts the counter at 0 again, while BenchMate's archive,
notes, ratings, pins and bean usage are all keyed by the shot number. A new shot #12 on the machine would be taken for the archived #12. Until the owner decides, the sync
stops (history_sync.NumberingReset); this module is the decision: **start a new numbering**.

BenchMate keeps its own numbers: `local = machine + offset`. The offset is 0 until the owner presses *Start a new numbering* on Diagnose -> Update and backup; then it becomes
the next multiple of 100 above the highest archived shot, so the machine's #0, #1, #2 ... are saved here as #400, #401, #402 ... and no archived shot is touched. Everything
BenchMate stores uses the local number; everything it asks the machine uses `to_machine`. A shot of an older numbering (a local number below the offset) is not on the machine any
more: `to_machine` says None, and nothing is read, written or deleted on the machine for it (its number now means another shot there).

State: data/shot-numbering.json {offset, epochs: [{offset, started_at_utc, archive_max_id, machine_next_id}]}. Without the file the offset is 0 and everything works as before."""
from __future__ import annotations

import json
import threading

from common import _atomic_write, utc_now

STEP = 100
_STATE = {'offset': 0, 'epochs': [], 'path': None, 'clash': False}
CLASH_FILE = 'shot-numbering-clash'   # there while the last sync saw the numbers clash
_LOCK = threading.Lock()


def configure(data_dir):
    """Read data/shot-numbering.json (the server does this once at start)."""
    path = data_dir / 'shot-numbering.json'
    with _LOCK:
        _STATE['path'] = path
        _STATE['clash'] = (data_dir / CLASH_FILE).exists()
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            offset = int(data.get('offset', 0))
            _STATE['offset'] = offset if offset >= 0 else 0
            _STATE['epochs'] = [e for e in data.get('epochs', []) if isinstance(e, dict)]
        except (OSError, ValueError, TypeError, AttributeError):
            _STATE['offset'], _STATE['epochs'] = 0, []


def offset():
    return _STATE['offset']


def epochs():
    return list(_STATE['epochs'])


def clash():
    """The machine counts from 0 again and the owner has not started a new numbering yet: a number on the machine may be another shot than the one here."""
    return _STATE['clash']


def set_clash(on):
    """Set by the sync when it stops at a clash, cleared by a clean sync or a new numbering. Kept in a file: it must outlive a restart of BenchMate."""
    with _LOCK:
        _STATE['clash'] = bool(on)
        if _STATE['path'] is not None:
            marker = _STATE['path'].with_name(CLASH_FILE)
            if on:
                _atomic_write(marker, b'')
            else:
                marker.unlink(missing_ok=True)


def to_machine(local_id):
    """The machine's number of a shot, or None when it is not on the machine (a shot of an older numbering)."""
    m = int(local_id) - _STATE['offset']
    return m if m >= 0 else None


# shortcut: since 1.5.102 the number shown is the local number itself (the 1.5.89 rule showed the machine's own number: the owner wanted the
# list to continue the old numbers, #400 after #374). The three functions and the pages' gmShotNo stay as the one place that decides it; delete
# them with their ~50 call sites if the shown number is never to differ from the local one again.
def number(local_id):
    """The number a shot is shown by: its local number (the one the files and links use)."""
    return local_id


def local_of(rows, shown):
    """The local number of the shot named by a number the owner typed (/fix 408): the same number."""
    return shown


def shown_text(value):
    """An AI's answer already names the shots by the local numbers it was sent: unchanged."""
    return value


def client_script():
    """/shot-offsets.js: the pages' gmShotNo(local id), the identity."""
    return 'window.gmShotNo=i=>i;'


def proposed_offset(archive_max_local):
    """The offset a new numbering would start with: the next multiple of STEP above the highest archived number (and above the present offset)."""
    top = max(int(archive_max_local), _STATE['offset'], 0)
    return (top // STEP + 1) * STEP


def start(new_offset, archive_max_id, machine_next_id):
    """Take the new offset (the caller holds the sync lock and has checked that the numbering really restarted). Returns the epoch."""
    with _LOCK:
        if new_offset <= _STATE['offset']:
            raise ValueError('a new numbering must start above the present one')
        epoch = {'offset': int(new_offset), 'started_at_utc': utc_now(), 'archive_max_id': int(archive_max_id), 'machine_next_id': machine_next_id}
        epochs_now = _STATE['epochs'] + [epoch]
        if _STATE['path'] is not None:
            _atomic_write(_STATE['path'], json.dumps({'offset': int(new_offset), 'epochs': epochs_now}, ensure_ascii=False, indent=2).encode('utf-8'))
        _STATE['offset'], _STATE['epochs'] = int(new_offset), epochs_now
    set_clash(False)
    return epoch
