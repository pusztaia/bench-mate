"""The machine's settings (GET /api/settings), shared (1.5.16).

Several things read this one answer: the PID value (PidWatch), the pump flow model, the cleaning schedule, and each page that shows them. The settings are a big
JSON the ESP32 builds on every request, and a burst of requests to the machine (opening the Diagnose page asked for them three times, besides the shot notes
and the live sample) can leave its websocket silent for seconds, which BenchMate reads as a dead link. So the answer is kept for MAX_AGE_S and every caller
shares it; callers that arrive together wait for the one read. Read only: nothing here writes to the machine."""
from __future__ import annotations

import json
import threading
import time
from urllib.parse import urljoin

import net_guard
import netio
from common import base_url

MAX_AGE_S = 10.0
_cache = {}   # host -> (monotonic time of the read, the settings dict)
_lock = threading.Lock()


def read(host, timeout=4, max_age=None):
    """The machine's settings as a dict ({} when the answer is not an object); raises on a network or format problem (an error is never kept).
    `max_age` seconds old at most; test mode keeps nothing, so each test sees its own answers."""
    if max_age is None:
        max_age = 0.0 if net_guard.active() else MAX_AGE_S
    key = str(host)
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < max_age:
            return hit[1]
        data = json.loads(netio.http_get(urljoin(base_url(host), 'api/settings'), timeout=timeout, retries=1).decode('utf-8'))
        data = data if isinstance(data, dict) else {}
        _cache[key] = (time.monotonic(), data)
        return data
