"""Shot numbering after the machine started counting again (shot_epoch.py, history_sync, machine_notes, shot_remove, GET /api/shot-numbering, POST /api/shot-numbering/start):
the sync stops while the numbers clash and never touches an archived shot; the owner's button starts a new numbering (local = machine + offset); the new shots are saved under the local
numbers and fetched under the machine's; a shot of the old numbering is never read, written or deleted on the machine; the offset is kept in a file. Against a faked machine."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import history_sync
import machine_notes
import netio
import server
import shot_epoch
import shot_log
import shot_remove
from test_shot_archive import cbuf, make_slog

C = shot_log.SHOT_FLAG_COMPLETED


def make_index(ids, stamp):
    """The machine's index: shots with these machine numbers, started at `stamp` + number."""
    nxt = (max(ids) + 1) if ids else 0
    out = shot_log.INDEX_HEADER.pack(shot_log.SHOT_INDEX_MAGIC, shot_log.SHOT_INDEX_VERSION, shot_log.SHOT_INDEX_ENTRY_SIZE, len(ids), nxt, b'\x00' * 16)
    for sid in ids:
        out += shot_log.INDEX_ENTRY.pack(sid, stamp + sid, 30000, 360, 0, C, cbuf('p', 32), cbuf('Profile', 48), 940, 72, 210, b'\x00' * 26)
    return out


machine = {'index': b'', 'slog': {}, 'notes': {}}
gets = []


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    path = url.split('/api/history/', 1)[1]
    gets.append(path)
    if path == 'index.bin':
        return machine['index']
    if path.endswith('.slog'):
        return machine['slog'][int(path[:6])]
    if path.endswith('.json'):
        note = machine['notes'].get(int(path.split('.')[0]))
        if note is None:
            if allow_404:
                return None
            raise RuntimeError('404')
        return json.dumps(note).encode()
    raise RuntimeError(f'unexpected URL {url}')


ws = []
original_ws = shot_remove._ws_request
shot_remove._ws_request = lambda host, message, tp, timeout=8: ws.append(message) or {}
original = netio.http_get
netio.http_get = fake_http_get
try:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        data = root / 'data'
        archive, shots = data / 'shot-archive', data / 'shots'
        for d in ('notes', 'explanations'):
            (data / d).mkdir(parents=True)
        srv = SimpleNamespace(archive_dir=archive, shots_dir=shots, notes_dir=data / 'notes', explain_dir=data / 'explanations', data_dir=data)

        def sync():
            gets.clear()
            return history_sync.sync_history('127.0.0.1', archive, delay_ms=0, shots_dir=shots)

        # -- the pure part ---------------------------------------------------------------------
        shot_epoch.configure(data)
        assert shot_epoch.offset() == 0 and shot_epoch.to_machine(5) == 5 and shot_epoch.to_machine(0) == 0
        assert shot_epoch.proposed_offset(-1) == 100 and shot_epoch.proposed_offset(346) == 400 and shot_epoch.proposed_offset(399) == 400 and shot_epoch.proposed_offset(400) == 500

        # -- the machine as it was: numbers 1 and 2 -------------------------------------------
        machine['index'] = make_index([1, 2], 1786000000)
        machine['slog'] = {1: make_slog(1), 2: make_slog(2)}
        r = sync()
        assert r['created'] == 2 and history_sync.numbering_status('127.0.0.1', archive, shots)['restarted'] is False
        old_slog = (archive / 'shots' / '000001.slog').read_bytes()
        assert old_slog == machine['slog'][1]

        # -- a firmware flash: the machine counts from 0 again, other shots under the old numbers -----
        machine['index'] = make_index([0, 1], 1799000000)
        machine['slog'] = {0: make_slog(0) + b'\x01', 1: make_slog(1) + b'\x02'}
        try:
            sync()
            raise AssertionError('the sync must stop')
        except history_sync.NumberingReset as e:
            assert 'numbering restarted' in str(e) and 'Shot numbering' in str(e), e
        assert gets == ['index.bin'], f'nothing is fetched before the stop: {gets}'
        assert (archive / 'shots' / '000001.slog').read_bytes() == old_slog, 'the archived shot is untouched'
        # (audit 1.5.132) ... and until the button, shot #1 of the machine is another shot: not read, not written, not deleted, also after a restart of BenchMate
        shot_epoch.configure(data)
        ws.clear()
        for call_ in (lambda: machine_notes.machine_shot_id(1), lambda: machine_notes.write_shot_notes_to_machine('127.0.0.1', 1, {'rating': 5})):
            try:
                call_()
                raise AssertionError('a clashing numbering must not reach the machine')
            except machine_notes.NotOnMachine as e:
                assert 'numbering restarted' in str(e), e
        gets.clear()
        assert machine_notes.fresh_machine_notes('127.0.0.1', 1, max_age=0) is None and gets == []
        ts1 = json.loads((shots / 'shot-000001.json').read_text(encoding='utf-8'))['shot']['timestamp_iso_utc']
        out = shot_remove.remove_shots(srv, '127.0.0.1', [{'id': 1, 'ts': ts1}], machine=True)
        assert out['removed'] == [] and ws == [] and 'numbering restarted' in out['errors'][0]['error'], (out, ws)
        status = history_sync.numbering_status('127.0.0.1', archive, shots)
        assert status['restarted'] and status['clashes'] == [1] and status['archive_max_id'] == 2 and status['proposed_offset'] == 100 and status['first_new_id'] == 100, status
        assert status['machine_next_id'] == 2 and status['machine_shots'] == 2

        # a machine that restarted but has no shot yet: no clash, but its next number is not above the archive's
        machine['index'] = make_index([], 0)
        status = history_sync.numbering_status('127.0.0.1', archive, shots)
        assert status['restarted'] and status['clashes'] == [] and status['machine_next_id'] == 0 and status['first_new_id'] == 100, status
        machine['index'] = make_index([0, 1], 1799000000)

        # -- the owner starts a new numbering -----------------------------------------------------
        done = history_sync.start_new_numbering('127.0.0.1', archive, shots)
        assert done['ok'] and done['offset'] == 100 and shot_epoch.offset() == 100, done
        assert not (archive / 'index.bin').exists() and (archive / 'index.bin.before-100').exists(), 'the index of the old numbering is set aside'
        assert json.loads((data / 'shot-numbering.json').read_text(encoding='utf-8'))['offset'] == 100
        try:
            history_sync.start_new_numbering('127.0.0.1', archive, shots)
            raise AssertionError('there is nothing to start now')
        except ValueError:
            pass
        r = sync()
        assert r['created'] == 2, r
        assert sorted(gets) == ['000000.slog', '000001.slog', 'index.bin'], f'the machine is asked by its own numbers: {gets}'
        assert (archive / 'shots' / '000100.slog').read_bytes() == machine['slog'][0] and (archive / 'shots' / '000101.slog').read_bytes() == machine['slog'][1]
        assert (archive / 'shots' / '000001.slog').read_bytes() == old_slog and (archive / 'shots' / '000002.slog').exists(), 'the old shots stay as they were'
        new = json.loads((shots / 'shot-000100.json').read_text(encoding='utf-8'))
        assert new['source']['slog_endpoint'] == '/api/history/000000.slog' and new['source']['archive'] == 'shots/000100.slog' and new['index_entry']['id'] == 100, new['source']
        assert json.loads((shots / 'shot-000001.json').read_text(encoding='utf-8'))['index_entry']['timestamp'] == 1786000001, 'the old shot file was not rewritten'
        r = sync()
        assert gets == ['index.bin'] and r['skipped'] == 2 and r['created'] == 0, (gets, r)
        assert history_sync.numbering_status('127.0.0.1', archive, shots)['restarted'] is False

        # -- a note of a new shot is asked by the machine's number; one of an old shot is never asked ---
        machine['notes'] = {0: {'rating': 4}, 1: {'rating': 1}}
        gets.clear()
        assert machine_notes.fetch_notes_raw('http://x/', 100) is not None and gets == ['0.json'], gets
        gets.clear()
        assert machine_notes.fetch_notes_raw('http://x/', 1) is None and gets == [], 'a shot of the old numbering is not on the machine: no request'
        assert machine_notes.fresh_machine_notes('127.0.0.1', 1, max_age=0) is None and gets == []
        assert machine_notes.machine_shot_id(101) == 1
        for call in (lambda: machine_notes.machine_shot_id(2), lambda: machine_notes.read_machine_note('127.0.0.1', 2, shots),
                     lambda: machine_notes.write_shot_notes_to_machine('127.0.0.1', 2, {'rating': 5})):
            try:
                call()
                raise AssertionError('an old shot must not reach the machine')
            except machine_notes.NotOnMachine as e:
                assert 'not on the machine' in str(e)
        assert issubclass(machine_notes.NotOnMachine, ValueError)

        # -- the machine delete: the old numbering's shot is only removed here, a new shot by the machine's number ----
        ws.clear()
        stamp = lambda sid: json.loads((shots / f'shot-{sid:06d}.json').read_text(encoding='utf-8'))['shot']['timestamp_iso_utc']
        out = shot_remove.remove_shots(srv, '127.0.0.1', [{'id': 2, 'ts': stamp(2)}], machine=True)
        assert out['removed'] == [2] and out['errors'] == [] and ws == [] and out['machine'] == [], f"the old shot 2 is removed here only, the machine's own shot 2 is not deleted: {out} {ws}"
        out = shot_remove.remove_shots(srv, '127.0.0.1', [{'id': 101, 'ts': stamp(101)}], machine=True)
        assert out['removed'] == [101] and out['errors'] == [] and out['machine'] == [101], out
        assert ws == [{'tp': 'req:history:delete', 'id': '1'}], f"a shot of the new numbering is deleted by the machine's number: {ws}"

        # -- the file: read back at the next start; a broken file means no offset ----------------------
        shot_epoch._STATE['offset'] = 0
        shot_epoch.configure(data)
        assert shot_epoch.offset() == 100 and shot_epoch.epochs()[0]['archive_max_id'] == 2
        (data / 'shot-numbering.json').write_text('{broken', encoding='utf-8')
        shot_epoch.configure(data)
        assert shot_epoch.offset() == 0
        try:
            shot_epoch.start(0, 1, 0)
            raise AssertionError('a new numbering must start above the present one')
        except ValueError:
            pass
        (data / 'shot-numbering.json').unlink()
        shot_epoch.configure(data)

        # -- (1.5.89) the restart that does not clash at once: old #5, #6, then the machine counts from 0 and those low numbers are free here ----
        root2 = root / 'late'
        data2 = root2 / 'data'
        a2, s2 = data2 / 'shot-archive', data2 / 'shots'
        for d in ('notes', 'explanations', 'beans', 'telegram'):
            (data2 / d).mkdir(parents=True)
        store = SimpleNamespace(archive_dir=a2, shots_dir=s2, notes_dir=data2 / 'notes', explain_dir=data2 / 'explanations', beans_dir=data2 / 'beans', data_dir=data2, telegram=None)
        shot_epoch.configure(data2)
        sync2 = lambda: history_sync.sync_history('127.0.0.1', a2, delay_ms=0, shots_dir=s2)
        read = lambda p: json.loads(p.read_text(encoding='utf-8'))
        machine['notes'] = {}
        machine['index'] = make_index([5, 6], 1786000000)
        machine['slog'] = {5: make_slog(5), 6: make_slog(6)}
        sync2()
        machine['index'] = make_index([0, 1], 1799000000)
        machine['slog'] = {0: make_slog(0) + b'\x01', 1: make_slog(1) + b'\x02'}
        assert sync2()['created'] == 2, 'the low numbers are free: they are saved, as on the owner\'s server'
        old5 = (s2 / 'shot-000005.json').read_bytes()

        # (audit 1.5.132) no clash seen yet, but the old #6 is not the machine's: its counter is below it, or its #5 has another start time
        def refused(sid, index):
            keep = machine['index']
            machine['index'] = index
            ws.clear()
            stamp_ = json.loads((s2 / f'shot-{sid:06d}.json').read_text(encoding='utf-8'))['shot']['timestamp_iso_utc']
            out = shot_remove.remove_shots(store, '127.0.0.1', [{'id': sid, 'ts': stamp_}], machine=True)
            assert out['removed'] == [] and ws == [] and 'another shot' in out['errors'][0]['error'], (sid, out, ws)
            try:
                machine_notes.write_shot_notes_to_machine('127.0.0.1', sid, {'rating': 5}, shots_dir=s2)
                raise AssertionError('the note of another shot must not be written')
            except machine_notes.NotOnMachine:
                pass
            machine['index'] = keep
        refused(6, machine['index'])
        refused(5, make_index([0, 1, 5], 1799000000))

        # the machine reaches an archived number it has not been seen with since: nothing is skipped or overwritten, the sync stops
        keep_index, keep_slog = machine['index'], dict(machine['slog'])
        machine['index'] = make_index([0, 1, 5], 1799000000)
        machine['slog'][5] = make_slog(5) + b'\x03'
        try:
            sync2()
            raise AssertionError('the sync must stop at an archived number that is another shot')
        except history_sync.NumberingReset as e:
            assert '#5' in str(e), e
        assert (s2 / 'shot-000005.json').read_bytes() == old5
        assert history_sync.numbering_status('127.0.0.1', a2, s2)['clashes'] == [5]
        machine['index'], machine['slog'] = keep_index, keep_slog

        # what hangs on the two new shots, and the same kinds for the old #5
        ts = {i: read(s2 / f'shot-{i:06d}.json')['shot']['timestamp_iso_utc'] for i in (0, 1, 5)}
        since = shot_log.iso(1786000006)   # the start of the last shot before the restart
        late, early = shot_log.iso(1799000001), shot_log.iso(1786000005)
        for sid in (0, 5):
            (data2 / 'notes' / f'{sid:06d}.json').write_text(json.dumps({'shot_id': sid, 'shot_ts': ts[sid], 'rating': 4}), encoding='utf-8')
            (data2 / 'explanations' / f'{sid:06d}.json').write_text(json.dumps({'shot_id': sid, 'shot_ts': ts[sid]}), encoding='utf-8')
        (a2 / 'notes' / '000000.json').write_text('{"rating": 3}', encoding='utf-8')
        for name in ('shot-pins.json', 'shot-favorites.json', 'shot-tests.json'):
            (data2 / name).write_text(json.dumps(['shot-000005.json', 'shot-000000.json']), encoding='utf-8')
        usage = [{'at': early, 'g': 18, 'shot': 0}, {'at': late, 'g': 19, 'shot': 0}, {'at': early, 'g': 18, 'shot': 5}]
        (data2 / 'beans' / 'x.json').write_text(json.dumps({'id': 'x', 'bags': [{'usage': usage}]}), encoding='utf-8')
        (data2 / 'milk-log.json').write_text(json.dumps([{'shot_id': '0', 'shot_ts': late, 'ml': 80}, {'shot_id': '5', 'shot_ts': early, 'ml': 80}]), encoding='utf-8')
        (a2 / 'removed.json').write_text(json.dumps({'removed': [{'id': 1, 'ts': late}, {'id': 5, 'ts': early}]}), encoding='utf-8')
        (data2 / 'telegram' / 'state.json').write_text(json.dumps({'last_shot_id': 1, 'last_shot_ts': late, 'q': {'sid': 0, 'ts': ts[0]}, 'queue': [1]}), encoding='utf-8')

        status = history_sync.numbering_status('127.0.0.1', a2, s2)
        assert status['restarted'] and status['to_move'] == [0, 1] and status['proposed_offset'] == 100, status
        done = history_sync.start_new_numbering('127.0.0.1', a2, s2, store)
        assert done['moved'] == 2 and shot_epoch.offset() == 100, done
        assert sorted(p.name for p in s2.glob('shot-*.json')) == [f'shot-{i:06d}.json' for i in (5, 6, 100, 101)]
        new = read(s2 / 'shot-000100.json')
        assert new['shot']['id'] == 100 and new['index_entry']['id'] == 100 and new['source']['archive'] == 'shots/000100.slog' and new['source']['slog_endpoint'] == '/api/history/000000.slog'
        assert (a2 / 'shots' / '000100.slog').read_bytes() == keep_slog[0] and not (a2 / 'shots' / '000000.slog').exists() and (a2 / 'notes' / '000100.json').exists()
        assert read(data2 / 'notes' / '000100.json')['shot_id'] == 100 and read(data2 / 'explanations' / '000100.json')['shot_id'] == 100
        assert read(data2 / 'notes' / '000005.json')['shot_id'] == 5 and (s2 / 'shot-000005.json').read_bytes() == old5, 'the old shots stay'
        for name in ('shot-pins.json', 'shot-favorites.json', 'shot-tests.json'):
            assert read(data2 / name) == ['shot-000005.json', 'shot-000100.json'], name
        assert [u['shot'] for u in read(data2 / 'beans' / 'x.json')['bags'][0]['usage']] == [0, 100, 5], 'a dose from before the restart keeps its number'
        assert [r['shot_id'] for r in read(data2 / 'milk-log.json')] == ['100', '5']
        assert [r['id'] for r in read(a2 / 'removed.json')['removed']] == [101, 5]
        st = read(data2 / 'telegram' / 'state.json')
        assert st['last_shot_id'] == 101 and st['q']['sid'] == 100 and st['queue'] == [101], st
        kept = data2 / 'renumber-backup-100'
        assert read(kept / 'notes' / '000000.json')['shot_id'] == 0 and (kept / 'shots' / 'shot-000000.json').exists() and (kept / 'archive-shots' / '000000.slog').exists() and (kept / 'data' / 'milk-log.json').exists()
        r = sync2()
        assert r['created'] == 0 and sorted(p.name for p in s2.glob('shot-*.json')) == [f'shot-{i:06d}.json' for i in (5, 6, 100, 101)], f'no second copy: {r}'
        shot_epoch._STATE.update(offset=0, epochs=[], path=None)
        shot_epoch.configure(data)
        machine['notes'] = {}

        # -- (1.5.102) what is shown is BenchMate's own (local) number, the same as in the files; the machine's number is only used towards the machine ------------------------------------------------------
        shot_epoch._STATE.update(offset=400, epochs=[{'offset': 400}], path=None)
        assert [shot_epoch.number(i) for i in (8, 172, 374, 400, 408, None)] == [8, 172, 374, 400, 408, None]
        shot_epoch._STATE.update(offset=600, epochs=[{'offset': 400}, {'offset': 600}])
        assert [shot_epoch.number(i) for i in (172, 408, 599, 603)] == [172, 408, 599, 603]
        rows = [{'id': 8}, {'id': 374}, {'id': 408}, {'id': 609}]   # oldest first, as shot_list_rows gives them
        # the number asked for is the local number
        assert shot_epoch.local_of(rows, 408) == 408
        # an AI's words name the shots by the local numbers it was sent: nothing is renamed
        said = {'a': 'Shot 408 beat shots #374, 409 and 610 (36 g, 93 °C); see #408.', 'n': [408, 'shot408']}
        assert shot_epoch.shown_text(said) == said
        assert shot_epoch.local_of(rows, 8) == 8 and shot_epoch.local_of(rows, 609) == 609 and shot_epoch.local_of(rows, 374) == 374
        script = shot_epoch.client_script()
        assert script == 'window.gmShotNo=i=>i;', script
        import bot_questionnaire
        assert bot_questionnaire.summary_text({'shot': {'id': 408}}, None, '').startswith('☕ Shot #408 ')
        shot_epoch._STATE.update(offset=0, epochs=[])
        shot_epoch.configure(data)

        # -- the routes ---------------------------------------------------------------------------------
        machine['index'] = make_index([], 0)
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        httpd.archive_dir, httpd.shots_dir, httpd.data_dir, httpd.default_gaggimate = archive, shots, data, '127.0.0.1'
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{httpd.server_address[1]}'

        def call(method, path, body=None):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={'Content-Type': 'application/json'})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return resp.status, json.loads(resp.read())
            except urllib.error.HTTPError as err:
                return err.code, json.loads(err.read())
        try:
            with urllib.request.urlopen(base + '/shot-offsets.js', timeout=20) as resp:
                assert resp.status == 200 and 'javascript' in resp.headers['Content-Type'] and resp.read().startswith(b'window.gmShotNo=')
            status, body = call('GET', '/api/shot-numbering')
            assert status == 200 and body['restarted'] and body['proposed_offset'] >= 100, body   # the archive holds 1, 2, 100, 101 and the machine says 0 again
            status, body = call('POST', '/api/shot-numbering/start', {})
            assert status == 400 and 'confirm' in body['error'] and shot_epoch.offset() == 0, 'no confirm: nothing happens'
            status, body = call('POST', '/api/shot-numbering/start', {'confirm': 'yes'})
            assert status == 400 and shot_epoch.offset() == 0
            status, body = call('POST', '/api/shot-numbering/start', {'confirm': True})
            assert status == 200 and body['offset'] == 200 and shot_epoch.offset() == 200, body   # above the highest archived number, 101
            status, body = call('POST', '/api/shot-numbering/start', {'confirm': True})
            assert status == 400 and 'did not restart' in body['error'], body
        finally:
            httpd.shutdown()
            httpd.server_close()
finally:
    netio.http_get = original
    shot_remove._ws_request = original_ws
    shot_epoch._STATE.update(offset=0, epochs=[], path=None)
src = (Path(__file__).resolve().parents[1] / 'backend' / 'server.py').read_text(encoding='utf-8')
assert 'shot_epoch.configure(server.data_dir)' in src
print('a restarted numbering stops the sync; the new numbering keeps the old shots and asks the machine by its own numbers')
