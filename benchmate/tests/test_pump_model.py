"""Diagnose -> PID -> Pump flow (1.5.11): GET /api/machine/pump-model gives the machine's pump flow model (the one field `pumpModelCoeffs` of its
settings, nothing else), a damaged value is dropped, firmware without the field and an unreachable machine are said in words. Offline: fake http_get."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import netio
import pump_model
import server

answer = {'settings': {'pid': '30,0.2,340,0.2', 'wifiPassword': 'secret', 'pumpModelCoeffs': '10.205,5.521'}}
asked = []


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    asked.append(url)
    if answer['settings'] is None:
        raise RuntimeError(f'HTTP download failed: {url} (<urlopen error [Errno 113] No route to host>)')
    return json.dumps(answer['settings']).encode()


# the string: two to four plain numbers, nothing else
for ok in ('10.205,5.521', ' 10.205 , 5.521 ', '0,0,-0.5854,10.79', '1e-3,2,3,4'):
    assert pump_model.clean_coeffs(ok) is not None, ok
assert pump_model.clean_coeffs(' 10.205 , 5.521 ') == '10.205,5.521'
for bad in ('', '10', '1,2,3', '1,2,3,4,5', 'a,b', '10.205;5.521', '1,2\n<script>', None, 5, 'x' * 100):
    assert pump_model.clean_coeffs(bad) is None, bad

original = netio.http_get
netio.http_get = fake_http_get
try:
    r = pump_model.pump_model('127.0.0.1:1')
    assert r['reported'] is True and r['coeffs'] == '10.205,5.521' and r['machine_error'] is None, r
    assert asked and asked[0].endswith('/api/settings'), asked
    assert 'secret' not in json.dumps(r) and '30,0.2' not in json.dumps(r), 'nothing else of the settings passes'
    assert set(r) == {'host', 'coeffs', 'reported', 'machine_error'}

    answer['settings'] = {'pumpModelCoeffs': '0,0,-0.5854,10.79'}
    assert pump_model.pump_model('127.0.0.1:1')['coeffs'] == '0,0,-0.5854,10.79'

    answer['settings'] = {'pumpModelCoeffs': 'rm -rf /'}   # a damaged value: reported, but not passed on
    r = pump_model.pump_model('127.0.0.1:1')
    assert r['reported'] is True and r['coeffs'] is None, r

    answer['settings'] = {'pid': '30,0.2,340,0.2'}   # older firmware: no such field
    r = pump_model.pump_model('127.0.0.1:1')
    assert r['reported'] is False and r['coeffs'] is None and r['machine_error'] is None, r

    answer['settings'] = None   # the machine cannot be reached: a readable reason
    r = pump_model.pump_model('127.0.0.1:1')
    assert r['machine_error'] and r['coeffs'] is None, r
finally:
    netio.http_get = original

# the history: a new line only when the value changed, dated from when it was seen
assert pump_model.canon(' 10.205 , 5.5210 ') == '10.205,5.521' and pump_model.canon('1,2,3') is None and pump_model.canon(None) is None
with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    assert pump_model.history(d) == {'rows': [], 'current': None}
    assert pump_model.record(d, '10.205,5.521', '2026-11-01T06:00:00Z')
    assert not pump_model.record(d, '10.205, 5.521', '2026-11-01T07:00:00Z'), 'the same value again: no new line'
    assert not pump_model.record(d, 'nonsense') and not pump_model.record(d, '1,2,3')
    assert pump_model.record(d, '9.8,5.9', '2026-11-10T06:00:00Z')
    h = pump_model.history(d)
    assert [r['coeffs'] for r in h['rows']] == ['10.205,5.521', '9.8,5.9'] and h['current']['coeffs'] == '9.8,5.9', h
    assert h['rows'][0] == {'coeffs': '10.205,5.521', 'seen_at_utc': '2026-11-01T06:00:00Z', 'source': 'settings'}
    for i in range(pump_model.HISTORY_MAX + 5):                       # the newest HISTORY_MAX are kept
        pump_model.record(d, f'10,{i + 1}')
    assert len(pump_model.load_history(d)) == pump_model.HISTORY_MAX
    (d / 'pump-history.json').write_text('{ broken', encoding='utf-8')
    assert pump_model.load_history(d) == [], 'a damaged file reads as empty'

    # the watcher: reads at most once a POLL_S, never two at once, a failure is quietly tried again later; reads only
    seen, now = [], [0.0]
    watch = pump_model.PumpWatch(d, lambda: '127.0.0.1:1', reader=lambda host: seen.append(host) or '10.205,5.521', clock=lambda: now[0])
    assert watch.refresh(False) is True
    for _ in range(100):
        if not watch.busy:
            break
        time.sleep(0.02)
    assert seen == ['127.0.0.1:1'] and pump_model.history(d)['current']['coeffs'] == '10.205,5.521'
    assert watch.refresh(False) is False, 'too soon after the last read'
    now[0] = pump_model.POLL_S + 1
    assert watch({'tp': 'evt:status'}) is None
    for _ in range(100):
        if not watch.busy:
            break
        time.sleep(0.02)
    assert len(seen) == 2, seen
    watch.refresh(True)                                               # forced: after a shot sync
    broken = pump_model.PumpWatch(d, lambda: '127.0.0.1:1', reader=lambda host: (_ for _ in ()).throw(RuntimeError('away')))
    broken.refresh(True)
    time.sleep(0.2)
    assert pump_model.history(d)['current']['coeffs'] == '10.205,5.521', 'a failed read changes nothing'

# the route is registered, and it only reads
import serversrc
src = serversrc.read()
assert "('/api/machine/pump-model', 'get_machine_pump_model')" in src
assert "('/api/machine/pump-model', post" not in src and "('/api/pump/history', 'get_pump_history')" in src and "('/api/pump/history', post" not in src
assert 'server.pump_watch = pump_model.PumpWatch(' in src and 'server.pump_watch.refresh()' in src
assert hasattr(server, 'pump_model')
print('the pump flow model is read from the machine, one field, nothing written')
