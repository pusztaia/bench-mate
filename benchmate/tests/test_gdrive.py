"""Google Drive backup (gdrive.py, Settings -> Google Drive) against a local mock of Google's sign-in and Drive:
the device sign-in, the upload (a ZIP without the token), the newest 10 kept, once a day only when something changed, failures
and the four routes; offline."""
import testmode  # noqa: F401  (first: no connection off this computer)
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import backup  # noqa: E402
import gdrive  # noqa: E402
import server  # noqa: E402


class Google:
    """What the mock answers and what it saw."""
    pending = 1
    token_error = None      # 'invalid_grant' for a refresh
    upload_status = 200
    folder = 'ok'           # 'gone' / 'trashed'
    hold = None             # an Event: the upload waits for it
    old = []                # files already in the folder, newest first
    seen = []
    uploads = []
    trashed = []
    folders = 0
    account = 'me'


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, obj, status=200, headers=()):
        body = json.dumps(obj).encode()
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        return self.rfile.read(int(self.headers.get('Content-Length') or 0))

    def handle_one(self):
        u = urlparse(self.path)
        raw = self.body()
        Google.seen.append((self.command, u.path))
        base = f'http://127.0.0.1:{self.server.server_address[1]}'
        if u.path == '/device/code':
            return self.answer({'device_code': 'dev', 'user_code': 'ABCD-EFGH', 'verification_url': 'https://www.google.com/device', 'expires_in': 60, 'interval': 0})
        if u.path == '/token':
            form = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
            assert form['client_id'] == 'cid' and form['client_secret'] == 'csecret', form
            if form['grant_type'] == 'refresh_token':
                if Google.token_error:
                    return self.answer({'error': Google.token_error}, 400)
                return self.answer({'access_token': 'access'})
            if Google.pending:
                Google.pending -= 1
                return self.answer({'error': 'authorization_pending'}, 428)
            return self.answer({'access_token': 'access', 'refresh_token': 'REFRESH-TOKEN'})
        assert u.path == '/session' or self.headers['Authorization'] == 'Bearer access', self.headers
        if u.path == '/drive/v3/about':
            return self.answer({'user': {'permissionId': Google.account, 'emailAddress': f'{Google.account}@example.com'}})
        if u.path == '/upload/drive/v3/files':
            assert parse_qs(u.query) == {'uploadType': ['resumable']}
            self.server.meta = json.loads(raw)
            return self.answer({}, headers=[('Location', base + '/session')])
        if u.path == '/session':
            if Google.hold:
                Google.hold.wait(10)
            if Google.upload_status != 200:
                return self.answer({'error': {'message': 'busy'}}, Google.upload_status)
            Google.uploads.append((self.server.meta, raw))
            return self.answer({'id': f'up{len(Google.uploads)}'})
        if u.path == '/drive/v3/files' and self.command == 'POST':
            Google.folders += 1
            return self.answer({'id': f'folder{Google.folders}'})
        if u.path == '/drive/v3/files':
            return self.answer({'files': Google.old})
        fid = u.path.rsplit('/', 1)[1]
        if self.command == 'PATCH':
            assert json.loads(raw) == {'trashed': True}
            Google.trashed.append(fid)
            return self.answer({'id': fid})
        if Google.folder == 'gone':
            return self.answer({'error': {}}, 404)
        return self.answer({'id': fid, 'trashed': Google.folder == 'trashed'})

    do_GET = do_POST = do_PUT = do_PATCH = handle_one


def wait(cond):
    for _ in range(200):
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError('timed out')


mock = ThreadingHTTPServer(('127.0.0.1', 0), Mock)
threading.Thread(target=mock.serve_forever, daemon=True).start()
os.environ['BENCHMATE_GDRIVE_URL'] = f'http://127.0.0.1:{mock.server_address[1]}'
for name in ('GDRIVE_CLIENT_ID', 'GDRIVE_CLIENT_SECRET'):
    os.environ.pop(name, None)

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp) / 'data'
    data.mkdir()
    (data / 'settings.json').write_text('{"a": 1}', encoding='utf-8')
    os.environ['BENCHMATE_GDRIVE_CLIENT_ID_FILE'] = str(Path(tmp) / 'id')
    os.environ['BENCHMATE_GDRIVE_CLIENT_SECRET_FILE'] = str(Path(tmp) / 'secret')
    clock = [1_000_000.0]
    drive = gdrive.Drive(data, now=lambda: clock[0])

    # --- not set up: nothing is sent
    assert drive.status()['configured'] is False and drive.status()['state'] == 'off'
    try:
        drive.connect()
        raise AssertionError('connect without keys')
    except ValueError:
        pass
    drive.tick()
    assert Google.seen == []

    (Path(tmp) / 'id').write_text('cid\n', encoding='utf-8')
    (Path(tmp) / 'secret').write_text('csecret\n', encoding='utf-8')

    # --- sign-in: the code is shown, one "pending", then connected
    st = drive.connect()
    assert st['state'] == 'waiting' and st['user_code'] == 'ABCD-EFGH' and st['verification_url'] == 'https://www.google.com/device', st
    wait(lambda: drive.status()['state'] == 'connected')
    assert Google.pending == 0
    assert drive.status()['account'] == 'me@example.com', drive.status()
    try:   # connected: a second Connect is refused
        drive.connect()
        raise AssertionError('connect while connected')
    except ValueError:
        pass

    def state():
        return json.loads((data / 'gdrive.json').read_text(encoding='utf-8'))

    # --- the first upload: a new folder, a ZIP without the token, the 2 oldest of 12 to the trash
    Google.old = [{'id': f'f{i}', 'name': f'benchmate-backup-{99 - i}.zip'} for i in range(12)]
    before = set(Path(tempfile.gettempdir()).glob(f'{backup.NAME_PREFIX}*.zip'))
    drive.tick()
    meta, raw = Google.uploads[-1]
    assert meta['name'].startswith(backup.NAME_PREFIX) and meta['parents'] == ['folder1'], meta
    assert zipfile.ZipFile(io.BytesIO(raw)).namelist() == ['data/settings.json']
    assert Google.trashed == ['f10', 'f11'], Google.trashed
    st = drive.status()
    assert st['last_name'] == meta['name'] and st['last_ok'] == clock[0] and st['last_error'] is None, st
    assert 'REFRESH-TOKEN' not in json.dumps(st) and 'csecret' not in json.dumps(st)
    assert set(Path(tempfile.gettempdir()).glob(f'{backup.NAME_PREFIX}*.zip')) == before
    Google.old = []

    # --- once a day, and only when something changed
    def uploads_after_tick():
        drive.tick()
        return len(Google.uploads)

    (data / 'settings.json').write_text('{"a": 22}', encoding='utf-8')
    clock[0] += 3600
    assert uploads_after_tick() == 1, 'not yet a day'
    (data / 'settings.json').write_text('{"a": 1}', encoding='utf-8')
    drive.run()   # by hand: always
    assert len(Google.uploads) == 2
    clock[0] += 90000
    assert uploads_after_tick() == 2, 'nothing changed'
    (data / 'settings.json').write_text('{"a": 333}', encoding='utf-8')
    assert uploads_after_tick() == 3

    # --- a failed upload: said, the last success kept, nothing trashed, again after an hour
    Google.upload_status, Google.trashed = 503, []
    Google.old = [{'id': f'f{i}', 'name': f'benchmate-backup-{99 - i}.zip'} for i in range(12)]
    good = state()['last_ok']
    clock[0] += 90000
    (data / 'settings.json').write_text('{"a": 4444}', encoding='utf-8')
    drive.tick()
    assert '503' in drive.status()['last_error'] and state()['last_ok'] == good and Google.trashed == []
    Google.upload_status, Google.old = 200, []
    clock[0] += 60
    assert uploads_after_tick() == 3, 'waits after a failure'
    clock[0] += 3600
    assert uploads_after_tick() == 4 and drive.status()['last_error'] is None

    # --- the folder deleted or trashed in Drive: a new one
    for how in ('gone', 'trashed'):
        Google.folder, n = how, Google.folders
        drive.run()
        assert Google.folders == n + 1 and Google.uploads[-1][0]['parents'] == [f'folder{n + 1}']
    Google.folder = 'ok'

    # --- one upload at a time
    Google.hold = threading.Event()
    assert drive.backup_now()['running'] is True
    try:
        drive.backup_now()
        raise AssertionError('two uploads')
    except ValueError:
        pass
    Google.hold.set()
    wait(lambda: not drive.status()['running'])
    Google.hold = None

    # --- the routes
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir, httpd.gdrive = data, drive
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{httpd.server_address[1]}'

    def post(path, headers=None):
        req = urllib.request.Request(base + path, data=b'{}', headers={'Content-Type': 'application/json', **(headers or {})}, method='POST')
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    with urllib.request.urlopen(base + '/api/gdrive', timeout=10) as r:
        assert json.loads(r.read())['state'] == 'connected'
    n = len(Google.uploads)
    post('/api/gdrive/backup')
    wait(lambda: len(Google.uploads) == n + 1 and not drive.status()['running'])
    try:
        post('/api/gdrive/disconnect', {'Origin': 'http://evil.example'})
        raise AssertionError('cross-site write')
    except urllib.error.HTTPError as e:
        assert e.code == 403
    kept = state()['folder_id']
    assert post('/api/gdrive/disconnect')['state'] == 'off' and sorted(state()) == ['account', 'folder_id'], state()
    Google.account = 'other'   # another account after Disconnect is refused, the pin stays
    post('/api/gdrive/connect')
    wait(lambda: drive.status()['state'] == 'off')
    assert 'another Google account' in drive.status()['last_error'], drive.status()
    assert 'refresh_token' not in state() and state()['account']['id'] == 'me', state()
    Google.account = 'me'
    assert post('/api/gdrive/connect')['state'] == 'waiting'
    wait(lambda: drive.status()['state'] == 'connected')
    assert state()['folder_id'] == kept, 'the same folder after a new sign-in'
    httpd.shutdown()

    # --- a connection from before the pin: another account cannot open its folder, so it cannot take the backups over
    (data / 'gdrive.json').write_text(json.dumps({'refresh_token': 'OWNER', 'folder_id': kept}), encoding='utf-8')
    drive.disconnect()
    Google.account, Google.folder = 'other', 'gone'   # drive.file: a folder of someone else's answers 404
    drive.connect()
    wait(lambda: drive.status()['state'] != 'waiting')
    assert drive.status()['state'] == 'off' and 'another Google account' in drive.status()['last_error'], drive.status()
    assert state() == {'folder_id': kept}, state()
    Google.account, Google.folder = 'me', ''
    drive.connect()
    wait(lambda: drive.status()['state'] == 'connected')
    assert state()['account']['id'] == 'me' and state()['folder_id'] == kept, state()

    # --- access revoked: the token goes, the page is told to connect again
    Google.token_error = 'invalid_grant'
    drive.run()
    st = drive.status()
    assert st['state'] == 'off' and 'Connect again' in st['last_error'], st
    assert 'refresh_token' not in state() and state()['folder_id'] == kept
    n = len(Google.seen)
    clock[0] += 90000
    drive.tick()
    assert len(Google.seen) == n, 'no endless retry'

    # --- a late invalid_grant of an old sign-in must not touch a newer one, nor bring back a removed one
    real = gdrive._call
    for newer in ({'refresh_token': 'NEW'}, {'folder_id': 'x'}):
        (data / 'gdrive.json').write_text('{"refresh_token": "OLD"}', encoding='utf-8')

        def late(*a, _newer=newer, **k):
            (data / 'gdrive.json').write_text(json.dumps(_newer), encoding='utf-8')
            raise gdrive.DriveError('Google answered 400', 400, 'invalid_grant')
        gdrive._call = late
        drive.run()
        assert state() == newer, state()

    # --- anything unexpected during the sign-in ends it with a message, never "waiting" for ever
    (data / 'gdrive.json').unlink()
    Google.pending = 0

    def broken(method, url, **k):
        if url.endswith('/token'):
            raise KeyError('refresh_token')
        return real(method, url, **k)
    gdrive._call = broken
    drive.connect()
    wait(lambda: drive.status()['state'] == 'off')
    assert 'KeyError' in drive.status()['last_error'], drive.status()
    gdrive._call = real

    # --- the connection log changes by itself: it alone does not make a new backup
    mark = backup.fingerprint(data)
    (data / 'link-events.json').write_text('[1]', encoding='utf-8')
    assert backup.fingerprint(data) == mark

# --- Drive's reason is kept (an object, not the OAuth string)
assert gdrive._reason({'error': {'errors': [{'reason': 'storageQuotaExceeded'}]}}) == 'storageQuotaExceeded'
assert gdrive._reason({'error': 'invalid_grant'}) == 'invalid_grant' and gdrive._reason({'error': {}}) is None and gdrive._reason([]) is None

mock.shutdown()
print('gdrive ok')
