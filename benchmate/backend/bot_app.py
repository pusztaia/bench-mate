"""The Telegram bot inside the server: BotApp (all the bot modules know of this app) and starting or restarting the bot under one lock."""
from __future__ import annotations

import contextlib
import json
import os
import threading

import bean_import
import bot_analysis
import bot_commands
import bot_notify
import bot_questionnaire
import bot_state
import gemini_client
import js_engines
import machine_ws
import pid_log
import shot_explain
import shot_favorites
import shot_notes
import telegram_api
import telegram_bot
from app_settings import _fold_name, load_settings
from common import APP_VERSION, NotFound, utc_now
from machine_control import (
    SYSTEM_PROFILE_IDS, change_machine_mode, cleaning_status, fetch_machine_profiles, select_machine_profile,
    sync_profiles,
)
from machine_notes import save_shot_rating
from machine_ws import _ota_settings
import profile_versions
from profile_cache import is_backflush_profile, list_machine_profiles, match_shot_profile
from shot_list import insights_rows, save_insights_scores, shot_list_rows


# ---------------------------------------------------------------------------------------------
# Telegram bot (1.2, replaces MATEbot): telegram_bot.py and the bot_*.py modules reach this app only through
# BotApp, which wraps the functions the pages use. Machine writes happen only in set_mode, select_profile and
# save_rating(write_machine=True), each after a confirmed press in the chat.
# ---------------------------------------------------------------------------------------------
class BotApp:
    def __init__(self, srv, link):
        self.srv, self.link = srv, link
        self.version = os.environ.get('BENCHMATE_VERSION') or APP_VERSION

    @property
    def host(self):
        return self.srv.default_gaggimate

    # shots
    def shot(self, sid):
        try:
            parsed = json.loads((self.srv.shots_dir / f'shot-{int(sid):06d}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError):
            return None
        if not isinstance(parsed.get('notes'), dict):
            parsed['notes'] = {}  # a shot with no machine note still has the dict the bot reads
        return shot_notes.overlay(parsed, self.srv.notes_dir)

    def shot_rows(self):
        return shot_list_rows(self.srv.shots_dir, self.srv.notes_dir)

    def profile_for(self, shot):
        s = shot.get('shot') or {}
        row = match_shot_profile(self.srv.profiles_dir, list_machine_profiles(self.srv.profiles_dir), s.get('profile_id'), s.get('profile_name'),
                                 profile_versions.shot_end_iso(s.get('timestamp_iso_utc'), s.get('duration_s')))
        if not row:
            return None
        try:
            return json.loads((self.srv.profiles_dir / row['file']).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None

    def is_utility(self, shot):
        s = shot.get('shot') or {}
        return is_backflush_profile(self.profile_for(shot)) or is_backflush_profile({'id': s.get('profile_id'), 'label': s.get('profile_name')}) \
            or str(s.get('profile_id') or '') in SYSTEM_PROFILE_IDS

    def diagnose(self, shot):
        try:
            return js_engines.diagnose(shot, self.profile_for(shot))
        except js_engines.EngineError as e:
            print(f'[telegram] diagnosis: {type(e).__name__}')
            return None

    def saved_rating(self, sid):
        try:
            return shot_notes.load_local(self.srv.notes_dir, sid)
        except shot_notes.NotesError:
            return None

    def is_favorite(self, sid):
        try:
            return shot_favorites.file_for(sid) in shot_favorites.load(self.srv.data_dir)
        except ValueError:
            return False

    def set_favorite(self, sid, on):
        # the Favourite mark (a BenchMate-only list; nothing reaches the machine)
        shot_favorites.set_favorite(self.srv.data_dir, shot_favorites.file_for(sid), bool(on), self.srv.shots_dir)

    def is_test(self, sid):
        try:
            return shot_favorites.file_for(sid) in shot_favorites.load(self.srv.data_dir, 'tests')
        except ValueError:
            return False

    def set_test(self, sid, on):
        # the Test mark (a BenchMate-only list; nothing reaches the machine): out of Insights, not asked about
        shot_favorites.set_mark(self.srv.data_dir, shot_favorites.file_for(sid), bool(on), self.srv.shots_dir, 'tests')

    def last_rated_notes(self):
        for row in reversed(self.shot_rows()):
            if row.get('rating') and not row.get('deleted'):
                shot = self.shot(row['id'])
                if shot:
                    return dict(shot.get('notes') or {})
        return {}

    # coffee
    def beans(self):
        return bean_import.list_beans(self.srv.beans_dir)

    def bean(self, bean_id):
        try:
            b = bean_import.load_bean(self.srv.beans_dir, bean_id)
        except (FileNotFoundError, ValueError):
            return None
        return {**b, 'left_g': shot_notes._stock(b)}

    def coffees(self, limit=6):
        def last_used(b):
            return max((u.get('at') or '' for bag in b.get('bags') or [] for u in bag.get('usage') or []), default='')
        stocked = [b for b in self.beans() if b.get('enabled', True) and shot_notes._stock(b) > 0]
        stocked.sort(key=last_used, reverse=True)
        return [{'id': b['id'], 'name': b.get('name') or '?', 'roaster': b.get('roaster') or '', 'left_g': shot_notes._stock(b)} for b in stocked[:limit]]

    def find_bean(self, text):
        want = _fold_name(text)
        return next((b for b in self.beans() if want and want in _fold_name(b.get('name') or '')), None)

    def save_rating(self, sid, shot_ts, form, write_machine):
        sid = shot_notes.shot_id(sid)
        form = shot_notes.with_default_gear(form, getattr(self.srv, 'data_dir', None), self.srv.notes_dir, sid)   # a first rating from the bot: the gear in use now
        return save_shot_rating(self.srv, self.host, sid, shot_ts, shot_notes.sanitise(form), write_machine=write_machine)

    def _public(self):
        return (os.environ.get('BENCHMATE_PUBLIC_URL') or '').rstrip('/')

    def viewer_link(self, sid):
        return f'{self._public()}/shot-viewer.html?shot={int(sid)}' if self._public() else None

    def page_link(self, page):
        return f'{self._public()}/{page}' if self._public() else None

    # machine
    def live(self):
        return self.link.live_status(sample_seconds=0.5, timeout=4)

    def machine_status(self):
        """The machine's merged evt:status as the shared link last saw it, without waiting; None when the link is not fresh."""
        if not self.link.fresh():
            return None
        with self.link.cond:
            return dict(self.link.status)

    def link_up(self):
        return self.link.fresh()  # an open socket the machine went silent on is not up

    def set_mode(self, mode):
        return change_machine_mode(self.link, mode)

    def machine_profiles(self):
        return fetch_machine_profiles(self.host)

    def select_profile(self, profile_id):
        result = select_machine_profile(self.host, profile_id)
        with contextlib.suppress(Exception):
            sync_profiles(self.host, self.srv.profiles_dir)
        return result

    def selected_profile(self):
        row = next((p for p in list_machine_profiles(self.srv.profiles_dir) if p.get('selected')), None)
        if not row:
            return None
        try:
            return json.loads((self.srv.profiles_dir / row['file']).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None

    def health(self):
        live = self.link.health_sample(sample_seconds=8.0, timeout=12)
        shots = [s for s in (self.shot(r['id']) for r in self.shot_rows()[-20:]) if s]
        profiles = []
        for row in list_machine_profiles(self.srv.profiles_dir):
            with contextlib.suppress(OSError, ValueError):
                profiles.append(json.loads((self.srv.profiles_dir / row['file']).read_text(encoding='utf-8')))
        return js_engines.health(live, shots, profiles)

    def ota(self):
        try:
            return _ota_settings(self.link.request({'tp': 'req:ota-settings'}, 'res:ota-settings', timeout=6))
        except Exception:
            return None

    def cleaning(self):
        return cleaning_status(self.host, self.srv.shots_dir, self.srv.notes_dir, self.srv.data_dir / 'cleaning.json')

    def heatup(self):
        return self.srv.heatup.snapshot()

    def pid_info(self):
        """What /pid shows, read from what BenchMate collected in data/ (the machine is not asked): the PID in effect, the last settled heat-up,
        and the newest shot with its heater record and whether the PID changed while it ran."""
        data = self.srv.data_dir
        heatups = pid_log.load_heatups(data)
        rows = sorted((r for r in self.shot_rows() if not r.get('deleted') and r.get('timestamp_iso_utc')), key=lambda r: r['timestamp_iso_utc'])
        shot = None
        if rows:
            start = rows[-1]['timestamp_iso_utc']
            shot = {'id': rows[-1].get('id'), 'started_at_utc': start, 'heater': pid_log.heater_for_shot(data, start),
                    'pid_changed': pid_log.pid_changed_between(data, start, profile_versions.shot_end_iso(start, rows[-1].get('duration_s')))}
        return {'pid': pid_log.pid_at(data, utc_now()), 'heatup': heatups[-1] if heatups else None, 'shot': shot}

    def ai_status(self):
        return gemini_client.status()

    def explain(self, sid, force=False):
        shot = self.shot(sid)
        if shot is None:
            raise NotFound(f'shot {sid} not found')
        ts = (shot.get('shot') or {}).get('timestamp_iso_utc') or ''
        bean = self.bean((shot.get('notes') or {}).get('bean_id')) if (shot.get('notes') or {}).get('bean_id') else self.find_bean((shot.get('notes') or {}).get('beanType') or '')
        x = js_engines.explain(shot, self.profile_for(shot), bean)
        kept = shot_explain.load(self.srv.explain_dir, sid, ts)
        if kept and not force:
            return {'record': kept, 'stale': kept.get('context_key') != x['key'], 'asked': False}
        return {'record': shot_explain.explain_shot(self.srv.explain_dir, sid, ts, x['context'], x['key']), 'stale': False, 'asked': True}

    def insights_rows(self):
        rows = insights_rows(self.srv.shots_dir, self.srv.notes_dir, self.srv.profiles_dir, shot_favorites.load(self.srv.data_dir, 'tests'))['shots']
        todo = [r for r in rows if not r.get('scored')][-60:]
        items = []
        for row in todo:
            shot = self.shot(row['id'])
            if not shot:
                continue
            try:
                row['tech_score'] = js_engines.score(shot, self.profile_for(shot))
            except js_engines.EngineError:
                break
            items.append({'file': row['file'], 'key': row['score_key'], 'score': row['tech_score']})
        if items:
            save_insights_scores(self.srv.shots_dir, self.srv.notes_dir, self.srv.profiles_dir, items)
        return rows


def telegram_overview(srv):
    """Settings -> Telegram and the top-bar lamp: never the token or the chat id."""
    token, chat = telegram_bot.credentials()
    settings = telegram_bot.sanitise_settings(load_settings(srv.data_dir).get('telegram'))
    bot = getattr(srv, 'telegram', None)
    info = bot.status() if bot else {'state': 'off', 'error': None, 'last_ok': None}
    missing = [n for n, v in (('token', token), ('chat id', chat)) if not v]
    return {'configured': not missing, 'missing': missing, 'disabled_by_env': not telegram_bot.enabled_by_env(),
            'node': js_engines.available(), **settings, **info}


_TELEGRAM_LOCK = threading.RLock()  # one start/stop/settings change at a time: never two Bots polling


def start_telegram(srv):
    """(Re)start the bot when configured, on in Settings and not switched off by BENCHMATE_TELEGRAM=0."""
    with _TELEGRAM_LOCK:
        return _start_telegram(srv)


def _start_telegram(srv):
    old = getattr(srv, 'telegram', None)
    if old:
        old.stop()
    machine_ws._LINK.on_up = None
    srv.telegram = None
    settings = load_settings(srv.data_dir).get('telegram')
    token, chat = telegram_bot.credentials()
    if not (telegram_bot.enabled_by_env() and telegram_bot.sanitise_settings(settings)['on'] and token and chat):
        return None
    try:
        chat_id = int(chat)
    except ValueError:
        print('[telegram] the chat id is not a number')
        return None
    app = BotApp(srv, machine_ws._LINK)
    bot = telegram_bot.Bot(telegram_api.Api(token), chat_id, app, bot_state.BotState(srv.data_dir / 'telegram' / 'state.json'), settings)
    q = bot_questionnaire.Questionnaire(bot, app)
    notifier = bot_notify.Notifier(bot, app, q)
    bot_commands.install(bot, app, on_wake=notifier.expect_ready)
    bot_analysis.install(bot, app)
    srv.telegram_notifier = notifier
    machine_ws._LINK.on_up = notifier.link_came_up  # the link tells the moment the machine answers
    srv.telegram = bot
    bot.start()
    notifier.on_synced()  # the first start marks the newest shot
    return bot
