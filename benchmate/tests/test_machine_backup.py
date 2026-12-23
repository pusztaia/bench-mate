"""Machine backup (machine_backup.py, routes_backup.py, history_sync.numbering_clashes): a backup reads the machine and keeps its profiles, settings (never the Wi-Fi),
machine profiles and the shot archive in one ZIP; a plan shows what a restore would change; a restore writes only what is chosen and only the allowed settings, never replaces
a machine note that exists, and refuses while a process runs; the routes guard the write with confirm. Against a local mock machine (HTTP and /ws on one port)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import history_sync
import machine_backup as mb
import machine_control
import server
import shot_log
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame


class Machine:
    """HTTP and /ws on one port: settings, profiles, machine profiles, notes and the shot index."""

    def __init__(self):
        self.settings = {}
        self.profiles = []
        self.machine_profiles = {}
        self.notes = {}
        self.index = b''
        self.posts = []
        self.saved = []
        self.unknown = set()   # settings this firmware does not have: a POST of them is ignored, a GET leaves them out
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(16)
        self.host = f'127.0.0.1:{self.listener.getsockname()[1]}'
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        try:
            data = bytearray()
            while not data.endswith(b'\r\n\r\n'):
                data.extend(recv_exact(conn, 1))
            lines = bytes(data).decode('latin-1').split('\r\n')
            method, path, _ = lines[0].split(' ', 2)
            headers = {k.strip().lower(): v.strip() for k, v in (line.split(':', 1) for line in lines[1:] if ':' in line)}
            if headers.get('upgrade', '').lower() == 'websocket':
                return self._ws(conn)
            body = recv_exact(conn, int(headers.get('content-length') or 0)) if headers.get('content-length') else b''
            route, _, query = path.partition('?')
            status, answer, ctype = '200 OK', b'', 'application/json'
            if method == 'GET' and route == '/api/settings':
                answer = json.dumps(self.settings).encode()
            elif method == 'POST' and route == '/api/settings':
                form = {k: v[0] for k, v in parse_qs(body.decode()).items()}
                self.posts.append(('settings', form))
                if 'pid' in form and form['pid'] == 'refuse':
                    status, answer = '400 Bad Request', b'{"error":"Invalid pid"}'
                else:
                    self.settings.update({k: v for k, v in form.items() if k not in self.unknown})
                    answer = b'{"success":true}'
            elif method == 'GET' and route == '/api/machine-profiles':
                if query.startswith('id='):
                    full = self.machine_profiles.get(unquote(query[3:]))
                    status, answer = ('200 OK', json.dumps(full).encode()) if full else ('404 Not Found', b'{"error":"not found"}')
                else:
                    answer = json.dumps([{'id': i, 'name': p['name'], 'revision': 1, 'settingKeys': list(p.get('settings', {}))} for i, p in self.machine_profiles.items()]
                                        + [{'id': 'builtin-x', 'name': 'Built in', 'revision': 1, 'hash': 'h'}]).encode()
            elif method == 'POST' and route == '/api/machine-profiles':
                form = {k: v[0] for k, v in parse_qs(body.decode()).items()}
                self.posts.append(('machine-profile', form))
                profile = json.loads(form['profile'])
                self.machine_profiles[profile['id']] = profile
                answer = b'{"ok":true}'
            elif method == 'GET' and route == '/api/history/index.bin':
                answer, ctype = self.index, 'application/octet-stream'
            else:
                status, answer = '404 Not Found', b'{"error":"nothing here"}'
            conn.sendall(f'HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\nContent-Length: {len(answer)}\r\nConnection: close\r\n\r\n'.encode() + answer)
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _ws(self, conn):
        conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
        try:
            while True:
                req = json.loads(read_client_text_frame(conn))
                tp, rid = req['tp'], req.get('rid')
                if tp == 'req:profiles:list':
                    out = {'tp': 'res:profiles:list', 'rid': rid, 'profiles': self.profiles}
                elif tp == 'req:profiles:save':
                    profile = dict(req['profile'])
                    profile.setdefault('id', f'new{len(self.profiles)}')
                    self.profiles = [p for p in self.profiles if p.get('id') != profile['id']] + [profile]
                    self.saved.append(profile)
                    out = {'tp': 'res:profiles:save', 'rid': rid, 'profile': profile}
                elif tp == 'req:history:notes:get':
                    out = {'tp': 'res:history:notes:get', 'rid': rid, 'notes': self.notes.get(int(req['id']))}
                elif tp == 'req:history:notes:save':
                    self.notes[int(req['id'])] = req['notes']
                    out = {'tp': 'res:history:notes:save', 'rid': rid}
                else:
                    continue
                send_server_text_frame(conn, json.dumps(out))
        except Exception:
            pass


def make_slog(sid, stamp=1786596120):
    return shot_log.SHOT_HEADER_BASE.pack(shot_log.SHOT_LOG_MAGIC, 8, 0, 512, 250, 0, 0, 0, 0, stamp + sid, b'p', b'Profile', 0)   # the header: start time as in make_index


def make_index(ids, stamp=1786596120):
    out = shot_log.INDEX_HEADER.pack(shot_log.SHOT_INDEX_MAGIC, shot_log.SHOT_INDEX_VERSION, shot_log.SHOT_INDEX_ENTRY_SIZE, len(ids), (max(ids) + 1) if ids else 0, b'\x00' * 16)
    for sid in ids:
        out += shot_log.INDEX_ENTRY.pack(sid, stamp + sid, 30000, 360, 0, 0, b'p'.ljust(32, b'\0'), b'Profile'.ljust(48, b'\0'), 940, 72, 210, b'\x00' * 26)
    return out


PROFILE = {'id': 'abc', 'label': 'Morning Kenya', 'type': 'pro', 'temperature': 93, 'phases': [{'name': 'Fill', 'phase': 'preinfusion', 'valve': 1, 'duration': 10, 'pump': {'target': 'pressure', 'pressure': 3, 'flow': 0}}]}
MP = {'id': 'mp1', 'name': 'My E24', 'revision': 1, 'settings': {'pressureScaling': 1.1}}
SETTINGS = {'pid': '30,0.2,340,0.2', 'pumpModelCoeffs': '10.2,5.5', 'temperatureOffset': -2, 'themeMode': 1, 'homekit': True, 'lastBackflushTime': 5, 'machineHardwareReady': True,
            'wifiSsid': 'HomeNet', 'wifiPassword': 'secret-pass', 'apPassword': 'ap-secret', 'mdnsName': 'gaggimate', 'haPassword': 'ha-secret', 'haUser': 'me'}

machine = Machine()
machine.settings = dict(SETTINGS)
machine.profiles = [dict(PROFILE), {'id': 'flush', 'label': '[Utility] Backflush', 'type': 'pro', 'temperature': 93, 'phases': [{'name': 'x'}]}]
machine.machine_profiles = {'mp1': dict(MP)}
machine.notes = {1: {'rating': 4, 'dose': 18}}
machine.index = make_index([1, 2])

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp) / 'data'
    archive = data / 'shot-archive'
    (archive / 'shots').mkdir(parents=True)
    (archive / 'notes').mkdir()
    (archive / 'shots' / '000001.slog').write_bytes(make_slog(1))
    (archive / 'shots' / '000002.slog').write_bytes(make_slog(2))
    (archive / 'notes' / '000001.json').write_text(json.dumps({'rating': 4, 'dose': 18}), encoding='utf-8')
    (archive / 'notes' / '000002.json').write_text(json.dumps({'rating': 5, 'beanId': 'b1'}), encoding='utf-8')
    (archive / 'index.bin').write_bytes(machine.index)

    # -- a backup ------------------------------------------------------------------------
    made = mb.create_backup(machine.host, data, archive)
    assert made['ok'] and mb.NAME_RE.match(made['name']), made
    assert made['counts'] == {'profiles': 2, 'machine_profiles': 1, 'settings': len(SETTINGS) - len(mb.NEVER), 'shots': 2, 'notes': 2}, made['counts']
    assert made['next_shot_id'] == 3 and made['machine_shots'] == 2
    with zipfile.ZipFile(data / 'machine-backups' / made['name']) as zf:
        names = zf.namelist()
        saved_settings = json.loads(zf.read('settings.json'))
        raw = b''.join(zf.read(n) for n in names)
    assert 'profiles/abc.json' in names and 'machine-profiles/mp1.json' in names and 'shots/shots/000001.slog' in names and 'shots/notes/000002.json' in names and 'shots/index.bin' in names, names
    for secret in ('secret-pass', 'ap-secret', 'ha-secret', 'HomeNet'):
        assert secret.encode() not in raw, f'{secret} must not be in the backup'
    assert 'wifiPassword' not in saved_settings and saved_settings['pid'] == '30,0.2,340,0.2' and saved_settings['haUser'] == 'me'
    assert [b['name'] for b in mb.list_backups(data)] == [made['name']]
    # names: only the ones this module made
    for bad in ('../x.zip', 'machine-backup-1.zip', 'x', '', None):
        try:
            mb.safe_path(data, bad)
            raise AssertionError(f'{bad!r} should be refused')
        except ValueError:
            pass
    try:
        mb.safe_path(data, 'machine-backup-20200101-000000.zip')
        raise AssertionError('a missing backup is NotFound')
    except Exception as e:
        assert type(e).__name__ == 'NotFound'

    # -- the machine is wiped by a firmware flash -----------------------------------------
    machine.settings = {'pid': '1,1,1,1', 'pumpModelCoeffs': '', 'temperatureOffset': 0, 'themeMode': 0, 'homekit': False, 'lastBackflushTime': 0, 'wifiSsid': 'NewNet', 'wifiPassword': 'new-pass'}
    machine.profiles = [{'id': 'flush', 'label': '[Utility] Backflush', 'type': 'pro', 'temperature': 93, 'phases': [{'name': 'x'}]}]
    machine.machine_profiles = {}
    machine.notes = {}
    machine.index = make_index([1])   # a new shot #1 already
    plan = mb.plan_restore(machine.host, data, made['name'])
    assert [(p['label'], p['status']) for p in plan['profiles']] == [('Morning Kenya', 'new')], plan['profiles']   # the built-in flush profile is not offered
    groups = {g['id']: g for g in plan['groups']}
    assert {c['key'] for c in groups['tuning']['changes']} == {'pid', 'pumpModelCoeffs'} and {c['key'] for c in groups['display']['changes']} == {'themeMode'}, groups['tuning']['changes']
    assert groups['integrations']['changes'][0]['key'] == 'homekit' or 'homekit' in {c['key'] for c in groups['integrations']['changes']}
    assert plan['machine_profiles'] == [{'id': 'mp1', 'name': 'My E24', 'status': 'new'}], plan['machine_profiles']
    assert plan['notes'] == {'in_backup': 2, 'on_machine': 1, 'ids': [1]}, plan['notes']
    assert plan['shots']['archived'] == 2 and plan['shots']['machine_next_id'] == 2 and plan['shots']['backup_next_id'] == 3

    # -- a restore writes only what is chosen ---------------------------------------------
    out = mb.restore(machine.host, data, made['name'], {'profiles': ['abc'], 'groups': ['tuning', 'display'], 'machine_profiles': ['mp1'], 'notes': True}, pause_s=0)
    assert out['ok'], out
    assert [p['label'] for p in machine.saved] == ['Morning Kenya'] and machine.saved[0]['id'].startswith('new'), machine.saved   # sent without its old id: the machine gives its own
    assert machine.settings['pid'] == '30,0.2,340,0.2' and machine.settings['pumpModelCoeffs'] == '10.2,5.5' and str(machine.settings['themeMode']) == '1'
    assert machine.settings['temperatureOffset'] == 0 and machine.settings['homekit'] is False, 'groups that were not chosen are untouched'
    assert machine.settings['wifiSsid'] == 'NewNet' and machine.settings['wifiPassword'] == 'new-pass', 'the Wi-Fi is never written'
    assert all(not (set(f) & set(mb.NEVER)) for kind, f in machine.posts if kind == 'settings')
    assert machine.machine_profiles['mp1']['name'] == 'My E24'
    assert machine.notes == {1: {'rating': 4, 'dose': 18}}, machine.notes   # shot #2 is not on the machine: nothing written
    parts = {(r['part'], r['ok']) for r in out['results']}
    assert ('profile', True) in parts and ('settings', True) in parts and ('machine profile', True) in parts and ('notes', True) in parts, out['results']
    # a note the machine already has is never replaced
    machine.notes = {1: {'rating': 2, 'doseOut': 40}}
    out = mb.restore(machine.host, data, made['name'], {'notes': True}, pause_s=0)
    assert machine.notes == {1: {'rating': 2, 'doseOut': 40}} and '1 left' in out['results'][0]['message'], out
    # a profile with the same name: left alone, or overwritten when asked
    machine.profiles = [dict(PROFILE, temperature=90, id='zzz')]
    plan = mb.plan_restore(machine.host, data, made['name'])
    assert plan['profiles'][0]['status'] == 'different' and plan['profiles'][0]['existing_id'] == 'zzz'
    out = mb.restore(machine.host, data, made['name'], {'profiles': ['abc']}, pause_s=0)
    assert not out['ok'] and 'already on the machine' in out['results'][0]['message'] and machine.profiles[0]['temperature'] == 90, out
    out = mb.restore(machine.host, data, made['name'], {'profiles': ['abc'], 'overwrite': ['abc']}, pause_s=0)
    assert out['ok'] and machine.profiles[0]['temperature'] == 93 and machine.profiles[0]['id'] == 'zzz', (out, machine.profiles)
    # a setting the firmware does not have (a nightly backup put back on v1.10.0 after a USB flash): neither a change nor a failure
    real_read = mb.read_backup
    def with_min_pump(data_dir, name):
        parts = real_read(data_dir, name)
        parts['settings'] = {**parts['settings'], 'minPumpPower': 0.0}
        return parts
    mb.read_backup, machine.unknown = with_min_pump, {'minPumpPower'}
    plan = mb.plan_restore(machine.host, data, made['name'])
    assert 'minPumpPower' not in {c['key'] for g in plan['groups'] for c in g['changes']}, plan['groups']
    out = mb.restore(machine.host, data, made['name'], {'groups': ['tuning']}, pause_s=0)
    assert out['ok'] and 'not on this firmware: minPumpPower' in out['results'][0]['message'] and 'kept its own' not in out['results'][0]['message'], out
    mb.read_backup, machine.unknown = real_read, set()
    # the machine refuses a value: reported, the others go on
    try:
        mb.write_machine_settings(machine.host, {'pid': 'refuse'})
        raise AssertionError('a refusal should raise')
    except RuntimeError as e:
        assert 'Invalid pid' in str(e), e
    # only the keys of the restore groups can be written
    for bad in ({'wifiPassword': 'x'}, {'setupDone': 1}, {'machineHardwareReady': 1}):
        try:
            mb.write_machine_settings(machine.host, bad)
            raise AssertionError(f'{bad} must be refused')
        except ValueError:
            pass
    # unknown parts and groups are reported, not guessed
    out = mb.restore(machine.host, data, made['name'], {'profiles': ['nope'], 'groups': ['nope'], 'machine_profiles': ['nope']}, pause_s=0)
    assert not out['ok'] and [r['ok'] for r in out['results']] == [False, False, False]
    # nothing while a process runs
    try:
        mb.restore(machine.host, data, made['name'], {'groups': ['tuning']}, link=SimpleNamespace(status={'process': {'a': 1}}), pause_s=0)
        raise AssertionError('a running process should stop the restore')
    except machine_control.MachineBusy:
        pass

    # -- the same number, another shot (the machine counts again after a reset): its note is not written ------
    machine.notes, machine.index = {}, make_index([1], stamp=1800000000)
    plan = mb.plan_restore(machine.host, data, made['name'])
    assert plan['notes']['ids'] == [] and plan['notes']['on_machine'] == 0, plan['notes']
    out = mb.restore(machine.host, data, made['name'], {'notes': True}, pause_s=0)
    assert machine.notes == {}, f'a note of another shot was written: {machine.notes}'
    machine.index = make_index([1])

    # -- a backup made under a new numbering (BenchMate's numbers are the machine's + the offset) ---------------
    import shot_epoch
    shot_epoch._STATE['offset'] = 100
    try:
        (archive / 'notes' / '000101.json').write_text(json.dumps({'rating': 3, 'dose': 17}), encoding='utf-8')
        (archive / 'shots' / '000101.slog').write_bytes(shot_log.SHOT_HEADER_BASE.pack(shot_log.SHOT_LOG_MAGIC, 8, 0, 512, 250, 0, 0, 0, 0, 1786596121, b'p', b'Profile', 0))   # the machine's #1
        machine.notes = {}
        machine.index = make_index([1])   # the machine's own number 1 is BenchMate's #101
        offset_backup = mb.create_backup(machine.host, data, archive)
        assert offset_backup['shot_offset'] == 100
        shot_epoch._STATE['offset'] = 0   # the restore reads the offset from the backup, not from today's state
        plan = mb.plan_restore(machine.host, data, offset_backup['name'])
        assert plan['notes']['ids'] == [101] and plan['notes']['on_machine'] == 1, plan['notes']
        out = mb.restore(machine.host, data, offset_backup['name'], {'notes': True}, pause_s=0)
        assert machine.notes == {1: {'rating': 3, 'dose': 17}}, f"the note of #101 goes to the machine's own #1: {machine.notes}"
        assert out['ok'], out
    finally:
        shot_epoch._STATE['offset'] = 0
        for stale in (archive / 'notes' / '000101.json', archive / 'shots' / '000101.slog'):
            stale.unlink(missing_ok=True)
        machine.index = make_index([1])

    # -- the routes ------------------------------------------------------------------------
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir, httpd.archive_dir, httpd.default_gaggimate = data, archive, machine.host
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
        status, raw, _ = call('GET', '/api/machine-backup')
        listing = json.loads(raw)
        names = [b['name'] for b in listing['backups']]
        assert status == 200 and made['name'] in names and names[0] == offset_backup['name'] and listing['archive_shots'] == 2 and 'wifiPassword' in listing['never_saved'], listing
        assert [g['id'] for g in listing['groups']] == ['tuning', 'calibration', 'brewing', 'cleaning', 'display', 'integrations']
        status, raw, headers = call('GET', '/api/machine-backup/download/' + made['name'])
        assert status == 200 and headers['Content-Type'] == 'application/zip' and raw[:2] == b'PK' and made['name'] in headers['Content-Disposition']
        assert call('GET', '/api/machine-backup/download/..%2Fx.zip')[0] == 400
        assert call('GET', '/api/machine-backup/download/machine-backup-20200101-000000.zip')[0] == 404
        status, raw, _ = call('POST', '/api/machine-backup/plan', {'name': made['name']})
        assert status == 200 and json.loads(raw)['profiles'][0]['label'] == 'Morning Kenya'
        assert call('POST', '/api/machine-backup/plan', {'name': '../x'})[0] == 400
        # the write needs confirm: true, and nothing is written without it
        before = len(machine.posts)
        status, raw, _ = call('POST', '/api/machine-backup/restore', {'name': made['name'], 'selection': {'groups': ['tuning']}})
        assert status == 400 and 'confirm' in json.loads(raw)['error'] and len(machine.posts) == before
        status, raw, _ = call('POST', '/api/machine-backup/restore', {'name': made['name'], 'confirm': 'yes', 'selection': {'groups': ['tuning']}})
        assert status == 400 and len(machine.posts) == before, 'only the boolean true confirms'
        status, raw, _ = call('POST', '/api/machine-backup/restore', {'name': made['name'], 'confirm': True, 'selection': {'groups': ['tuning']}})
        assert status == 200 and json.loads(raw)['ok'] and len(machine.posts) > before
        status, raw, _ = call('POST', '/api/machine-backup', {})
        second = json.loads(raw)
        assert status == 200 and second['name'] != made['name'], second
        assert call('DELETE', '/api/machine-backup/' + second['name'])[0] == 200 and call('DELETE', '/api/machine-backup/' + second['name'])[0] == 404
        assert call('DELETE', '/api/machine-backup/..%2Fx.zip')[0] == 400
        # the same-origin guards of every POST apply
        req = urllib.request.Request(base + '/api/machine-backup/restore', data=b'{}', method='POST', headers={'Content-Type': 'application/json', 'Origin': 'http://evil.example'})
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError('a cross-site restore must be refused')
        except urllib.error.HTTPError as e:
            assert e.code == 403
    finally:
        httpd.shutdown()
        httpd.server_close()

# -- the shot numbering guard ------------------------------------------------------------------
E = lambda ts: SimpleNamespace(timestamp=ts)
assert history_sync.numbering_clashes({1: E(100), 2: E(200)}, {1: E(100), 2: E(200), 3: E(300)}) == [], 'the same shots and a new one: no clash'
assert history_sync.numbering_clashes({1: E(100), 2: E(200)}, {1: E(900)}) == [1], 'shot #1 on the machine is another shot than the archived #1'
assert history_sync.numbering_clashes({}, {1: E(900)}) == [] and history_sync.numbering_clashes({1: E(0)}, {1: E(900)}) == [], 'no archive yet, or an unknown time: not a clash'
src = (Path(__file__).resolve().parents[1] / 'backend' / 'history_sync.py').read_text(encoding='utf-8')
assert 'raise NumberingReset' in src and src.index('numbering_clashes(previous, latest)') < src.index('# data/shots written by an older parser'), 'the guard runs before anything is fetched'
print('the machine backup: read, kept without the Wi-Fi, compared, restored only as chosen; the shot numbering guarded')

# The nightly after v1.10.0 adds minPumpPower (the gear pump's floor while it has a setpoint): a restore writes it back with the pump settings.
assert 'minPumpPower' in mb.GROUP_KEYS['tuning'], 'minPumpPower in the PID and pump group'
print('minPumpPower ok')
