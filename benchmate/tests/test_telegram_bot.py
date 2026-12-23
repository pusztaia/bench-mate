"""The bot core (telegram_bot.py) against the mock Telegram: only the configured chat, commands and buttons,
one-time confirmations (2 min), the outbox (Telegram down, quiet hours), settings, polling with a kept offset."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp
from mock_telegram import CHAT, TOKEN, MockTelegram, message, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
clock = {'t': 1_000_000.0}
noon = {'now': datetime(2026, 10, 17, 12, 0)}

# settings: defaults, bad values dropped
s = tb.sanitise_settings({'on': True, 'notify': {'shot': False, 'bogus': True}, 'quiet': {'from': '23:00', 'to': '25:00'}})
assert s['on'] is True and s['notify']['shot'] is False and 'bogus' not in s['notify'] and s['notify']['digest'] is False
assert s['quiet'] == {'from': '23:00', 'to': '07:00'} and s['digest_day'] == {'weekday': 6, 'time': '20:00'}
assert tb.in_quiet(tb.DEFAULT_SETTINGS, datetime(2026, 10, 17, 23, 30)) and tb.in_quiet(tb.DEFAULT_SETTINGS, datetime(2026, 10, 17, 6, 59))
assert not tb.in_quiet(tb.DEFAULT_SETTINGS, datetime(2026, 10, 17, 7, 0))

# credentials: env first, else the files; missing -> ''
with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / 'tok').write_text(' T:K \n', encoding='utf-8')
    os.environ['BENCHMATE_TELEGRAM_TOKEN_FILE'] = str(Path(tmp) / 'tok')
    os.environ['BENCHMATE_TELEGRAM_CHAT_ID_FILE'] = str(Path(tmp) / 'none')
    assert tb.credentials() == ('T:K', '')
    os.environ['TELEGRAM_CHAT_ID'] = '42'
    assert tb.credentials() == ('T:K', '42')
    del os.environ['TELEGRAM_CHAT_ID']

with tempfile.TemporaryDirectory() as tmp:
    state = BotState(Path(tmp) / 'state.json')
    bot = tb.Bot(ta.Api(TOKEN), CHAT, FakeApp(), state, settings={'on': True},
                 clock=lambda: clock['t'], now=lambda: noon['now'])
    seen = []
    bot.register('ping', lambda args: bot.send('pong ' + args), 'answers pong')
    bot.on_callback('z', lambda payload, mid: seen.append((payload, mid)))
    bot.action('mode', lambda arg: f'switched to {arg}')

    # a foreign chat is dropped silently
    bot.handle_update(message(1, '/ping', chat_id=999))
    assert mock.sent() == []
    # commands (with @botname), help, unknown, free text
    bot.handle_update(message(2, '/ping@test_bot  a b'))
    assert mock.sent()[-1]['text'] == 'pong a b'
    bot.handle_update(message(3, '/help'))
    assert '/ping — answers pong' in mock.sent()[-1]['text'] and '/start' not in mock.sent()[-1]['text']
    bot.handle_update(message(4, '/nope'))
    assert 'Unknown command' in mock.sent()[-1]['text']
    bot.handle_update(message(5, 'hello'))
    assert mock.sent()[-1]['text'] == 'Use the buttons, or /help.'
    # buttons: answered, dispatched by prefix
    bot.handle_update(press(6, 'z:abc', message_id=150))
    assert seen == [('abc', 150)] and mock.sent('answerCallbackQuery')[-1]['callback_query_id'] == 'cb6'
    # a handler that raises: the bot says so and lives on
    bot.register('boom', lambda args: 1 / 0, 'fails')
    bot.handle_update(message(7, '/boom'))
    assert mock.sent()[-1]['text'].startswith('⚠️ Something went wrong (ZeroDivisionError)')

    # confirmations: Yes runs the action once; a second press or a late one is refused
    bot.ask_confirm('mode', 'Brew', 'Switch GaggiMate to Brew?')
    buttons = mock.sent()[-1]['reply_markup']['inline_keyboard'][0]
    assert [b['text'] for b in buttons] == ['Yes', 'No']
    yes = buttons[0]['callback_data']
    bot.handle_update(press(8, yes, message_id=160))
    assert mock.sent('editMessageText')[-1]['text'] == 'switched to Brew'
    bot.handle_update(press(9, yes, message_id=160))
    assert mock.sent('editMessageText')[-1]['text'] == 'switched to Brew'  # the result stays
    assert 'expired' in mock.sent('answerCallbackQuery')[-1]['text'] and mock.sent('answerCallbackQuery')[-1]['callback_query_id'] == 'cb9'
    bot.ask_confirm('mode', 'Standby', 'Switch to Standby?')
    late = mock.sent()[-1]['reply_markup']['inline_keyboard'][0][0]['callback_data']
    clock['t'] += tb.CONFIRM_S + 1
    bot.handle_update(press(10, late, message_id=161))
    assert mock.sent('editMessageText')[-1]['text'] == 'switched to Brew'
    assert 'expired' in mock.sent('answerCallbackQuery')[-1]['text']
    bot.ask_confirm('mode', 'Standby', 'Switch to Standby?')
    no = mock.sent()[-1]['reply_markup']['inline_keyboard'][0][1]['callback_data']
    bot.handle_update(press(11, no, message_id=162))
    assert mock.sent('editMessageText')[-1]['text'] == 'Cancelled.'
    assert state['confirm'] == {}  # used and expired tokens are gone

    # Telegram down: a notification waits in the outbox, goes once when it is back; older than 1 h is dropped
    mock.fail['sendMessage'] = [(502, 'Bad Gateway')]
    assert bot.send('Backflush due', kind='backflush') is None and len(state['outbox']) == 1
    bot.flush_outbox()
    assert mock.sent()[-1]['text'] == 'Backflush due' and state['outbox'] == []
    bot.flush_outbox()
    assert [t for t in mock.texts() if t == 'Backflush due'] == ['Backflush due']
    mock.fail['sendMessage'] = [(502, 'Bad Gateway')]
    bot.send('old news', kind='offline')
    clock['t'] += tb.OUTBOX_MAX_AGE_S + 1
    bot.flush_outbox()
    assert 'old news' not in mock.texts() and state['outbox'] == []

    # quiet hours: a notification waits until morning; a reply, the questionnaire and Ready after a /wake go at once
    noon['now'] = datetime(2026, 10, 17, 23, 0)
    bot.send('Quiet backflush', kind='backflush')
    bot.send('reply now')
    bot.send('Shot #1', kind='shot')
    bot.send('Ready', kind='ready')
    assert 'Quiet backflush' not in mock.texts() and 'reply now' in mock.texts() and 'Shot #1' in mock.texts() and 'Ready' in mock.texts()
    clock['t'] += 600
    noon['now'] = datetime(2026, 10, 18, 7, 5)
    bot.flush_outbox()
    assert 'Quiet backflush' in mock.texts()  # held for quiet hours, not dropped by age

    # polling: the offset is kept before handling, so nothing is handled twice after a restart
    mock.updates = [message(20, '/ping x'), message(21, '/ping y')]
    assert bot.poll_once(timeout=0) == 2 and state['offset'] == 22
    again = tb.Bot(ta.Api(TOKEN), CHAT, FakeApp(), BotState(Path(tmp) / 'state.json'), settings={'on': True})
    again.register('ping', lambda args: again.send('pong ' + args), '')
    assert again.poll_once(timeout=0) == 0

    # status for the lamp and Settings
    assert bot.status()['state'] == 'off'
    bot.run_once()
    assert bot.status()['state'] == 'ok' and bot.status()['error'] is None
    mock.fail['getUpdates'] = [(409, 'Conflict')]
    bot.run_once()
    assert bot.status()['state'] == 'error' and 'second copy' in bot.status()['error']
    mock.fail['getUpdates'] = [(401, 'Unauthorized')]
    assert bot.run_once() is False and 'token' in bot.status()['error']
    # an exception that is not a TelegramError: nothing sent twice, nothing lost
    import http.client
    import threading
    real_send = bot.api.send_message
    def flaky(chat, text, buttons=None):
        if text == 'B':
            raise http.client.IncompleteRead(b'')
        return real_send(chat, text, buttons)
    bot.api.send_message = flaky
    box = [{'text': t, 'buttons': None, 'kind': 'backflush', 'at': clock['t'], 'held': False} for t in 'ABC']
    state['outbox'] = box
    bot.flush_outbox()
    assert [i['text'] for i in state['outbox']] == ['B'] and mock.texts().count('A') == 1 and mock.texts().count('C') == 1
    assert bot.send('B', kind='backflush') is None and [i['text'] for i in state['outbox']] == ['B', 'B']
    bot.api.send_message = real_send
    bot.flush_outbox()
    assert state['outbox'] == [] and mock.texts().count('A') == 1 and mock.texts().count('B') == 2

    # a notification held for quiet hours and released while Telegram is down keeps its hour from the release
    noon['now'] = datetime(2026, 10, 19, 23, 0)
    bot.send('Held', kind='firmware')
    assert state['outbox'][0]['held'] is True
    clock['t'] += 8 * 3600
    noon['now'] = datetime(2026, 10, 20, 7, 5)
    mock.fail['sendMessage'] = [(502, 'Bad Gateway')]
    bot.flush_outbox()
    assert [i['text'] for i in state['outbox']] == ['Held'] and state['outbox'][0]['held'] is False
    bot.flush_outbox()
    assert mock.texts().count('Held') == 1 and state['outbox'] == []

    # off means off: a long poll that returns after stop() handles nothing and leaves the lamp alone; off-then-on restarts
    gate, entered, calls = threading.Event(), threading.Event(), []
    def slow(offset, timeout=0):
        calls.append(1)
        if len(calls) == 1:
            entered.set()
            gate.wait(5)
            return [message(90, '/ping late')]
        time.sleep(0.05)
        return []
    bot.api.get_updates = slow
    offset = state['offset']
    bot.start()
    old = bot.thread
    assert entered.wait(5)
    bot.stop()
    assert bot.status()['state'] == 'off'
    bot.start()
    new = bot.thread
    assert new is not old
    gate.set()
    old.join(5)
    assert not old.is_alive() and 'pong late' not in mock.texts() and state['offset'] == offset
    assert new.is_alive()
    bot.stop()
    new.join(5)
    assert bot.status()['state'] == 'off'
mock.close()

# the tickers (Ready, offline, ...) run on their own short beat, not only after a long poll; never two at once
import threading
with tempfile.TemporaryDirectory() as tmp:
    quiet = tb.Bot(ta.Api(TOKEN), CHAT, FakeApp(), BotState(Path(tmp) / 's.json'), settings={'on': True})
    assert 0 < tb.Bot.TICK_S <= 3, tb.Bot.TICK_S
    quiet.TICK_S = 0.05
    ticks = []
    quiet.tickers.append(lambda: ticks.append(time.monotonic()))
    stop = threading.Event()
    t = threading.Thread(target=quiet._ticker, args=(stop,), daemon=True)
    t.start()
    time.sleep(0.5)
    stop.set()
    t.join(2)
    assert not t.is_alive() and len(ticks) >= 5, ticks
    gate, running, inside = threading.Event(), [], []
    def slow():
        running.append(1)
        gate.wait(3)
    quiet.tickers[:] = [slow]
    first = threading.Thread(target=quiet.tick, daemon=True)
    first.start()
    time.sleep(0.2)
    quiet.tick()                          # a tick is running: this one does nothing, it does not wait
    assert running == [1], running
    gate.set()
    first.join(2)
    quiet.tick()
    assert running == [1, 1]
print('telegram bot core ok')
