#!/usr/bin/env python3
"""Local server + GaggiMate shot-history/profile sync for BenchMate (benchmate; formerly tools-for-gaggimate, earlier gaggimate-diagnostics)."""
from __future__ import annotations

import argparse
import contextlib
import email.utils
import gzip
import json
import mimetypes
import os
import re
import shutil
import tempfile
import time
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import backup
import bean_ai
import bean_import
import bot_app
import equipment_store
import gdrive
import gemini_client
import history_sync
import machine_ws
import milk_logo
import milk_store
import coffee_advice
import profile_suggest
import shot_coach
import shot_explain
import shot_notes
import shot_remove
import telegram_api
import telegram_bot
from app_settings import (
    _save_setting, home_location, load_settings, proxy_enabled, save_ai_settings, save_currency, save_home_location, save_proxy,
    save_machine_host,
)
from bot_app import start_telegram, telegram_overview
from common import APP_VERSION, NotFound, _json_file, image_tag, looks_unreachable, unreachable_message
from generated_profiles import (
    delete_generated_profile, list_generated_profiles, rename_generated_profile, save_generated_profile,
)
from history_sync import BrewEndSync, list_archived_shots, load_archived_shot
from live_watch import FlushWatch, HeatupWatch, LiveHistory, ShotHeaterWatch
import pid_advice
import gm_proxy
import link_events
import uptime_log
import firmware_log
import shot_epoch
import origin_guard
import pid_curves
import pump_model
import pid_log
import profile_versions
import shot_pins
from pid_log import PidWatch
from machine_control import (
    MachineBusy, backflush_guide, backflush_profiles, build_backflush_profile, change_machine_mode, cleaning_status,
    control_shot, delete_machine_profile, install_backflush_profile, load_backflush_params, machine_state,
    record_backflush, save_backflush_params, select_machine_profile, send_profile_to_machine, start_backflush,
    sync_profiles,
)
from machine_notes import (
    _holds_note, _shot_file_json, fresh_machine_notes, read_machine_note, refresh_shot_notes, save_shot_rating,
    save_shot_ratings_batch,
)
from machine_ws import MachineLink, _same_host, fetch_live_status, fetch_machine_health
from profile_cache import list_machine_profiles
from routes_machine import MachineRoutes
from routes_shots import ShotRoutes
from routes_pid import PidRoutes
from routes_library import LibraryRoutes
from routes_ai import AiRoutes
from routes_backup import BackupRoutes
from shot_list import insights_rows, save_insights_scores, shot_list_rows, shot_profile_ref, shot_score_rows


# The self-hosted UI fonts; python:3.14-slim's mimetypes table may not know woff2.
mimetypes.add_type('font/woff2', '.woff2')
mimetypes.add_type('application/manifest+json', '.webmanifest')  # the home-screen icons (manifest.webmanifest)


class RequestTooLarge(Exception):
    """A request body over Handler.MAX_BODY (413)."""


def _error_status(exc):
    """The HTTP status of an error a route lets through: bad input 400, missing 404, machine busy 409,
    too large 413, failed import 422, anything else 500."""
    if isinstance(exc, bean_import.BeanImportError):
        return 422
    if isinstance(exc, gemini_client.GeminiError):  # Gemini (Explain this shot, AI coach, profile suggestion): not set up 503, failed 502
        return exc.status
    if isinstance(exc, ValueError):  # shot_notes.NotesError is one too
        return 400
    if isinstance(exc, (NotFound, FileNotFoundError)):
        return 404
    if isinstance(exc, RequestTooLarge):
        return 413
    if isinstance(exc, MachineBusy):
        return 409
    return 500


APP_DIR = Path(__file__).resolve().parents[1]  # the app folder (backend/ is in it): data/ and web/ are in it too
WEB_DIR = APP_DIR / 'web'  # the browser's files: the only folder served as static files

# gzip (1.5.92): the pages' own files and JSON answers from GZIP_MIN bytes up, to a browser that accepts it. The Pi sends them over Wi-Fi: about a fifth of the bytes.
GZIP_MIN = 1024
GZIP_FILES = frozenset({'.js', '.mjs', '.css', '.html', '.svg', '.json'})
_GZ_CACHE = {}   # path -> (mtime_ns, size, gzipped bytes): a file is compressed once, again when it changes (about a hundred files in all)
LIVE_RETRY_MS = 5000   # /api/live/stream: how long the browser waits before it asks again


def accepts_gzip(headers):
    tokens = [t.replace(' ', '').lower() for t in (headers.get('Accept-Encoding') or '').split(',')]
    return any(t.split(';')[0] == 'gzip' and not t.endswith('q=0') for t in tokens)


class Handler(MachineRoutes, ShotRoutes, PidRoutes, LibraryRoutes, AiRoutes, BackupRoutes, SimpleHTTPRequestHandler):
    """Static files plus the JSON API. Routes are looked up in GET_ROUTES / POST_ROUTES / DELETE_ROUTES
    (see _route); a route returns the JSON body, or (body, status), and raises for errors (_error_status)."""

    server_version = f'GaggiMateTools/{APP_VERSION}'
    MAX_BODY = 8 * 1024 * 1024
    timeout = 30   # seconds per socket read: a silent or stalled client frees its thread (the machine page's websocket is the proxy port's own handler)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def log_message(self, fmt, *args):
        print('[http]', fmt % args, flush=True)
        with contextlib.suppress(IndexError, AttributeError):   # the request line is `"GET /api/x HTTP/1.1"`: noted for the connection log
            link_events.EVENTS.note_request('in', args[0].split()[1])

    def end_headers(self):
        # static files are revalidated on every load (a cheap 304 when unchanged): without this the
        # browser's heuristic cache kept an old app.js next to a new page after an update
        if getattr(self, '_static', False):
            self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Frame-Options', 'DENY')   # no page of another site may frame the app (clickjacking)
        super().end_headers()

    def json_response(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        packed = len(data) >= GZIP_MIN and accepts_gzip(self.headers)
        if packed:
            data = gzip.compress(data, 6, mtime=0)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        if packed:
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Vary', 'Accept-Encoding')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_static_gzip(self):
        """True when the requested web file was answered here, gzipped (or 304). Anything else (a range, a directory, a small or other file, a browser
        without gzip) is left to SimpleHTTPRequestHandler."""
        if self.headers.get('Range') or not accepts_gzip(self.headers):
            return False
        path = Path(self.translate_path(self.path))
        if path.suffix not in GZIP_FILES or not path.is_file():
            return False
        st = path.stat()
        if st.st_size < GZIP_MIN:
            return False
        since = self.headers.get('If-Modified-Since')
        if since and not self.headers.get('If-None-Match'):
            with contextlib.suppress(TypeError, ValueError):
                if int(st.st_mtime) <= email.utils.parsedate_to_datetime(since).timestamp():
                    self.send_response(304)
                    self.end_headers()
                    return True
        hit = _GZ_CACHE.get(path)
        if not hit or hit[:2] != (st.st_mtime_ns, st.st_size):
            hit = _GZ_CACHE[path] = (st.st_mtime_ns, st.st_size, gzip.compress(path.read_bytes(), 6, mtime=0))
        self.send_response(200)
        self.send_header('Content-Type', self.guess_type(str(path)))
        self.send_header('Content-Encoding', 'gzip')
        self.send_header('Vary', 'Accept-Encoding')
        self.send_header('Content-Length', str(len(hit[2])))
        self.send_header('Last-Modified', self.date_time_string(st.st_mtime))
        self.end_headers()
        self.wfile.write(hit[2])
        return True

    @staticmethod
    def _route(routes, path):
        """(handler, the path after a prefix route) for `path`, or (None, None). A pattern ending in
        '/' is a prefix; the table is searched in order, so a specific path must come before the
        prefix it starts with (/api/profiles/generated before /api/profiles/)."""
        for pattern, fn in routes:
            if pattern.endswith('/') and path.startswith(pattern):
                return fn, path[len(pattern):]
            if path == pattern:
                return fn, ''
        return None, None

    def _respond(self, fn, *args):
        try:
            result = fn(self, *args)
        except Exception as e:
            status = _error_status(e)
            if status == 500 and looks_unreachable(e):  # the machine is off or away: say so, keep the detail
                return self.json_response({'error': unreachable_message(self.server.default_gaggimate),
                                           'error_kind': 'unreachable', 'detail': str(e)}, 502)
            return self.json_response({'error': str(e) or type(e).__name__}, status)
        if isinstance(result, tuple):
            return self.json_response(*result)
        return self.json_response(result)

    def _host(self, body):
        # only the saved machine: another `host` in a body would open a second websocket to any address and write there (400)
        host = body.get('host')
        if host and not _same_host(host, self.server.default_gaggimate):
            raise ValueError('that is not the saved GaggiMate')
        return self.server.default_gaggimate

    def _with_profiles_cache(self, result, host):
        """After a write to the machine's profiles: refresh the local cache, and say so in the result."""
        try:
            result['profiles_cache'] = sync_profiles(host, self.server.profiles_dir)
        except Exception as e:
            result['profiles_cache_error'] = str(e)
        return result

    # -- GET ------------------------------------------------------------------------------
    def _host_refused(self):
        """True after answering 403 to a request whose Host is a name from the internet (DNS rebinding, see origin_guard.refuse_host)."""
        why = origin_guard.refuse_client(self.client_address[0], self.headers) or origin_guard.refuse_host(self.headers)
        if not why:
            return False
        self._drain_body()
        self.json_response({'error': why}, 403)
        return True

    def do_HEAD(self):
        if not self._host_refused():
            super().do_HEAD()

    def do_GET(self):
        if self._host_refused():
            return
        self._static = False
        p = urlparse(self.path).path
        if p == '/api/backup/download':
            return self._send_backup()
        if p == '/shot-offsets.js':   # read by the pages before their own scripts (shot_epoch.py)
            data = shot_epoch.client_script().encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/javascript; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if p == '/api/live/stream':
            return self._stream_live()
        if p.startswith('/api/machine/core-dumps/download/'):
            return self._send_core_dump(p[len('/api/machine/core-dumps/download/'):])
        if p.startswith('/api/machine-backup/download/'):
            return self._send_machine_backup(p[len('/api/machine-backup/download/'):])
        fn, rest = self._route(self.GET_ROUTES, p)
        if fn is None:
            self._static = True
            if self._send_static_gzip():
                return
            return super().do_GET()
        return self._respond(fn, rest)

    def get_status(self, _):
        srv = self.server
        # version: the image tag the stack runs (BENCHMATE_VERSION, set from benchmate.env), else APP_VERSION;
        # image: whether it runs as the stack's image (False when started by hand)
        tag = image_tag()
        return {'ok': True, 'version': tag or APP_VERSION, 'image': bool(tag),
                'gaggimate_host': srv.default_gaggimate, 'shots_dir': str(srv.shots_dir), 'archive_dir': str(srv.archive_dir),
                'profiles_dir': str(srv.profiles_dir), 'profiles_source': 'GaggiMate /ws req:profiles:list'}


    def get_settings(self, _):
        saved = load_settings(self.server.data_dir)
        return {'gaggimate_host': self.server.default_gaggimate, 'saved': bool(saved.get('gaggimate_host')),
                'home_location': home_location(saved), 'currency': saved.get('currency') or None}


    def get_backup_status(self, _):
        # Settings -> BenchMate: what a full backup would hold now (files, uncompressed bytes)
        return backup.summary(self.server.data_dir)

    def _stream_live(self):
        """GET /api/live/stream: the Dashboard's readings as server-sent events, one per new evt:status of the shared link (the same
        JSON as POST /api/live/status). A failure is sent as {error, error_kind} and ends the stream; the browser's EventSource
        reconnects after LIVE_RETRY_MS. A client that left shows up at the next write."""
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Accel-Buffering', 'no')   # a reverse proxy (nginx) must pass each event on at once
        self.end_headers()

        def send(obj):
            self.wfile.write(b'data: ' + json.dumps(obj, ensure_ascii=False).encode() + b'\n\n')

        after = None
        with contextlib.suppress(OSError):   # the page was closed or hidden
            self.wfile.write(b'retry: %d\n\n' % LIVE_RETRY_MS)
            while True:
                try:
                    result = self._live(self.server.default_gaggimate, 0.5, 4.0, after)
                except Exception as e:
                    if looks_unreachable(e):
                        return send({'error': unreachable_message(self.server.default_gaggimate), 'error_kind': 'unreachable'})
                    return send({'error': str(e) or type(e).__name__})
                send(result)
                after = result.get('seq') if result['connected'] else None
                time.sleep(0.2 if result['connected'] else 1.0)   # never a busy loop, whatever the link does

    def _send_backup(self):
        """GET /api/backup/download: data/ as one ZIP, sent as a download (Settings -> BenchMate -> Download full backup).
        Packed into a temp file while the shot sync's lock is held, then streamed with its length; the file is deleted."""
        tmp = None
        try:
            fd, name = tempfile.mkstemp(prefix=backup.NAME_PREFIX, suffix='.zip')
            os.close(fd)
            tmp = Path(name)
            packed = backup.pack(self.server.data_dir, tmp)
            size = tmp.stat().st_size
            self.send_response(200)
            self.send_header('Content-Type', 'application/zip')
            self.send_header('Content-Length', str(size))
            self.send_header('Content-Disposition', f'attachment; filename="{backup.backup_name()}"')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Backup-Files', str(packed['files']))
            if packed['skipped']:
                self.send_header('X-Backup-Skipped', str(len(packed['skipped'])))
            self.end_headers()
            with open(tmp, 'rb') as f:
                shutil.copyfileobj(f, self.wfile, 1024 * 1024)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser cancelled the download
        except OSError as e:
            return self.json_response({'error': f'The backup could not be made: {e}'}, 500)
        finally:
            if tmp is not None:
                with contextlib.suppress(OSError):
                    tmp.unlink()


    def get_telegram(self, _):
        return telegram_overview(self.server)

    def post_telegram(self, body):
        with bot_app._TELEGRAM_LOCK:
            current = load_settings(self.server.data_dir).get('telegram') or {}
            merged = telegram_bot.sanitise_settings({**current, **{k: v for k, v in body.items() if k in ('on', 'notify', 'quiet', 'digest_day')}})
            _save_setting(self.server.data_dir, 'telegram', merged)
            bot = getattr(self.server, 'telegram', None)
            if bot and merged['on']:
                bot.set_settings(merged)
            else:
                start_telegram(self.server)
            return telegram_overview(self.server)

    def post_telegram_test(self, _body):
        bot = getattr(self.server, 'telegram', None)
        if bot is None:
            raise ValueError('the bot is off: switch it on first')
        try:
            bot.api.send_message(bot.chat_id, 'Test message from BenchMate')
        except telegram_api.TelegramError as e:
            return {'ok': False, 'error': str(e)}
        except Exception as e:  # e.g. http.client.InvalidURL: its text holds the URL, so the token (R8)
            print(f'[telegram] test message failed: {type(e).__name__}')
            return {'ok': False, 'error': f'Could not send ({type(e).__name__}) — check the token.'}
        return {'ok': True}

    def post_telegram_reconnect(self, _body):
        start_telegram(self.server)
        return telegram_overview(self.server)


    # -- POST -----------------------------------------------------------------------------
    def _drain_body(self):
        # read a small body first: answering with it unread makes some stacks (Windows) reset the connection
        with contextlib.suppress(ValueError, OSError):
            length = int(self.headers.get('Content-Length') or 0)
            if 0 < length <= self.MAX_BODY:
                self.rfile.read(length)

    def _refused(self, json_body):
        """True after answering a write that must not go on: from another site (403: no login here, so the browser's own origin rules are the guard) or, for a
        POST, with a body that is not JSON (415)."""
        code, why = 403, origin_guard.refuse_cross_site(self.headers)
        if not why and json_body:
            code, why = 415, origin_guard.refuse_body_type(self.headers)
        if not why:
            return False
        self._drain_body()
        self.json_response({'error': why}, code)
        return True

    def do_POST(self):
        if self._host_refused() or self._refused(json_body=True):
            return
        fn, _rest = self._route(self.POST_ROUTES, urlparse(self.path).path)
        if fn is None:
            self._drain_body()
            return self.json_response({'error': 'not found'}, 404)
        return self._respond(lambda handler: fn(handler, handler._json_body()))

    def _json_body(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise ValueError('invalid Content-Length') from None
        if length < 0:   # read(-1) would read until the client hangs up
            raise ValueError('invalid Content-Length')
        if length > self.MAX_BODY:
            raise RequestTooLarge('request too large')
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
        except ValueError:
            raise ValueError('invalid JSON body') from None
        if not isinstance(body, dict):
            raise ValueError('a JSON object is expected')
        return body


    def post_settings(self, body):
        # Settings (gear): the machine address of every page, the location of the world maps, the default currency
        out = {'saved': True}
        if 'home_location' in body:
            out['home_location'] = save_home_location(self.server.data_dir, body.get('home_location'))
        if 'currency' in body:
            out['currency'] = save_currency(self.server.data_dir, body.get('currency'))
        if 'ai' in body:
            out['ai'] = save_ai_settings(self.server.data_dir, body.get('ai'))
        if 'gaggimate_host' in body:
            self.server.default_gaggimate = save_machine_host(self.server.data_dir, body.get('gaggimate_host'))
        elif not ({'home_location', 'currency', 'ai'} & body.keys()):
            raise ValueError('nothing to save')
        out['gaggimate_host'] = self.server.default_gaggimate
        return out


    # -- DELETE ---------------------------------------------------------------------------
    def do_DELETE(self):
        if self._host_refused() or self._refused(json_body=False):
            return
        fn, rest = self._route(self.DELETE_ROUTES, urlparse(self.path).path)
        if fn is None:
            return self.json_response({'error': 'not found'}, 404)
        return self._respond(fn, rest)


# The route tables: a pattern and the NAME of the Handler method that answers it. A pattern ending in '/' is a prefix; the tables are searched in order
# (see Handler._route), so a specific path must come before the prefix it starts with. The methods live in the Handler and in the routes_*.py mixins.
_GET = (
    ('/api/status', 'get_status'),
    ('/api/equipment', 'get_equipment'),
    ('/api/live/history', 'get_live_history'),
    ('/api/backup/status', 'get_backup_status'),
    ('/api/gdrive', 'get_gdrive'),
    ('/api/machine/notes/', 'get_machine_note'),
    ('/api/machine/state', 'get_machine_state'),
    ('/api/machine/cleaning', 'get_machine_cleaning'),
    ('/api/machine/pump-model', 'get_machine_pump_model'),
    ('/api/pump/history', 'get_pump_history'),
    ('/api/link/events', 'get_link_events'),
    ('/api/uptime', 'get_uptime'),
    ('/api/machine-backup', 'get_machine_backups'),
    ('/api/shot-numbering', 'get_shot_numbering'),
    ('/api/machine/core-dumps', 'get_core_dumps'),
    ('/api/proxy', 'get_proxy'),
    ('/api/machine/backflush/profiles', 'get_backflush_profiles'),
    ('/api/machine/firmware', 'get_machine_firmware'),
    ('/api/backflush/guide', 'get_backflush_guide'),
    ('/api/telegram', 'get_telegram'),
    ('/api/settings', 'get_settings'),
    ('/api/pid', 'get_pid'),
    ('/api/pid/shots', 'get_pid_shots'),
    ('/api/pid/advice', 'get_pid_advice'),
    ('/api/pid/curves', 'get_pid_curves'),
    ('/api/pid/settings', 'get_pid_settings'),
    ('/api/pid/curves/', 'get_pid_curves'),
    ('/api/shots', 'get_shots'),
    ('/api/shots/pins', 'get_shot_pins'),
    ('/api/shots/favorites', 'get_shot_favorites'),
    ('/api/shots/tests', 'get_shot_tests'),
    ('/api/insights', 'get_insights'),
    ('/api/explain/status', 'get_explain_status'),
    ('/api/ai', 'get_ai'),
    ('/api/shots/explain/', 'get_shot_explanation'),
    ('/api/coach', 'get_coach_kept'),
    ('/api/coach/', 'get_coach'),
    ('/api/profile-suggest/prompt', 'get_profile_suggest_prompt'),   # before the prefix: it is not a coffee id
    ('/api/profile-suggest/', 'get_profile_suggestion'),
    ('/api/grind-start', 'get_grind_start'),
    ('/api/shots/', 'get_shot'),
    ('/api/notes/', 'get_saved_rating'),
    ('/api/archive', 'get_archive'),
    ('/api/archive/progress', 'get_archive_progress'),
    ('/api/archive/', 'get_archived_shot'),
    ('/api/profiles', 'get_profiles'),
    ('/api/profiles/library', 'get_profile_library'),
    ('/api/profiles/generated', 'get_generated_profiles'),
    ('/api/profiles/generated/', 'get_generated_profile'),
    ('/api/profiles/', 'get_machine_profile'),
    ('/api/beans', 'get_beans'),
    ('/api/coffee-advice', 'get_coffee_advice'),
    ('/api/milk', 'get_milk'),
    ('/api/milk/shots', 'get_milk_shots'),
    ('/api/beans/meta', 'get_beans_meta'),
    ('/api/beans/', 'get_bean'),
)

_POST = (
    ('/api/gdrive/connect', 'post_gdrive_connect'),
    ('/api/gdrive/backup', 'post_gdrive_backup'),
    ('/api/gdrive/disconnect', 'post_gdrive_disconnect'),
    ('/api/machine-backup', 'post_machine_backup'),
    ('/api/machine-backup/plan', 'post_machine_backup_plan'),
    ('/api/machine-backup/restore', 'post_machine_backup_restore'),
    ('/api/shot-numbering/start', 'post_shot_numbering_start'),
    ('/api/machine/core-dump', 'post_core_dump'),
    ('/api/telegram', 'post_telegram'),
    ('/api/telegram/test', 'post_telegram_test'),
    ('/api/telegram/reconnect', 'post_telegram_reconnect'),
    ('/api/sync', 'post_sync'),
    ('/api/sync/profiles', 'post_sync_profiles'),
    ('/api/archive/sync', 'post_archive_sync'),
    ('/api/archive/sync/start', 'post_archive_sync_start'),
    ('/api/health/live', 'post_health_live'),
    ('/api/live/status', 'post_live_status'),
    ('/api/profiles/generated', 'post_generated_profile'),
    ('/api/profiles/generated/rename', 'post_generated_rename'),
    ('/api/profiles/send', 'post_profile_send'),
    ('/api/profiles/machine/delete', 'post_profile_delete'),
    ('/api/profiles/select', 'post_profile_select'),
    ('/api/machine/mode', 'post_machine_mode'),
    ('/api/machine/shot', 'post_machine_shot'),
    ('/api/machine/backflush/done', 'post_backflush_done'),
    ('/api/machine/firmware/channel', 'post_machine_firmware_channel'),
    ('/api/machine/firmware/update', 'post_machine_firmware_update'),
    ('/api/machine/backflush/profile', 'post_backflush_profile'),
    ('/api/backflush/guide', 'post_backflush_guide'),
    ('/api/machine/backflush', 'post_machine_backflush'),
    ('/api/beans', 'post_bean'),
    ('/api/coffee-advice/roasters', 'post_coffee_advice_roasters'),
    ('/api/coffee-advice', 'post_coffee_advice'),
    ('/api/milk/cartons', 'post_milk_carton'),
    ('/api/milk/cartons/open', 'post_milk_open'),
    ('/api/milk/cartons/seal', 'post_milk_seal'),
    ('/api/milk/cartons/empty', 'post_milk_empty'),
    ('/api/milk/cartons/left', 'post_milk_left'),
    ('/api/milk/consume', 'post_milk_consume'),
    ('/api/milk/presets', 'post_milk_presets'),
    ('/api/milk/shot', 'post_milk_shot'),
    ('/api/milk/logo/find', 'post_milk_logo_find'),
    ('/api/milk/logo', 'post_milk_logo'),
    ('/api/equipment/items', 'post_equipment_item'),
    ('/api/equipment/active', 'post_equipment_active'),
    ('/api/equipment/import', 'post_equipment_import'),
    ('/api/beans/import', 'post_bean_import'),
    ('/api/beans/reread', 'post_bean_reread'),
    ('/api/beans/notes-english', 'post_bean_notes_english'),
    ('/api/beans/import-json', 'post_beans_import_json'),
    ('/api/shots/delete', 'post_shots_delete'),
    ('/api/shots/pins', 'post_shot_pins'),
    ('/api/shots/favorites', 'post_shot_favorites'),
    ('/api/shots/tests', 'post_shot_tests'),
    ('/api/shots/notes', 'post_shot_notes'),
    ('/api/shots/notes/batch', 'post_shot_notes_batch'),
    ('/api/insights/scores', 'post_insights_scores'),
    ('/api/shots/explain', 'post_shot_explain'),
    ('/api/shots/explain/followup', 'post_shot_explain_followup'),
    ('/api/coach', 'post_coach'),
    ('/api/pid/advice', 'post_pid_advice'),
    ('/api/pid/settings', 'post_pid_settings'),
    ('/api/profile-suggest', 'post_profile_suggest'),
    ('/api/profile-suggest/followup', 'post_profile_suggest_followup'),
    ('/api/grind-start', 'post_grind_start'),
    ('/api/settings', 'post_settings'),
    ('/api/proxy', 'post_proxy'),
    ('/api/ai/test', 'post_ai_test'),
)

_DELETE = (
    ('/api/machine-backup/', 'delete_machine_backup'),
    ('/api/machine/core-dumps/', 'delete_core_dump'),
    ('/api/beans/', 'delete_bean'),
    ('/api/equipment/items/', 'delete_equipment_item'),
    ('/api/milk/cartons/', 'delete_milk_carton'),
    ('/api/milk/log/', 'delete_milk_drink'),
    ('/api/milk/logo/', 'delete_milk_logo'),
    ('/api/profiles/generated/', 'delete_generated'),
)


def _resolve(table):
    return tuple((pattern, getattr(Handler, name)) for pattern, name in table)


Handler.GET_ROUTES = _resolve(_GET)
Handler.POST_ROUTES = _resolve(_POST)
Handler.DELETE_ROUTES = _resolve(_DELETE)


def main():
    ap = argparse.ArgumentParser(description=f'BenchMate {APP_VERSION} local web server')
    ap.add_argument('--bind', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--gaggimate', default='gaggimate.local')
    ap.add_argument('--proxy-port', type=int, default=int(os.environ.get('BENCHMATE_PROXY_PORT') or 8764), help="the port of the GaggiMate's own interface (when switched on in Settings)")
    ap.add_argument('--shots', default='data/shots')
    ap.add_argument('--archive', default='data/shot-archive')
    args = ap.parse_args()
    root = APP_DIR
    os.chdir(root)
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    server.shots_dir = (root / args.shots).resolve()
    server.archive_dir = (root / args.archive).resolve()
    server.archive_job_lock = threading.Lock()
    server.archive_job = {'state': 'idle', 'phase': 'idle', 'processed': 0, 'total': 0, 'created': 0, 'skipped': 0, 'errors_count': 0, 'current_id': None, 'percent': 0.0, 'error': None, 'result': None}
    server.profiles_dir = (root / 'data/profiles').resolve()
    server.generated_profiles_dir = (server.profiles_dir / 'generated').resolve()
    server.data_dir = (root / 'data').resolve()
    server.beans_dir = (root / 'data/beans').resolve()
    server.notes_dir = (root / 'data/notes').resolve()
    server.explain_dir = (root / 'data/explanations').resolve()  # Explain this shot: Gemini's answers, one file a shot
    server.pid_advice_dir = (root / 'data/pid-advice').resolve()  # PID advice: the last AI opinion
    server.coach_dir = (root / 'data/coaching').resolve()  # AI coach: Gemini's answers, one file per coffee and mode
    server.advice_dir = (root / 'data/coffee-advice').resolve()  # coffee advice: the roaster list and the last answer
    server.suggest_dir = (root / 'data/profile-suggestions').resolve()  # profile suggestion: Gemini's answer, one file per coffee
    try:
        for d in (server.shots_dir, server.archive_dir, server.generated_profiles_dir, server.beans_dir, server.notes_dir):
            d.mkdir(parents=True, exist_ok=True)
    except PermissionError as e:
        # one clear line instead of a traceback on every container restart
        uid = os.getuid() if hasattr(os, 'getuid') else '?'
        raise SystemExit(f'BenchMate: cannot write the data directory ({e.filename}). It must be writable by '
                         f'this user (uid {uid}): on the host, chown -R {uid}:{uid} the directory mounted at {server.data_dir} '
                         f'(the stack\'s prepare script does it), or copy the old data with migrate-data.sh.') from None
    # the address saved on the Diagnose page wins over --gaggimate (the stack's start value)
    server.default_gaggimate = load_settings(server.data_dir).get('gaggimate_host') or args.gaggimate
    gemini_client.set_settings(load_settings(server.data_dir).get('ai'))  # Settings -> AI
    machine_ws._LINK = MachineLink(lambda: server.default_gaggimate)  # one websocket slot on the machine, shared
    brew_sync = BrewEndSync(server, machine_ws._LINK)
    machine_ws._LINK.watchers.append(brew_sync)  # new shots arrive by themselves while the link is open
    server.heatup = HeatupWatch(machine_ws._LINK)  # overshoot and settling after a heat-up (Dashboard)
    machine_ws._LINK.watchers.append(server.heatup)
    server.pid_watch = PidWatch(server.data_dir, lambda: server.default_gaggimate)  # the machine's PID values over time (tuning data)
    machine_ws._LINK.watchers.append(server.pid_watch)
    shot_epoch.configure(server.data_dir)   # the offset between the machine's shot numbers and BenchMate's (0 until the owner starts a new numbering)
    link_events.EVENTS.configure(server.data_dir / 'link-events.json')   # the connection log: silences of the machine, reconnects, BenchMate's own hold-ups
    link_events.EVENTS.start_lag_watch()
    server.pump_watch = pump_model.PumpWatch(server.data_dir, lambda: server.default_gaggimate)   # the pump flow model over time
    machine_ws._LINK.watchers.append(server.pump_watch)
    server.heatup.on_curve = lambda rec: pid_curves.save(server.data_dir, 'heatup', rec['started_at_utc'], {**rec, 'pid': pid_log.current_pid(server.data_dir)})
    server.heatup.on_rest_curve = lambda r: pid_curves.attach_rest(server.data_dir, r['started_at_utc'], r['curve'])   # the idle curve after the ripple window, up to 30 minutes
    server.heatup.on_rest = lambda r: (pid_log.attach_rest(server.data_dir, r['started_at_utc'], r), pid_curves.attach_rest(server.data_dir, r['started_at_utc'], r.get('curve')))  # the 60 s ripple after it settled, on the same row
    server.heatup.on_settled = lambda m: pid_log.record_heatup(server.data_dir, m)  # every settled heat-up, with the PID in effect
    server.shot_heater = ShotHeaterWatch(machine_ws._LINK)  # the heater during each shot (tuning data)
    machine_ws._LINK.watchers.append(server.shot_heater)
    server.shot_heater.on_shot = lambda rec: (pid_log.record_shot_heater(server.data_dir, rec), pid_curves.save(server.data_dir, 'shot', rec['started_at_utc'], {
        'interval_s': rec['interval_s'], 'columns': rec['columns'], 'samples': rec['curve'], 'duration_s': rec['duration_s'],
        'pid': pid_log.current_pid(server.data_dir)}))   # the summary, and the raw curve (data/pid-curves/)
    server.flush_watch = FlushWatch(machine_ws._LINK)   # the recovery after a flush or a backflush (tuning data)
    machine_ws._LINK.watchers.append(server.flush_watch)
    server.flush_watch.on_flush = lambda rec: pid_log.record_flush(server.data_dir, rec)
    server.live_history = LiveHistory(machine_ws._LINK)  # the chart's last 5 minutes, also while no page polls (Dashboard)
    machine_ws._LINK.watchers.append(server.live_history)
    server.uptime = uptime_log.UptimeLog(server.data_dir / 'uptime.json', ask=uptime_log.asker(machine_ws._LINK))   # when the display was powered on
    machine_ws._LINK.watchers.append(server.uptime)
    server.firmware = firmware_log.FirmwareLog(server.data_dir / 'firmware.json')   # which firmware each shot was pulled with
    machine_ws._LINK.watchers.append(server.firmware)
    ask_version = uptime_log.asker(machine_ws._LINK)   # its answer carries the versions too
    machine_ws._LINK.keep_open()  # the watchers see the machine whether or not a page uses the link
    server.gm_proxy = gm_proxy.ProxyServer(machine_ws._LINK, lambda: server.default_gaggimate, args.bind, args.proxy_port)   # the original interface through one shared socket (off until Settings)
    server.gm_proxy.set_enabled(proxy_enabled(server.data_dir))
    server.gdrive = gdrive.Drive(server.data_dir)   # the daily backup to Google Drive (off until connected in Settings)
    server.gdrive.start()
    server.telegram = None
    # after every successful sync (not only BrewEndSync's own): Notifier.on_synced is idempotent (last_shot_id)
    server.sync_listeners = [lambda result: ask_version(), lambda result: server.pid_watch.refresh(), lambda result: server.pump_watch.refresh(), lambda result: server.telegram_notifier.on_synced(result) if getattr(server, 'telegram', None) else None]
    start_telegram(server)  # Telegram bot (1.2): when configured and on in Settings -> Telegram
    print('Telegram bot: ' + telegram_overview(server)['state'])
    print(f'BenchMate: http://{args.bind}:{args.port}')
    print("GaggiMate's own interface through BenchMate: " + (f'http://{args.bind}:{args.proxy_port} (on)' if server.gm_proxy.status()['running'] else f"off (switch it on in Settings; port {args.proxy_port})" + (f" - {server.gm_proxy.error}" if server.gm_proxy.error else '')))
    print(f'GaggiMate default: {server.default_gaggimate} (set on the Diagnose page; --gaggimate {args.gaggimate})')
    print(f'Parsed shot cache: {server.shots_dir}')
    print(f'Raw shot archive: {server.archive_dir} (one incremental sync from index.bin; data/shots is parsed from it)')
    print('Profiles: fetched from GaggiMate /ws via req:profiles:list')
    print(f'Generated profiles (saved from generator.html): {server.generated_profiles_dir}')
    print('Profile Generator "Send to GaggiMate" writes via /ws req:profiles:save (explicit user action only)')
    print(f'Coffee library (beans.html): {server.beans_dir}')
    print(f'Shot ratings: {server.notes_dir} (written to GaggiMate via /ws req:history:notes:save only on "Save & write")')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.gm_proxy.stop()
        server.server_close()


if __name__ == '__main__':
    main()
