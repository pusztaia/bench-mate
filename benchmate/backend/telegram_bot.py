"""The Telegram bot's core (replaces MATEbot): long polling on its own thread, only the configured chat, commands,
buttons and typed answers dispatched to the bot modules, one-time confirmations for every machine write, an outbox
for notifications (Telegram down, quiet hours) and the state shown by the top-bar lamp and Settings -> Telegram.

The token and chat id are host files (or TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID), never in data/ or a response.
"""
import contextlib
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path

from telegram_api import POLL_S, TelegramError

log = logging.getLogger('telegram')

NOTIFY_KINDS = ('shot', 'ready', 'offline', 'warn', 'backflush', 'firmware', 'digest')
DEFAULT_SETTINGS = {'on': False, 'notify': {k: k != 'digest' for k in NOTIFY_KINDS},
                    'quiet': {'from': '22:00', 'to': '07:00'}, 'digest_day': {'weekday': 6, 'time': '20:00'}}
IMMEDIATE = ('reply', 'shot', 'ready')  # sent at once even in quiet hours: an answer, the questionnaire for your shot, Ready after your /wake
CONFIRM_S = 120
OUTBOX_MAX_AGE_S = 3600
BACKOFF_S = (5, 60)
CONFLICT_WAIT_S = 60
_HHMM = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')


def _hhmm(value, default):
    text = str(value or '').strip()
    return text if _HHMM.match(text) else default


def sanitise_settings(value):
    """Settings -> Telegram (data/settings.json 'telegram'): on, notify per kind, quiet hours, the digest's day."""
    value = value if isinstance(value, dict) else {}
    notify = value.get('notify') if isinstance(value.get('notify'), dict) else {}
    quiet = value.get('quiet') if isinstance(value.get('quiet'), dict) else {}
    day = value.get('digest_day') if isinstance(value.get('digest_day'), dict) else {}
    weekday = day.get('weekday')
    return {
        'on': value.get('on') is True,
        'notify': {k: (notify[k] is True) if isinstance(notify.get(k), bool) else DEFAULT_SETTINGS['notify'][k] for k in NOTIFY_KINDS},
        'quiet': {'from': _hhmm(quiet.get('from'), '22:00'), 'to': _hhmm(quiet.get('to'), '07:00')},
        'digest_day': {'weekday': weekday if isinstance(weekday, int) and not isinstance(weekday, bool) and 0 <= weekday <= 6 else 6,
                       'time': _hhmm(day.get('time'), '20:00')},
    }


def in_quiet(settings, now):
    start, end = settings['quiet']['from'], settings['quiet']['to']
    t = now.strftime('%H:%M')
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)


def _read(path):
    try:
        return Path(path).read_text(encoding='utf-8').strip()
    except OSError:
        return ''


def credentials():
    token = os.environ.get('TELEGRAM_BOT_TOKEN') or _read(os.environ.get('BENCHMATE_TELEGRAM_TOKEN_FILE', '/app/secrets/telegram-bot-token'))
    chat = os.environ.get('TELEGRAM_CHAT_ID') or _read(os.environ.get('BENCHMATE_TELEGRAM_CHAT_ID_FILE', '/app/secrets/telegram-chat-id'))
    return token.strip(), chat.strip()


def enabled_by_env():
    return os.environ.get('BENCHMATE_TELEGRAM', '1').strip() != '0'


class Bot:
    TICK_S = 2.0  # the tickers (Ready, offline, ...) run on this beat of their own, not only after a long poll

    def __init__(self, api, chat_id, app, state, settings=None, clock=time.time, now=datetime.now):
        self.api, self.chat_id, self.app, self.state = api, int(chat_id), app, state
        self.settings = sanitise_settings(settings)
        self.clock, self.now = clock, now
        self.commands, self.help, self.callbacks, self.actions = {}, [], {}, {}
        self.text_handler = None
        self.tickers = []
        self._tick_lock = threading.Lock()
        self.info = {'state': 'off', 'error': None, 'last_ok': None}
        self.stopping = threading.Event()
        self.thread = None
        self.wait = BACKOFF_S[0]
        self.register('help', self.cmd_help, 'this list')
        self.register('start', self.cmd_help, None)

    # -- wiring ---------------------------------------------------------------------------------------------
    def register(self, name, fn, help_text):
        self.commands[name] = fn
        if help_text:
            self.help.append((name, help_text))

    def on_callback(self, prefix, fn):
        self.callbacks[prefix] = fn

    def action(self, name, fn):
        self.actions[name] = fn

    def set_settings(self, value):
        self.settings = sanitise_settings(value)

    def cmd_help(self, _args):
        self.send('\n'.join(f'/{name} — {text}' for name, text in self.help))

    # -- sending ----------------------------------------------------------------------------------------------
    def send(self, text, buttons=None, kind='reply'):
        if kind not in IMMEDIATE and in_quiet(self.settings, self.now()):
            return self._queue(text, buttons, kind, held=True)
        try:
            return self.api.send_message(self.chat_id, text, buttons)
        except TelegramError as e:
            if e.status == 400:
                raise
            return self._queue(text, buttons, kind)
        except Exception as e:  # e.g. http.client.IncompleteRead, a None result: not lost, sent later
            log.error('telegram: sending failed (%s)', type(e).__name__)
            return self._queue(text, buttons, kind)

    def _queue(self, text, buttons, kind, held=False):
        with self.state.lock:
            self.state['outbox'] = self.state['outbox'] + [{'text': text, 'buttons': buttons, 'kind': kind,
                                                            'at': self.clock(), 'held': held}]
        return None

    def flush_outbox(self):
        with self.state.lock:
            box = list(self.state['outbox'])
        keep = []
        for item in box:
            if not item.get('held') and self.clock() - item['at'] > OUTBOX_MAX_AGE_S:
                continue  # Telegram was down for over an hour: old news
            if item['kind'] not in IMMEDIATE and in_quiet(self.settings, self.now()):
                keep.append(item)
                continue
            try:
                self.api.send_message(self.chat_id, item['text'], item.get('buttons'))
            except Exception as e:
                if not isinstance(e, TelegramError):
                    log.error('telegram: sending failed (%s)', type(e).__name__)
                # released from quiet hours but not sent: its hour starts now, not at 23:00
                keep.append({**item, 'held': False, 'at': self.clock()} if item.get('held') else item)
        with self.state.lock:
            added = [i for i in self.state['outbox'] if i not in box]  # queued by another thread meanwhile
            self.state['outbox'] = keep + added

    def edit(self, message_id, text, buttons=None):
        if not message_id:
            return self.send(text, buttons)
        try:
            self.api.edit_message(self.chat_id, message_id, text, buttons)
        except TelegramError:
            return self.send(text, buttons)  # the message is gone or too old to edit: a new one
        return message_id

    # -- confirmations ----------------------------------------------------------------------------------------
    def ask_confirm(self, action, arg, prompt):
        token = secrets.token_hex(4)
        now = self.clock()
        with self.state.lock:
            pending = {k: v for k, v in self.state['confirm'].items() if v['expires'] > now}
            pending[token] = {'action': action, 'arg': arg, 'expires': now + CONFIRM_S}
            self.state['confirm'] = pending
        return self.send(f'❓ {prompt}', [[('Yes', f'y:{token}'), ('No', f'n:{token}')]])

    def _on_confirm(self, token, message_id, yes):
        now = self.clock()
        with self.state.lock:
            pending = dict(self.state['confirm'])
            item = pending.pop(token, None)
            self.state['confirm'] = {k: v for k, v in pending.items() if v['expires'] > now}
        if item is None or item['expires'] <= now:
            # a second tap (often while the first action still runs): a toast, the result message stays
            return self.ack('This confirmation was used or expired — send the command again.')
        self.ack()
        if not yes:
            return self.edit(message_id, 'Cancelled.')
        fn = self.actions.get(item['action'])
        return self.edit(message_id, fn(item['arg']) if fn else 'Unknown action.')

    # -- dispatch ---------------------------------------------------------------------------------------------
    def handle_update(self, update):
        msg, cb = update.get('message'), update.get('callback_query')
        chat = (((msg or (cb or {}).get('message') or {}).get('chat')) or {}).get('id')
        if chat != self.chat_id:
            return  # only the configured chat; others get no answer at all
        try:
            if cb:
                self._handle_callback(cb)
            elif msg and isinstance(msg.get('text'), str):
                self._handle_text(msg['text'].strip())
        except Exception as e:
            log.error('telegram: a handler failed (%s)', type(e).__name__)  # the type only: a message may hold the token's URL
            with contextlib.suppress(Exception):
                self.send(f'⚠️ Something went wrong ({type(e).__name__}); the details are in the log.')   # an exception text may hold a file path

    def _handle_text(self, text):
        if text.startswith('/'):
            head, _, args = text[1:].partition(' ')
            fn = self.commands.get(head.split('@')[0].lower())
            if fn is None:
                return self.send('Unknown command — /help lists them.')
            return fn(args.strip())
        if self.text_handler and self.text_handler(text):
            return None
        return self.send('Use the buttons, or /help.')

    def ack(self, text=''):
        """Answer the callback being handled (once): plain, or with a toast `text`. Handlers call it as soon as they
        know whether the press is a live one; _handle_callback answers plain if none did."""
        cb_id, self._cb_id = getattr(self, '_cb_id', None), None
        if cb_id:
            with contextlib.suppress(TelegramError):
                self.api.answer_callback(cb_id, text)

    def _handle_callback(self, cb):
        self._cb_id = cb['id']
        try:
            self._dispatch_callback(cb)
        finally:
            self.ack()

    def _dispatch_callback(self, cb):
        prefix, _, payload = str(cb.get('data') or '').partition(':')
        message_id = (cb.get('message') or {}).get('message_id')
        if prefix in ('y', 'n'):
            return self._on_confirm(payload, message_id, prefix == 'y')
        fn = self.callbacks.get(prefix)
        return fn(payload, message_id) if fn else None

    # -- polling ----------------------------------------------------------------------------------------------
    def poll_once(self, timeout=POLL_S, stop=None):
        updates = self.api.get_updates(self.state['offset'], timeout=timeout)
        if stop is not None and stop.is_set():
            return 0  # turned off during the long poll: handle nothing, keep the offset (Telegram resends)
        for update in updates:
            self.state['offset'] = max(self.state['offset'], int(update['update_id']) + 1)  # kept first: never twice
            self.handle_update(update)
        return len(updates)

    def tick(self):
        if not self._tick_lock.acquire(blocking=False):
            return  # the other beat (the loop's or the fast one) is in the middle of it
        try:
            for fn in list(self.tickers):
                try:
                    fn()
                except Exception as e:
                    log.error('telegram: a ticker failed (%s)', type(e).__name__)
        finally:
            self._tick_lock.release()

    def _ticker(self, stop):
        while not stop.wait(self.TICK_S):
            self.tick()

    def run_once(self, timeout=0, stop=None):
        """One round of the loop: poll, then the outbox and the tickers. False: stop (the token was refused, or
        `stop` was set: then nothing is handled and the status is left alone)."""
        try:
            self.poll_once(timeout=timeout, stop=stop)
            if stop is not None and stop.is_set():
                return False
            self.info.update(state='ok', error=None, last_ok=time.time())
            self.wait = BACKOFF_S[0]
            self.flush_outbox()
            self.tick()
            return True
        except TelegramError as e:
            if stop is not None and stop.is_set():
                return False
            if e.status == 401:
                self.info.update(state='error', error=str(e))
                return False
            self.info.update(state='error' if e.status == 409 else 'connecting', error=str(e))
            return CONFLICT_WAIT_S if e.status == 409 else self._backoff()
        except Exception as e:
            if stop is not None and stop.is_set():
                return False
            log.error('telegram: the loop failed (%s)', type(e).__name__)  # never str(e): see Api.call's URL
            self.info.update(state='connecting', error=f'Unexpected error ({type(e).__name__})')
            return self._backoff()

    def _backoff(self):
        wait, self.wait = self.wait, min(self.wait * 2, BACKOFF_S[1])
        return wait

    def _loop(self, stop):
        self.info.update(state='connecting', error=None)
        while not stop.is_set():
            result = self.run_once(timeout=POLL_S, stop=stop)
            if result is False:
                return
            if result is not True:
                stop.wait(result)

    def start(self):
        if self.thread and self.thread.is_alive() and not self.stopping.is_set():
            return
        self.stopping = threading.Event()  # its own event: a thread still in its long poll sees the old one set and exits
        self.thread = threading.Thread(target=self._loop, args=(self.stopping,), daemon=True, name='telegram-bot')
        self.thread.start()
        threading.Thread(target=self._ticker, args=(self.stopping,), daemon=True, name='telegram-ticker').start()

    def stop(self):
        self.stopping.set()
        self.info.update(state='off', error=None)

    def status(self):
        return dict(self.info)
