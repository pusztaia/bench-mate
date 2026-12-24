"""PID tuning data (pid_log.py): the PID history, the settled heat-ups kept with the PID in effect, the PID of a shot, and the watcher that
reads the machine's settings (a fake reader: nothing reaches a real machine)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import pid_log as pl  # noqa: E402

assert pl.parse_pid('58.397,1.027,249.055,0.0') == {'kp': 58.397, 'ki': 1.027, 'kd': 249.055, 'kf': 0.0}
assert pl.parse_pid('2, 0.1, 0.01') == {'kp': 2.0, 'ki': 0.1, 'kd': 0.01, 'kf': 0.0}      # three values: Kff 0
assert all(pl.parse_pid(x) is None for x in ('', None, 'a,b,c', '1,2', '1,2,3,4,5', '1,,3'))

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    assert pl.record_pid(d, '58.397,1.027,249.055,0.0', '2026-11-05T06:00:00Z')            # the first value
    assert not pl.record_pid(d, '58.397, 1.027, 249.055, 0', '2026-11-05T07:00:00Z')        # the same value again: no new line
    assert not pl.record_pid(d, 'nonsense')
    assert pl.record_pid(d, '60,1.2,250,0', '2026-11-05T09:00:00Z', source='autotune')
    assert [r['pid'] for r in pl.load_history(d)] == ['58.397,1.027,249.055,0', '60,1.2,250,0'] and pl.current_pid(d) == '60,1.2,250,0'
    # the PID of a shot: the newest value seen at or before it
    early = pl.pid_at(d, '2026-11-05T05:59:59Z')                                            # before anything was seen: the first value, marked assumed
    assert early['pid'] == '58.397,1.027,249.055,0' and early['assumed'] is True, early
    assert pl.pid_at(d, '2026-11-05T08:00:00Z')['assumed'] is False
    assert pl.pid_at(Path(tmp) / 'nothing-here', '2026-11-05T08:00:00Z') is None             # nothing recorded at all: no PID
    assert pl.pid_at(d, '2026-11-05T08:00:00Z')['pid'] == '58.397,1.027,249.055,0'
    late = pl.pid_at(d, '2026-11-05T09:00:00Z')
    assert late['pid'] == '60,1.2,250,0' and late['source'] == 'autotune' and late['values']['kd'] == 250.0, late
    assert pl.pid_at(d, 'not a time') is None

    # heat-ups: only settled ones are kept, with the PID in effect; the last one before a shot within 6 hours is shown with it
    settled = {'state': 'settled', 'started_at_utc': '2026-11-05T09:10:00Z', 'mode': 1, 'target_c': 93.0, 'start_c': 40.0, 'peak_c': 95.1,
               'overshoot_c': 2.1, 'settle_s': 75, 'total_s': 420, 'from_start': True}
    assert not pl.record_heatup(d, {**settled, 'state': 'interrupted'}, finished_at='2026-11-05T09:20:00Z')
    assert pl.record_heatup(d, {**settled, 'hp_avg': 62.5, 'hp_max': 100.0, 'hp_saturated_s': 48}, finished_at='2026-11-05T09:20:00Z')
    first = pl.load_heatups(d)[0]
    assert (first['hp_avg'], first['hp_max'], first['hp_saturated_s']) == (62.5, 100.0, 48), first                     # the heater figures are kept
    assert pl.record_heatup(d, {**settled, 'overshoot_c': 0.4, 'started_at_utc': '2026-11-05T12:00:00Z'}, pid='61,1,250,0', finished_at='2026-11-05T12:10:00Z')
    heat = pl.load_heatups(d)
    assert [h['overshoot_c'] for h in heat] == [2.1, 0.4] and heat[0]['pid'] == '60,1.2,250,0' and heat[1]['pid'] == '61,1,250,0', heat
    assert pl.heatup_before(d, '2026-11-05T09:30:00Z')['overshoot_c'] == 2.1
    assert pl.heatup_before(d, '2026-11-05T09:15:00Z') is None                              # it had not finished yet
    assert pl.heatup_before(d, '2026-11-05T13:00:00Z')['overshoot_c'] == 0.4                # the newest one before the shot
    assert pl.heatup_before(d, '2026-11-05T19:00:00Z') is None                              # more than 6 hours ago: not this shot's
    shot = pl.for_shot(d, '2026-11-05T09:30:00Z')
    assert shot['pid'] == '60,1.2,250,0' and shot['heatup']['settle_s'] == 75 and shot['values']['kp'] == 60.0, shot
    assert pl.for_shot(d, '2026-11-04T00:00:00Z')['assumed'] is True and pl.for_shot(d, '2026-11-04T00:00:00Z')['heatup'] is None
    assert set(pl.overview(d)) == {'history', 'heatups', 'shot_heater', 'flushes'}
    # the rest ripple of a settled heat-up is added to its row (found by its start time)
    rest = {'started_at_utc': '2026-11-05T09:10:00Z', 'sd': 0.2, 'p2p': 0.9, 'mean_error': -0.1, 'hp_avg': 31.5, 'n': 118}
    assert pl.attach_rest(d, rest['started_at_utc'], rest)
    assert pl.load_heatups(d)[0]['rest'] == {'sd': 0.2, 'p2p': 0.9, 'mean_error': -0.1, 'hp_avg': 31.5, 'n': 118}, pl.load_heatups(d)[0]
    assert 'rest' not in pl.load_heatups(d)[1]
    assert not pl.attach_rest(d, '2020-01-01T00:00:00Z', rest) and not pl.attach_rest(d, rest['started_at_utc'], 'nonsense')   # unknown row, bad value
    # the heater record of a shot: kept (the newest 200), found within 90 s of the shot's time, laid over the shot's PID
    rec = {'started_at_utc': '2026-11-05T09:30:20Z', 'hp_avg': 55.0, 'hp_max': 100.0, 'hp_saturated_s': 6, 'hp_at_min_temp': 80.0, 'min_ct': 90.4, 'duration_s': 30.0}
    assert pl.record_shot_heater(d, rec) and not pl.record_shot_heater(d, 'nonsense')
    assert pl.heater_for_shot(d, '2026-11-05T09:30:00Z')['hp_max'] == 100.0                  # the machine's clock 20 s off
    assert pl.heater_for_shot(d, '2026-11-05T09:40:00Z') is None and pl.heater_for_shot(d, 'bad') is None
    assert pl.for_shot(d, '2026-11-05T09:30:00Z')['heater']['hp_avg'] == 55.0
    assert pl.for_shot(d, '2026-11-04T00:00:00Z')['heater'] is None
    assert pl.overview(d)['shot_heater'][0]['min_ct'] == 90.4
    for i in range(210):
        pl.record_shot_heater(d, {**rec, 'started_at_utc': f'2026-11-06T{i // 60:02d}:{i % 60:02d}:00Z'})
    kept = pl.load_shot_heater(d)
    assert len(kept) == 200 and kept[-1]['started_at_utc'] == '2026-11-06T03:29:00Z' and kept[0]['started_at_utc'] > rec['started_at_utc'], len(kept)
    # a PID value first seen between a shot's start and its end: the shot is marked
    assert pl.pid_changed_between(d, '2026-11-05T08:30:00Z', '2026-11-05T09:30:00Z') is True    # (the value of 09:00:00Z is seen inside)
    assert pl.pid_changed_between(d, '2026-11-05T09:10:00Z', '2026-11-05T09:30:00Z') is False
    assert pl.pid_changed_between(d, 'bad', '2026-11-05T09:30:00Z') is False
    # the heater's watts (for Kff = 1000 / watts): kept here, 300-1500 W like the machine's own autotune page, null clears it
    assert pl.load_settings(d) == {'heater_w': None}
    assert pl.save_settings(d, {'heater_w': 1200}) == {'heater_w': 1200}
    assert pl.save_settings(d, {'heater_w': '1150.5'}) == {'heater_w': 1150.5} and pl.load_settings(d) == {'heater_w': 1150.5}
    for bad in (0, 100, 5000, 'abc', float('nan'), True, [1200]):
        try:
            pl.save_settings(d, {'heater_w': bad})
            raise AssertionError(f'accepted {bad!r}')
        except ValueError:
            pass
    assert pl.load_settings(d) == {'heater_w': 1150.5}, 'a refused value changes nothing'
    assert pl.save_settings(d, {'heater_w': None}) == {'heater_w': None} and pl.load_settings(d) == {'heater_w': None}
    (d / 'pid-settings.json').write_text('{broken', encoding='utf-8')
    assert pl.load_settings(d) == {'heater_w': None}
    # a damaged file is read as empty, never an error
    (d / 'heatups.json').write_text('{broken', encoding='utf-8')
    assert pl.load_heatups(d) == []

# the watcher: reads the machine's PID in the background, at most once a minute unless asked, takes an autotune result from its event
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    reads, now = [], [100.0]

    def reader(host):
        reads.append(host)
        if host == 'down':
            raise OSError('unreachable')
        return '58.397,1.027,249.055,0.0'

    def settle(watch):
        for _ in range(100):
            if not watch.busy:
                return
            time.sleep(0.02)
        raise AssertionError('the read did not finish')

    watch = pl.PidWatch(d, lambda: 'machine.local', reader, clock=lambda: now[0])
    watch({'tp': 'evt:status'})
    settle(watch)
    assert reads == ['machine.local'] and pl.current_pid(d) == '58.397,1.027,249.055,0'
    watch({'tp': 'evt:status'})                                                             # within a minute: not again
    now[0] += 30
    watch({'tp': 'evt:status'})
    settle(watch)
    assert len(reads) == 1
    now[0] += 31
    watch({'tp': 'evt:status'})
    settle(watch)
    assert len(reads) == 2
    assert watch.refresh() is True                                                          # forced (after a sync): not held back by the minute
    settle(watch)
    assert len(reads) == 3
    watch({'tp': 'evt:autotune-result', 'pid': '70,2,300,1'})                               # the machine's autotune result
    assert pl.current_pid(d) == '70,2,300,1' and pl.load_history(d)[-1]['source'] == 'autotune'
    down = pl.PidWatch(d, lambda: 'down', reader, clock=lambda: now[0])                     # an unreachable machine: no error, no change
    down.refresh()
    settle(down)
    assert pl.current_pid(d) == '70,2,300,1'
    none = pl.PidWatch(d, lambda: '', reader, clock=lambda: now[0])                         # no machine address: nothing is read
    none.refresh()
    settle(none)
    assert len(reads) == 4                                                                  # only the 'down' read was added
print('PID log test passed.')
