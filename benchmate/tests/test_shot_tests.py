"""Test shots (shot_favorites.py, kind 'tests'): the owner's list of shots that are a test, not coffee (data/shot-tests.json, shot file names,
kept apart from the favourites), its two routes, the `test` flag of GET /api/shots rows, and that /api/insights leaves them out. Nothing is
written to the machine. Offline: temporary data folders only."""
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

import server
import shot_favorites as sf
import shot_list
from common import NotFound


def raises(exc, fn, *args, **kw):
    try:
        fn(*args, **kw)
    except exc:
        return True
    return False


def shot(shots, sid, ts):
    data = {'shot': {'id': sid, 'timestamp_iso_utc': ts, 'profile_id': 'p1', 'profile_name': 'Classic 9 bar', 'duration_s': 28.0,
                     'final_weight_g': 0.0}, 'notes': {}, 'index_entry': {}, 'samples': []}
    (shots / f'shot-{sid:06d}.json').write_text(json.dumps(data), encoding='utf-8')


# the list: its own file, the same rules as the favourites
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    shots = d / 'shots'
    shots.mkdir()
    for n in (370, 371, 372):
        shot(shots, n, f'2026-11-29T11:0{n - 370}:00Z')
    assert sf.load(d, 'tests') == []
    assert sf.set_mark(d, 'shot-000372.json', True, shots, 'tests') == ['shot-000372.json']
    assert sf.set_mark(d, 'shot-000372.json', True, shots, 'tests') == ['shot-000372.json']           # twice = once
    assert (d / 'shot-tests.json').is_file() and not (d / 'shot-favorites.json').exists()            # apart from the favourites
    assert sf.load(d) == [] and sf.load(d, 'tests') == ['shot-000372.json']
    assert raises(NotFound, sf.set_mark, d, 'shot-000999.json', True, shots, 'tests')
    assert raises(ValueError, sf.set_mark, d, '../x.json', True, shots, 'tests')
    assert raises(ValueError, sf.load, d, 'pins')                                                      # only the known kinds
    assert sf.set_favorite(d, 'shot-000371.json', True, shots) == ['shot-000371.json']                 # the favourites still work as before
    assert sf.load(d, 'tests') == ['shot-000372.json']

    # /api/insights (insights_rows) leaves a test shot out; the Viewer's rows keep it
    profiles, notes = d / 'profiles', d / 'notes'
    profiles.mkdir()
    notes.mkdir()
    ids = lambda rows: [r['id'] for r in rows]
    assert ids(shot_list.insights_rows(shots, notes, profiles)['shots']) == [370, 371, 372]
    assert ids(shot_list.insights_rows(shots, notes, profiles, tests=sf.load(d, 'tests'))['shots']) == [370, 371]
    assert sf.set_mark(d, 'shot-000372.json', False, shots, 'tests') == []                              # undone: counted again
    assert ids(shot_list.insights_rows(shots, notes, profiles, tests=sf.load(d, 'tests'))['shots']) == [370, 371, 372]

# the routes, the `test` flag of GET /api/shots, and /api/insights through the server
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = Path(tmp)
    httpd.shots_dir = Path(tmp) / 'shots'
    httpd.notes_dir = Path(tmp) / 'notes'
    httpd.profiles_dir = Path(tmp) / 'profiles'
    for p in (httpd.shots_dir, httpd.notes_dir, httpd.profiles_dir):
        p.mkdir()
    shot(httpd.shots_dir, 371, '2026-11-29T11:01:00Z')
    shot(httpd.shots_dir, 372, '2026-11-29T11:02:00Z')
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]

    def call(path, body=None, headers=None):
        req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                     headers={'Content-Type': 'application/json', **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def flags():
        status, body = call('/api/shots')
        rows = body if isinstance(body, list) else body.get('shots', body.get('rows', []))
        return {r['id']: r.get('test') for r in rows}
    try:
        assert call('/api/shots/tests') == (200, {'tests': []})
        assert flags() == {371: False, 372: False}
        assert call('/api/shots/tests', {'file': 'shot-000372.json', 'test': True}) == (200, {'tests': ['shot-000372.json']})
        assert flags() == {371: False, 372: True}
        assert [r['id'] for r in call('/api/insights')[1]['shots']] == [371]
        assert call('/api/shots/tests', {'file': 'shot-000999.json', 'test': True})[0] == 404
        assert call('/api/shots/tests', {'file': '../x', 'test': True})[0] == 400
        status, _ = call('/api/shots/tests', {'file': 'shot-000371.json', 'test': True}, {'Origin': 'http://evil.example'})
        assert status == 403, status                                                                    # a page of another site is refused
        assert call('/api/shots/tests', {'file': 'shot-000372.json', 'test': False}) == (200, {'tests': []})
        assert [r['id'] for r in call('/api/insights')[1]['shots']] == [371, 372]
        assert call('/api/shots/favorites') == (200, {'favorites': []})                                 # the favourites untouched
    finally:
        httpd.shutdown()
        httpd.server_close()
print('test shots: their own list, routed, flagged in /api/shots, left out of /api/insights')
