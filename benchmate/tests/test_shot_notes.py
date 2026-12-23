"""Shot rating: local notes, coffee-library usage (once per shot) and the GaggiMate write."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bean_import
import machine_notes
import common
import shot_list
import shot_log
import server
import shot_notes as sn
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame


def expect_error(fn, needle):
    try:
        fn()
    except sn.NotesError as e:
        assert needle in str(e), e
    else:
        raise AssertionError(f'expected NotesError ({needle})')


# ---------------------------------------------------------------- form validation
n = sn.sanitise({'rating': '4', 'balanceTaste': 'Sour', 'doseIn': '18,5', 'doseOut': '37', 'grindSetting': ' 8 ', 'notes': 'jammy'})
assert n['rating'] == 4 and n['balanceTaste'] == 'sour' and n['doseIn'] == '18.5' and n['doseOut'] == '37'
assert n['ratio'] == '2.00' and n['grindSetting'] == '8'
assert sn.sanitise({})['ratio'] == '' and sn.sanitise({'rating': ''})['rating'] == 0
assert sn.sanitise({})['grindRpm'] == '' and sn.sanitise({'grindRpm': ' 1400 rpm '})['grindRpm'] == '1400'
expect_error(lambda: sn.sanitise({'grindRpm': 'fast'}), 'rpm')
expect_error(lambda: sn.sanitise({'grindRpm': '99999'}), 'rpm')
assert sn.machine_payload(5, {'x': 'keep'}, sn.sanitise({'grindRpm': '1200'}))['grindRpm'] == '1200'

# the basket and the puck screen (names from Inventory -> Gear) are note fields like the grinder RPM
g = sn.sanitise({'basket': ' IMS B682 ', 'puckScreen': 'Decent 1.7'})
assert g['basket'] == 'IMS B682' and g['puckScreen'] == 'Decent 1.7'
assert sn.sanitise({})['basket'] == '' and sn.sanitise({})['puckScreen'] == '' and len(sn.sanitise({'basket': 'x' * 90})['basket']) == 40
assert 'basket' in sn.MACHINE_FIELDS and 'puckScreen' in sn.MACHINE_FIELDS, 'written to the machine note with the others (the firmware keeps unknown fields)'
mp = sn.machine_payload(5, {'x': 'keep'}, sn.sanitise({'basket': 'IMS B682', 'puckScreen': 'Decent 1.7'}))
assert mp['basket'] == 'IMS B682' and mp['puckScreen'] == 'Decent 1.7' and mp['x'] == 'keep'
assert sn.machine_payload(5, {'basket': 'old'}, sn.sanitise({}))['basket'] == 'old', 'an empty field leaves what the machine holds'
merged = sn.merge_form({'rating': 3, 'basket': 'A', 'puckScreen': 'B'}, {'basket': 'C'})
assert merged['basket'] == 'C' and merged['puckScreen'] == 'B' and merged['rating'] == 3, 'a batch edit changes only what is filled in'

# a first rating by a client that does not say which gear (the Telegram bot): the basket and the puck screen in use now
import equipment_store as es
with tempfile.TemporaryDirectory() as gtd:
    d = Path(gtd)
    notes_dir = d / 'notes'
    assert sn.with_default_gear({'rating': 4}, d, notes_dir, 5) == {'rating': 4}, 'no gear set up: nothing to add'
    es.save_item(d, {'kind': 'basket', 'name': 'IMS B682'})
    es.save_item(d, {'kind': 'screen', 'name': 'Decent 1.7'})
    assert es.active_names(d) == {'basket': 'IMS B682', 'puckScreen': 'Decent 1.7'}
    filled = sn.with_default_gear({'rating': 4}, d, notes_dir, 5)
    assert filled == {'rating': 4, 'basket': 'IMS B682', 'puckScreen': 'Decent 1.7'}, filled
    form = {'rating': 4, 'basket': ''}
    assert sn.with_default_gear(form, d, notes_dir, 5) == form, 'the editor sends both fields: its choice, even an empty one, stands'
    assert sn.with_default_gear('x', d, notes_dir, 5) == 'x'
    sn.save_local(notes_dir, 5, sn.sanitise({'rating': 3}))
    assert sn.with_default_gear({'rating': 4}, d, notes_dir, 5) == {'rating': 4}, 'a shot that already has a note keeps what it has'
    assert sn.with_default_gear({'rating': 4}, d, notes_dir, 6)['basket'] == 'IMS B682', 'another shot is a first rating'
    # laid over the machine's note like the other fields
    shot = {'shot': {'id': 5}, 'notes': {'rating': 0}}
    sn.save_local(notes_dir, 6, sn.sanitise({'rating': 5, 'basket': 'IMS B682', 'puckScreen': 'Decent 1.7'}))
    shot = sn.overlay({'shot': {'id': 6}, 'notes': {}}, notes_dir)
    assert shot['notes']['basket'] == 'IMS B682' and shot['notes']['puckScreen'] == 'Decent 1.7', shot['notes']
_src = Path(__file__).resolve().parents[1] / 'backend'
assert "with_default_gear(body.get('notes')" in __import__('serversrc').read(), 'the rating route gives a first rating the gear in use'
assert 'with_default_gear(form' in (_src / 'bot_app.py').read_text(encoding='utf-8'), 'so does the bot'
expect_error(lambda: sn.sanitise({'rating': 6}), 'rating')
expect_error(lambda: sn.sanitise({'doseIn': 'lots'}), 'dose in')
expect_error(lambda: sn.sanitise({'doseIn': '0'}), 'between')
expect_error(lambda: sn.sanitise({'balanceTaste': 'salty'}), 'balance')
expect_error(lambda: sn.shot_id('../1'), 'shot id')


def stock(beans_dir, bean_id):
    bean = bean_import.load_bean(beans_dir, bean_id)
    return round(sum(sn._left(b) for b in bean['bags']), 1), bean


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    beans_dir, notes_dir = data / 'beans', data / 'notes'
    a = bean_import.save_bean(beans_dir, {'name': 'Gakenke', 'roaster': 'Twenty Eight', 'bags': [
        {'weight_g': 20, 'status': 'open', 'usage': [{'at': '2026-10-01T08:00:00Z', 'g': 10}]},  # 10 g left
        {'weight_g': 250, 'status': 'unopened'},
    ]})
    b = bean_import.save_bean(beans_dir, {'name': 'Nifty Fifty', 'bags': [{'weight_g': 250, 'status': 'open'}]})
    plain = bean_import.save_bean(beans_dir, {'name': 'Catalogue only'})
    assert stock(beans_dir, a['id'])[0] == 260

    # ---------------------------------------------------------------- usage: open bag first, then the next one
    r = sn.record_usage(beans_dir, 259, a['id'], '18')
    assert r['taken_g'] == 18 and r['returned_g'] == 0 and r['shortfall_g'] == 0 and r['left_g'] == 242
    left, bean = stock(beans_dir, a['id'])
    assert left == 242
    assert bean['bags'][0]['status'] == 'empty' and bean['bags'][1]['status'] == 'open' and bean['bags'][1]['opened_at']
    assert [u['g'] for u in bean['bags'][0]['usage']] == [10, 10] and bean['bags'][0]['usage'][1]['shot'] == 259
    assert bean['bags'][1]['usage'][0] == {**bean['bags'][1]['usage'][0], 'g': 8, 'shot': 259}

    # saving the same shot again replaces its usage (and reopens the bag it had emptied)
    r = sn.record_usage(beans_dir, 259, a['id'], '18.5')
    assert r['returned_g'] == 18 and r['taken_g'] == 18.5 and stock(beans_dir, a['id'])[0] == 241.5
    rows = [u for bag in stock(beans_dir, a['id'])[1]['bags'] for u in bag['usage'] if u.get('shot') == 259]
    assert round(sum(u['g'] for u in rows), 1) == 18.5

    # another coffee: the first one gets its grams back
    r = sn.record_usage(beans_dir, 259, b['id'], '18')
    assert r['returned_g'] == 18.5 and r['bean_name'] == 'Nifty Fifty'
    assert stock(beans_dir, a['id'])[0] == 260 and stock(beans_dir, b['id'])[0] == 232
    assert stock(beans_dir, a['id'])[1]['bags'][0]['status'] == 'open'  # 10 g left again

    # other shots and manual rows are untouched; no bean / no dose only gives back
    sn.record_usage(beans_dir, 260, b['id'], '20')
    r = sn.record_usage(beans_dir, 259, '', '')
    assert r['returned_g'] == 18 and r['taken_g'] == 0 and stock(beans_dir, b['id'])[0] == 230
    assert stock(beans_dir, a['id'])[1]['bags'][0]['usage'] == [{'at': '2026-10-01T08:00:00Z', 'g': 10}]

    # more than the bags hold, and a coffee without bags
    r = sn.record_usage(beans_dir, 261, a['id'], '300')
    assert r['taken_g'] == 260 and r['shortfall_g'] == 40 and r['left_g'] == 0
    r = sn.record_usage(beans_dir, 262, plain['id'], '18')
    assert r['taken_g'] == 0 and r['shortfall_g'] == 0 and r['left_g'] is None
    try:
        sn.record_usage(beans_dir, 263, 'missing-bean', '18')
        raise AssertionError('expected NotesError')
    except sn.NotesError:
        pass
    # a shot re-rated with a coffee deleted meanwhile (another tab): refused before anything is written, the old coffee keeps its dose
    before = stock(beans_dir, b['id'])[0]
    try:
        sn.record_usage(beans_dir, 260, 'missing-bean', '18')
        raise AssertionError('expected NotesError')
    except sn.NotesError:
        pass
    assert stock(beans_dir, b['id'])[0] == before, 'shot 260 still uses Nifty Fifty: its 20 g stay taken'

    # ---------------------------------------------------------------- local notes over machine notes
    parsed = {'shot': {'id': 259, 'timestamp_iso_utc': '2026-10-08T07:00:00Z'},
              'notes': {'rating': 2, 'beanType': 'Old', 'custom': 'kept', '_parse_error': 'x'}}
    assert sn.overlay(dict(parsed), notes_dir)['notes'] == parsed['notes']  # nothing saved yet
    sn.save_local(notes_dir, 259, sn.sanitise({'rating': 5, 'doseIn': '18', 'bean_id': b['id'], 'beanType': 'Nifty Fifty'}),
                  '2026-10-08T07:00:00Z')
    out = sn.overlay(json.loads(json.dumps(parsed)), notes_dir)
    assert out['notes'] == {'rating': 5, 'beanType': 'Nifty Fifty', 'custom': 'kept', 'doseIn': '18', 'bean_id': b['id']}
    assert out['local_notes']['saved_at'] and out['local_notes']['machine_written_at'] is None
    other = {'shot': {'id': 259, 'timestamp_iso_utc': '2027-01-01T07:00:00Z'}, 'notes': {'rating': 1}}
    assert sn.overlay(other, notes_dir)['notes'] == {'rating': 1}  # same id after a history wipe
    assert sn.mark_written(notes_dir, 259)['machine_written_at']

# ---------------------------------------------------------------- machine payload
p = sn.machine_payload(259, {'rating': 2, 'beanType': 'Old', 'custom': 'kept', 'notes': 'old note'},
                       sn.sanitise({'rating': 4, 'doseIn': '18', 'doseOut': '36'}))
assert p == {'rating': 4, 'beanType': 'Old', 'custom': 'kept', 'notes': 'old note', 'doseIn': '18', 'doseOut': '36',
             'ratio': '2.00', 'id': '259'}
assert sn.machine_payload(7, {'rating': 3}, sn.sanitise({}))['rating'] == 3  # no stars given: keep the machine's


# ---------------------------------------------------------------- GaggiMate write over /ws
def mock_gaggimate(listener, connections, received, existing):
    while connections:
        conn, _ = listener.accept()
        with conn:
            header = bytearray()
            while not header.endswith(b'\r\n\r\n'):
                header.extend(recv_exact(conn, 1))
            if b'index.bin' in header:   # asked before a write: an empty index whose counter is past the shot; not one of the websocket connections
                body = shot_log.INDEX_HEADER.pack(shot_log.SHOT_INDEX_MAGIC, shot_log.SHOT_INDEX_VERSION, shot_log.SHOT_INDEX_ENTRY_SIZE, 0, 1000, bytes(16))
                conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body)
                continue
            connections -= 1
            conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            req = json.loads(read_client_text_frame(conn))
            received.append(req)
            reply = {'tp': 'res:' + req['tp'][4:], 'rid': req['rid'], 'msg': 'Ok'}
            if req['tp'] == 'req:history:notes:get':
                reply['notes'] = existing
            send_server_text_frame(conn, json.dumps(reply))


def start_mock(connections, existing):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    received = []
    thread = threading.Thread(target=mock_gaggimate, args=(listener, connections, received, existing), daemon=True)
    thread.start()
    return f'127.0.0.1:{listener.getsockname()[1]}', received, thread, listener


host, received, thread, listener = start_mock(2, {'rating': 2, 'beanType': 'Old', 'custom': 'kept'})
result = machine_notes.write_shot_notes_to_machine(host, 259, sn.sanitise({'rating': 4, 'doseIn': '18'}), timeout=3)
thread.join(timeout=2)
listener.close()
assert [r['tp'] for r in received] == ['req:history:notes:get', 'req:history:notes:save']
assert received[0]['id'] == '259' and received[1]['id'] == '259'
assert received[1]['notes'] == {'rating': 4, 'beanType': 'Old', 'custom': 'kept', 'doseIn': '18', 'id': '259'}
assert result['ok'] and result['id'] == 259


# ---------------------------------------------------------------- the endpoint
def post(port, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api/shots/notes', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.beans_dir, httpd.notes_dir = data / 'beans', data / 'notes'
    httpd.default_gaggimate = '127.0.0.1:9'  # nothing listens: a machine write must fail cleanly
    bean = bean_import.save_bean(httpd.beans_dir, {'name': 'Gakenke', 'bags': [{'weight_g': 250, 'status': 'open'}]})
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        form = {'rating': 4, 'doseIn': '18', 'bean_id': bean['id'], 'beanType': ''}
        status, body = post(port, {'shot_id': 259, 'shot_ts': '2026-10-08T07:00:00Z', 'notes': form})
        assert status == 200 and body['machine'] is None and 'machine_error' not in body
        assert body['inventory']['taken_g'] == 18 and body['notes']['beanType'] == 'Gakenke'
        assert (httpd.notes_dir / '000259.json').exists()
        status, body = post(port, {'shot_id': 259, 'notes': form})  # saved again: still one dose
        assert body['inventory']['returned_g'] == 18 and body['inventory']['left_g'] == 232
        status, body = post(port, {'shot_id': 259, 'notes': form, 'write_machine': True})
        assert status == 200 and body['machine'] is None and body['machine_error']  # local save kept
        assert body['inventory']['left_g'] == 232
        status, body = post(port, {'shot_id': 'x', 'notes': form})
        assert status == 400 and 'shot id' in body['error']
        status, body = post(port, {'shot_id': 260, 'notes': {'rating': 9}})
        assert status == 400
    finally:
        httpd.shutdown()

# ---------------------------------------------------------------- a note changed on the machine after the app saved
with tempfile.TemporaryDirectory() as tmp:
    notes_dir = Path(tmp)
    ts = '2026-10-08T07:00:00Z'
    machine_then = {'rating': 2, 'beanType': 'Machine bean', 'custom': 'kept'}
    sn.save_local(notes_dir, 259, sn.sanitise({'rating': 5, 'beanType': 'Gakenke', 'bean_id': 'gakenke-1', 'notes': 'jammy'}), ts, machine_then)

    def shown(machine_now):
        return sn.overlay({'shot': {'id': 259, 'timestamp_iso_utc': ts}, 'notes': dict(machine_now)}, notes_dir)

    out = shown(machine_then)  # unchanged on the machine: the app's values
    assert out['notes']['rating'] == 5 and out['notes']['beanType'] == 'Gakenke' and out['local_notes']['changed_on_machine'] == []
    assert sn.effective_rating(sn.load_local(notes_dir, 259), machine_then) == 5

    mate = {**machine_then, 'rating': '4', 'beanType': 'Nifty Fifty', 'doseIn': '18'}  # rated elsewhere (the machine's web UI)
    out = shown(mate)
    assert out['notes']['rating'] == '4' and out['notes']['beanType'] == 'Nifty Fifty' and 'bean_id' not in out['notes']
    assert out['notes']['notes'] == 'jammy' and out['notes']['custom'] == 'kept'  # untouched fields keep the app's / machine's
    assert out['local_notes']['changed_on_machine'] == ['beanType', 'doseIn', 'rating']
    assert sn.effective_rating(sn.load_local(notes_dir, 259), mate) == 4

    # after "write to GaggiMate" the written note is the reference again
    sn.mark_written(notes_dir, 259, {'rating': 5, 'beanType': 'Gakenke', 'notes': 'jammy', 'custom': 'kept'})
    out = shown({'rating': 5, 'beanType': 'Gakenke', 'notes': 'jammy', 'custom': 'kept'})
    assert out['local_notes']['changed_on_machine'] == [] and out['notes']['bean_id'] == 'gakenke-1'

    # the machine's note could not be read (only an old copy): the app's values stand, nothing "changed"
    out = sn.overlay({'shot': {'id': 259, 'timestamp_iso_utc': ts}, 'notes': {'rating': 1}}, notes_dir, detect_changes=False)
    assert out['local_notes']['changed_on_machine'] == [] and out['notes']['beanType'] == 'Gakenke'

    # a rating saved before this rule (no machine_base): the app's value, as before
    sn.save_local(notes_dir, 260, sn.sanitise({'rating': 3}), '')
    assert sn.effective_rating(sn.load_local(notes_dir, 260), {'rating': 1}) == 3
    assert sn.effective_rating(None, {'rating': '2'}) == 2 and sn.effective_rating(None, None) == 0

# ---------------------------------------------------------------- written to the machine, then its note can't be read
# (the ESP is busy with the Diagnose page): the synced data/shots copy must not make the coffee look "changed"
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    ts = '2026-10-08T07:00:00Z'
    host, received, thread, listener = start_mock(2, {'rating': 3, 'custom': 'kept'})
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.beans_dir, httpd.notes_dir, httpd.shots_dir = data / 'beans', data / 'notes', data / 'shots'
    httpd.default_gaggimate = host
    httpd.shots_dir.mkdir()
    shot_file = httpd.shots_dir / 'shot-000259.json'
    shot_file.write_text(json.dumps({'shot': {'id': 259, 'timestamp_iso_utc': ts}, 'samples': [],
                                     'notes': {'rating': 3, 'custom': 'kept'}}), encoding='utf-8')
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    machine_notes._NOTES_OFFLINE['until'] = time.monotonic() + 600  # HTTP reads of the machine fail
    try:
        status, body = post(port, {'shot_id': 259, 'shot_ts': ts, 'write_machine': True,
                                   'notes': {'rating': 3, 'beanType': 'Gakenke'}})
        thread.join(timeout=2)
        assert status == 200 and body['machine'] and body['machine']['notes']['beanType'] == 'Gakenke', body
        assert json.loads(shot_file.read_text(encoding='utf-8'))['notes']['beanType'] == 'Gakenke'
        machine_notes._NOTES_CACHE.clear()  # later: the machine still can't be read
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/shots/shot-000259.json', timeout=10) as r:
            shown = json.loads(r.read())
        assert shown['notes']['beanType'] == 'Gakenke' and shown['local_notes']['changed_on_machine'] == [], shown
    finally:
        machine_notes._NOTES_OFFLINE['until'] = 0.0
        httpd.shutdown()
        listener.close()

# ---------------------------------------------------------------- a note the machine does not serve
# Firmware 1.9.0 has no 404 for a note file it does not find or cannot open: the web UI's index.html comes back
# with 200. Another device at the address may answer 404. For a shot known to have a note (index has_notes, or
# a note in the copy) that is "could not be read", never "no note": the synced copy keeps its note and the
# rating saved here is not hidden as "changed on GaggiMate".
from http.server import BaseHTTPRequestHandler

NOTE_MACHINE = {'mode': 'spa', 'note': {}}


class NoteMachine(BaseHTTPRequestHandler):
    def do_GET(self):
        mode = NOTE_MACHINE['mode']
        if mode == 'note':
            body, ctype, code = json.dumps(NOTE_MACHINE['note']).encode(), 'application/json', 200
        elif mode == 'spa':
            body, ctype, code = b'<!doctype html><html><body>GaggiMate</body></html>', 'text/html', 200
        else:
            body, ctype, code = b'Not found', 'text/plain', 404
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    ts = '2026-10-16T05:06:47Z'
    machine_httpd = ThreadingHTTPServer(('127.0.0.1', 0), NoteMachine)
    threading.Thread(target=machine_httpd.serve_forever, daemon=True).start()
    mhost = f'127.0.0.1:{machine_httpd.server_address[1]}'
    machine_note = {'rating': 4, 'beanType': 'Halo Beriti', 'doseIn': '19', 'doseOut': '27.3'}
    try:
        for mode in ('spa', '404'):
            NOTE_MACHINE['mode'] = mode
            machine_notes._NOTES_CACHE.clear()
            assert server.fresh_machine_notes(mhost, 273) == {}, mode  # nothing known about a note: none
            assert server.fresh_machine_notes(mhost, 273, expect_note=True) is None, mode  # cached {} too
            machine_notes._NOTES_CACHE.clear()
            assert server.fresh_machine_notes(mhost, 273, expect_note=True) is None, mode
            assert machine_notes.fetch_notes_raw(common.base_url(mhost), 273) is None, mode  # the sync never archives the page
        NOTE_MACHINE.update(mode='note', note=machine_note)
        machine_notes._NOTES_CACHE.clear()
        assert server.fresh_machine_notes(mhost, 273, expect_note=True) == machine_note
        assert json.loads(machine_notes.fetch_notes_raw(common.base_url(mhost), 273)) == machine_note

        assert server._holds_note({'index_entry': {'has_notes': True}, 'notes': {}})
        assert server._holds_note({'notes': {'rating': 4}}) and not server._holds_note({'notes': {'id': ''}})
        assert not server._holds_note({'index_entry': {'has_notes': False}, 'notes': None}) and not server._holds_note(None)

        # the endpoint: a shot with a note and a rating saved here, the machine serving its web page instead
        httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        httpd.beans_dir, httpd.notes_dir, httpd.shots_dir = data / 'beans', data / 'notes', data / 'shots'
        httpd.default_gaggimate = mhost
        httpd.shots_dir.mkdir()
        shot_file = httpd.shots_dir / 'shot-000273.json'
        stored = {'shot': {'id': 273, 'timestamp_iso_utc': ts}, 'samples': [],
                  'index_entry': {'id': 273, 'has_notes': True}, 'notes': dict(machine_note)}
        shot_file.write_text(json.dumps(stored), encoding='utf-8')
        sn.save_local(httpd.notes_dir, 273, sn.sanitise({'rating': 5, 'beanType': 'Halo Beriti', 'doseOut': '27.3'}), ts, machine_note)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

        def get_shot():
            machine_notes._NOTES_CACHE.clear()
            with urllib.request.urlopen(f'http://127.0.0.1:{httpd.server_address[1]}/api/shots/shot-000273.json', timeout=10) as r:
                return json.loads(r.read())

        try:
            for mode in ('spa', '404'):
                NOTE_MACHINE['mode'] = mode
                shown = get_shot()
                assert shown['notes']['rating'] == 5 and shown['notes']['beanType'] == 'Halo Beriti', (mode, shown['notes'])
                assert shown['local_notes']['changed_on_machine'] == [], (mode, shown['local_notes'])
                assert json.loads(shot_file.read_text(encoding='utf-8'))['notes'] == machine_note, mode  # copy untouched
                row = shot_list.shot_list_rows(httpd.shots_dir, httpd.notes_dir)[0]
                assert row['rating'] == 5 and row['coffee'] == 'Halo Beriti', row
            # the machine's newer note still comes through
            NOTE_MACHINE.update(mode='note', note={**machine_note, 'rating': 3, 'beanType': 'Kirinyaga'})
            shown = get_shot()
            assert shown['notes']['beanType'] == 'Kirinyaga' and 'beanType' in shown['local_notes']['changed_on_machine']
            assert json.loads(shot_file.read_text(encoding='utf-8'))['notes']['beanType'] == 'Kirinyaga'
            # a shot without a note: none on the machine is just none
            NOTE_MACHINE['mode'] = 'spa'
            bare = {'shot': {'id': 274, 'timestamp_iso_utc': ts}, 'samples': [], 'index_entry': {'id': 274, 'has_notes': False}, 'notes': {}}
            (httpd.shots_dir / 'shot-000274.json').write_text(json.dumps(bare), encoding='utf-8')
            machine_notes._NOTES_CACHE.clear()
            assert server.refresh_shot_notes(dict(bare), mhost)['notes'] == {}
        finally:
            httpd.shutdown()
    finally:
        machine_httpd.shutdown()
        machine_notes._NOTES_CACHE.clear()

print('Shot rating test passed.')
