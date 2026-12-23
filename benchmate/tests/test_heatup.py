"""HeatupWatch: the overshoot past a new target and the time until the temperature is stable there,
import testmode  # noqa: F401  (first: no connection off this computer)
from simulated evt:status streams (no machine, no network)."""
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))

from server import HeatupWatch  # noqa: E402
import pid_log  # noqa: E402
from live_watch import ShotHeaterWatch  # noqa: E402


def feed(w, samples, t0=0.0, gen=1, step=0.5):
    """samples: (ct, tt, mode[, shot[, hp]]) every `step` seconds from t0; returns the next time."""
    t = t0
    for s in samples:
        ct, tt, m = s[:3]
        status = {'ct': ct, 'tt': tt, 'm': m, 'process': {'a': 1 if len(s) > 3 and s[3] else 0}}
        if len(s) > 4:
            status['hp'] = s[4]
        w.observe(status, t, gen, 'now')
        t += step
    return t


def steady(ct, tt, m, seconds, step=0.5):
    return [(ct, tt, m)] * int(seconds / step)


# 1. heat-up from 25 °C to 93 °C: overshoot to 95.2, back within ±0.5 at t=120 s, stable 30 s
w = HeatupWatch()
rise = [(25 + (95.2 - 25) * i / 160, 93, 1) for i in range(160)]           # 0 .. 80 s: up to 95.2
fall = [(95.2 - (95.2 - 93.3) * i / 80, 93, 1) for i in range(1, 81)]      # 80 .. 120 s: down to 93.3
t = feed(w, rise + fall)
snap = w.snapshot(t)
assert snap['current'] and snap['current']['state'] == 'settling', snap
assert snap['current']['overshoot_c'] == 2.2, snap['current']
assert 39 <= snap['current']['since_peak_s'] <= 41, snap['current']  # settling: the time since the peak
t = feed(w, steady(93.1, 93, 1, 31), t)
snap = w.snapshot(t)
assert snap['current'] is None, snap
last = snap['last']
assert last['state'] == 'settled' and last['overshoot_c'] == 2.2 and last['target_c'] == 93.0, last
assert 34 <= last['settle_s'] <= 40, last            # peak at 80 s, into the band (≤ 93.5) at ~116 s
assert 112 <= last['total_s'] <= 121, last           # from the start of the heat-up
assert last['from_start'] is False                   # BenchMate began to watch while it was heating

assert snap['last']['state'] == 'settled'
# every settled heat-up is handed to on_settled (the PID data keeps it); a callback that fails changes nothing
w = HeatupWatch()
got = []
w.on_settled = got.append
t = feed(w, rise + fall)
t = feed(w, steady(93.1, 93, 1, 31), t)
assert len(got) == 1 and got[0]['state'] == 'settled' and got[0]['overshoot_c'] == 2.2 and got[0]['settle_s'] is not None, got
# the callbacks run after the lock is released: one may read the watch (a plain Lock would deadlock), and a slow one holds nobody up
w = HeatupWatch()
seen = []
t_end = [0.0]
w.on_curve = lambda rec: seen.append('curve')
w.on_settled = lambda m: seen.append(('settled', w.snapshot(t_end[0])['last']['state']))   # snapshot inside the callback
t = feed(w, rise + fall)
t_end[0] = t + 31
t = feed(w, steady(93.1, 93, 1, 31), t)
assert seen == ['curve', ('settled', 'settled')], seen   # in order, and the snapshot did not block
w = HeatupWatch()
w.on_settled = lambda m: 1 / 0
t = feed(w, rise + fall)
t = feed(w, steady(93.1, 93, 1, 31), t)
assert w.snapshot(t)['last']['state'] == 'settled'

# 2. a slow approach without overshoot: overshoot 0, settles when it enters the band
w = HeatupWatch()
t = feed(w, steady(93, 93, 1, 5))                    # steady: nothing measured
assert w.snapshot(t)['current'] is None and w.snapshot(t)['last'] is None
t = feed(w, [(93, 96, 1)], t)                        # a profile with 96 °C selected
t = feed(w, [(93 + 2.6 * i / 60, 96, 1) for i in range(60)], t)
t = feed(w, steady(95.7, 96, 1, 31), t)
last = w.snapshot(t)['last']
assert last['state'] == 'settled' and last['overshoot_c'] == 0.0 and last['from_start'] is True, last
assert last['settle_s'] == 0 and 20 <= last['total_s'] <= 31, last  # no peak: stable when it entered the band

# 3. a shot during the heat-up interrupts it; the recovery after a shot is not measured
w = HeatupWatch()
t = feed(w, [(60 + i * 0.2, 93, 1) for i in range(40)])
assert w.snapshot(t)['current']['state'] == 'settling'
t = feed(w, [(70, 93, 1, True)] * 10, t)
snap = w.snapshot(t)
assert snap['current'] is None and snap['last']['state'] == 'interrupted' and 'shot' in snap['last']['reason'], snap
t = feed(w, [(86, 93, 1)] * 20, t)                    # 7 °C below right after the shot: no new measurement
assert w.snapshot(t)['current'] is None

# 4. standby interrupts; brew again from a cold boiler starts a new one
w = HeatupWatch()
t = feed(w, [(40, 93, 1)] * 4)
t = feed(w, [(40, 93, 0)] * 4, t)
assert w.snapshot(t)['last']['reason'] == 'the machine went to standby'
t = feed(w, [(41, 93, 1)] * 4, t)
assert w.snapshot(t)['current']['start_c'] == 41.0

# 5. steam -> brew: approached from above, overshoot is the dip below the target
w = HeatupWatch()
t = feed(w, steady(145, 145, 2, 5))
t = feed(w, [(145 - (145 - 91.5) * i / 100, 93, 1) for i in range(101)], t)
t = feed(w, [(91.5 + 1.3 * i / 20, 93, 1) for i in range(21)], t)
t = feed(w, steady(92.9, 93, 1, 31), t)
last = w.snapshot(t)['last']
assert last['state'] == 'settled' and last['overshoot_c'] == 1.5 and last['peak_c'] == 91.5, last
assert 6 <= last['settle_s'] <= 10, last             # from the dip (peak) back up into the band

# 6. a gap in the status stream (the link was closed) interrupts it
w = HeatupWatch()
t = feed(w, [(50, 93, 1)] * 4)
t = feed(w, [(80, 93, 1)] * 2, t + 60)
snap = w.snapshot(t)
assert snap['last']['state'] == 'interrupted' and snap['current']['from_start'] is False, snap

# 7. 'stable' (the Start shot button): Brew, no shot, within the band for 30 s
w = HeatupWatch()
t = feed(w, steady(93.2, 93, 1, 20))
assert w.snapshot(t)['stable'] is False and 19 <= w.snapshot(t)['stable_s'] <= 20
t = feed(w, steady(93.2, 93, 1, 12), t)
assert w.snapshot(t)['stable'] is True
t = feed(w, [(93.8, 93, 1)], t)                      # out of the band: starts again
assert w.snapshot(t)['stable'] is False and w.snapshot(t)['stable_s'] is None
t = feed(w, steady(93.0, 93, 1, 31), t)
assert w.snapshot(t)['stable'] is True
t = feed(w, [(92.8, 93, 1, True)], t)                # a shot runs: not 'stable'
assert w.snapshot(t)['stable'] is False
t = feed(w, steady(93.0, 145, 2, 1), t)              # steam: not 'stable'
assert w.snapshot(t)['stable'] is False
w = HeatupWatch()
t = feed(w, steady(93.0, 93, 1, 31))
assert w.snapshot(t + 20)['stable'] is False         # no status for a while: not known

# 8. heater power: time-weighted average, maximum and the seconds at full power (hp >= 95) of a settled heat-up
w = HeatupWatch()
got = []
w.on_settled = got.append
ramp = [(25 + 68 * i / 60, 93, 1, False, 100 if i < 40 else 40) for i in range(60)]   # 30 s: 20 s at 100, 10 s at 40
t = feed(w, ramp)
t = feed(w, [(93.1, 93, 1, False, 0)] * 62, t)                                       # in the band, heater off: 31 s
row = got[0]
assert row['hp_max'] == 100 and 19 <= row['hp_saturated_s'] <= 21, row
assert 35 <= row['hp_avg'] <= 45, row                                               # (100*20 + 40*10 + 0*31) / ~61
# no `hp` in the status (an older firmware): the figures are absent, nothing else changes
w = HeatupWatch()
got = []
w.on_settled = got.append
t = feed(w, [(25 + 68 * i / 60, 93, 1) for i in range(60)])
t = feed(w, steady(93.1, 93, 1, 31), t)
assert got[0]['hp_avg'] is None and got[0]['hp_max'] is None and got[0]['hp_saturated_s'] is None and got[0]['state'] == 'settled', got
# a status whose hp is not a number is skipped
w = HeatupWatch()
got = []
w.on_settled = got.append
t = feed(w, [(25 + 68 * i / 60, 93, 1, False, 'x' if i % 2 else float('nan')) for i in range(60)])
t = feed(w, steady(93.1, 93, 1, 31), t)
assert got[0]['hp_avg'] is None and got[0]['state'] == 'settled', got

# 9. the rest ripple: the 60 s after a heat-up settles in Brew (no shot): ct against tt
def settled_watch():
    w = HeatupWatch()
    w.rests = []
    w.on_rest = w.rests.append
    t = feed(w, [(25 + 68 * i / 60, 93, 1) for i in range(60)])
    t = feed(w, steady(93.1, 93, 1, 31), t)
    assert w.snapshot(t)['last']['state'] == 'settled'
    return w, t


def ripple(seconds, ct=(93.2, 92.8), hp=30, step=0.5, mode=1, tt=93, shot=False):
    return [(ct[i % 2], tt, mode, shot, hp) for i in range(int(seconds / step))]


w, t = settled_watch()
t = feed(w, ripple(30), t)
assert w.rests == []                                                                # not yet 60 s
t = feed(w, ripple(31), t)
assert len(w.rests) == 1, w.rests
r = w.rests[0]
assert r['started_at_utc'] == 'now' and r['n'] >= 100 and abs(r['p2p'] - 0.4) < 0.01 and abs(r['sd'] - 0.2) < 0.01, r
assert abs(r['mean_error']) < 0.01 and r['hp_avg'] == 30, r
t = feed(w, ripple(30), t)
assert len(w.rests) == 1                                                            # one window per heat-up
# a signed mean error: the temperature sits below the target
w, t = settled_watch()
t = feed(w, ripple(61, ct=(92.6, 92.8)), t)
assert abs(w.rests[0]['mean_error'] + 0.3) <= 0.01 and 0.2 <= w.rests[0]['p2p'] <= 0.5, w.rests   # (a status or two at 93.1 after the settle)
# dropped: a shot, a mode change, a new target, a gap in the stream
w, t = settled_watch()
t = feed(w, ripple(30), t)
t = feed(w, ripple(5, shot=True), t)
t = feed(w, ripple(61), t)
assert w.rests == [], 'a shot starts: no window'
w, t = settled_watch()
t = feed(w, ripple(30), t)
t = feed(w, ripple(5, mode=2, tt=145, ct=(145, 145)), t)
t = feed(w, ripple(61), t)
assert w.rests == [], 'the mode changed: no window'
w, t = settled_watch()
t = feed(w, ripple(30), t)
t = feed(w, ripple(2, tt=95, ct=(93, 93)), t)
t = feed(w, ripple(61), t)
assert w.rests == [], 'the target changed: no window'
w, t = settled_watch()
t = feed(w, ripple(30), t)
t = feed(w, ripple(61), t + 40)
assert w.rests == [], 'the link was closed for a while: no window'
# too few samples (a slow stream) is not a report; no hp: hp_avg is None
w, t = settled_watch()
t = feed(w, ripple(61, step=5), t, step=5)
assert w.rests == [], w.rests
w, t = settled_watch()
t = feed(w, [(93.2 if i % 2 else 92.8, 93, 1) for i in range(122)], t)
assert len(w.rests) == 1 and w.rests[0]['hp_avg'] is None, w.rests
# a failing callback changes nothing
w, t = settled_watch()
w.on_rest = lambda r: 1 / 0
t = feed(w, ripple(61), t)
assert w.snapshot(t)['last']['state'] == 'settled'

# 10. the heater during a shot (ShotHeaterWatch): average, maximum, seconds at full power, the power at the coldest moment
def shot_status(ct, hp=None, a=1, m=1, u=0):
    s = {'ct': ct, 'tt': 93, 'm': m, 'process': {'a': a, 'u': u}}
    if hp is not None:
        s['hp'] = hp
    return s


def run_shot(w, seconds, t, hp_of, ct_of, **kw):
    if w.last_seen is None:   # the stream was seen idle first (a shot already running when it appears is not recorded)
        w.observe(shot_status(93, 0, a=0), t - 0.5, 1, 'wall')
    for i in range(int(seconds / 0.5)):
        w.observe(shot_status(ct_of(i), hp_of(i), **kw), t, 1, 'wall')
        t += 0.5
    return t


w = ShotHeaterWatch()
w.shots = []
w.on_shot = w.shots.append
t = 0.0
t = run_shot(w, 30, t, lambda i: 100 if i < 20 else 20, lambda i: 93 - min(i, 40) * 0.0625 if i < 40 else 90.5 + (i - 40) * 0.05)   # 10 s at 100 %, dip to 90.5 °C at 20 s
assert w.shots == []                                                                        # still running
w.observe(shot_status(92, 0, a=0), t, 1, 'wall')
assert len(w.shots) == 1, w.shots
s = w.shots[0]
assert s['started_at_utc'] == 'wall' and s['hp_max'] == 100 and 9 <= s['hp_saturated_s'] <= 11, s
assert 44 <= s['hp_avg'] <= 48 and s['min_ct'] == 90.5 and s['hp_at_min_temp'] == 20 and 29 <= s['duration_s'] <= 31, s
# not a shot: a flush or backflush (process.u == 1), another mode, a shot under 5 s, a gap
w = ShotHeaterWatch()
w.shots = []
w.on_shot = w.shots.append
t = run_shot(w, 20, 0.0, lambda i: 50, lambda i: 92, u=1)
w.observe(shot_status(92, 0, a=0), t, 1, 'wall')
t = run_shot(w, 20, t + 1, lambda i: 50, lambda i: 92, m=2)
w.observe(shot_status(92, 0, a=0), t, 1, 'wall')
t = run_shot(w, 4, t + 1, lambda i: 50, lambda i: 92)
w.observe(shot_status(92, 0, a=0), t, 1, 'wall')
assert w.shots == [], w.shots
t = run_shot(w, 10, t + 1, lambda i: 50, lambda i: 92)
t = run_shot(w, 10, t + 60, lambda i: 50, lambda i: 92)                                     # the stream stopped for a minute: no half record
w.observe(shot_status(92, 0, a=0), t, 1, 'wall')
assert w.shots == [], w.shots
# no heater power in the status: the heater figures are None, the temperature figures stay
w = ShotHeaterWatch()
w.shots = []
w.on_shot = w.shots.append
t = run_shot(w, 20, 1.0, lambda i: None, lambda i: 92 - (i % 4) * 0.1)
w.observe(shot_status(92, a=0), t, 1, 'wall')
assert w.shots[0]['hp_avg'] is None and w.shots[0]['hp_at_min_temp'] is None and w.shots[0]['min_ct'] == 91.7, w.shots
# a failing callback changes nothing
w = ShotHeaterWatch()
w.on_shot = lambda r: 1 / 0
t = run_shot(w, 20, 0.0, lambda i: 10, lambda i: 92)
w.observe(shot_status(92, 0, a=0), t, 1, 'wall')

# 11. a second rise above the band within 10 minutes of settling reopens the same heat-up
def quiet_settle():
    w = HeatupWatch()
    w.rows = []
    w.on_settled = w.rows.append
    t = feed(w, [(25 + 68.4 * i / 60, 93, 1) for i in range(61)])
    t = feed(w, steady(93.1, 93, 1, 90), t)
    assert w.snapshot(t)['last']['overshoot_c'] == 0.4 and len(w.rows) == 1
    return w, t


w, t = quiet_settle()
t = feed(w, steady(94.5, 93, 1, 20), t)
snap = w.snapshot(t)
assert snap['current'] and snap['current']['overshoot_c'] == 1.5 and snap['current']['settle_s'] is None and snap['stable'] is False, snap
t = feed(w, steady(93.1, 93, 1, 31), t)
last = w.snapshot(t)['last']
assert last['state'] == 'settled' and last['overshoot_c'] == 1.5 and last['peak_c'] == 94.5 and last['settle_s'] <= 21, last
assert len(w.rows) == 2 and w.rows[1]['overshoot_c'] == 1.5 and w.rows[1]['started_at_utc'] == w.rows[0]['started_at_utc'], w.rows
# a shot during the reopened part: the kept heat-up still gets the larger overshoot, without a settle time
w, t = quiet_settle()
t = feed(w, steady(94.5, 93, 1, 5), t)
t = feed(w, [(92, 93, 1, True)] * 4, t)
assert len(w.rows) == 2 and w.rows[1]['overshoot_c'] == 1.5 and w.rows[1]['settle_s'] is None and w.rows[1]['state'] == 'settled', w.rows
# not reopened: after 10 minutes, after a shot, after standby
for before in (steady(93.1, 93, 1, 600), [(93, 93, 1, True)] * 4, [(93, 93, 0)] * 4):
    w, t = quiet_settle()
    t = feed(w, before, t)
    t = feed(w, steady(94.5, 93, 1, 5), t)
    assert w.snapshot(t)['current'] is None and len(w.rows) == 1, (before[0], w.rows)

w, t = quiet_settle()
t = feed(w, [(92, 93, 1)] * 4, t)                     # below the band: not an overshoot
assert w.snapshot(t)['current'] is None

# 12. the PID data keeps one row per heat-up: a later one with the same start replaces it
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    row = {'state': 'settled', 'started_at_utc': '2026-01-01T00:00:00Z', 'overshoot_c': 0.4}
    pid_log.record_heatup(d, row)
    pid_log.record_heatup(d, {**row, 'overshoot_c': 1.5})
    assert [r['overshoot_c'] for r in pid_log.load_heatups(d)] == [1.5]

print('test_heatup: ok')
