"""LiveHistory: the Dashboard chart's last 5 minutes kept on the server (GET /api/live/history),
from simulated evt:status streams (no machine, no network)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))

import server  # noqa: E402
from server import LiveHistory  # noqa: E402


def status(ct, a=0):
    return {'ct': ct, 'tt': 93, 'pr': 0.1, 'pt': 0, 'fl': 0, 'tf': 0, 'm': 1, 'cw': None, 'sys': {'s': 'ready'},
            'process': {'a': a, 's': 'brew'}}


# 1. one sample per 0.5 s (the newest values win), only the chart's fields, time in ms
h = LiveHistory()
h.observe(status(90), 1000.0, 'm')
h.observe(status(90.5), 1000.2, 'm')   # the second message of the same push (1.9.0 splits it)
h.observe(status(91, a=1), 1000.6, 'm')
snap = h.snapshot(1001.0)
assert snap['now'] == 1001000, snap
assert [s['t'] for s in snap['samples']] == [1000000, 1000600], snap
assert snap['samples'][0]['ct'] == 90.5, snap                       # the newest values of that step
assert snap['samples'][1]['process'] == {'a': 1}, snap
assert 'sys' not in snap['samples'][0] and 'cw' not in snap['samples'][0], snap  # no None, nothing else

# 2. the last 5 minutes only
h = LiveHistory()
for i in range(0, 700):
    h.observe(status(90), 1000.0 + i * 0.5, 'm')
samples = h.snapshot(1000.0 + 699 * 0.5)['samples']
assert samples[0]['t'] >= (1000.0 + 699 * 0.5 - 300) * 1000, samples[0]
assert len(samples) == 601, len(samples)
assert h.snapshot(1000.0 + 699 * 0.5 + 400)['samples'] == []      # a snapshot long after: nothing old shown

# 3. a new machine address starts over
h.observe(status(80), 1400.0, 'other')
assert [s['ct'] for s in h.snapshot(1400.0)['samples']] == [80]

# 4. as a link watcher: only evt:status, from the link's merged status; the route answers without a link
class FakeLink:
    def __init__(self):
        import threading
        self.cond = threading.Condition()
        self.status, self.host = status(93), 'm'

h = LiveHistory(FakeLink())
h({'tp': 'evt:ota-progress'})
assert h.snapshot()['samples'] == []
h({'tp': 'evt:status'})
assert [s['ct'] for s in h.snapshot()['samples']] == [93]

route = server.Handler._route(server.Handler.GET_ROUTES, '/api/live/history')
assert route[0] is server.Handler.get_live_history, route


class NoHistory:
    server = object()


assert server.Handler.get_live_history(NoHistory(), '')['samples'] == []
print('live history OK')
