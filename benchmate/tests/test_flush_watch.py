"""FlushWatch: the recovery after a flush or a backflush (the dip, the seconds until the temperature is back, the overshoot, the heater's work)
from simulated evt:status streams, and its record in data/flushes.json (no machine, no network).
"""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))

import pid_log  # noqa: E402
from live_watch import FlushWatch  # noqa: E402


def feed(w, samples, t0=0.0, gen=1, step=0.5):
    """samples: (ct, tt, mode, process) every `step` seconds, process = None | 'flush' | 'shot' (+ hp as the 5th item); returns the next time."""
    t = t0
    for s in samples:
        ct, tt, m, proc = s[:4]
        status = {'ct': ct, 'tt': tt, 'm': m}
        if proc:
            status['process'] = {'a': 1, 'u': 1 if proc == 'flush' else 0}
        else:
            status['process'] = {'a': 0, 'u': 1}   # the finished flush stays as the last process
        if len(s) > 4:
            status['hp'] = s[4]
        w.observe(status, t, gen, f'2026-12-24T09:00:{int(t) % 60:02d}Z')
        t += step
    return t


def idle(ct, seconds, tt=93, m=1):
    return [(ct, tt, m, None, 10)] * int(seconds / 0.5)


def run_flush(w, back_after=40, flush_s=10, over=1.4):
    """idle at 93, a flush of `flush_s` s that cools to 88, a climb from there towards 92.5 in `back_after` s, a rise to 93 + over, then idle."""
    got = []
    w.on_flush = got.append
    t = feed(w, idle(93.0, 20))
    t = feed(w, [(93 - 5 * i / (2 * flush_s), 93, 1, 'flush', 5) for i in range(int(flush_s * 2))], t)
    n = int(back_after * 2)
    t = feed(w, [(88 + 4.5 * i / n, 93, 1, None, 100) for i in range(n)], t)           # up to 92.5 = within 1 °C: back at the end
    t = feed(w, [(92.5 + (93 + over - 92.5) * i / 20, 93, 1, None, 60) for i in range(21)], t)
    t = feed(w, idle(93.0 + over, 130, 93), t)
    return got, t


# 1. one flush: dip 5 °C, back within 1 °C 40 s after it, overshoot 1.4 °C
w = FlushWatch()
got, t = run_flush(w)
assert len(got) == 1, got
r = got[0]
assert r['drop_c'] == 5.0 and r['target_c'] == 93.0 and r['pre_c'] == 93.0, r
assert 34 <= r['recover_s'] <= 38, r   # 92.0 (1 °C under the target) is reached at ~36 s of the climb
assert r['overshoot_c'] == 1.4, r
assert r['settle_s'] is None, r   # 94.4 stays above the 1 °C band: back (from below) but never settled
assert 9 <= r['duration_s'] <= 10.5, r
assert r['hp_saturated_s'] >= 30 and 20 <= r['hp_avg'] <= 100, r   # the climb at full power

# 1b. a small overshoot (0.5 °C) stays in the band: settled at once on the way up
w = FlushWatch()
got, t = run_flush(w, over=0.5)
assert len(got) == 1 and got[0]['overshoot_c'] == 0.5 and 34 <= got[0]['settle_s'] <= 38, got

# 2. a flush shorter than MIN_S (3 s) is not kept, one of exactly 3 s is
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(91.0, 93, 1, 'flush', 100)] * 7, t)
t = feed(w, [(93.0, 93, 1, None, 20)] * 300, t)
assert len(got) == 1 and got[0]['duration_s'] == 3.0, got

# 2b. shorter than MIN_S
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(91.0, 93, 1, 'flush', 100)] * 6, t)
t = feed(w, [(93.0, 93, 1, None, 20)] * 300, t)
assert got == [], got

# 3. a shot during the recovery ends it: no record (the temperature was not back yet)
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(90.0, 93, 1, 'flush', 100)] * 20, t)
t = feed(w, [(89.5, 93, 1, None, 100)] * 20, t)
t = feed(w, [(89.8, 93, 1, 'shot', 100)] * 20, t)
t = feed(w, idle(93.0, 200), t)
assert got == [], got

# 4. no recovery within GIVE_UP_S: dropped, and standby ends it too
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(85.0, 93, 1, 'flush', 100)] * 20, t)
t = feed(w, [(85.0, 93, 1, None, 100)] * 700, t)
assert got == [], got
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(85.0, 93, 1, 'flush', 100)] * 20, t)
t = feed(w, [(85.0, 93, 0, None, 0)] * 10, t)
assert got == [], got

# 5. a shot is not a flush; a flush already running when the stream appears is skipped
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(91.0, 93, 1, 'shot', 100)] * 60, t)
t = feed(w, idle(93.0, 200), t)
assert got == [], got
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, [(90.0, 93, 1, 'flush', 100)] * 20)
t = feed(w, idle(93.0, 200), t)
assert got == [], got

# 6. a second flush while the first one recovers: the first is not kept (not back), the second is, from the first one's start temperature
w = FlushWatch()
got = []
w.on_flush = got.append
t = feed(w, idle(93.0, 10))
t = feed(w, [(91.0, 93, 1, 'flush', 100)] * 20, t)
t = feed(w, [(90.0, 93, 1, None, 100)] * 10, t)
t = feed(w, [(88.0, 93, 1, 'flush', 100)] * 20, t)
t = feed(w, [(92.5, 93, 1, None, 80)] * 20, t)
t = feed(w, idle(93.2, 130), t)
assert len(got) == 1 and got[0]['pre_c'] == 93.0 and got[0]['min_c'] == 88.0, got

# 7. the record is kept with the PID in effect, replaced by the same start, bounded
with tempfile.TemporaryDirectory() as d:
    data = Path(d)
    pid_log.record_pid(data, '58.397,1.027,249.055,0.23', '2026-12-01T06:00:00Z')
    row = {'started_at_utc': '2026-12-24T09:00:20Z', 'duration_s': 10.0, 'target_c': 93.0, 'pre_c': 93.0, 'min_c': 88.0, 'drop_c': 5.0,
           'recover_s': 40, 'overshoot_c': 1.4, 'hp_avg': 80.0, 'hp_saturated_s': 35}
    assert pid_log.record_flush(data, row) is True
    assert pid_log.record_flush(data, {**row, 'recover_s': 41}) is True   # the same start: replaced
    assert pid_log.record_flush(data, {'duration_s': 5}) is False       # no start time: refused
    rows = pid_log.load_flushes(data)
    assert len(rows) == 1 and rows[0]['recover_s'] == 41 and rows[0]['pid'] == '58.397,1.027,249.055,0.23', rows
    assert pid_log.overview(data)['flushes'] == rows
    for i in range(pid_log.FLUSHES_MAX + 5):
        pid_log.record_flush(data, {**row, 'started_at_utc': f'2026-12-25T09:{i // 60:02d}:{i % 60:02d}Z'})
    assert len(pid_log.load_flushes(data)) == pid_log.FLUSHES_MAX

print('flush watch ok')
