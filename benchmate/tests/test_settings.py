"""Settings: the GaggiMate address (validation, persistence, every page's default) and the location of the
Beans world map (a country and a city from places.json, resolved to coordinates here)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import server


def call(port, path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    assert server.load_settings(data) == {}
    for good in ('192.0.2.68', 'gaggimate.local', '127.0.0.1:8792', 'http://10.0.0.5/'):
        assert server.save_machine_host(data, f' {good} ') == good.rstrip('/')
    for bad in ('', 'bad host', '192.0.2.68/api', 'x;rm -rf', '-start.local', 'a' * 300):
        try:
            server.save_machine_host(data, bad)
            raise AssertionError(f'accepted {bad!r}')
        except ValueError:
            pass
    assert server.load_settings(data) == {'gaggimate_host': 'http://10.0.0.5'}
    # only the home network: a public address, or a name that resolves to one, is refused; a name that does not resolve (the machine is off) is saved
    real_lookup = socket.getaddrinfo

    def lookup(host, *a, **k):
        if host == 'public.example':
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 0))]
        if host == 'off.local':
            raise socket.gaierror('not found')
        return real_lookup(host, *a, **k)
    socket.getaddrinfo = lookup
    for good in ('192.168.1.50', '100.64.0.5', 'off.local', 'http://10.0.0.5'):
        assert server.save_machine_host(data, good) == good
    for bad in ('8.8.8.8', 'public.example', 'https://public.example:443/'):
        try:
            server.save_machine_host(data, bad)
            raise AssertionError(f'accepted {bad!r}')
        except ValueError:
            pass
    socket.getaddrinfo = real_lookup
    assert server.load_settings(data) == {'gaggimate_host': 'http://10.0.0.5'}
    # the location: a country and a city of places.json (no city: the capital), any case and accents; empty removes it
    assert server.save_home_location(data, {'country': 'hungary'}) == {'country': 'Hungary', 'city': 'Budapest', 'lat': 47.5, 'lon': 19.08}
    gyor = server.save_home_location(data, {'country': ' Hungary ', 'city': 'gyor'})
    assert gyor['city'] == 'Gy\u0151r' and 47 < gyor['lat'] < 48 and 17 < gyor['lon'] < 18, gyor
    assert server.save_home_location(data, {'country': 'Costa Rica', 'city': ''})['city'] == 'San Jos\u00e9'
    assert server.save_home_location(data, {'country': 'United States', 'city': 'Seattle'})['lon'] < -120
    for bad in ({'country': 'Atlantis'}, {'country': 'Hungary', 'city': 'Paris'}, {'country': 'Hungary', 'city': '<script>'}):
        try:
            server.save_home_location(data, bad)
            raise AssertionError(f'accepted {bad!r}')
        except ValueError:
            pass
    assert server.load_settings(data)['home_location']['city'] == 'Seattle'
    assert server.home_location(server.load_settings(data))['country'] == 'United States'
    assert server.home_location({'home_location': 'Hungary'}) is None  # the plain text of an earlier version
    assert server.save_home_location(data, {'country': '  '}) is None and server.save_home_location(data, None) is None
    assert server.load_settings(data) == {'gaggimate_host': 'http://10.0.0.5'}
    # the default currency of a bean's price: an ISO code in capitals, a symbol or a short word as typed; empty removes it
    assert server.save_currency(data, ' huf ') == 'HUF' and server.save_currency(data, 'Ft') == 'Ft' and server.save_currency(data, '€') == '€'
    for bad in ('<b>', 'a' * 9, 'HUF;'):
        try:
            server.save_currency(data, bad)
            raise AssertionError(f'accepted {bad!r}')
        except ValueError:
            pass
    assert server.load_settings(data)['currency'] == '€'
    assert server.save_currency(data, '') is None and server.save_currency(data, None) is None
    assert server.load_settings(data) == {'gaggimate_host': 'http://10.0.0.5'}
    (data / 'settings.json').write_text('not json', encoding='utf-8')
    assert server.load_settings(data) == {}

with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = Path(tmp)
    httpd.shots_dir = httpd.archive_dir = httpd.profiles_dir = Path(tmp)
    httpd.default_gaggimate = '127.0.0.1:9'  # the start-up value (--gaggimate)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        assert call(port, '/api/settings') == (200, {'gaggimate_host': '127.0.0.1:9', 'saved': False, 'home_location': None, 'currency': None})
        assert call(port, '/api/status')[1]['gaggimate_host'] == '127.0.0.1:9'
        status, body = call(port, '/api/settings', {'gaggimate_host': 'not a host'})
        assert status == 400 and 'IP or host name' in body['error']
        assert call(port, '/api/settings', {'gaggimate_host': '127.0.0.1:8792'}) == (200, {'gaggimate_host': '127.0.0.1:8792', 'saved': True})
        assert httpd.default_gaggimate == '127.0.0.1:8792'  # the next request without a host uses it
        for empty in ({}, {'foo': 1}):   # nothing known to save: said so, not taken for an empty machine address
            status, body = call(port, '/api/settings', empty)
            assert status == 400 and body['error'] == 'nothing to save', (status, body)
        assert httpd.default_gaggimate == '127.0.0.1:8792'
        assert call(port, '/api/status')[1]['gaggimate_host'] == '127.0.0.1:8792'
        assert json.loads((Path(tmp) / 'settings.json').read_text(encoding='utf-8')) == {'gaggimate_host': '127.0.0.1:8792'}
        # the location alone: the address stays
        status, body = call(port, '/api/settings', {'home_location': {'country': 'Hungary', 'city': 'Debrecen'}})
        assert status == 200 and body['home_location']['city'] == 'Debrecen' and body['gaggimate_host'] == '127.0.0.1:8792', body
        assert call(port, '/api/settings')[1]['home_location']['city'] == 'Debrecen' and httpd.default_gaggimate == '127.0.0.1:8792'
        status, body = call(port, '/api/settings', {'home_location': {'country': 'Hungary', 'city': 'Nowhere'}})
        assert status == 400 and 'city list of Hungary' in body['error'], body
        assert call(port, '/api/settings', {'home_location': None})[1]['home_location'] is None
        # the currency alone: the address stays
        status, body = call(port, '/api/settings', {'currency': 'eur'})
        assert status == 200 and body['currency'] == 'EUR' and httpd.default_gaggimate == '127.0.0.1:8792', body
        assert call(port, '/api/settings')[1]['currency'] == 'EUR'
        assert call(port, '/api/settings', {'currency': '<x>'})[0] == 400
        assert call(port, '/api/settings', {'currency': ''})[1]['currency'] is None
    finally:
        httpd.shutdown()

print('Settings test passed.')
