"""The route tables (Handler.GET_ROUTES / POST_ROUTES / DELETE_ROUTES): lookup order and error statuses.
Offline: the server points at a closed port and no route here reaches the machine."""
import testmode  # noqa: F401  (first: no connection off this computer)
import email.utils
import gzip
import http.client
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


def call(port, path, body=None, method=None, raw=None):
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data, headers={'Content-Type': 'application/json'},
                                 method=method or ('POST' if data is not None else 'GET'))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# lookup: exact paths, prefixes in table order
route = server.Handler._route
assert route(server.Handler.GET_ROUTES, '/api/profiles/generated')[0] is server.Handler.get_generated_profiles
assert route(server.Handler.GET_ROUTES, '/api/profiles/generated/a.json') == (server.Handler.get_generated_profile, 'a.json')
assert route(server.Handler.GET_ROUTES, '/api/profiles/machine-x.json') == (server.Handler.get_machine_profile, 'machine-x.json')
assert route(server.Handler.GET_ROUTES, '/api/archive/progress')[0] is server.Handler.get_archive_progress
assert route(server.Handler.GET_ROUTES, '/api/beans/meta')[0] is server.Handler.get_beans_meta
assert route(server.Handler.GET_ROUTES, '/index.html') == (None, None)
assert route(server.Handler.POST_ROUTES, '/api/sync/') == (None, None)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = root
    for name in ('shots_dir', 'archive_dir', 'profiles_dir', 'generated_profiles_dir', 'beans_dir', 'notes_dir'):
        setattr(httpd, name, root / name)
        (root / name).mkdir()
    httpd.default_gaggimate = '127.0.0.9:1'  # nothing listens there
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        # 404: unknown routes, missing files, a non-machine profile name
        assert call(port, '/api/nope', {})[0] == 404
        assert call(port, '/api/shots/shot-000001.json') == (404, {'error': 'not found'})
        assert call(port, '/api/profiles/other.json') == (404, {'error': 'not found'})
        assert call(port, '/api/profiles/generated/missing.json')[0] == 404
        assert call(port, '/api/nope', method='DELETE')[0] == 404
        # 400: bad input, in the body or the path
        assert call(port, '/api/settings', raw=b'{not json') == (400, {'error': 'invalid JSON body'})
        assert call(port, '/api/settings', raw=b'[1, 2]') == (400, {'error': 'a JSON object is expected'})
        assert call(port, '/api/archive/abc') == (400, {'error': 'invalid shot id'})
        assert call(port, '/api/shots/notes', {'shot_id': 'x'})[0] == 400
        assert call(port, '/api/profiles/generated', {'filename': '', 'profile': {}})[0] == 400
        # a negative length is refused, not read until the client hangs up
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.putrequest('POST', '/api/settings')
        conn.putheader('Content-Type', 'application/json')
        conn.putheader('Content-Length', '-1')
        conn.endheaders()
        assert conn.getresponse().status == 400
        conn.close()
        # 413 before the body is read
        # (headers only: unread body bytes would make Windows reset the socket before the answer arrives)
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        conn.putrequest('POST', '/api/settings')
        conn.putheader('Content-Type', 'application/json')
        conn.putheader('Content-Length', str(server.Handler.MAX_BODY + 1))
        conn.endheaders()
        assert conn.getresponse().status == 413
        conn.close()
        # a full round trip through the tables: save, list, read, delete a generated profile
        assert call(port, '/api/profiles/generated', {'filename': 'r1', 'profile': {'label': 'R1'}}) == (200, {'ok': True, 'file': 'r1.json'})
        assert [r['file'] for r in call(port, '/api/profiles/generated')[1]] == ['r1.json']
        assert call(port, '/api/profiles/generated/r1.json') == (200, {'label': 'R1'})
        assert call(port, '/api/profiles/generated/r1.json', method='DELETE') == (200, {'ok': True, 'file': 'r1.json'})
        # machine profiles: the cache list skips the manifest and unreadable files
        (root / 'profiles_dir' / 'machine-a.json').write_text(json.dumps({'id': 'a', 'label': 'A', 'selected': True}), encoding='utf-8')
        (root / 'profiles_dir' / 'machine-b.json').write_text('broken', encoding='utf-8')
        (root / 'profiles_dir' / 'machine-profiles.json').write_text('{}', encoding='utf-8')
        assert call(port, '/api/profiles') == (200, [{'temperature': None, 'weight': None, 'phases': 0, 'file': 'machine-a.json', 'id': 'a', 'label': 'A', 'description': '',
                                                      'selected': True, 'utility': False}])
        assert call(port, '/api/profiles/machine-a.json')[1]['label'] == 'A'
        # downloads: the shot file as stored (no saved rating laid over), the rating saved here
        stored = {'shot': {'id': 7, 'timestamp_iso_utc': '2026-10-09T04:40:28Z'}, 'notes': {'beanType': 'Machine'}}
        (root / 'shots_dir' / 'shot-000007.json').write_text(json.dumps(stored), encoding='utf-8')
        (root / 'notes_dir' / '000007.json').write_text(json.dumps({'beanType': 'Mine', 'shot_id': 7, 'shot_ts': '2026-10-09T04:40:28Z',
                                                                    'machine_base': {'beanType': 'Machine'}}), encoding='utf-8')
        assert call(port, '/api/shots/shot-000007.json?raw=1') == (200, stored)
        assert call(port, '/api/notes/7')[1]['machine_base'] == {'beanType': 'Machine'}
        assert call(port, '/api/notes/8') == (404, {'error': 'no rating saved here for this shot'})
        assert call(port, '/api/notes/abc')[0] == 400
        # the machine cannot be reached: a sentence for the page, the technical detail beside it
        status, body = call(port, '/api/sync/profiles', {})
        assert status == 502 and body['error_kind'] == 'unreachable', (status, body)
        assert body['error'] == 'The GaggiMate at 127.0.0.9:1 cannot be reached. Is it switched on and on the same network?', body
        assert body['detail'] and 'Errno' not in body['error']
        # gzip (1.5.92): big JSON answers and the pages' own files are sent compressed to a browser that accepts it, and only then
        def get(path, **headers):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            conn.request('GET', path, headers=headers)
            r = conn.getresponse()
            body = r.read()
            conn.close()
            return r.status, {k.lower(): v for k, v in r.getheaders()}, body
        big = {'label': 'Big', 'pad': 'espresso ' * 400}
        (root / 'generated_profiles_dir' / 'big.json').write_text(json.dumps(big), encoding='utf-8')
        status, h, body = get('/api/profiles/generated/big.json', **{'Accept-Encoding': 'gzip, deflate'})
        assert status == 200 and h['content-encoding'] == 'gzip' and 'accept-encoding' in h['vary'].lower() and len(body) < 600, (status, h, len(body))
        assert json.loads(gzip.decompress(body)) == big and int(h['content-length']) == len(body)
        status, h, body = get('/api/profiles/generated/big.json')
        assert 'content-encoding' not in h and json.loads(body) == big, 'no gzip for a client that did not ask'
        status, h, body = get('/api/profiles/generated/big.json', **{'Accept-Encoding': 'gzip;q=0'})
        assert 'content-encoding' not in h, 'gzip;q=0 refuses it'
        assert 'content-encoding' not in get('/api/settings', **{'Accept-Encoding': 'gzip'})[1], 'a small answer stays as it is'
        status, h, body = get('/shell.js', **{'Accept-Encoding': 'gzip'})
        raw = (server.WEB_DIR / 'shell.js').read_bytes()
        assert status == 200 and h['content-encoding'] == 'gzip' and gzip.decompress(body) == raw and h['content-type'].startswith('text/javascript'), (status, h)
        assert h['cache-control'] == 'no-cache' and h['last-modified'] and len(body) < len(raw) / 2
        assert get('/shell.js', **{'Accept-Encoding': 'gzip', 'If-Modified-Since': h['last-modified']})[0] == 304, 'unchanged: revalidated cheaply'
        assert get('/shell.js', **{'Accept-Encoding': 'gzip', 'If-Modified-Since': email.utils.formatdate(0, usegmt=True)})[0] == 200
        status, h, body = get('/shell.js')
        assert status == 200 and 'content-encoding' not in h and body == raw
        status, h, body = get('/shell.js', **{'Accept-Encoding': 'gzip', 'Range': 'bytes=0-9'})
        assert 'content-encoding' not in h, 'a range request is left to the plain handler'
        status, h, body = get('/index.html', **{'Accept-Encoding': 'gzip'})
        assert status == 200 and gzip.decompress(body) == (server.WEB_DIR / 'index.html').read_bytes()
        # static files come from web/ only: the app folder's data, sources and tests are never served (1.3), also
        # not by a way around (files that do exist, so a 404 means "not served", not "missing")
        def static(path):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            conn.request('GET', path)  # sent as written: no client-side normalising of .. or %2e
            status = conn.getresponse().status
            conn.close()
            return status
        app = Path(__file__).resolve().parents[1]
        assert (app / 'web' / 'index.html').is_file() and static('/index.html') == 200
        for rel in ('backend/server.py', 'README.md', 'tests/test_routes.py', 'data/shots/sample-shot-v1.json'):
            assert (app / rel).is_file(), rel
            for path in (f'/{rel}', f'/../{rel}', f'/%2e%2e/{rel}', f'/web/../{rel}'):
                assert static(path) == 404, (path, static(path))
    finally:
        httpd.shutdown()

print('Route table test passed.')
