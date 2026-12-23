"""BotApp.pid_info (what /pid shows): the PID in effect, the last settled heat-up and the heater record of the newest shot, from what BenchMate collected in data/ (read only)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_app
import pid_log

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    srv = SimpleNamespace(data_dir=data, default_gaggimate='127.0.0.1:9')
    app = bot_app.BotApp(srv, link=None)
    app.shot_rows = lambda: []

    # nothing collected: nothing invented
    assert app.pid_info() == {'pid': None, 'heatup': None, 'shot': None}

    pid_log.record_pid(data, '58.397,1.027,249.055,0.0', seen_at='2026-11-06T20:00:00Z')
    pid_log.record_heatup(data, {'state': 'settled', 'started_at_utc': '2026-11-06T20:05:00Z', 'target_c': 93.0, 'start_c': 25.0, 'total_s': 400, 'overshoot_c': 0.8,
                                 'settle_s': 40, 'hp_avg': 60.0, 'hp_max': 100.0, 'hp_saturated_s': 100}, finished_at='2026-11-06T20:12:00Z')
    pid_log.record_heatup(data, {'state': 'settled', 'started_at_utc': '2026-11-06T21:05:00Z', 'target_c': 93.0, 'start_c': 30.0, 'total_s': 300, 'overshoot_c': 0.4,
                                 'settle_s': 30}, finished_at='2026-11-06T21:10:00Z')
    info = app.pid_info()
    assert info['pid']['pid'] == '58.397,1.027,249.055,0' or info['pid']['pid'] == '58.397,1.027,249.055,0.0', info
    assert info['pid']['values']['kp'] == 58.397 and info['pid']['seen_since_utc'] == '2026-11-06T20:00:00Z'
    assert info['heatup']['started_at_utc'] == '2026-11-06T21:05:00Z', 'the newest settled heat-up'
    assert info['shot'] is None

    # the newest shot (by its time, a deleted one skipped) with its heater record, and whether the PID changed while it ran
    app.shot_rows = lambda: [
        {'id': 10, 'timestamp_iso_utc': '2026-11-06T20:30:00Z', 'duration_s': 28, 'deleted': False},
        {'id': 12, 'timestamp_iso_utc': '2026-11-06T22:30:00Z', 'duration_s': 30, 'deleted': True},
        {'id': 11, 'timestamp_iso_utc': '2026-11-06T22:00:00Z', 'duration_s': 30, 'deleted': False},
        {'id': 9, 'timestamp_iso_utc': '', 'duration_s': 20, 'deleted': False}]
    info = app.pid_info()
    assert info['shot']['id'] == 11 and info['shot']['heater'] is None and info['shot']['pid_changed'] is False, info['shot']
    pid_log.record_shot_heater(data, {'started_at_utc': '2026-11-06T22:00:02Z', 'duration_s': 30, 'hp_avg': 55.2, 'hp_max': 100.0, 'hp_saturated_s': 12, 'hp_at_min_temp': 74.0, 'min_ct': 91.2})
    assert app.pid_info()['shot']['heater']['hp_avg'] == 55.2
    pid_log.record_pid(data, '60,1.1,250,0', seen_at='2026-11-06T22:00:15Z')   # changed while shot 11 ran
    assert app.pid_info()['shot']['pid_changed'] is True and app.pid_info()['pid']['values']['kp'] == 60.0
print('bot pid info ok')
