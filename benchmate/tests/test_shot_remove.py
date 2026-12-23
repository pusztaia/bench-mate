"""Removing shots from the Shot viewer (shot_remove.py, POST /api/shots/delete): the files of a shot in this app go, a removal list keeps the
sync from fetching it again, and, only when asked, the GaggiMate is told req:history:delete. A mock machine; never the real one."""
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

import history_sync  # noqa: E402
import server  # noqa: E402
import shot_log  # noqa: E402
import shot_remove  # noqa: E402
from shot_log import Entry  # noqa: E402
from test_machine_profiles import read_client_text_frame, recv_exact, send_server_text_frame  # noqa: E402


def call(port, path, body=None, method=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method=method or ('POST' if body is not None else 'GET'))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# a mock machine: records every request and answers req:history:delete like the firmware ("Ok")
requests = []
listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(8)
MACHINE = f'127.0.0.1:{listener.getsockname()[1]}'


def serve(conn):
    with conn:
        try:
            header = bytearray()
            while not header.endswith(b'\r\n\r\n'):
                header.extend(recv_exact(conn, 1))
            if b'index.bin' in header:   # asked before a delete on the machine: an empty index whose counter is past every shot here
                body = shot_log.INDEX_HEADER.pack(shot_log.SHOT_INDEX_MAGIC, shot_log.SHOT_INDEX_VERSION, shot_log.SHOT_INDEX_ENTRY_SIZE, 0, 8, bytes(16))
                conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n' % len(body) + body)
                return
            conn.sendall(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
            while True:
                req = json.loads(read_client_text_frame(conn))
                requests.append(req)
                send_server_text_frame(conn, json.dumps({'tp': 'res:' + req['tp'][4:], 'rid': req['rid'], 'msg': 'Ok'}))
        except Exception:
            pass


def accept():
    while True:
        try:
            c, _ = listener.accept()
        except OSError:
            return
        threading.Thread(target=serve, args=(c,), daemon=True).start()


threading.Thread(target=accept, daemon=True).start()

TS = {5: '2026-10-01T07:00:00Z', 6: '2026-10-02T07:00:00Z', 7: '2026-10-03T07:00:00Z'}

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = root
    httpd.shots_dir, httpd.archive_dir = root / 'shots', root / 'archive'
    httpd.notes_dir, httpd.explain_dir = root / 'notes', root / 'explanations'
    httpd.profiles_dir = root / 'profiles'
    httpd.default_gaggimate = MACHINE
    for d in (httpd.shots_dir, httpd.archive_dir, httpd.notes_dir, httpd.explain_dir):
        d.mkdir()
    slog_dir, arch_notes = history_sync._archive_dirs(httpd.archive_dir)

    def make(sid):
        """Every file one shot leaves in the app."""
        (httpd.shots_dir / f'shot-{sid:06d}.json').write_text(json.dumps({'shot': {'id': sid, 'timestamp_iso_utc': TS[sid], 'profile_name': 'P', 'duration_s': 30, 'final_weight_g': 40}}), encoding='utf-8')
        (slog_dir / f'{sid:06d}.slog').write_bytes(b'SHOT')
        (arch_notes / f'{sid:06d}.json').write_text('{}', encoding='utf-8')
        (httpd.notes_dir / f'{sid:06d}.json').write_text(json.dumps({'shot_ts': TS[sid], 'rating': 4}), encoding='utf-8')
        (httpd.explain_dir / f'{sid:06d}.json').write_text(json.dumps({'shot_id': sid, 'shot_ts': TS[sid]}), encoding='utf-8')

    def files(sid):
        return [p for p in (httpd.shots_dir / f'shot-{sid:06d}.json', slog_dir / f'{sid:06d}.slog', arch_notes / f'{sid:06d}.json',
                            httpd.notes_dir / f'{sid:06d}.json', httpd.explain_dir / f'{sid:06d}.json') if p.exists()]

    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        for sid in (5, 6, 7):
            make(sid)
        assert [r['id'] for r in call(port, '/api/shots')[1]] == [5, 6, 7]

        # bad input: nothing removed
        for bad in ({}, {'shots': []}, {'shots': 'x'}, {'shots': [{'id': 'five', 'ts': TS[5]}]}, {'shots': [{'id': 5}]},
                    {'shots': [{'id': i, 'ts': 'x'} for i in range(51)]}):
            assert call(port, '/api/shots/delete', bad)[0] == 400, bad
        assert len(files(5)) == 5 and not requests

        # a shot of another time (ids are reused after a wiped machine): refused, its files stay
        status, body = call(port, '/api/shots/delete', {'shots': [{'id': 5, 'ts': '2020-01-01T00:00:00Z'}]})
        assert status == 200 and body['removed'] == [] and body['errors'][0]['id'] == 5, body
        assert len(files(5)) == 5

        # this app only: every file of the shot goes, the others stay, the machine is not asked
        status, body = call(port, '/api/shots/delete', {'shots': [{'id': 5, 'ts': TS[5]}]})
        assert status == 200 and body['removed'] == [5] and body['machine'] == [] and body['errors'] == [], body
        assert files(5) == [] and len(files(6)) == 5 and len(files(7)) == 5 and requests == [], (files(5), requests)
        assert [r['id'] for r in call(port, '/api/shots')[1]] == [6, 7]

        # the removal list: the sync would not fetch it again; another time with the same id is a new shot
        assert shot_remove.removed_keys(httpd.archive_dir) == {f'5|{TS[5]}'}
        e5 = Entry(5, 1790838000, 30000, 40.0, 0, 0, 'p', 'P', None, None, None)
        e5b = Entry(5, 1790838000 + 86400, 30000, 40.0, 0, 0, 'p', 'P', None, None, None)
        gone = shot_remove.removed_keys(httpd.archive_dir)
        kept = [e for e in [e5, e5b] if shot_remove.entry_key(e) not in gone]
        assert kept == [e5b], kept

        # with the machine: told once, by id, and only then the files go
        status, body = call(port, '/api/shots/delete', {'shots': [{'id': 6, 'ts': TS[6]}], 'machine': True})
        assert status == 200 and body['removed'] == [6] and body['machine'] == [6], body
        assert [(r['tp'], r['id']) for r in requests] == [('req:history:delete', '6')], requests
        assert files(6) == [] and len(files(7)) == 5

        # the machine cannot be reached: the shot stays here too (one state, not two), an error says why
        httpd.default_gaggimate = '127.0.0.1:9'
        status, body = call(port, '/api/shots/delete', {'shots': [{'id': 7, 'ts': TS[7]}], 'machine': True})
        assert status == 200 and body['removed'] == [] and body['machine'] == [] and body['errors'][0]['id'] == 7, body
        assert len(files(7)) == 5 and f'7|{TS[7]}' not in shot_remove.removed_keys(httpd.archive_dir)
    finally:
        httpd.shutdown()
        listener.close()
print('shot removal ok')
