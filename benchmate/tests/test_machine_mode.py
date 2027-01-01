"""Mode buttons on Diagnose: POST /api/machine/mode -> req:change-mode over the shared link (mock /ws).
Refused while a shot runs (the firmware would stop it) or the machine isn't ready; steam, hot water and
a flush may be stopped by a switch. The result is the mode the machine reports afterwards (the firmware
sends no answer)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import netio
import machine_ws
import machine_control
import server
from mock_machine import ModeMachine



def call(port, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/machine/mode', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


machine = ModeMachine()
link = server.MachineLink(lambda: machine.host)


def changes():
    return [r['mode'] for r in machine.requests if r['tp'] == 'req:change-mode']



# directly
result = server.change_machine_mode(link, 2)
assert result['ok'] and result['machine_mode'] == 2 and result['previous'] == 0 and result['label'] == 'Steam', result
assert changes() == [2]
assert server.change_machine_mode(link, 2)['ok'] and changes() == [2]  # already there: nothing is sent
for bad in (4, 9, -1, '1', True, None):
    try:
        server.change_machine_mode(link, bad)
        raise AssertionError(f'accepted mode {bad!r}')
    except ValueError:
        pass
machine.state['process'] = {'a': 1, 's': 'brew', 'l': 'Main Extraction', 'u': 0}
try:
    server.change_machine_mode(link, 0)
    raise AssertionError('switched during a running shot')
except server.MachineBusy as e:
    assert 'shot is running' in str(e)
machine.state['process'] = {'a': 1}  # the steam process: leaving steam mode stops it, as on the machine
assert server.change_machine_mode(link, 1)['ok'] and changes() == [2, 1]
machine.state['process'] = {'a': 1, 's': 'brew', 'l': 'Flush', 'u': 1}  # a flush may be stopped too
assert server.change_machine_mode(link, 2)['ok'] and changes() == [2, 1, 2]
machine.state['process'] = {'a': 0}
machine.state['sys'] = {'s': 'waiting'}
try:
    server.change_machine_mode(link, 0)
    raise AssertionError('switched while not ready')
except server.MachineBusy as e:
    assert 'not ready' in str(e)
assert changes() == [2, 1, 2]
machine.state['sys'] = {'s': 'ready'}

# through the route
with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = httpd.shots_dir = httpd.archive_dir = httpd.profiles_dir = Path(tmp)
    httpd.default_gaggimate = machine.host
    machine_ws._LINK = link
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        status, body = call(port, {'mode': 1})
        assert status == 200 and body['ok'] and body['machine_mode'] == 1, body
        assert call(port, {'mode': 'steam'})[0] == 400
        assert call(port, {'mode': 0, 'host': '127.0.0.1:9'})[0] == 400  # not the saved machine
        machine.state['process'] = {'a': 1, 's': 'infusion', 'u': 0}
        assert call(port, {'mode': 0})[0] == 409
        assert changes() == [2, 1, 2, 1]
    finally:
        machine_ws._LINK = None
        httpd.shutdown()
        link.close()

# the top-bar lamp: the shared link's mode while it is open, else a TCP check (no websocket)
machine.state.update({'m': 0, 'process': None, 'sys': {'s': 'ready'}})
link2 = server.MachineLink(lambda: machine.host)
assert server.change_machine_mode(link2, 1)['ok']
state = server.machine_state(link2, machine.host)
assert state['reachable'] and state['mode'] == 1 and state['mode_label'] == 'Brew' and state['source'] == 'link', state
saved = {'host': machine.host}
link3 = server.MachineLink(lambda: saved['host'])
assert server.change_machine_mode(link3, 1)['ok']
closed = socket.socket(); closed.bind(('127.0.0.1', 0)); gone = closed.getsockname()[1]; closed.close()
saved['host'] = f'127.0.0.1:{gone}'  # a new saved address: the open link to the old one does not count
assert server.machine_state(link3, saved['host'])['reachable'] is False
link3.close()
link2.close()
state = server.machine_state(link2, machine.host)
assert state['reachable'] and state['mode'] is None and state['source'] == 'tcp', state  # the port answers
closed = socket.socket(); closed.bind(('127.0.0.1', 0)); port = closed.getsockname()[1]; closed.close()
assert server.machine_state(None, f'127.0.0.1:{port}')['reachable'] is False

# Start / Stop shot (POST /api/machine/shot -> control_shot)
machine.state.update({'m': 0, 'process': None, 'sys': {'s': 'ready'}})
link4 = server.MachineLink(lambda: machine.host)


def starts():
    return [r for r in machine.requests if r['tp'] == 'req:process:activate']


try:
    server.control_shot(link4, 'start')
    raise AssertionError('started outside Brew mode')
except server.MachineBusy as e:
    assert 'Brew' in str(e)
assert server.change_machine_mode(link4, 1)['ok']
machine.state['warn'] = [{'k': 'water', 'a': 1, 'l': 2}]  # an error-level warning: the firmware would ask on its screen
try:
    server.control_shot(link4, 'start')
    raise AssertionError('started with an error warning')
except server.MachineBusy as e:
    assert 'the machine reports: Water tank low. Fix it' in str(e), e
_util = (Path(__file__).resolve().parents[1] / 'web' / 'util.js').read_text(encoding='utf-8')  # the pages use the same words
assert all(f"{k}: '{v}'" in _util for k, v in machine_control.MACHINE_WARNINGS.items())
machine.state['warn'] = [{'k': 'scale', 'a': 1, 'l': 1}]  # a plain warning does not block
assert starts() == []
machine.state['puid'] = 'manual'
try:
    server.control_shot(link4, 'start')
    raise AssertionError('started a Manual Shot')
except server.MachineBusy as e:
    assert 'only on the machine' in str(e), e
assert starts() == []
machine.state['puid'] = 'p9bar'
result = server.control_shot(link4, 'start')
assert result['ok'] and result['running'], result
assert starts()[-1].get('ignoreWarnings') is False
try:
    server.control_shot(link4, 'start')
    raise AssertionError('started twice')
except server.MachineBusy as e:
    assert 'already running' in str(e)
result = server.control_shot(link4, 'stop')
assert result['ok'] and not result['running'], result
assert server.control_shot(link4, 'stop')['ok']  # nothing running: nothing to do
for bad in ('go', None, 1):
    try:
        server.control_shot(link4, bad)
        raise AssertionError(f'accepted {bad!r}')
    except ValueError:
        pass

# Run backflush (POST /api/machine/backflush -> start_backflush): the firmware's own cleaning start
def backflushes():
    return [r for r in machine.requests if r['tp'] == 'req:cleaning:backflush:start']


machine.state.update({'m': 0, 'process': None, 'sys': {'s': 'ready'}, 'warn': [{'k': 'backflush', 'a': 1, 'l': 2}]})
result = server.start_backflush(link4)  # in Standby and with the backflush reminder itself: fine, the firmware switches to Brew
assert result['ok'] and result['running'] and result['previous_profile'] == {'id': 'p9bar', 'label': '9 Bar'}, result
assert result['seconds'] == 90, result  # the built-in profile's length (loaded: the list has no phases), for the countdown
assert len(backflushes()) == 1 and machine.selected == 'flush'
try:
    server.start_backflush(link4)
    raise AssertionError('started a backflush while one runs')
except server.MachineBusy as e:
    assert 'running' in str(e)
assert len(backflushes()) == 1
machine.state['process'] = None
assert server.start_backflush(link4)['previous_profile'] is None  # the backflush profile was still selected: nothing to go back to
machine.state['process'] = None
for state, word in (({'warn': [{'k': 'water', 'a': 1, 'l': 2}]}, 'Water tank low'), ({'warn': [], 'sys': {'s': 'waiting'}}, 'not ready')):
    machine.state.update(state)
    try:
        server.start_backflush(link4)
        raise AssertionError(f'started with {state}')
    except server.MachineBusy as e:
        assert word in str(e), e
assert len(backflushes()) == 2
machine.state.update({'sys': {'s': 'ready'}, 'warn': []})

# firmware without the cleaning schedule (the v1.9.0 release): select 'flush', Brew, activate; recorded here at the end
done = []
machine.state.update({'m': 0, 'process': None})
machine.selected = 'p9bar'
before = len(machine.requests)
result = server.start_backflush(link4, legacy=True, on_finished=lambda: done.append(1))
assert result['ok'] and result['previous_profile'] == {'id': 'p9bar', 'label': '9 Bar'}, result
assert result['seconds'] == 90, result
sent = [r['tp'] for r in machine.requests[before:]]
assert sent == ['req:profiles:list', 'req:profiles:select', 'req:change-mode', 'req:profiles:load', 'req:process:activate'], sent
assert machine.selected == 'flush' and machine.state['m'] == 1 and not backflushes()[2:]
watch = next(fn for fn in link4.listeners if isinstance(fn, machine_control.BackflushWatch))
assert watch.planned_s == 90
machine.state['process'] = {'a': 1, 's': 'brew', 'l': 'Pressurize', 'e': 89000, 'u': 1}
time.sleep(0.4)
machine.state['process'] = None  # the firmware clears a finished utility run at once
time.sleep(0.4)
assert done == [1] and watch not in link4.listeners
# stopped half way: not recorded
machine.state['process'] = None
server.start_backflush(link4, legacy=True, on_finished=lambda: done.append(2))
machine.state['process'] = {'a': 1, 's': 'brew', 'l': 'Depressurize', 'e': 30000, 'u': 1}
time.sleep(0.4)
assert server.control_shot(link4, 'stop')['ok']
time.sleep(0.4)
assert done == [1] and not any(isinstance(fn, machine_control.BackflushWatch) for fn in link4.listeners)
# no backflush profile on the machine: nothing is selected or started
machine.has_flush, machine.selected = False, 'p9bar'
before = len(machine.requests)
try:
    server.start_backflush(link4, legacy=True)
    raise AssertionError('started without a backflush profile')
except server.MachineBusy as e:
    assert 'backflush profile' in str(e)
assert [r['tp'] for r in machine.requests[before:]] == ['req:profiles:list']

# no 'flush' id, but the user's own profiles named Backflush: one is chosen and run; a plain (not utility) one
# runs as a shot and ends with "Finished", which counts; stopped, it keeps its phase name and does not
machine.extra = [('bf01', 'Backflush quick'), ('bf02', 'Daily BACKFLUSH'), ('x9', 'Turbo')]
assert [r['id'] for r in server.backflush_profiles(link4)] == ['bf01', 'bf02'], server.backflush_profiles(link4)  # by name
try:
    server.start_backflush(link4, legacy=True)
    raise AssertionError('guessed between two backflush profiles')
except server.MachineBusy as e:
    assert 'choose' in str(e)
for bad in ('x9', 'p9bar', 'nope'):
    try:
        server.start_backflush(link4, legacy=True, profile_id=bad)
        raise AssertionError(f'ran {bad} as a backflush')
    except ValueError:
        pass
machine.state['process'] = None
result = server.start_backflush(link4, legacy=True, profile_id='bf02', on_finished=lambda: done.append(3))
assert result['ok'] and result['profile'] == {'id': 'bf02', 'label': 'Daily BACKFLUSH'} and machine.selected == 'bf02', result
assert result['previous_profile'] == {'id': 'p9bar', 'label': '9 Bar'}
machine.state['process'] = {'a': 1, 's': 'brew', 'l': 'Pressurize', 'e': 20000, 'u': 0}
time.sleep(0.4)
machine.state['process'] = {'a': 0, 's': 'brew', 'l': 'Finished', 'e': 31000, 'u': 0}  # a shot stays in the status
time.sleep(0.4)
assert done == [1, 3], done
machine.state['process'] = None
machine.selected = 'p9bar'
server.start_backflush(link4, legacy=True, profile_id='bf01', on_finished=lambda: done.append(4))
machine.state['process'] = {'a': 1, 's': 'brew', 'l': 'Pressurize', 'e': 5000, 'u': 0}
time.sleep(0.4)
machine.state['process'] = {'a': 0, 's': 'brew', 'l': 'Pressurize', 'e': 6000, 'u': 0}  # stopped by hand
time.sleep(0.4)
assert done == [1, 3] and not any(isinstance(fn, machine_control.BackflushWatch) for fn in link4.listeners)
machine.state['process'] = None
machine.has_flush, machine.extra = True, []

# recorded here: the Cleaning card's history source takes it, shots after it are counted
with tempfile.TemporaryDirectory() as tmp:
    record = Path(tmp) / 'cleaning.json'
    server.record_backflush(record, when='2026-10-10T08:00:00Z')
    assert json.loads(record.read_text(encoding='utf-8'))['backflush']['last_utc'] == '2026-10-10T08:00:00Z'
    shots = Path(tmp) / 'shots'
    shots.mkdir()
    for sid, ts in ((1, '2026-10-09T07:00:00Z'), (2, '2026-10-11T07:00:00Z')):
        (shots / f'shot-{sid:06d}.json').write_text(json.dumps({'shot': {'id': sid, 'timestamp_iso_utc': ts, 'profile_id': 'p9bar'},
                                                                'index_entry': {'id': sid}, 'notes': {}}), encoding='utf-8')
    original = netio.http_get
    netio.http_get = lambda *a, **k: json.dumps({'targetSteamTemp': 145}).encode()
    try:
        c = server.cleaning_status('127.0.0.1:1', shots, Path(tmp) / 'notes', record)
    finally:
        netio.http_get = original
    assert c['source'] == 'history' and c['backflush']['last_utc'] == '2026-10-10T08:00:00Z' and c['backflush']['shots_since'] == 1, c
link4.close()

print('Machine mode test passed.')
