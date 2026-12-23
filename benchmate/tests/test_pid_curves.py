"""The raw heater / temperature / flow curves of each shot and each heat-up (data/pid-curves/, pid_curves.py): kept, found, pruned, and served read only
on /api/pid/curves. The watchers hand the samples over; no machine, no network."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import pid_curves as pc  # noqa: E402
import pid_log  # noqa: E402
import server  # noqa: E402
from live_watch import HeatupWatch, ShotHeaterWatch  # noqa: E402

COLS = ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr']


def samples(n, step=0.5):
    return [[round(i * step, 2), 90.0 + i * 0.1, 93.0, 80.0, 0.0, 0.0, 0.0] for i in range(n)]


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    # --- keeping and finding
    rec = {'started_at_utc': '2026-11-06T07:30:05Z', 'target_c': 93.0, 'interval_s': 0.5, 'columns': COLS, 'samples': samples(80)}
    assert pc.save(d, 'shot', rec['started_at_utc'], {**rec, 'pid': '58.397,1.027,249.055,0'})
    assert not pc.save(d, 'shot', 'not a time', rec) and not pc.save(d, 'weird', rec['started_at_utc'], rec) and not pc.save(d, 'shot', rec['started_at_utc'], 'x')
    files = sorted(p.name for p in (d / 'pid-curves').iterdir())
    assert files == ['shot-20261106T073005Z.json'], files
    text = (d / 'pid-curves' / files[0]).read_text(encoding='utf-8')
    assert ', ' not in text and '": ' not in text, 'a curve is written compactly (up to 1800 rows)'
    got = pc.load(d, 'shot', rec['started_at_utc'])
    assert got['pid'] == '58.397,1.027,249.055,0' and len(got['samples']) == 80 and got['columns'] == COLS and got['kind'] == 'shot', got
    assert pc.load(d, 'shot', '2020-01-01T00:00:00Z') is None and pc.load(d, 'heatup', rec['started_at_utc']) is None
    listed = pc.listing(d)
    assert [(r['kind'], r['started_at_utc'], r['n']) for r in listed] == [('shot', rec['started_at_utc'], 80)] and listed[0]['file'] == files[0], listed
    assert 'samples' not in listed[0]

    # --- the rest curve is added to its heat-up's file
    heat = {'started_at_utc': '2026-11-06T06:00:00Z', 'target_c': 93.0, 'interval_s': 1.0, 'columns': COLS, 'samples': samples(60, 1.0)}
    assert pc.save(d, 'heatup', heat['started_at_utc'], heat)
    assert pc.attach_rest(d, heat['started_at_utc'], samples(30, 1.0)) and not pc.attach_rest(d, '2020-01-01T00:00:00Z', samples(3)) and not pc.attach_rest(d, heat['started_at_utc'], 'x')
    assert len(pc.load(d, 'heatup', heat['started_at_utc'])['rest_samples']) == 30
    assert [r['kind'] for r in pc.listing(d)] == ['shot', 'heatup'], 'newest first'                     # 07:30 shot, then 06:00 heat-up
    assert [r['kind'] for r in pc.listing(d, kind='heatup')] == ['heatup'] and len(pc.listing(d, limit=1)) == 1

    # --- the oldest are pruned (the newest MAX kept, per kind)
    pc.MAX_KEPT = {'shot': 3, 'heatup': 2}
    for i in range(6):
        pc.save(d, 'shot', f'2026-11-07T0{i}:00:00Z', {**rec, 'started_at_utc': f'2026-11-07T0{i}:00:00Z'})
    kept = [r['started_at_utc'] for r in pc.listing(d, kind='shot')]
    assert kept == ['2026-11-07T05:00:00Z', '2026-11-07T04:00:00Z', '2026-11-07T03:00:00Z'], kept
    assert len(pc.listing(d, kind='heatup')) == 1                                                       # the other kind is not touched
    # a damaged file is skipped, not an error
    (d / 'pid-curves' / 'shot-20261107T050000Z.json').write_text('{broken', encoding='utf-8')
    assert [r['started_at_utc'] for r in pc.listing(d, kind='shot')] == ['2026-11-07T04:00:00Z', '2026-11-07T03:00:00Z']
    assert pc.load(d, 'shot', '2026-11-07T05:00:00Z') is None
    assert pc.listing(Path(tmp) / 'nothing') == []
    pc.MAX_KEPT = {'shot': 200, 'heatup': 300}

    # --- the watchers hand the samples over
    w = ShotHeaterWatch()
    got_shots = []
    w.on_shot = got_shots.append
    w.observe({'ct': 93, 'tt': 93, 'm': 1, 'process': {'a': 0}}, 0.0, 1, 'w')
    for i in range(1, 21):
        w.observe({'ct': 92.5 - i * 0.01, 'tt': 93, 'm': 1, 'hp': 70, 'pw': 60, 'fl': 4.2, 'pr': 8.9, 'process': {'a': 1, 'u': 0}}, i * 0.5, 1, 'wall')
    w.observe({'ct': 92, 'tt': 93, 'm': 1, 'process': {'a': 0}}, 11.0, 1, 'wall')
    assert len(got_shots) == 1 and got_shots[0]['columns'] == COLS and len(got_shots[0]['curve']) == 20, got_shots
    first = got_shots[0]['curve'][0]
    assert first[0] == 0.0 and first[2] == 93 and first[3] == 70 and first[4] == 60 and first[5] == 4.2 and first[6] == 8.9, first
    assert pid_log.record_shot_heater(d, got_shots[0]) and 'curve' not in pid_log.load_shot_heater(d)[-1], 'the summary file stays small'

    h = HeatupWatch()
    curves, rests = [], []
    h.on_curve = curves.append
    h.on_rest = rests.append
    t = 0.0
    for i in range(60):                                         # 30 s up to the target, every 0.5 s
        h.observe({'ct': 25 + 68 * i / 60, 'tt': 93, 'm': 1, 'hp': 100, 'process': {'a': 0}}, t, 1, 'now')
        t += 0.5
    for i in range(62):                                         # 31 s in the band: settles
        h.observe({'ct': 93.1, 'tt': 93, 'm': 1, 'hp': 20, 'process': {'a': 0}}, t, 1, 'now')
        t += 0.5
    assert len(curves) == 1, curves
    c = curves[0]
    assert c['kind'] == 'heatup' and c['started_at_utc'] == 'now' and c['target_c'] == 93.0 and c['interval_s'] == 1.0 and c['columns'] == COLS, c
    assert 55 <= len(c['samples']) <= 66 and c['samples'][0][0] == 0.0 and c['samples'][0][3] == 100, len(c['samples'])   # about one a second
    assert c['from_start'] is False, 'a watcher that began watching mid-climb says so: the model fit skips such a curve'
    for i in range(130):                                        # the rest window
        h.observe({'ct': 93.0 + (0.2 if i % 2 else -0.2), 'tt': 93, 'm': 1, 'hp': 25, 'process': {'a': 0}}, t, 1, 'now')
        t += 0.5
    assert len(rests) == 1 and 55 <= len(rests[0]['curve']) <= 66, rests
    # the idle curve goes on after the ripple window and is handed over whole when the idle ends (here: a shot), the ripple stays the first 60 s
    long = []
    h.on_rest_curve = long.append
    for i in range(240):
        h.observe({'ct': 93.0, 'tt': 93, 'm': 1, 'hp': 25, 'process': {'a': 0}}, t, 1, 'now')
        t += 0.5
    assert long == [] and len(rests) == 1, 'still idling: nothing handed over yet'
    h.observe({'ct': 93.0, 'tt': 93, 'm': 1, 'hp': 25, 'process': {'a': 1}}, t, 1, 'now')
    assert len(long) == 1 and long[0]['started_at_utc'] == 'now' and 170 <= len(long[0]['curve']) <= 190, [len(x['curve']) for x in long]
    # a heat-up that begins in front of the watcher (a new target while it watches) says it began with the heater
    h3 = HeatupWatch()
    c3 = []
    h3.on_curve = c3.append
    t = 0.0
    for i in range(6):
        h3.observe({'ct': 93.0, 'tt': 93, 'm': 1, 'hp': 20, 'process': {'a': 0}}, t, 1, 'a')
        t += 0.5
    for i in range(24):                                         # the target goes up by 4 degrees: the heater runs flat out
        h3.observe({'ct': 93.0 + 4 * i / 24, 'tt': 97, 'm': 1, 'hp': 100, 'process': {'a': 0}}, t, 1, 'b')
        t += 0.5
    for i in range(70):
        h3.observe({'ct': 97.1, 'tt': 97, 'm': 1, 'hp': 20, 'process': {'a': 0}}, t, 1, 'b')
        t += 0.5
    assert len(c3) == 1 and c3[0]['from_start'] is True, c3
    # interrupted heat-ups leave no curve
    h2 = HeatupWatch()
    cs = []
    h2.on_curve = cs.append
    h2.observe({'ct': 40, 'tt': 93, 'm': 1, 'hp': 100, 'process': {'a': 0}}, 0.0, 1, 'x')
    h2.observe({'ct': 41, 'tt': 93, 'm': 1, 'hp': 100, 'process': {'a': 1}}, 1.0, 1, 'x')
    assert cs == []

    # --- the routes (read only)
    (d / 'shots').mkdir(exist_ok=True)
    pc.save(d, 'shot', '2026-11-08T08:00:00Z', {**rec, 'started_at_utc': '2026-11-08T08:00:00Z', 'pid': 'p'})
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir, httpd.shots_dir, httpd.notes_dir = d, d / 'shots', d / 'notes'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]

    def get(path):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=15) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    try:
        status, rows = get('/api/pid/curves')
        assert status == 200 and rows[0]['started_at_utc'] == '2026-11-08T08:00:00Z' and 'samples' not in rows[0], rows
        assert all(r['kind'] == 'shot' for r in get('/api/pid/curves?kind=shot')[1]) and len(get('/api/pid/curves?limit=1')[1]) == 1
        status, one = get('/api/pid/curves/' + rows[0]['file'])
        assert status == 200 and len(one['samples']) == 80 and one['pid'] == 'p', one
        assert get('/api/pid/curves/shot-20990101T000000Z.json')[0] == 404
        assert get('/api/pid/curves/..%2Fheatups.json')[0] == 400 and get('/api/pid/curves/notes.txt')[0] == 400
    finally:
        httpd.shutdown()
print('PID curves test passed.')
