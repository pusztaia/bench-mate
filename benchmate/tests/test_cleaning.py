"""Diagnose -> Cleaning: when the machine was last backflushed / descaled (GET /api/machine/cleaning).
Firmware 1.9.0 reports it in its settings (only those fields are taken); older firmware: the newest synced
shot of the backflush profile ('flush'). Offline: fake http_get, temp data/shots."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import netio
import server

SETTINGS_190 = {'targetSteamTemp': 145, 'wifiPassword': 'secret', 'mqttPassword': 'secret2',
                'backflushIntervalDays': 14, 'backflushIntervalShots': 100, 'descalingIntervalWeeks': 8, 'descalingIntervalShots': 0,
                'lastBackflushTime': int(time.time()) - 3 * 86400, 'lastDescalingTime': int(time.time()) - 70 * 86400,
                'shotsSinceBackflush': 42, 'shotsSinceDescaling': 300}
answer = {'settings': SETTINGS_190}


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    if url.endswith('/api/settings'):
        if answer['settings'] is None:
            raise RuntimeError(f'HTTP download failed: {url} (<urlopen error [Errno 113] No route to host>)')
        return json.dumps(answer['settings']).encode()
    raise AssertionError(url)


def shot(shots, sid, ts, profile_id, name, deleted=False):
    d = {'shot': {'id': sid, 'timestamp_iso_utc': ts, 'profile_id': profile_id, 'profile_name': name},
         'index_entry': {'id': sid, 'deleted': deleted}, 'notes': {}}
    (shots / f'shot-{sid:06d}.json').write_text(json.dumps(d), encoding='utf-8')


original = netio.http_get
netio.http_get = fake_http_get
try:
    with tempfile.TemporaryDirectory() as td:
        shots, notes = Path(td) / 'shots', Path(td) / 'notes'
        shots.mkdir()
        notes.mkdir()

        # firmware 1.9.0: its own schedule; nothing else of its settings comes through
        c = server.cleaning_status('127.0.0.1:1', shots, notes)
        assert c['source'] == 'machine' and c['machine_error'] is None, c
        b = c['backflush']
        assert b['shots_since'] == 42 and b['interval_days'] == 14 and b['interval_shots'] == 100 and b['due'] is False, b
        assert b['last_utc'].endswith('Z')
        d = c['descaling']
        assert d['interval_days'] == 56 and d['interval_shots'] is None and d['due'] is True, d  # 70 days > 8 weeks
        assert 'secret' not in json.dumps(c)
        answer['settings'] = {**SETTINGS_190, 'shotsSinceBackflush': 120}
        assert server.cleaning_status('127.0.0.1:1', shots, notes)['backflush']['due'] is True  # 120 >= 100 shots

        # older firmware: the newest backflush among the synced shots, the shots after it counted
        answer['settings'] = {'targetSteamTemp': 145, 'wifiPassword': 'secret'}
        shot(shots, 1, '2026-09-01T07:00:00Z', 'p9bar', '9 Bar')
        shot(shots, 2, '2026-09-20T07:00:00Z', 'flush', 'Backflush')
        shot(shots, 3, '2026-09-21T07:00:00Z', 'p9bar', '9 Bar')
        shot(shots, 4, '2026-09-22T07:00:00Z', 'x1', 'Lever')
        shot(shots, 5, '2026-09-23T07:00:00Z', 'x1', 'Lever', deleted=True)  # deleted on the machine: not counted
        c = server.cleaning_status('127.0.0.1:1', shots, notes)
        assert c['source'] == 'history' and c['descaling'] is None, c
        assert c['backflush']['last_utc'] == '2026-09-20T07:00:00Z' and c['backflush']['shots_since'] == 2, c
        assert c['backflush']['due'] is None and 'secret' not in json.dumps(c)

        # the machine cannot be reached: the history, and a readable reason
        answer['settings'] = None
        c = server.cleaning_status('192.0.2.68', shots, notes)
        assert c['source'] == 'history' and 'cannot be reached' in c['machine_error'] and 'Errno' not in c['machine_error'], c

        # no backflush synced yet: every shot counts
        (shots / 'shot-000002.json').unlink()
        c = server.cleaning_status('192.0.2.68', shots, notes)
        assert c['backflush']['last_utc'] is None and c['backflush']['shots_since'] == 3, c
finally:
    netio.http_get = original

print('Cleaning status test passed.')
