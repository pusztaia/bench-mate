"""Pinned shots of the Analysis library (shot_pins.py): the list kept in data/shot-pins.json, and its two routes."""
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
import shot_pins as sp


def raises(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    return False


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    assert sp.load(d) == []
    assert sp.set_pin(d, 'shot-000257.json', True) == ['shot-000257.json']
    assert sp.set_pin(d, 'shot-000257.json', True) == ['shot-000257.json']              # twice = once
    assert sp.set_pin(d, 'shot-000258.json', True) == ['shot-000257.json', 'shot-000258.json']
    assert sp.set_pin(d, 'shot-000257.json', False) == ['shot-000258.json']
    assert sp.set_pin(d, 'shot-000999.json', False) == ['shot-000258.json']             # unpinning what is not pinned changes nothing
    assert raises(sp.set_pin, d, '../x.json', True) and raises(sp.set_pin, d, 'shot-abc.json', True) and raises(sp.set_pin, d, '', True)
    (d / 'shot-pins.json').write_text('{broken', encoding='utf-8')
    assert sp.load(d) == []                                                              # a damaged file reads as empty
    for n in range(sp.MAX_PINS):
        sp.set_pin(d, f'shot-{n:06d}.json', True)
    assert raises(sp.set_pin, d, 'shot-999999.json', True)                               # the 201st

with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = Path(tmp)
    httpd.shots_dir = Path(tmp) / 'shots'
    httpd.notes_dir = Path(tmp) / 'notes'
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]

    def call(path, body=None):
        req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                     headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    try:
        assert call('/api/shots/pins') == (200, {'pins': []})                            # not read as a shot file called "pins"
        assert call('/api/shots/pins', {'file': 'shot-000257.json', 'pinned': True}) == (200, {'pins': ['shot-000257.json']})
        assert call('/api/shots/pins')[1] == {'pins': ['shot-000257.json']}
        assert call('/api/shots/pins', {'file': '../etc/passwd', 'pinned': True})[0] == 400
        assert call('/api/shots/pins', {'file': 'shot-000257.json', 'pinned': False}) == (200, {'pins': []})
    finally:
        httpd.shutdown()
print('Shot pins test passed.')
