"""The machine's crash dump (support_dump.py, routes_backup.py): read from the machine (404 means none), kept in data/support/, listed newest first, downloaded, deleted, pruned to 10; the
names are the ones this module made; a page or the firmware's text instead of a dump is not kept; nothing is written to the machine (the only request is a GET)."""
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

import netio
import server
import support_dump as sd

machine = {'body': None, 'error': None}
requests = []


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    requests.append(url)
    if machine['error']:
        raise RuntimeError(machine['error'])
    return machine['body']


original = netio.http_get
netio.http_get = fake_http_get
try:
    with tempfile.TemporaryDirectory() as td:
        data = Path(td)
        # no dump on the machine (404): nothing is kept
        machine['body'] = None
        res = sd.fetch_dump('127.0.0.1', data)
        assert res['available'] is False and 'no crash dump' in res['message'] and sd.list_dumps(data) == [], res
        assert requests == ['http://127.0.0.1/api/core-dump'], requests
        # what is not a dump: the web UI's page, the firmware's text, nothing
        for junk in (b'<!doctype html>', b'No core dump available', b''):
            machine['body'] = junk
            assert sd.fetch_dump('127.0.0.1', data)['available'] is False, junk
        assert sd.list_dumps(data) == []
        # a dump is kept under a name of its own, byte for byte
        dump = b'\x7fELF' + bytes(range(256)) * 40
        machine['body'] = dump
        res = sd.fetch_dump('127.0.0.1', data)
        assert res['available'] and sd.NAME_RE.match(res['name']) and res['size_bytes'] == len(dump), res
        assert (data / 'support' / res['name']).read_bytes() == dump
        second = sd.fetch_dump('127.0.0.1', data)   # the same second: a number in the name, the order stays the order of making
        assert second['name'] != res['name'] and [d['name'] for d in sd.list_dumps(data)][0] == second['name'], (second, sd.list_dumps(data))
        # too large: not kept; an error of the machine reaches the caller
        machine['body'] = b'\x00' * (sd.MAX_BYTES + 1)
        try:
            sd.fetch_dump('127.0.0.1', data)
            raise AssertionError('a dump over the limit must not be kept')
        except ValueError as e:
            assert 'larger than' in str(e)
        machine['error'] = 'the machine could not be reached'
        try:
            sd.fetch_dump('127.0.0.1', data)
            raise AssertionError('an error should reach the caller')
        except RuntimeError:
            pass
        machine['error'] = None
        # only ten are kept
        machine['body'] = dump
        for _ in range(12):
            sd.fetch_dump('127.0.0.1', data)
        names = [d['name'] for d in sd.list_dumps(data)]
        assert len(names) == sd.MAX_KEEP and second['name'] not in names, names
        # names
        for bad in ('../x.bin', 'core-dump-1.bin', 'x', '', None):
            try:
                sd.safe_path(data, bad)
                raise AssertionError(f'{bad!r} should be refused')
            except ValueError:
                pass
        try:
            sd.safe_path(data, 'core-dump-20200101-000000.bin')
            raise AssertionError('missing is NotFound')
        except Exception as e:
            assert type(e).__name__ == 'NotFound'

        # -- the routes -----------------------------------------------------------------------
        requests.clear()
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        httpd.data_dir, httpd.default_gaggimate = data, '127.0.0.1'
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{httpd.server_address[1]}'

        def call(method, path, body=None):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={'Content-Type': 'application/json'})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.status, r.read(), r.headers
            except urllib.error.HTTPError as e:
                return e.code, e.read(), e.headers
        try:
            status, raw, _ = call('GET', '/api/machine/core-dumps')
            listing = json.loads(raw)['dumps']
            assert status == 200 and len(listing) == sd.MAX_KEEP and listing[0]['size_bytes'] == len(dump)
            name = listing[0]['name']
            status, raw, headers = call('GET', '/api/machine/core-dumps/download/' + name)
            assert status == 200 and raw == dump and headers['Content-Type'] == 'application/octet-stream' and name in headers['Content-Disposition']
            assert call('GET', '/api/machine/core-dumps/download/..%2Fx.bin')[0] == 400
            assert call('GET', '/api/machine/core-dumps/download/core-dump-20200101-000000.bin')[0] == 404
            machine['body'] = None
            status, raw, _ = call('POST', '/api/machine/core-dump', {})
            assert status == 200 and json.loads(raw)['available'] is False
            machine['body'] = dump
            status, raw, _ = call('POST', '/api/machine/core-dump', {})
            made = json.loads(raw)
            assert status == 200 and made['available'] and len(sd.list_dumps(data)) == sd.MAX_KEEP
            assert call('DELETE', '/api/machine/core-dumps/' + made['name'])[0] == 200 and call('DELETE', '/api/machine/core-dumps/' + made['name'])[0] == 404
            assert call('DELETE', '/api/machine/core-dumps/..%2Fx.bin')[0] == 400
            # the same-origin guard of every POST applies
            req = urllib.request.Request(base + '/api/machine/core-dump', data=b'{}', method='POST', headers={'Content-Type': 'application/json', 'Origin': 'http://evil.example'})
            try:
                urllib.request.urlopen(req, timeout=10)
                raise AssertionError('a cross-site request must be refused')
            except urllib.error.HTTPError as e:
                assert e.code == 403
        finally:
            httpd.shutdown()
            httpd.server_close()
        assert set(requests) == {'http://127.0.0.1/api/core-dump'}, f'the only request to the machine is the GET of the dump: {set(requests)}'
finally:
    netio.http_get = original
print('the crash dump is read from the machine, kept, listed, downloaded, deleted and pruned; nothing is written to the machine')
