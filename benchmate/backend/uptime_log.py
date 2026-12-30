"""Display uptime: when the machine's display was powered on (standby counts), kept in data/uptime.json as [[start_s, end_s], ...] (epoch seconds).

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
            self.data = [[int(a), int(b)] for a, b in data] if isinstance(data, list) else []
        except (OSError, ValueError, TypeError):
            self.data = []

    def __call__(self, msg):
        tp = msg.get('tp')
        if tp == 'evt:status':
            self._seen()
        elif tp == 'res:ota-settings':
            up = msg.get('displayUptime')
            if isinstance(up, (int, float)) and up >= 0:
                self._booted(int(up))

    def sessions(self):
        with self.lock:
            return [list(s) for s in self.data]

    def _seen(self):
        now = int(self.clock())
        with self.lock:
            new = not self.data or now - self.data[-1][1] > GAP_S
            if new:
                self.data.append([now, now])
            else:
                self.data[-1][1] = max(self.data[-1][1], now)
            ask, self.asked = new or not self.asked, True
            if new or now - self.saved >= SAVE_S:
                self._save(now)
        if ask and self.ask:
            self.ask()

    def _booted(self, up):
        now = int(self.clock())
        boot = now - up
        with self.lock:
            if not self.data or now - self.data[-1][1] > GAP_S:
                self.data.append([now, now])
            start, end = self.data.pop()
            start, end = min(start, boot), max(end, now)
            while self.data and self.data[-1][1] >= boot - SAVE_S:   # seen after this boot (its end may be up to SAVE_S stale): the same power-on
                start = min(start, self.data.pop()[0])
            self.data.append([start, end])
            self._save(now)

    def _save(self, now):
        self.saved = now
        try:
            _atomic_write(self.path, json.dumps(self.data, separators=(',', ':')).encode())
        except OSError:
            pass   # kept in memory, written with the next save
