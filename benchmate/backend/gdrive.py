"""Full backup to the owner's Google Drive (Settings -> Google Drive): the same ZIP as the download (backup.py),
once a day when something changed, or on *Back up now*; the newest KEEP stay, older ones go to Drive's trash.

Sign-in is Google's device flow with the owner's own OAuth client (type "TVs and Limited Input devices"): the page shows a code,
the owner types it at google.com/device. Scope drive.file: the app sees only files it made. The refresh token is in
data/gdrive.json, which no backup holds; it is never sent to the browser and never logged. Off until connected."""
from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import backup
import net_guard
from common import APP_VERSION, log_failure, write_json

ANOTHER_ACCOUNT = 'This is another Google account. To change it, delete data/gdrive.json on the server, then Connect.'
SCOPE = 'https://www.googleapis.com/auth/drive.file'
FOLDER_NAME = 'BenchMate backups'
FOLDER_MIME = 'application/vnd.google-apps.folder'
KEEP = 10
EVERY_S = 86400
RETRY_S = 3600
TICK_S = 600
UPLOAD_TIMEOUT_S = 600
STATE_FILE = 'gdrive.json'   # backup.EXCLUDE_FILES names it too
SIGN_IN_AGAIN = 'The Google sign-in expired or was removed. Connect again.'


class DriveError(RuntimeError):
    """Google could not answer; the text is for the page (no address, no token)."""

    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.status, self.code = status, code


def _key(env, file_env, default_file):
    value = os.environ.get(env)
    if not value:
        try:
            value = Path(os.environ.get(file_env) or default_file).read_text(encoding='utf-8')
        except OSError:
            value = ''
    return value.strip()


def client():
    return (_key('GDRIVE_CLIENT_ID', 'BENCHMATE_GDRIVE_CLIENT_ID_FILE', '/app/secrets/gdrive-client-id'),
            _key('GDRIVE_CLIENT_SECRET', 'BENCHMATE_GDRIVE_CLIENT_SECRET_FILE', '/app/secrets/gdrive-client-secret'))


def _auth_url(path):
    return (os.environ.get('BENCHMATE_GDRIVE_URL') or 'https://oauth2.googleapis.com') + path


def _api_url(path):
    return (os.environ.get('BENCHMATE_GDRIVE_URL') or 'https://www.googleapis.com') + path


def _reason(body):
    """The short identifier of a refusal: OAuth sends a string, Drive an object with a reason."""
    error = body.get('error') if isinstance(body, dict) else None
    if isinstance(error, dict):
        error = next((e.get('reason') for e in error.get('errors') or [] if isinstance(e, dict)), None)
    return error if isinstance(error, str) else None


def _call(method, url, *, form=None, obj=None, stream=None, length=None, token=None, timeout=30):
    """One request: (parsed JSON answer, headers). A refusal or no answer raises DriveError."""
    net_guard.check(urlparse(url).hostname)   # test mode: only a local mock
    headers = {'User-Agent': f'benchmate/{APP_VERSION}', 'Accept': 'application/json'}
    data = stream
    if form is not None:
        data, headers['Content-Type'] = urlencode(form).encode(), 'application/x-www-form-urlencoded'
    elif obj is not None:
        data, headers['Content-Type'] = json.dumps(obj).encode(), 'application/json; charset=UTF-8'
    if stream is not None:
        headers['Content-Type'], headers['Content-Length'] = 'application/zip', str(length)
    if token:
        headers['Authorization'] = f'Bearer {token}'
    try:
        with urlopen(Request(url, data=data, headers=headers, method=method), timeout=timeout) as r:
            body, got = r.read(), r.headers
    except HTTPError as e:
        try:
            code = _reason(json.loads(e.read()))
        except (ValueError, OSError, http.client.HTTPException):
            code = None
        raise DriveError(f'Google answered {e.code}' + (f' ({code})' if code else ''), e.code, code) from None
    except (OSError, http.client.HTTPException):   # URLError is an OSError; SSL and half-read answers too
        raise DriveError('Google could not be reached') from None
    try:
        return (json.loads(body) if body else {}), got
    except ValueError:
        raise DriveError('Google sent an answer that could not be read') from None


def _account(access):
    """Whose Drive the token opens: {id, email}."""
    got, _ = _call('GET', _api_url('/drive/v3/about?fields=user(permissionId,emailAddress)'), token=access)
    try:
        return {'id': str(got['user']['permissionId']), 'email': str(got['user'].get('emailAddress') or '')}
    except (KeyError, TypeError, AttributeError):
        raise DriveError('Google sent an answer that could not be read') from None


def _opens(access, folder):
    """A folder from before the account pin: under drive.file only the account that owns it can open it."""
    try:
        _call('GET', _api_url(f'/drive/v3/files/{folder}?fields=id'), token=access)
    except DriveError as e:
        if e.status in (403, 404):
            return False
        raise
    return True


def _kept(state):
    """What outlives a sign-in: the folder, and the account the backups are pinned to (anyone at home can Disconnect and Connect)."""
    return {k: state[k] for k in ('folder_id', 'account') if state.get(k)}


def _save(path, state):
    write_json(path, state, mode=0o600)   # holds the refresh token: for this user only


class Drive:
    def __init__(self, data_dir, now=time.time):
        self.data_dir = Path(data_dir)
        self.now = now
        self._lock = threading.Lock()     # the state file
        self._busy = threading.Lock()     # one upload at a time
        self._pending = None              # the sign-in under way: memory only, a restart forgets it
        self._sign_in_error = None
        self._failed_at = None
        self._stop = threading.Event()

    # -- state ------------------------------------------------------------------------------
    def _state(self):
        try:
            state = json.loads((self.data_dir / STATE_FILE).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        return state if isinstance(state, dict) else {}

    def _update(self, token, **fields):
        """Save fields, unless the sign-in the work started with is gone (Disconnect during an upload)."""
        with self._lock:
            state = self._state()
            if state.get('refresh_token') == token:
                _save(self.data_dir / STATE_FILE, {**state, **fields})

    def status(self):
        state, pending = self._state(), self._pending
        out = {'configured': all(client()), 'running': self._busy.locked(), 'user_code': None, 'verification_url': None,
               'state': 'waiting' if pending else 'connected' if state.get('refresh_token') else 'off',
               'account': (state.get('account') or {}).get('email'),
               'last_ok': state.get('last_ok'), 'last_name': state.get('last_name'),
               'last_error': self._sign_in_error or state.get('last_error')}
        if pending:
            out.update(user_code=pending['user_code'], verification_url=pending['verification_url'])
        return out

    # -- sign-in ----------------------------------------------------------------------------
    def connect(self):
        cid, secret = client()
        if not (cid and secret):
            raise ValueError('Google Drive is not set up: the client ID and secret are missing')
        if self._state().get('refresh_token'):
            raise ValueError('Google Drive is already connected: press Disconnect first')
        answer, _ = _call('POST', _auth_url('/device/code'), form={'client_id': cid, 'scope': SCOPE})
        pending = {'user_code': str(answer['user_code']), 'verification_url': str(answer['verification_url'])}
        self._pending, self._sign_in_error = pending, None
        threading.Thread(target=self._sign_in, args=(pending, cid, secret, answer), name='gdrive-sign-in', daemon=True).start()
        return self.status()

    def _sign_in(self, pending, cid, secret, answer):
        try:
            self._poll(pending, cid, secret, answer)
        except Exception as e:   # a thread of its own: never leave the page on "waiting"
            log_failure('gdrive', e, once=False)
            if self._pending is pending:
                self._pending, self._sign_in_error = None, f'The sign-in failed ({type(e).__name__}). Connect again.'

    def _poll(self, pending, cid, secret, answer):
        interval = answer.get('interval', 5)
        deadline = time.monotonic() + answer.get('expires_in', 1800)
        error = 'The code expired. Connect again.'
        while time.monotonic() < deadline and not self._stop.wait(interval):
            if self._pending is not pending:
                return   # Disconnect, or Connect pressed again
            try:
                got, _ = _call('POST', _auth_url('/token'), form={'client_id': cid, 'client_secret': secret, 'device_code': answer['device_code'],
                                                                   'grant_type': 'urn:ietf:params:oauth:grant-type:device_code'})
            except DriveError as e:
                if e.code == 'slow_down':
                    interval += 5
                elif e.code != 'authorization_pending' and e.status is not None and e.status < 500:
                    error = 'Access was not given.' if e.code == 'access_denied' else str(e)
                    break
                continue
            try:
                account = _account(got['access_token'])
                legacy = self._state()
                foreign = not legacy.get('account') and legacy.get('folder_id') and not _opens(got['access_token'], legacy['folder_id'])
            except DriveError:
                error = 'The account could not be read. Connect again.'
                break
            with self._lock:
                if self._pending is not pending:
                    return
                old = self._state()
                pinned = (old.get('account') or {}).get('id')
                if (pinned and pinned != account['id']) or (not pinned and foreign):
                    self._pending, self._sign_in_error = None, ANOTHER_ACCOUNT
                    return
                _save(self.data_dir / STATE_FILE, {**_kept(old), 'refresh_token': got['refresh_token'], 'account': account})
                self._pending, self._failed_at = None, None
            return
        if self._pending is pending:
            self._pending, self._sign_in_error = None, error

    def disconnect(self):
        with self._lock:
            self._pending = self._sign_in_error = self._failed_at = None
            kept = _kept(self._state())
            if kept:   # no secret: the next sign-in goes on in the same folder (the newest KEEP stay the newest KEEP), with the same account only
                _save(self.data_dir / STATE_FILE, kept)
            else:
                (self.data_dir / STATE_FILE).unlink(missing_ok=True)
        return self.status()

    # -- upload -----------------------------------------------------------------------------
    def backup_now(self):
        if not self._state().get('refresh_token'):
            raise ValueError('Google Drive is not connected')
        if not self._busy.acquire(blocking=False):
            raise ValueError('a backup is being uploaded already')
        threading.Thread(target=self._upload, name='gdrive-upload', daemon=True).start()
        return self.status()

    def run(self):
        """One upload, on this thread; nothing when one is running."""
        if self._busy.acquire(blocking=False):
            self._upload()

    def tick(self):
        """The daily run: connected, a day since the last upload, and a file changed."""
        state = self._state()
        if not state.get('refresh_token') or self._pending or not all(client()):
            return
        if self._failed_at is not None and self.now() - self._failed_at < RETRY_S:
            return
        if self.now() - (state.get('last_ok') or 0) < EVERY_S or backup.fingerprint(self.data_dir) == state.get('last_fingerprint'):
            return
        self.run()

    def _upload(self):
        """With self._busy held; releases it."""
        token = self._state().get('refresh_token')
        try:
            if token:
                self._send(token)
        except Exception as e:   # a thread of its own: everything ends up on the page
            self._failed_at = self.now()
            if isinstance(e, DriveError) and e.code == 'invalid_grant':
                with self._lock:
                    state = self._state()
                    if state.get('refresh_token') == token:   # not a newer sign-in, not one removed meanwhile
                        _save(self.data_dir / STATE_FILE, {**_kept(state), 'last_ok': state.get('last_ok'), 'last_error': SIGN_IN_AGAIN})
            else:
                log_failure('gdrive', e, once=False)
                self._update(token, last_error=str(e) if isinstance(e, DriveError) else f'The backup failed ({type(e).__name__})')
        finally:
            self._busy.release()

    def _send(self, token):
        cid, secret = client()
        got, _ = _call('POST', _auth_url('/token'), form={'client_id': cid, 'client_secret': secret, 'refresh_token': token, 'grant_type': 'refresh_token'})
        access = got['access_token']
        if not self._state().get('account'):   # signed in before the account was recorded
            self._update(token, account=_account(access))
        folder = self._folder(token, access)
        mark, name = backup.fingerprint(self.data_dir), backup.backup_name()
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / name
            backup.pack(self.data_dir, zip_path)
            _, headers = _call('POST', _api_url('/upload/drive/v3/files?uploadType=resumable'), obj={'name': name, 'parents': [folder]}, token=access)
            # shortcut: one PUT, a broken upload starts over an hour later; resume by Content-Range if the ZIP gets too big for that
            with open(zip_path, 'rb') as f:
                _call('PUT', headers['Location'], stream=f, length=zip_path.stat().st_size, timeout=UPLOAD_TIMEOUT_S)
        self._failed_at = None
        self._update(token, last_ok=self.now(), last_name=name, last_fingerprint=mark, last_error=None)
        self._rotate(folder, access)

    def _folder(self, token, access):
        folder = self._state().get('folder_id')
        if folder:
            try:
                found, _ = _call('GET', _api_url(f'/drive/v3/files/{folder}?fields=id,trashed'), token=access)
                if not found.get('trashed'):
                    return folder
            except DriveError as e:
                if e.status != 404:
                    raise
        made, _ = _call('POST', _api_url('/drive/v3/files'), obj={'name': FOLDER_NAME, 'mimeType': FOLDER_MIME}, token=access)
        self._update(token, folder_id=made['id'])
        return made['id']

    def _rotate(self, folder, access):
        query = urlencode({'q': f"'{folder}' in parents and trashed=false", 'orderBy': 'createdTime desc', 'pageSize': 1000, 'fields': 'files(id,name)'})
        listed, _ = _call('GET', _api_url(f'/drive/v3/files?{query}'), token=access)
        ours = [f for f in listed.get('files', []) if str(f.get('name', '')).startswith(backup.NAME_PREFIX)]
        for old in ours[KEEP:]:
            _call('PATCH', _api_url(f'/drive/v3/files/{old["id"]}'), obj={'trashed': True}, token=access)

    # -- the daily thread -------------------------------------------------------------------
    def start(self):
        def loop():
            while not self._stop.wait(TICK_S):
                try:
                    self.tick()
                except Exception as e:
                    log_failure('gdrive', e)
        threading.Thread(target=loop, name='gdrive-daily', daemon=True).start()
