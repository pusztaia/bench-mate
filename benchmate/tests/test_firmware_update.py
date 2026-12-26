"""Diagnose -> Update and backup (firmware_update.py): the GaggiMate's versions and channel, the channel switch and the machine's own over-the-air update,
over the one shared link to a mock machine. The writes need `confirm`; the update is refused while a process runs, while an update runs, when
nothing is behind and when the backup fails, and the backup always comes first. Nothing reaches a real machine."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import firmware_update as fw
import machine_ws
import server
from machine_control import MachineBusy
from mock_machine import ModeMachine


def raises(exc, fn, *args, **kw):
    try:
        fn(*args, **kw)
    except exc as e:
        return str(e) or True
    return False


machine = ModeMachine()
link = server.MachineLink(lambda: machine.host)
sent = lambda tp, **match: [r for r in machine.requests if r['tp'] == tp and all(r.get(k) == v for k, v in match.items())]
calls = []


def starts(n):
    """The mock's req:ota-start requests once `n` have arrived (the request travels over the socket)."""
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and len(sent('req:ota-start')) < n:
        time.sleep(0.05)
    return sent('req:ota-start')


def backup_ok(host, data_dir, archive_dir):
    calls.append(('backup', len(sent('req:ota-start'))))
    return {'name': 'gaggimate-backup-test.zip'}


def backup_fails(*_a):
    raise RuntimeError('the machine did not answer')


tmp = Path(tempfile.mkdtemp())

# the status: versions, what is behind, the channel
s = fw.status(link)
assert s['versions'] == {'display': 'v1.10.0', 'controller': 'v1.10.0', 'latest': '1.11.0'}, s
assert s['display_info'] == {}, s   # an older firmware sends no uptime, restart reason or addresses
machine.ota.update(displayUptime=3700, displayResetReason=3, displayIPAddress='192.0.2.5', displayAPAddress='')
assert fw.status(link)['display_info'] == {'uptime_s': 3700, 'reset_reason': 3, 'ip': '192.0.2.5'}, fw.status(link)   # an empty address is left out
for k in ('displayUptime', 'displayResetReason', 'displayIPAddress', 'displayAPAddress'):
    machine.ota.pop(k)
assert s['behind'] == {'display': True, 'controller': True} and s['channel'] == 'latest' and s['updating'] is False, s

# the channel: a write, so only with confirm; the same channel again writes nothing
assert raises(ValueError, fw.set_channel, link, 'nightly', False) and not sent('req:ota-settings', update=True)
assert raises(ValueError, fw.set_channel, link, 'beta', True)
assert fw.set_channel(link, 'nightly', True)['channel'] == 'nightly' and machine.ota['channel'] == 'nightly'
n = len(sent('req:ota-settings', update=True))
assert fw.set_channel(link, 'nightly', True)['channel'] == 'nightly' and len(sent('req:ota-settings', update=True)) == n, 'no write for the same channel'

# the update: confirm first
assert raises(ValueError, fw.start_update, link, machine.host, tmp, tmp, False, backup=backup_ok) and not calls and not sent('req:ota-start')
# a running process: busy, no backup, no start
machine.state['process'] = {'a': 1, 's': 'brew'}
time.sleep(0.3)
assert raises(MachineBusy, fw.start_update, link, machine.host, tmp, tmp, True, backup=backup_ok) and not calls and not sent('req:ota-start')
machine.state['process'] = None
time.sleep(0.3)
# a failed backup: the update does not start
assert raises(RuntimeError, fw.start_update, link, machine.host, tmp, tmp, True, backup=backup_fails) and not sent('req:ota-start')
# a shot started while the backup was being made: checked again before the start, nothing started
def backup_then_shot(*_a):
    machine.state['process'] = {'a': 1, 's': 'brew'}
    time.sleep(0.3)
    return {'name': 'gaggimate-backup-test.zip'}
assert raises(MachineBusy, fw.start_update, link, machine.host, tmp, tmp, True, backup=backup_then_shot) and not sent('req:ota-start')
machine.state['process'] = None
time.sleep(0.3)
# a second update while the first one is still being prepared (another tab): busy, only one start
inner = []
def backup_and_second_tab(*_a):
    inner.append(raises(MachineBusy, fw.start_update, link, machine.host, tmp, tmp, True, backup=backup_ok))
    return {'name': 'gaggimate-backup-test.zip'}
fw.start_update(link, machine.host, tmp, tmp, True, backup=backup_and_second_tab)
assert inner and inner[0] and len(starts(1)) == 1 and not calls, (inner, calls)
machine.requests[:] = [r for r in machine.requests if r['tp'] != 'req:ota-start']   # the checks below count from here
# an update already running: busy
machine.ota['updating'] = True
assert raises(MachineBusy, fw.start_update, link, machine.host, tmp, tmp, True, backup=backup_ok) and not calls
machine.ota['updating'] = False
# the update: the backup first, then one req:ota-start for both parts
r = fw.start_update(link, machine.host, tmp, tmp, True, backup=backup_ok)
assert r == {'component': 'both', 'latest': '1.11.0', 'backup': 'gaggimate-backup-test.zip'}, r
assert calls == [('backup', 0)] and len(starts(1)) == 1 and starts(1)[0]['cp'] == 'both'
deadline = time.monotonic() + 3
while time.monotonic() < deadline and (fw.status(link).get('progress') or {}).get('phase') != 4:
    time.sleep(0.1)
assert fw.status(link)['progress'] == {'phase': 4, 'progress': 100}, fw.status(link)
# only the display behind -> cp display; nothing behind -> refused
machine.ota['controllerUpdateAvailable'] = False
assert fw.start_update(link, machine.host, tmp, tmp, True, backup=backup_ok)['component'] == 'display' and starts(2)[-1]['cp'] == 'display'
machine.ota['displayUpdateAvailable'] = False
assert raises(ValueError, fw.start_update, link, machine.host, tmp, tmp, True, backup=backup_ok) and len(sent('req:ota-start')) == 2
# an older firmware's answer without the versions: None, nothing behind
for k in ('latestVersion', 'controllerVersion'):
    machine.ota.pop(k)
s = fw.status(link)
assert s['versions'] == {'display': 'v1.10.0', 'controller': None, 'latest': None} and s['behind'] == {'display': False, 'controller': False}, s
machine.ota.update(latestVersion='1.11.0', controllerVersion='v1.10.0', displayUpdateAvailable=True, controllerUpdateAvailable=True)

# the routes: only the saved machine, the shared link, confirm
machine_ws._LINK = link
httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
httpd.data_dir = tmp
httpd.archive_dir = tmp / 'archive'
httpd.default_gaggimate = machine.host
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]


def call(path, body=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method='POST' if body is not None else 'GET')
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


try:
    st, body = call('/api/machine/firmware')
    assert st == 200 and body['versions']['latest'] == '1.11.0' and body['channel'] == 'nightly', body
    assert call('/api/machine/firmware/channel', {'channel': 'latest'})[0] == 400
    assert call('/api/machine/firmware/channel', {'channel': 'latest', 'confirm': True}) == (200, call('/api/machine/firmware')[1])
    assert machine.ota['channel'] == 'latest'
    assert call('/api/machine/firmware/update', {})[0] == 400
    assert call('/api/machine/firmware/update', {'confirm': True, 'host': '10.0.0.9'})[0] == 400   # another machine: refused
    n_before = len(sent('req:ota-start'))
    fw.create_backup, real = backup_ok, fw.create_backup      # the route's backup, without reading a whole machine here
    try:
        st, body = call('/api/machine/firmware/update', {'confirm': True})
    finally:
        fw.create_backup = real
    assert st == 200 and body['component'] == 'both' and len(starts(n_before + 1)) == n_before + 1, (st, body)
finally:
    httpd.shutdown()
    httpd.server_close()
    machine_ws._LINK = None
    link.close()
print('firmware update ok')
