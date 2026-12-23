"""Telegram Bot API client (telegram_api.py) against a local mock: requests, buttons, errors in words, net_guard."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import net_guard
import telegram_api as ta
from mock_telegram import CHAT, TOKEN, MockTelegram, message

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
api = ta.Api(TOKEN)

# sendMessage: text, buttons, no link previews, our User-Agent
mid = api.send_message(CHAT, 'hello', [[('★1', 'q:r:1'), ('★2', 'q:r:2')]])
assert mid == 101
sent = mock.sent()[-1]
assert sent['text'] == 'hello' and sent['disable_web_page_preview'] is True
assert sent['reply_markup'] == {'inline_keyboard': [[{'text': '★1', 'callback_data': 'q:r:1'}, {'text': '★2', 'callback_data': 'q:r:2'}]]}
assert mock.calls[-1][2] == 'BenchMate'
assert len(api.send_message(CHAT, 'x' * 5000) and mock.sent()[-1]['text']) == 4096

# callback data over Telegram's 64 bytes is refused before sending
try:
    ta.keyboard([[('a', 'q:' + 'x' * 70)]])
except ValueError as e:
    assert 'too long' in str(e)
else:
    raise AssertionError('long callback data accepted')

# getUpdates from an offset
mock.updates = [message(5, '/status'), message(6, '/help')]
assert [u['update_id'] for u in api.get_updates(6, timeout=0)] == [6]
assert mock.sent('getUpdates')[-1]['allowed_updates'] == ['message', 'callback_query']

# editMessageText: "not modified" is no error (and was not delivered)
mock.fail['editMessageText'] = [(400, 'Bad Request: message is not modified')]
api.edit_message(CHAT, 101, 'same')
assert len(mock.sent('editMessageText')) == 1 and 'same' not in mock.texts()

# texts(): what the user saw, in order, delivered calls only
api.edit_message(CHAT, 101, 'edited')
assert mock.texts() == ['hello', 'x' * 4096, 'edited'], mock.texts()

# errors in words, with the status
try:
    ta.Api('wrong').get_me()
except ta.TelegramError as e:
    assert e.status == 401 and 'token' in str(e)
else:
    raise AssertionError('401 not raised')
mock.fail['getUpdates'] = [(409, 'Conflict: terminated by other getUpdates request')]
try:
    api.get_updates(0, timeout=0)
except ta.TelegramError as e:
    assert e.status == 409 and 'second copy' in str(e)
else:
    raise AssertionError('409 not raised')

# unreachable: a closed local port
s = socket.socket()
s.bind(('127.0.0.1', 0))
closed = s.getsockname()[1]
s.close()
os.environ['BENCHMATE_TELEGRAM_URL'] = f'http://127.0.0.1:{closed}'
try:
    api.get_me()
except ta.TelegramError as e:
    assert e.status is None and 'not reachable' in str(e) and TOKEN not in str(e)
else:
    raise AssertionError('unreachable not raised')

# test mode: the real Telegram is refused before any socket, as a TelegramError
os.environ['BENCHMATE_TELEGRAM_URL'] = 'https://api.telegram.org'
try:
    api.get_me()
except ta.TelegramError as e:
    assert 'not reachable' in str(e)
else:
    raise AssertionError('api.telegram.org reached in test mode')
assert net_guard.blocked == ['api.telegram.org']
net_guard.blocked.clear()  # refused on purpose
mock.close()
print('telegram api ok')
