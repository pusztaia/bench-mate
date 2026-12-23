"""Favourite shots (shot_favorites.py): the list kept in data/shot-favorites.json (shot file names), its two routes, the prune of shots that are gone,
the same-origin guard; nothing is written to the machine."""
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
from common import NotFound


def raises(exc, fn, *args):
    try:
        fn(*args)
    except exc:
        return True
    return False


assert sf.file_for(257) == 'shot-000257.json' and sf.file_for('42') == 'shot-000042.json'
assert raises(ValueError, sf.file_for, 'x') and raises(ValueError, sf.file_for, -1) and raises(ValueError, sf.file_for, True) and raises(ValueError, sf.file_for, None)

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    shots = d / 'shots'
    shots.mkdir()
    for n in (257, 258, 259):
        (shots / f'shot-{n:06d}.json').write_text('{}', encoding='utf-8')
    assert sf.load(d) == []
    assert sf.set_favorite(d, 'shot-000257.json', True, shots) == ['shot-000257.json']
    assert sf.set_favorite(d, 'shot-000257.json', True, shots) == ['shot-000257.json']          # twice = once
    assert sf.set_favorite(d, 'shot-000258.json', True, shots) == ['shot-000257.json', 'shot-000258.json']
    assert sf.set_favorite(d, 'shot-000257.json', False, shots) == ['shot-000258.json']
    assert sf.set_favorite(d, 'shot-000999.json', False, shots) == ['shot-000258.json']         # unmarking what is not marked changes nothing
    assert raises(NotFound, sf.set_favorite, d, 'shot-000999.json', True, shots)                  # a shot that is not here
    assert raises(ValueError, sf.set_favorite, d, '../x.json', True, shots) and raises(ValueError, sf.set_favorite, d, '', True, shots)
    # a shot that went away is dropped on the next write
    (shots / 'shot-000258.json').unlink()
    assert sf.set_favorite(d, 'shot-000259.json', True, shots) == ['shot-000259.json']
    (d / 'shot-favorites.json').write_text('{broken', encoding='utf-8')
    assert sf.load(d) == []                                                                       # a damaged file reads as empty
    (d / 'shot-favorites.json').write_text(json.dumps(['shot-000001.json', '../evil', 5]), encoding='utf-8')
    assert sf.load(d) == ['shot-000001.json']                                                     # only names this module could have made
    (d / 'shot-favorites.json').write_text('[]', encoding='utf-8')
    real_cap, sf.MAX_FAVORITES = sf.MAX_FAVORITES, 5                                              # the cap, without writing 2000 files
    try:
        for n in range(5):
            (shots / f'shot-{n + 1000:06d}.json').write_text('{}', encoding='utf-8')
            sf.set_favorite(d, f'shot-{n + 1000:06d}.json', True, shots)
        (shots / 'shot-009999.json').write_text('{}', encoding='utf-8')
        assert raises(ValueError, sf.set_favorite, d, 'shot-009999.json', True, shots)            # the sixth
    finally:
        sf.MAX_FAVORITES = real_cap
    assert real_cap == 2000

with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = Path(tmp)
    httpd.shots_dir = Path(tmp) / 'shots'
    httpd.shots_dir.mkdir()
    (httpd.shots_dir / 'shot-000257.json').write_text('{}', encoding='utf-8')
    httpd.notes_dir = Path(tmp) / 'notes'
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
    try:
        assert call('/api/shots/favorites') == (200, {'favorites': []})                           # not read as a shot file called "favorites"
        assert call('/api/shots/favorites', {'file': 'shot-000257.json', 'favorite': True}) == (200, {'favorites': ['shot-000257.json']})
        assert call('/api/shots/favorites') == (200, {'favorites': ['shot-000257.json']})
        assert call('/api/shots/favorites', {'file': 'shot-000999.json', 'favorite': True})[0] == 404
        assert call('/api/shots/favorites', {'file': '../x', 'favorite': True})[0] == 400
        assert call('/api/shots/favorites', {'file': 'shot-000257.json', 'favorite': False}) == (200, {'favorites': []})
        status, _ = call('/api/shots/favorites', {'file': 'shot-000257.json', 'favorite': True}, {'Origin': 'http://evil.example'})
        assert status == 403, status                                                              # a page of another site is refused
        assert call('/api/shots/favorites') == (200, {'favorites': []})
    finally:
        httpd.shutdown()
        httpd.server_close()
print('favourite shots: stored by file name, pruned, routed, same-origin only')
