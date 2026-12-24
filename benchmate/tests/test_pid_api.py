"""The PID tuning data on the routes: /api/pid lists what was collected, and a shot (GET /api/shots/<file>) carries the PID in effect at its
time and the heat-up before it. Local server, a copy of a fixture shot, no machine."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import pid_log
import server

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json'   # shot time 2026-10-08T04:35:58Z


def get(port, path):
    with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=15) as resp:
        return json.loads(resp.read())


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    (data / 'shots').mkdir()
    (data / 'notes').mkdir()
    shutil.copy(FIXTURE, data / 'shots' / 'shot-000257.json')
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir, httpd.shots_dir, httpd.notes_dir = data, data / 'shots', data / 'notes'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        assert get(port, '/api/pid') == {'history': [], 'heatups': [], 'shot_heater': [], 'flushes': []}
        assert get(port, '/api/shots/shot-000257.json')['pid'] is None               # nothing collected yet: no PID on the shot
        pid_log.record_pid(data, '58.397,1.027,249.055,0.0', '2026-11-01T06:00:00Z')   # first seen after the shot was made
        early = get(port, '/api/shots/shot-000257.json')['pid']
        assert early['pid'] == '58.397,1.027,249.055,0' and early['assumed'] is True, early   # the shots that existed get the first value
        pid_log.record_heatup(data, {'state': 'settled', 'started_at_utc': '2026-10-08T04:20:00Z', 'mode': 1, 'target_c': 93.0, 'start_c': 30.0,
                                     'peak_c': 95.0, 'overshoot_c': 2.0, 'settle_s': 80, 'total_s': 400, 'from_start': True},
                              finished_at='2026-10-08T04:28:00Z')
        shot = get(port, '/api/shots/shot-000257.json')
        assert shot['pid']['pid'] == '58.397,1.027,249.055,0' and shot['pid']['values']['kp'] == 58.397, shot['pid']
        assert shot['pid']['heatup']['overshoot_c'] == 2.0 and shot['pid']['heatup']['settle_s'] == 80, shot['pid']
        pid_log.record_pid(data, '60,1.2,250,0', '2026-10-09T06:00:00Z')              # a later change does not touch this older shot
        assert get(port, '/api/shots/shot-000257.json')['pid']['pid'] == '58.397,1.027,249.055,0'
        overview = get(port, '/api/pid')
        assert len(overview['history']) == 2 and len(overview['heatups']) == 1, overview
        pid_log.attach_rest(data, '2026-10-08T04:20:00Z', {'sd': 0.2, 'p2p': 0.8, 'mean_error': 0.1, 'hp_avg': 30.0, 'n': 120})
        assert get(port, '/api/pid')['heatups'][0]['rest']['p2p'] == 0.8
        # the shots with the PID in effect, a PID change inside the shot and the heater record, without opening a shot file or asking the machine
        pid_log.record_shot_heater(data, {'started_at_utc': '2026-10-08T04:36:10Z', 'hp_avg': 40.0, 'hp_max': 100.0, 'hp_saturated_s': 3, 'hp_at_min_temp': 90.0, 'min_ct': 91.0, 'duration_s': 38.0})
        second = json.loads(FIXTURE.read_text(encoding='utf-8'))
        second['shot'].update(id=258, timestamp_iso_utc='2026-10-09T05:59:50Z')           # the PID of 06:00:00 appears while it runs (40 s)
        (data / 'shots' / 'shot-000258.json').write_text(json.dumps(second), encoding='utf-8')
        listed = get(port, '/api/pid/shots')
        assert [r['file'] for r in listed] == ['shot-000258.json', 'shot-000257.json'], listed          # newest first
        old, new = listed[1], listed[0]
        assert old['id'] == 257 and old['pid'] == '58.397,1.027,249.055,0' and old['pid_changed'] is False and old['heater']['hp_max'] == 100.0, old
        assert new['pid_changed'] is True and new['heater'] is None and new['duration_s'] > 30 and 'timestamp_iso_utc' in new, new
        assert [r['file'] for r in get(port, '/api/pid/shots?limit=1')] == ['shot-000258.json']
        assert len(get(port, '/api/pid/shots?limit=zzz')) == 2 and len(get(port, '/api/pid/shots?limit=0')) == 2   # a bad limit is the default
        (data / 'shots' / 'shot-000258.json').unlink()
        # the heater's watts: read and written here (BenchMate's own file, never the machine), validated
        def post(path, body):
            req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        assert get(port, '/api/pid/settings') == {'heater_w': None}
        assert post('/api/pid/settings', {'heater_w': 1200}) == (200, {'heater_w': 1200}) and get(port, '/api/pid/settings') == {'heater_w': 1200}
        assert post('/api/pid/settings', {'heater_w': 12})[0] == 400 and post('/api/pid/settings', {'heater_w': 'x'})[0] == 400
        assert get(port, '/api/pid/settings') == {'heater_w': 1200}
        assert 'pid' not in get(port, '/api/shots/shot-000257.json?raw=1')           # the stored file is untouched: the PID is laid over on reading
    finally:
        httpd.shutdown()
print('PID routes test passed.')
