"""The machine's pump flow model (1.5.11): Settings -> Machine -> Pump flow of the GaggiMate, read for the Diagnose PID section.

The firmware keeps it as one comma separated string, `pumpModelCoeffs` ("pmc"): two values are the flow at 1 bar and at 9 bar (ml/s, the
default is "10.205,5.521"), four values are a cubic a, b, c, d of the pressure. Either way it is the most the pump can give at a pressure
(full drive); the machine sets the real flow as a share of it. GET /api/machine/pump-model reads that one field from GET /api/settings and
passes on nothing else of the machine's settings. Nothing here writes to the GaggiMate.

History (1.5.12): data/pump-history.json keeps every value BenchMate has seen, oldest first: {coeffs, seen_at_utc, source}; a new line only when the value
changed. Like the PID history it is dated from when BenchMate saw a change (it looks every POLL_S while connected, after a shot sync and whenever the
Diagnose card reads the machine), so a change made on the machine is dated from the next look. PumpWatch does the background reading."""
from __future__ import annotations

import json
import math
import re
import threading
import time

import machine_settings
from common import base_url, keep_aside, looks_unreachable, unreachable_message, utc_now, write_json

HISTORY_MAX = 200
POLL_S = 60.0            # how often the machine's settings are read while BenchMate is connected
_LOCK = threading.RLock()

_SHAPE = re.compile(r'^\s*-?\d+(\.\d+)?([eE][-+]?\d+)?(\s*,\s*-?\d+(\.\d+)?([eE][-+]?\d+)?){1,3}\s*$')


def clean_coeffs(value):
    """The string when it is two or four plain numbers separated by commas (what the firmware accepts), else None."""
    if not isinstance(value, str) or len(value) > 80 or not _SHAPE.match(value) or value.count(',') not in (1, 3):
        return None
    return ','.join(part.strip() for part in value.split(','))


def pump_model(host):
    """{host, coeffs, reported, machine_error}: coeffs is the machine's string (None when the firmware sends none, or a damaged one)."""
    out = {'host': base_url(host).rstrip('/'), 'coeffs': None, 'reported': False, 'machine_error': None}
    try:
        data = machine_settings.read(host)
    except Exception as e:
        out['machine_error'] = unreachable_message(host) if looks_unreachable(e) else str(e)
        return out
    if 'pumpModelCoeffs' in data:
        out['reported'] = True
        out['coeffs'] = clean_coeffs(data.get('pumpModelCoeffs'))
    return out


def canon(value):
    """'10.205, 5.521' -> '10.205,5.521' (numbers in their short form); None when it is not a pump model value."""
    c = clean_coeffs(value)
    if not c or not all(math.isfinite(float(x)) for x in c.split(',')):   # 1e999 is inf
        return None
    return ','.join(f'{float(x):g}' for x in c.split(','))


def _read(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        keep_aside(path)   # keep what cannot be read: the next write must not replace it with one row
        return []
    return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def load_history(data_dir):
    return _read(data_dir / 'pump-history.json')


def record(data_dir, coeffs, seen_at=None, source='settings'):
    """Note a pump model value as seen now. True when it is a new value (a line is added), False when it equals the newest one or is not one."""
    value = canon(coeffs)
    if not value:
        return False
    with _LOCK:
        rows = load_history(data_dir)
        if rows and rows[-1].get('coeffs') == value:
            return False
        rows.append({'coeffs': value, 'seen_at_utc': seen_at or utc_now(), 'source': source})
        path = data_dir / 'pump-history.json'
        write_json(path, rows[-HISTORY_MAX:], indent=1)
        return True


def history(data_dir):
    """GET /api/pump/history: {rows (oldest first), current (the newest row or None)}."""
    rows = load_history(data_dir)
    return {'rows': rows, 'current': rows[-1] if rows else None}


def read_machine_coeffs(host, timeout=4):
    """The machine's pump model string; raises on a network problem or when the firmware reports none."""
    value = clean_coeffs(machine_settings.read(host, timeout=timeout).get('pumpModelCoeffs'))
    if not value:
        raise ValueError('the machine sent no pump flow model')
    return value


class PumpWatch:
    """A link watcher (like PidWatch): keeps data/pump-history.json current. It reads the machine's settings in the background at most every
    POLL_S while status messages arrive (and once when asked: after a shot sync). Reads only."""

    def __init__(self, data_dir, host_fn, reader=read_machine_coeffs, clock=time.monotonic):
        self.data_dir, self.host_fn, self.reader, self.clock = data_dir, host_fn, reader, clock
        self.last_poll = None
        self.busy = False
        self.lock = threading.Lock()

    def __call__(self, msg):
        if msg.get('tp') == 'evt:status':
            self.refresh(False)

    def refresh(self, force=True):
        """Read the machine's value in a background thread (not more often than POLL_S unless forced; never two at once)."""
        with self.lock:
            now = self.clock()
            if self.busy or (not force and self.last_poll is not None and now - self.last_poll < POLL_S):
                return False
            self.busy, self.last_poll = True, now
        threading.Thread(target=self._run, daemon=True, name='pump-watch').start()
        return True

    def _run(self):
        try:
            host = self.host_fn()
            if host:
                record(self.data_dir, self.reader(host))
        except Exception:
            pass   # the machine is away or old firmware: try again at the next poll
        finally:
            with self.lock:
                self.busy = False
