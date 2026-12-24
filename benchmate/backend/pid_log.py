"""PID tuning data (1.4): which PID values the machine had, and how each heat-up went with them. Collected so the values can be tuned
later from real numbers; nothing here writes to the GaggiMate (it only reads GET /api/settings and the autotune event).

Files under data/:
  pid-history.json  every PID value BenchMate has seen, oldest first: {pid, seen_at_utc, source}. A new line only when the value changed.
  shot-heater.json  the heater during each shot (ShotHeaterWatch): average, maximum, seconds at full power, the power at the coldest
                    moment, the coldest temperature; the last SHOT_HEATER_MAX kept.
  flushes.json      how the boiler recovered after each flush or backflush (FlushWatch): the dip under the target, the seconds until it was back,
                    the overshoot after it, the heater's work, and the PID in effect, the last FLUSHES_MAX kept.
  heatups.json      every heat-up that settled (HeatupWatch): target, start and peak temperature, overshoot, the time from the peak
                    to stable, the total time, and the PID in effect, oldest first, the last HEATUPS_MAX kept.

The PID of a shot is the newest value seen at or before the shot's time (`pid_at`): BenchMate learns a change when it next looks (every
POLL_S while it is connected, after each shot sync, on the autotune event), so a change made on the machine is dated from when BenchMate saw it.
A shot from before the first value was seen gets that first value, marked `assumed` (the owner says the shots that existed when the
recording started were all made with the PID set then).
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone

import machine_settings
from common import keep_aside, utc_now, write_json

HEATUPS_MAX = 500
HISTORY_MAX = 500
SHOT_HEATER_MAX = 200
FLUSHES_MAX = 200
SHOT_HEATER_MATCH_S = 90   # a heater record belongs to the shot whose time is within this of its start (two clocks)
POLL_S = 60.0            # how often the machine's settings are read while BenchMate is connected
HEATUP_BEFORE_S = 6 * 3600   # the heat-up shown with a shot: the last one that finished within this long before it
NAMES = ('kp', 'ki', 'kd', 'kf')
_LOCK = threading.RLock()


def parse_pid(text):
    """'58.397,1.027,249.055,0.0' -> {'kp': 58.397, 'ki': 1.027, 'kd': 249.055, 'kf': 0.0}; None when it is not 3-4 numbers.
    (The fourth value is the thermal feedforward gain Kff.)"""
    parts = [p.strip() for p in str(text or '').split(',')]
    if not 3 <= len(parts) <= 4 or not all(re.fullmatch(r'-?\d+(\.\d+)?', p) for p in parts):
        return None
    values = [float(p) for p in parts] + [0.0] * (4 - len(parts))
    return dict(zip(NAMES, values))


def _canon(text):
    values = parse_pid(text)
    return ','.join(f'{values[n]:g}' for n in NAMES) if values else None


def _read(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        keep_aside(path)   # keep what cannot be read: the next write must not replace it with one row
        return []
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def _write(path, rows):
    write_json(path, rows, indent=1)


def _ts(iso):
    try:
        return datetime.fromisoformat(str(iso).replace('Z', '+00:00')).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


def load_history(data_dir):
    return [r for r in _read(data_dir / 'pid-history.json') if r.get('pid') and r.get('seen_at_utc')]   # a hand-edited row without them is skipped


def load_shot_heater(data_dir):
    return _read(data_dir / 'shot-heater.json')


HEATER_W_RANGE = (300, 1500)   # the watts the machine's own autotune page accepts


def load_settings(data_dir):
    """BenchMate's own PID settings (data/pid-settings.json): {'heater_w': the heater's watts or None}. Kff = 1000 / watts is the flow feed-forward's value."""
    rows = _read(data_dir / 'pid-settings.json')   # the file is a one-item list, like the other PID files
    watts = rows[0].get('heater_w') if rows else None
    return {'heater_w': watts if isinstance(watts, (int, float)) and not isinstance(watts, bool) and HEATER_W_RANGE[0] <= watts <= HEATER_W_RANGE[1] else None}


def save_settings(data_dir, body):
    """Keep the heater's watts (300-1500 W; None clears it). ValueError for anything else, the old value then stays."""
    raw = body.get('heater_w') if isinstance(body, dict) else None
    if raw is None:
        watts = None
    else:
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise ValueError('the heater watts must be a number')
        try:
            watts = float(raw)
        except ValueError:
            raise ValueError('the heater watts must be a number') from None
        if not (HEATER_W_RANGE[0] <= watts <= HEATER_W_RANGE[1]):
            raise ValueError(f'the heater watts must be between {HEATER_W_RANGE[0]} and {HEATER_W_RANGE[1]}')
        watts = int(watts) if watts == int(watts) else round(watts, 1)
    with _LOCK:
        _write(data_dir / 'pid-settings.json', [{'heater_w': watts}])
    return {'heater_w': watts}


def load_heatups(data_dir):
    return _read(data_dir / 'heatups.json')


def load_flushes(data_dir):
    return _read(data_dir / 'flushes.json')


def record_flush(data_dir, rec, pid=None):
    """Keep one flush recovery (FlushWatch.on_flush) with the PID in effect, the newest FLUSHES_MAX."""
    if not isinstance(rec, dict) or not rec.get('started_at_utc'):
        return False
    row = {k: rec.get(k) for k in ('started_at_utc', 'duration_s', 'target_c', 'pre_c', 'min_c', 'drop_c', 'recover_s', 'settle_s', 'overshoot_c', 'hp_avg', 'hp_saturated_s')}
    row['pid'] = _canon(pid) if pid else current_pid(data_dir)
    with _LOCK:
        rows = [r for r in load_flushes(data_dir) if r.get('started_at_utc') != row['started_at_utc']]
        rows.append(row)
        _write(data_dir / 'flushes.json', rows[-FLUSHES_MAX:])
    return True


def record_pid(data_dir, pid, seen_at=None, source='settings'):
    """Note a PID value as seen now. Returns True when it is a new value (a line is added), False when it equals the newest one
    or is not a PID."""
    value = _canon(pid)
    if not value:
        return False
    with _LOCK:
        rows = load_history(data_dir)
        if rows and rows[-1].get('pid') == value:
            return False
        rows.append({'pid': value, 'seen_at_utc': seen_at or utc_now(), 'source': source})
        _write(data_dir / 'pid-history.json', rows[-HISTORY_MAX:])
        return True


def current_pid(data_dir):
    rows = load_history(data_dir)
    return rows[-1]['pid'] if rows else None


def pid_at(data_dir, when_iso):
    """The PID in effect at a time: {pid, values, seen_since_utc, source, assumed} from the newest value seen at or before it. A time
    before the first value was seen gets that first value with `assumed` True; None when nothing was seen at all (or the time is bad)."""
    when = _ts(when_iso)
    rows = load_history(data_dir)
    if when is None or not rows:
        return None
    best = None
    for row in rows:
        seen = _ts(row.get('seen_at_utc'))
        if seen is not None and seen <= when:
            best = row
    assumed = best is None
    best = best or rows[0]
    return {'pid': best['pid'], 'values': parse_pid(best['pid']), 'seen_since_utc': best['seen_at_utc'], 'source': best.get('source', 'settings'),
            'assumed': assumed}


def record_heatup(data_dir, m, pid=None, finished_at=None):
    """Keep one settled heat-up (HeatupWatch's public measurement) with the PID in effect. Interrupted measurements are not kept."""
    if not isinstance(m, dict) or m.get('state') != 'settled':
        return False
    row = {k: m.get(k) for k in ('started_at_utc', 'mode', 'target_c', 'start_c', 'peak_c', 'overshoot_c', 'settle_s', 'total_s', 'from_start',
                                       'hp_avg', 'hp_max', 'hp_saturated_s')}
    row['finished_at_utc'] = finished_at or utc_now()
    row['pid'] = _canon(pid) if pid else current_pid(data_dir)
    with _LOCK:
        # the same start again (a later rise reopened it) replaces the row
        rows = [r for r in load_heatups(data_dir) if not row['started_at_utc'] or r.get('started_at_utc') != row['started_at_utc']]
        rows.append(row)
        _write(data_dir / 'heatups.json', rows[-HEATUPS_MAX:])
    return True


def record_shot_heater(data_dir, rec):
    """Keep one shot's heater record (ShotHeaterWatch.on_shot), the newest SHOT_HEATER_MAX."""
    if not isinstance(rec, dict) or not rec.get('started_at_utc'):
        return False
    with _LOCK:
        rows = load_shot_heater(data_dir)
        rows.append({k: rec.get(k) for k in ('started_at_utc', 'duration_s', 'hp_avg', 'hp_max', 'hp_saturated_s', 'hp_at_min_temp', 'min_ct')})
        _write(data_dir / 'shot-heater.json', rows[-SHOT_HEATER_MAX:])
    return True


def heater_for_shot(data_dir, when_iso):
    """The heater record of the shot that started at `when_iso` (the machine's clock): the nearest record within SHOT_HEATER_MATCH_S, else None."""
    when = _ts(when_iso)
    if when is None:
        return None
    best, gap = None, None
    for row in load_shot_heater(data_dir):
        started = _ts(row.get('started_at_utc'))
        if started is not None and abs(started - when) <= SHOT_HEATER_MATCH_S and (gap is None or abs(started - when) < gap):
            best, gap = row, abs(started - when)
    return best


def pid_changed_between(data_dir, start_iso, end_iso):
    """Was a different PID value seen between a shot's start and its end?"""
    a, b = pid_at(data_dir, start_iso), pid_at(data_dir, end_iso)
    return bool(a and b and a['pid'] != b['pid'])


REST_KEYS = ('sd', 'p2p', 'mean_error', 'hp_avg', 'n')


def attach_rest(data_dir, started_at_utc, rest):
    """Add the rest ripple measured after a settled heat-up (HeatupWatch.on_rest) to that heat-up's row, found by its start time.
    False when there is no such row or the value is not a dict."""
    if not isinstance(rest, dict):
        return False
    with _LOCK:
        rows = load_heatups(data_dir)
        for row in reversed(rows):
            if row.get('started_at_utc') == started_at_utc:
                row['rest'] = {k: rest.get(k) for k in REST_KEYS}
                _write(data_dir / 'heatups.json', rows)
                return True
    return False


def heatup_before(data_dir, when_iso, max_age_s=HEATUP_BEFORE_S):
    """The last settled heat-up that finished at or before a time, within max_age_s of it; None when there is none."""
    when = _ts(when_iso)
    if when is None:
        return None
    best = None
    for row in load_heatups(data_dir):
        end = _ts(row.get('finished_at_utc'))
        if end is not None and end <= when and when - end <= max_age_s and (best is None or end >= _ts(best['finished_at_utc'])):
            best = row
    return best


def for_shot(data_dir, when_iso):
    """What the Shot Viewer shows for a shot: {pid, values, seen_since_utc, source, heatup, heater}; None when no PID was seen by then
    and no heat-up or heater record fits."""
    found = pid_at(data_dir, when_iso)
    heat = heatup_before(data_dir, when_iso)
    heater = heater_for_shot(data_dir, when_iso)
    if not found and not heat and not heater:
        return None
    return {**(found or {'pid': None, 'values': None, 'seen_since_utc': None, 'source': None, 'assumed': False}), 'heatup': heat, 'heater': heater}


def overview(data_dir):
    """Everything collected, for an export or a later recommendation (GET /api/pid)."""
    return {'history': load_history(data_dir), 'heatups': load_heatups(data_dir), 'shot_heater': load_shot_heater(data_dir), 'flushes': load_flushes(data_dir)}


def read_machine_pid(host, timeout=4):
    """The machine's PID string (GET /api/settings, the `pid` field only); raises on a network or format problem."""
    pid = machine_settings.read(host, timeout=timeout).get('pid')
    if not _canon(pid):
        raise ValueError('the machine sent no PID value')
    return str(pid)


class PidWatch:
    """A link watcher (like HeatupWatch): keeps data/pid-history.json current. It reads the machine's settings in the background at most
    every POLL_S while status messages arrive (and once when asked: after a shot sync), and takes the PID of an autotune result from
    its event. Reads only."""

    def __init__(self, data_dir, host_fn, reader=read_machine_pid, clock=time.monotonic):
        self.data_dir, self.host_fn, self.reader, self.clock = data_dir, host_fn, reader, clock
        self.last_poll = None
        self.busy = False
        self.lock = threading.Lock()

    def __call__(self, msg):
        tp = msg.get('tp')
        if tp == 'evt:autotune-result':
            record_pid(self.data_dir, msg.get('pid'), source='autotune')
        elif tp == 'evt:status':
            self.refresh(False)

    def refresh(self, force=True):
        """Read the machine's PID in a background thread (not more often than POLL_S unless forced; never two at once)."""
        with self.lock:
            now = self.clock()
            if self.busy or (not force and self.last_poll is not None and now - self.last_poll < POLL_S):
                return False
            self.busy, self.last_poll = True, now
        threading.Thread(target=self._run, daemon=True, name='pid-watch').start()
        return True

    def _run(self):
        try:
            host = self.host_fn()
            if host:
                record_pid(self.data_dir, self.reader(host))
        except Exception:
            pass   # the machine is away or old firmware: try again at the next poll
        finally:
            with self.lock:
                self.busy = False
