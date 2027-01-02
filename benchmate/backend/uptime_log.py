"""Display uptime: when the machine's display was powered on, awake or in standby, kept in data/uptime.json as [[start_s, end_s, state], ...]
(epoch seconds; state 1 awake, 0 standby mode, null not known). Rows that touch are one power-on; a change of state starts a new row.

A link watcher: a status frame means the display is on. A silence of up to GAP_S is the same session. The display's own counter (`displayUptime` of
res:ota-settings, nightly firmware after 1.10.0-20) moves a session's start back to the boot and joins what BenchMate missed. Read only."""
from __future__ import annotations

import json
import threading
import time

from common import _atomic_write

GAP_S = 300     # shortcut: without the counter a Wi-Fi outage longer than this reads as "off"
SAVE_S = 60


def asker(link):
    """Ask the display for its uptime counter in the background; the answer reaches the watcher like any message."""
    def run():
        try:
            link.request({'tp': 'req:ota-settings'}, 'res:ota-settings', timeout=6)   # read only
        except Exception:
            pass   # no answer (the machine left again, old firmware): the session simply starts when it was first seen
    return lambda: threading.Thread(target=run, daemon=True, name='uptime-ask').start()


class UptimeLog:
    def __init__(self, path, ask=None, clock=time.time):
        self.path, self.ask, self.clock = path, ask, clock
        self.lock = threading.Lock()
        self.saved = 0.0
        self.asked = False
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            rows = data if isinstance(data, list) else []
            self.data = [[int(r[0]), int(r[1]), r[2] if len(r) > 2 and r[2] in (0, 1) else None] for r in rows]   # two columns: 1.6.42 to 1.6.49
        except (OSError, ValueError, TypeError, IndexError, KeyError):
            self.data = []

    def __call__(self, msg):
        tp = msg.get('tp')
        if tp == 'evt:status':
            mode = msg.get('m')
            self._seen(None if mode is None else int(mode != 0))   # mode 0 is standby
        elif tp == 'res:ota-settings':
            up = msg.get('displayUptime')
            if isinstance(up, (int, float)) and up >= 0:
                self._booted(int(up))

    def sessions(self):
        with self.lock:
            return [list(s) for s in self.data]

    def _seen(self, state):
        now = int(self.clock())
        with self.lock:
            new = not self.data or now - self.data[-1][1] > GAP_S
            changed = new
            if new:
                self.data.append([now, now, state])
            else:
                last = self.data[-1]
                last[1] = max(last[1], now)
                if state is not None and state != last[2]:   # a frame without a mode keeps the state
                    self.data.append([last[1], last[1], state])
                    changed = True
            ask, self.asked = new or not self.asked, True
            if changed or now - self.saved >= SAVE_S:
                self._save(now)
        if ask and self.ask:
            self.ask()

    def _booted(self, up):
        """The display has been on since now - up: fill what BenchMate did not see since then, with the state not known."""
        now = int(self.clock())
        boot = now - up
        with self.lock:
            if not self.data or now - self.data[-1][1] > GAP_S:
                self.data.append([now, now, None])
            i = next(i for i, r in enumerate(self.data) if r[1] >= boot - SAVE_S)   # seen after this boot (its end may be up to SAVE_S stale)
            rows, seen = self.data[:i], self.data[i][1] if self.data[i][0] < boot else boot
            for row in self.data[i:]:
                if row[0] > seen:
                    rows.append([seen, row[0], None])
                rows.append(row)
                seen = max(seen, row[1])
            rows[-1][1] = max(rows[-1][1], now)
            self.data = rows
            self._save(now)

    def _save(self, now):
        self.saved = now
        try:
            _atomic_write(self.path, json.dumps(self.data, separators=(',', ':')).encode())
        except OSError:
            pass   # kept in memory, written with the next save
