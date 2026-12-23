"""The connection log (link_events.py): a silence of the machine is recorded with its length and whether BenchMate itself was held up too; the requests of those seconds
are listed; a reconnect after a silence and a reader that stopped by itself are recorded; the file keeps them; GET /api/link/events shows them. Against the mock machine."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import link_events as le
import machine_ws
import server
from mock_machine import ModeMachine

# -- the pure parts ---------------------------------------------------------------------
assert le.short_path('/api/shots/shot-000257.json?fresh=0') == '/api/shots/*'
assert le.short_path('/api/settings') == '/api/settings' and le.short_path('/index.html') == 'page files' and le.short_path('/api/pid/curves/12') == '/api/pid/curves/*'
ev = le.LinkEvents()
for p in ('/api/shots/a.json', '/api/shots/b.json', '/api/settings', '/index.html'):
    ev.note_request('in', p)
ev.note_request('out', '/api/settings')
now = time.monotonic()
assert ev.requests_between(now - 5, now + 1)[0] == '2× in /api/shots/*', ev.requests_between(now - 5, now + 1)
assert '1× out /api/settings' in ev.requests_between(now - 5, now + 1) and ev.requests_between(now + 10, now + 20) == []
# a silence with no hold-up of BenchMate is the machine's; one that overlaps a hold-up is BenchMate's
t = time.monotonic()
assert ev.gap(4.0, t)['cause'] == 'machine'
ev.lags.append((t + 5.0, 2.0))
assert ev.gap(4.0, t + 5.5)['cause'] == 'app'
assert ev.gap(3.0, t + 60.0)['cause'] == 'machine', 'an old hold-up does not count'
# the newest first, the counts of the last 24 hours, the cap
rows = ev.recent(10)
assert rows[0]['kind'] == 'gap' and rows[0]['at'] >= rows[-1]['at']
s = ev.summary(24)
assert s['gap'] == 3 and s['machine'] == 2 and s['app'] == 1 and s['longest_s'] == 4.0, s
for _ in range(le.MAX_EVENTS + 20):
    ev.record('lag', seconds=1.1)
assert len(ev.events) == le.MAX_EVENTS
# the file: written on each event, read back by configure, a broken file starts empty
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'link-events.json'
    a = le.LinkEvents(path)
    a.record('drop', detail='OSError at machine_ws.py:1', requests=['1× out /api/settings'])
    b = le.LinkEvents()
    b.configure(path)
    assert b.events[-1]['kind'] == 'drop' and b.events[-1]['requests'] == ['1× out /api/settings'], b.events
    path.write_text('{broken', encoding='utf-8')
    c = le.LinkEvents()
    c.configure(path)
    assert c.events == []


def kinds(kind):
    return [e for e in le.EVENTS.events if e['kind'] == kind]


def wait(cond, seconds=5.0):
    deadline = time.time() + seconds
    while time.time() < deadline and not cond():
        time.sleep(0.05)
    return cond()


# -- the link against the mock machine --------------------------------------------------
le.EVENTS.events.clear()
le.EVENTS.lags.clear()
old_gap = le.GAP_S
le.GAP_S = 0.6
machine = ModeMachine()
link = machine_ws.MachineLink(lambda: machine.host)
machine_ws._LINK = link
try:
    link.keep_open()
    assert wait(lambda: link.fresh(1.0)), 'the link should be up'
    assert kinds('gap') == [], 'no silence yet'
    # the machine goes quiet for ~1.3 s and the connection stays open: a gap, the machine's
    le.EVENTS.note_request('out', '/api/settings')
    machine.silent = True
    time.sleep(1.3)
    machine.silent = False
    assert wait(lambda: kinds('gap')), 'the silence should be recorded'
    first = kinds('gap')[0]
    assert 1.0 <= first['seconds'] <= 3.0 and first['cause'] == 'machine', first
    assert '1× out /api/settings' in first.get('requests', []), first
    # the same silence while BenchMate was held up too: the app's
    n = len(kinds('gap'))
    le.EVENTS.lags.append((time.monotonic() + 1.0, 1.5))
    machine.silent = True
    time.sleep(1.3)
    machine.silent = False
    assert wait(lambda: len(kinds('gap')) > n)
    assert kinds('gap')[-1]['cause'] == 'app', kinds('gap')[-1]
    # a silence long enough for the keeper to give the socket up is a `stale` event
    link.STALE_S = 0.5
    machine.silent = True
    assert wait(lambda: kinds('stale')), 'a stale reconnect is recorded'
    machine.silent = False
    link.STALE_S = 10.0
    # the machine closes the connection by itself: the reader stops by itself, a `drop` event
    assert wait(lambda: link.fresh(1.0)), 'the link is back'
    machine.drop()
    assert wait(lambda: kinds('drop')), 'a drop is recorded'
    assert ' at ' in kinds('drop')[0]['detail'], kinds('drop')[0]   # "Type at file:line"
    # the controller link (firmware 1.10.0 reports lnk, rssi, lat, rtx in the status frames): a silence carries the link as it was and as it is
    assert wait(lambda: link.fresh(1.0)), 'the link is back after the drop'
    machine.state.update({'lnk': 'ble', 'rssi': -52, 'lat': 152, 'rtx': 5})
    assert wait(lambda: le.EVENTS.link_now.get('rtx') == 5), 'the facts of the status frames are kept'
    time.sleep(2.4)   # a link sample is kept every LINK_SAMPLE_S
    n = len(kinds('gap'))
    machine.silent = True
    machine.state.update({'rtx': 9, 'lat': 400, 'rssi': -61})
    time.sleep(1.3)
    machine.silent = False
    assert wait(lambda: len(kinds('gap')) > n), 'the silence is recorded'
    info = kinds('gap')[-1].get('link')
    assert info == {'link': 'ble', 'rssi_dbm': -61, 'latency_ms': 400, 'latency_before_ms': 152, 'resent': 4}, info
    # the facts of an unmeasured link are left out: lat -1, rssi 0
    assert le.LinkEvents().link_around(0) is None
    probe = le.LinkEvents()
    probe.note_link({'lnk': 'uart', 'rssi': 0, 'lat': -1, 'rtx': 0})
    assert probe.link_around(time.monotonic() + 1) == {'link': 'uart', 'resent': 0}, probe.link_around(time.monotonic() + 1)
    probe.note_link({'lnk': 'ble', 'rssi': -70})
    assert probe.link_around(time.monotonic() + 1)['rssi_dbm'] == -70 and 'latency_ms' not in probe.link_around(time.monotonic() + 1)
finally:
    link.stop_keeping()
    link.close()
    le.GAP_S = old_gap

# -- what the health check keeps of a status frame and of the OTA answer (firmware 1.10.0) ---------------------------
sample = machine_ws._status_sample({'ct': 90, 'lnk': 'ble', 'rssi': -52, 'lat': 152, 'rtx': 5}, time.monotonic())
assert (sample['lnk'], sample['rssi'], sample['lat'], sample['rtx']) == ('ble', -52, 152, 5), sample
assert machine_ws._status_sample({'ct': 90}, time.monotonic())['lnk'] is None, 'an older firmware: no link data'
ota = machine_ws._ota_settings({'displayVersion': 'v1.10.0', 'spiffsTotal': 1572864, 'spiffsUsed': 600000, 'spiffsFree': 972864, 'spiffsUsedPct': 38, 'heapFree': 150000, 'heapLargest': 90000, 'heapTotal': 300000, 'controllerTaskHealth': True, 'secret': 'x'})
assert ota['spiffsUsedPct'] == 38 and ota['heapLargest'] == 90000 and ota['controllerTaskHealth'] is True and 'secret' not in ota, ota

# -- the route --------------------------------------------------------------------------
httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
httpd.default_gaggimate = '127.0.0.1:9'
threading.Thread(target=httpd.serve_forever, daemon=True).start()
try:
    with urllib.request.urlopen(f'http://127.0.0.1:{httpd.server_address[1]}/api/link/events?limit=2', timeout=10) as r:
        body = json.loads(r.read())
    assert len(body['events']) == 2 and body['events'][0]['at'] >= body['events'][1]['at'], body['events']
    assert body['summary']['gap'] >= 2 and body['gap_s'] == old_gap and 'lag_s' in body, body['summary']
    with urllib.request.urlopen(f'http://127.0.0.1:{httpd.server_address[1]}/api/link/events?limit=x', timeout=10) as r:
        assert json.loads(r.read())['events'], 'a bad limit gives the default'
finally:
    httpd.shutdown()
    httpd.server_close()
src = (Path(__file__).resolve().parents[1] / 'backend' / 'machine_ws.py').read_text(encoding='utf-8')
assert 'link_events.EVENTS.gap(quiet, now)' in src and 'link_events.EVENTS.stale(' in src and 'link_events.EVENTS.drop(' in src
web = Path(__file__).resolve().parents[1] / 'web'
diag = (web / 'diagnose.html').read_text(encoding='utf-8')
assert 'id="linkLog"' in diag and '<script type="module" src="link-events-card.js"></script>' in diag, 'the card is on the Diagnose page'
print('the connection log records a silence, its cause, the requests of those seconds, a stale reconnect and a drop')
