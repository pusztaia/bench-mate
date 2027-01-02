"""Display uptime (uptime_log.py): sessions from status frames, short silences joined, the display's own uptime counter filling what BenchMate missed."""
import testmode  # noqa: F401
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import uptime_log

now = [1_000_000.0]
asked = []
STATUS = {'tp': 'evt:status'}

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'uptime.json'
    log = uptime_log.UptimeLog(path, ask=lambda: asked.append(1), clock=lambda: now[0])
    assert log.sessions() == []

    def at(t, msg=STATUS):
        now[0] = 1_000_000.0 + t
        log(msg)

    awake, standby = {'tp': 'evt:status', 'm': 1}, {'tp': 'evt:status', 'm': 0}
    at(0, standby)
    at(100)                                    # a frame without a mode keeps the state
    at(100 + uptime_log.GAP_S, awake)          # a silence of exactly the gap is still the same power-on
    assert log.sessions() == [[1_000_000, 1_000_400, 0], [1_000_400, 1_000_400, 1]] and len(asked) == 1
    at(500, awake)
    at(2000, awake)                            # a longer one: a new row, and the counter is asked again
    assert log.sessions() == [[1_000_000, 1_000_400, 0], [1_000_400, 1_000_500, 1], [1_002_000, 1_002_000, 1]] and len(asked) == 2
    at(2010, {'tp': 'res:ota-settings', 'displayUptime': 50})   # booted at 1960: the time before BenchMate saw it is not known
    assert log.sessions()[2:] == [[1_001_960, 1_002_000, None], [1_002_000, 1_002_010, 1]]
    at(2020, {'tp': 'res:ota-settings', 'displayUptime': 2040})   # never rebooted since before the first row: the hole is filled, not known
    filled = [[999_980, 1_000_000, None], [1_000_000, 1_000_400, 0], [1_000_400, 1_000_500, 1], [1_000_500, 1_001_960, None],
              [1_001_960, 1_002_000, None], [1_002_000, 1_002_020, 1]]
    assert log.sessions() == filled, log.sessions()
    for bad in ({'tp': 'res:ota-settings'}, {'tp': 'res:ota-settings', 'displayUptime': 'x'}, {'tp': 'res:ota-settings', 'displayUptime': -1}, {'tp': 'evt:other'}):
        at(2020, bad)
    at(1500)                                   # the clock stepped back: nothing shrinks
    assert log.sessions() == filled
    at(2100)
    assert uptime_log.UptimeLog(path, clock=lambda: now[0]).sessions()[-1] == [1_002_000, 1_002_100, 1]   # saved and read back
    path.write_text('[[5, 9]]', encoding='utf-8')               # a file of 1.6.42
    assert uptime_log.UptimeLog(path).sessions() == [[5, 9, None]]
    path.write_text('{"not": "a list"}', encoding='utf-8')
    assert uptime_log.UptimeLog(path).sessions() == []

print('ok')
