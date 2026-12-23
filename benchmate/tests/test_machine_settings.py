"""The machine's settings are read once for everyone (machine_settings.py) and a page that reads many shots at once does not ask the machine for each note
(GET /api/shots/<file>?fresh=0). Offline: a fake http_get that counts, a temporary data folder, the real HTTP handler."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import shutil
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import machine_notes
import machine_settings
import net_guard
import netio
import server
import shot_notes as sn

calls = []
answer = {'body': b'{"pid": "30,0.2,340,0.2", "pumpModelCoeffs": "10.205,5.521"}', 'fail': False}


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    calls.append(url)
    if answer['fail']:
        raise RuntimeError('No route to host')
    if '/api/history/' in url:
        return b'{"rating": 4}'
    return answer['body']


original = netio.http_get
netio.http_get = fake_http_get
try:
    # the settings: one read for every caller inside MAX_AGE_S
    machine_settings._cache.clear()
    assert machine_settings.read('127.0.0.1:1', max_age=10)['pid'] == '30,0.2,340,0.2'
    assert machine_settings.read('127.0.0.1:1', max_age=10)['pumpModelCoeffs'] == '10.205,5.521'
    assert len(calls) == 1 and calls[0].endswith('/api/settings'), calls
    machine_settings.read('127.0.0.1:2', max_age=10)
    assert len(calls) == 2, 'another machine address has its own answer'
    machine_settings.read('127.0.0.1:1', max_age=0)
    assert len(calls) == 3, 'max_age 0 always reads'
    # test mode keeps nothing by default, so a test that changes the answer sees it
    n = len(calls)
    machine_settings.read('127.0.0.1:1')
    machine_settings.read('127.0.0.1:1')
    assert len(calls) == n + 2 and net_guard.active()
    # an error is never kept; an answer that is not an object is {}
    machine_settings._cache.clear()
    answer['fail'] = True
    try:
        machine_settings.read('127.0.0.1:1', max_age=10)
        raise AssertionError('the error should reach the caller')
    except RuntimeError:
        pass
    answer['fail'] = False
    answer['body'] = b'[1, 2]'
    assert machine_settings.read('127.0.0.1:1', max_age=10) == {}
    # callers that ask together share one read (a thread per caller)
    machine_settings._cache.clear()
    answer['body'] = b'{"pid": "1,2,3,4"}'
    calls.clear()
    out = []
    threads = [threading.Thread(target=lambda: out.append(machine_settings.read('127.0.0.1:1', max_age=10))) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(calls) == 1 and all(o['pid'] == '1,2,3,4' for o in out), (len(calls), out)

    # a shot read with ?fresh=0 does not ask the machine for its note; the plain read does; the saved rating is laid over either way
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        shots, notes = data / 'shots', data / 'notes'
        shots.mkdir()
        shutil.copy(Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json', shots / 'shot-000257.json')
        sn.save_local(notes, 257, sn.sanitise({'rating': 5, 'basket': 'IMS B682'}))
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        httpd.shots_dir, httpd.notes_dir, httpd.default_gaggimate = shots, notes, '127.0.0.1:9'
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]

        def get(path):
            with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=10) as r:
                return json.loads(r.read())

        try:
            machine_notes._NOTES_CACHE.clear()
            machine_notes._NOTES_OFFLINE['until'] = 0.0
            calls.clear()
            quiet = get('/api/shots/shot-000257.json?fresh=0')
            assert calls == [], f'?fresh=0 must not reach the machine: {calls}'
            assert quiet['notes']['rating'] == 5 and quiet['notes']['basket'] == 'IMS B682', 'the saved rating is laid over'
            plain = get('/api/shots/shot-000257.json')
            assert any('/api/history/' in u for u in calls), 'the plain read asks the machine for the note'
            assert plain['notes']['rating'] == 5
            calls.clear()
            get('/api/shots/shot-000257.json?raw=1')
            assert calls == [], 'raw reads the file as stored'
        finally:
            httpd.shutdown()
            httpd.server_close()
finally:
    netio.http_get = original

# the pages that read many shots at once ask without the machine
web = Path(__file__).resolve().parents[1] / 'web'
for name in ('machine.js', 'shot-diagnosis.js', 'analysis-page.js', 'viewer/notes.js'):
    assert '?fresh=0' in (web / name).read_text(encoding='utf-8'), name
assert 'ENV PYTHONUNBUFFERED=1' in (Path(__file__).resolve().parents[1] / 'Dockerfile').read_text(encoding='utf-8')
print('the machine is asked once for its settings and not for a dozen notes')
