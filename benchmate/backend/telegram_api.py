"""The Telegram Bot API methods the bot uses (telegram_bot.py), over HTTPS with the standard library.

BENCHMATE_TELEGRAM_URL points the calls at a mock (the tests); net_guard.check runs before every call.
The token is part of the URL path only: it is never put into an error message or a log line.
"""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlparse

import net_guard

DEFAULT_URL = 'https://api.telegram.org'
USER_AGENT = 'BenchMate'
POLL_S = 50
MAX_TEXT = 4096
MAX_CALLBACK = 64


class TelegramError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def base_url():
    return (os.environ.get('BENCHMATE_TELEGRAM_URL') or DEFAULT_URL).rstrip('/')


def keyboard(rows):
    """[[(label, callback_data), ...], ...] -> an inline keyboard (Telegram allows 64 bytes of callback data)."""
    out = []
    for row in rows or []:
        line = []
        for label, data in row:
            if len(str(data).encode('utf-8')) > MAX_CALLBACK:
                raise ValueError(f'callback data too long: {data[:20]}…')
            line.append({'text': str(label), 'callback_data': str(data)})
        out.append(line)
    return {'inline_keyboard': out}


def _describe(code, description):
    if code == 401:
        return 'Telegram refused the bot token (401)'
    if code == 409:
        return 'another program is reading this bot (is a second copy of BenchMate running?)'
    return f'Telegram error {code}: {description or "no description"}'


class Api:
    def __init__(self, token):
        self.token = str(token or '').strip()

    def call(self, method, payload=None, timeout=15):
        url = f'{base_url()}/bot{self.token}/{method}'
        data = json.dumps(payload or {}, ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(url, data=data, method='POST',
                                     headers={'Content-Type': 'application/json', 'User-Agent': USER_AGENT})
        try:
            net_guard.check(urlparse(url).hostname)  # test mode: only a local mock
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = json.loads(r.read() or b'{}')
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read() or b'{}')
            except ValueError:
                body = {}
            raise TelegramError(_describe(e.code, body.get('description')), e.code) from None
        except (urllib.error.URLError, OSError) as e:
            raise TelegramError(f'Telegram not reachable: {getattr(e, "reason", e)}') from None
        except ValueError:
            raise TelegramError('Telegram sent an answer that is not JSON') from None
        if not body.get('ok'):
            code = body.get('error_code')
            raise TelegramError(_describe(code, body.get('description')), code)
        return body.get('result')

    def get_updates(self, offset, timeout=POLL_S):
        return self.call('getUpdates', {'offset': offset, 'timeout': timeout,
                                        'allowed_updates': ['message', 'callback_query']}, timeout=timeout + 10) or []

    def send_message(self, chat_id, text, buttons=None):
        payload = {'chat_id': chat_id, 'text': str(text)[:MAX_TEXT], 'disable_web_page_preview': True}
        if buttons:
            payload['reply_markup'] = keyboard(buttons)
        return self.call('sendMessage', payload)['message_id']

    def edit_message(self, chat_id, message_id, text, buttons=None):
        payload = {'chat_id': chat_id, 'message_id': message_id, 'text': str(text)[:MAX_TEXT],
                   'disable_web_page_preview': True, 'reply_markup': keyboard(buttons or [])}
        try:
            self.call('editMessageText', payload)
        except TelegramError as e:
            if e.status == 400 and 'not modified' in str(e):
                return
            raise

    def answer_callback(self, callback_id, text=''):
        self.call('answerCallbackQuery', {'callback_query_id': callback_id, 'text': str(text)[:200]})

    def get_me(self):
        return self.call('getMe')
