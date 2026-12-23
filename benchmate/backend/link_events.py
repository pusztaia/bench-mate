"""The connection log (1.5.27): when the link to the machine went quiet, for how long, and whether the machine or BenchMate itself was to blame.

The machine sends a status frame about every 500 ms. The link (machine_ws.MachineLink) tells this module every time a frame arrives after a silence of GAP_S or
more, when it reconnects because of a silence (STALE_S) and when its reader stops by itself. Next to that a thread checks, every 0.5 s, whether it was woken
on time: a sleep that overshoots by LAG_S or more means BenchMate's own process was held up (a throttled CPU quota, a stall), not the machine. A silence
that overlaps such a hold-up is marked `app`, any other `machine` (the machine, its Wi-Fi or the network). Each event also carries what was asked in those
seconds: the requests browsers made to BenchMate (`in`), the ones BenchMate made to the machine (`out`) and the ones the proxy port passed on (`proxy`),
so a burst of requests to the machine shows next to the silence. Firmware 1.10.0 also reports the controller link in every status frame (`lnk` ble / uart, `rssi`, `lat`
the round trip in ms, `rtx` frames resent since boot): an event carries it (`link`: the signal, the latency now and before, the frames resent during the silence), so a silence on a
weak Bluetooth link can be told from one on a good link.

Kept in data/link-events.json (the newest MAX_EVENTS). Read only: nothing here talks to the machine."""
from __future__ import annotations

import collections
import json
import re
import threading
import time
from datetime import UTC, datetime, timedelta

from common import _atomic_write, utc_now

GAP_S = 3.0          # a silence of the machine at least this long is recorded when it ends
LAG_S = 1.0          # BenchMate's own thread late by at least this much is recorded
LAG_TICK_S = 0.5
LINK_FIELDS = ('lnk', 'rssi', 'lat', 'rtx')   # evt:status fields of firmware 1.10.0
LINK_SAMPLE_S = 2.0
MAX_EVENTS = 300
KINDS = ('gap', 'stale', 'drop', 'lag')
_ID_LIKE = re.compile(r'\d|\.json$|\.slog$')


def short_path(path):
    """A request path without its query and with the last segment of a long /api path (a shot file, an id) as `*`, so the same kind of request counts together."""
    path = str(path or '').split('?', 1)[0]
    if not path.startswith('/api/'):
        return 'page files'
    parts = path.split('/')
    if len(parts) > 3 and _ID_LIKE.search(parts[-1]):
        parts[-1] = '*'
    return '/'.join(parts)


class LinkEvents:
    def __init__(self, path=None):
        self.path = path                   # data/link-events.json; None keeps the events in memory only (tests)
        self.lock = threading.Lock()
        self.events = []                   # oldest first
        self.requests = collections.deque(maxlen=400)   # (monotonic time, 'in' | 'out' | 'proxy', short path)
        self.lags = collections.deque(maxlen=50)        # (monotonic time it ended, seconds)
        self.link_now = {}                               # the latest controller link facts (merged over the frames)
        self.link_samples = collections.deque(maxlen=90)  # (monotonic time, link facts), one every LINK_SAMPLE_S
        self._lag_thread = None

    # -- the file ---------------------------------------------------------------------
    def configure(self, path):
        self.path = path
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(data, list):
                with self.lock:
                    self.events = [e for e in data if isinstance(e, dict)][-MAX_EVENTS:]
        except (OSError, ValueError):
            pass

    def _save(self):
        if self.path is None:
            return
        try:
            _atomic_write(self.path, json.dumps(self.events, ensure_ascii=False).encode('utf-8'))
        except OSError:
            pass   # a log that cannot be written must never disturb the link

    def record(self, kind, **fields):
        event = {'at': utc_now(), 'kind': kind, **{k: v for k, v in fields.items() if v not in (None, '', [])}}
        with self.lock:
            self.events.append(event)
            del self.events[:-MAX_EVENTS]
            self._save()
        return event

    # -- what was asked ---------------------------------------------------------------
    def note_request(self, direction, path):
        self.requests.append((time.monotonic(), direction, short_path(path)))

    def requests_between(self, start, end, limit=6):
        """['3× in /api/shots/*', '2× out /api/settings', ...] for the requests noted in [start, end] (monotonic), the most frequent first."""
        count = collections.Counter((d, p) for t, d, p in list(self.requests) if start <= t <= end)
        return [f'{n}× {d} {p}' for (d, p), n in count.most_common(limit)]

    # -- the controller link (firmware 1.10.0) ----------------------------------------
    def note_link(self, msg):
        """An evt:status frame: keep the controller link facts it carries (a firmware before 1.10.0 sends none: nothing is kept)."""
        fields = {k: msg[k] for k in LINK_FIELDS if k in msg}
        if not fields:
            return
        now = time.monotonic()
        self.link_now = {**self.link_now, **fields}
        if not self.link_samples or now - self.link_samples[-1][0] >= LINK_SAMPLE_S:
            self.link_samples.append((now, dict(self.link_now)))

    def link_around(self, start):
        """The controller link as it is now, with what it was before `start` (monotonic): {'link': 'ble', 'rssi_dbm': -52, 'latency_ms': 152, 'latency_before_ms': 40, 'resent': 3}; None when the firmware reports none."""
        now = dict(self.link_now)
        if not now:
            return None
        before = next((facts for t, facts in reversed(list(self.link_samples)) if t <= start), {})
        out = {}
        if now.get('lnk') in ('ble', 'uart', 'none'):
            out['link'] = now['lnk']
        if now.get('lnk') == 'ble' and isinstance(now.get('rssi'), (int, float)) and now['rssi'] != 0:
            out['rssi_dbm'] = int(now['rssi'])
        if isinstance(now.get('lat'), (int, float)) and now['lat'] >= 0:
            out['latency_ms'] = int(now['lat'])
        if isinstance(before.get('lat'), (int, float)) and before['lat'] >= 0:
            out['latency_before_ms'] = int(before['lat'])
        if isinstance(now.get('rtx'), int) and isinstance(before.get('rtx'), int) and now['rtx'] >= before['rtx']:
            out['resent'] = now['rtx'] - before['rtx']   # frames the controller link had to send again while it was quiet
        return out or None

    # -- the events -------------------------------------------------------------------
    def gap(self, seconds, ended):
        """The machine was silent for `seconds` and has just sent a frame again (`ended`: the monotonic time of it)."""
        start = ended - seconds
        held_up = any(end >= start - LAG_TICK_S and end - s <= ended + LAG_TICK_S for end, s in list(self.lags))
        return self.record('gap', seconds=round(seconds, 1), cause='app' if held_up else 'machine',
                           requests=self.requests_between(start - 1.0, ended), link=self.link_around(start))

    def stale(self, seconds):
        now = time.monotonic()
        return self.record('stale', seconds=round(seconds, 1), requests=self.requests_between(now - seconds - 1.0, now), link=self.link_around(now - seconds))

    def drop(self, detail):
        now = time.monotonic()
        return self.record('drop', detail=detail, requests=self.requests_between(now - 3.0, now), link=self.link_around(now - 3.0))

    def start_lag_watch(self):
        if self._lag_thread is not None:
            return
        self._lag_thread = threading.Thread(target=self._lag_loop, daemon=True, name='link-lag-watch')
        self._lag_thread.start()

    def _lag_loop(self):
        last = time.monotonic()
        while True:
            time.sleep(LAG_TICK_S)
            now = time.monotonic()
            late = now - last - LAG_TICK_S
            last = now
            if late >= LAG_S:
                self.lags.append((now, late))
                self.record('lag', seconds=round(late, 1), requests=self.requests_between(now - late - LAG_TICK_S - 1.0, now))

    # -- reading ----------------------------------------------------------------------
    def recent(self, limit=40):
        with self.lock:
            return list(reversed(self.events[-max(1, min(int(limit), MAX_EVENTS)):]))

    def summary(self, hours=24):
        """Counts of the events in the last `hours`: {'gap': n, 'machine': n, 'app': n, 'stale': n, 'drop': n, 'lag': n, 'longest_s': x}."""
        since = (datetime.now(UTC) - timedelta(hours=hours)).isoformat().replace('+00:00', 'Z')
        with self.lock:
            rows = [e for e in self.events if e.get('at', '') >= since]
        out = {k: sum(1 for e in rows if e['kind'] == k) for k in KINDS}
        out['machine'] = sum(1 for e in rows if e['kind'] == 'gap' and e.get('cause') == 'machine')
        out['app'] = sum(1 for e in rows if e['kind'] == 'gap' and e.get('cause') == 'app')
        out['longest_s'] = max([e.get('seconds', 0) for e in rows if e['kind'] == 'gap'] or [0])
        return out


EVENTS = LinkEvents()
