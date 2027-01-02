"""Which firmware each shot was pulled with. The machine's shot file does not say, so data/firmware.json keeps when each version was seen:
[{display, controller, first_s, last_s}, ...] (epoch seconds, oldest first; a row grows while the same versions are seen again).

A link watcher of every res:ota-settings; the server asks for one after every shot sync. A shot's version is known when it was seen right after the
shot, or the same one before and after it. Read only."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

from common import keep_aside, write_json

AFTER_S = 180   # the sync after a shot may come this late (BrewEndSync's last try on an older firmware is at 150 s)


def _text(v):
    return v.strip()[:64] or None if isinstance(v, str) else None


class FirmwareLog:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock
        self.lock = threading.Lock()
        self.rows = []
        try:
            self.rows = [{'display': str(r['display']), 'controller': _text(r.get('controller')), 'first_s': int(r['first_s']), 'last_s': int(r['last_s'])}
                         for r in json.loads(path.read_text(encoding='utf-8'))]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            keep_aside(path)

    def __call__(self, msg):
        if msg.get('tp') != 'res:ota-settings' or not _text(msg.get('displayVersion')):
            return
        seen = {'display': _text(msg['displayVersion']), 'controller': _text(msg.get('controllerVersion'))}
        now = int(self.clock())
        with self.lock:
            last = self.rows[-1] if self.rows else None
            if last and {k: last[k] for k in seen} == seen:
                last['last_s'] = max(last['last_s'], now)
            else:
                self.rows.append({**seen, 'first_s': now, 'last_s': now})
            write_json(self.path, self.rows)

    def for_shot(self, start_iso, duration_s):
        """{display, controller} of the shot that started at `start_iso` (the machine's clock), None when it is not known."""
        try:
            start = datetime.fromisoformat(str(start_iso)).timestamp()
            end = start + float(duration_s or 0)
        except (TypeError, ValueError):
            return None
        with self.lock:
            row = next((r for r in self.rows if r['last_s'] >= start and r['first_s'] <= end + AFTER_S), None)
        return {k: row[k] for k in ('display', 'controller')} if row else None
