"""Status and control commands (bot_commands.py) with a fake app: /status, /doctor, /profile, /profiles with select,
/wake and /sleep only after Yes, refusals in words, the ready watch started after Wake."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_commands as bc
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp
from mock_telegram import CHAT, TOKEN, MockTelegram, message, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url


class MachineBusy(Exception):
    pass


def buttons():
    calls = [p for m, p, _ in mock.calls if m in ('sendMessage', 'editMessageText')]
    return [b['callback_data'] for row in calls[-1].get('reply_markup', {}).get('inline_keyboard', []) for b in row]


n = [0]


def say(bot, text):
    n[0] += 1
    bot.handle_update(message(n[0], text))


def tap(bot, data):
    n[0] += 1
    bot.handle_update(press(n[0], data))


with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 's.json'), settings={'on': True})
    woke = []
    bc.install(bot, app, on_wake=lambda: woke.append(1))

    say(bot, '/status')
    text = mock.texts()[-1]
    assert 'Standby' in text and '93.0 °C (target 93.0 °C)' in text and 'Classic 9 bar' in text and 'ready' in text, text
    app.up = False
    app.live_status = {'connected': False, 'status': {}}
    say(bot, '/status')
    assert 'GaggiMate not reachable at 127.0.0.1:9' in mock.texts()[-1]
    app.up, app.live_status = True, {'connected': True, 'status': {'m': 1, 'ct': 92.4, 'tt': 93.0, 'sys': {'s': 'ready'}}}

    say(bot, '/doctor')
    text = mock.texts()[-1]
    assert 'All 1 checks fine' in text and 'Telegram: ok' not in text and 'Node.js' in text and 'AI: gemini-test' in text and 'BenchMate 1.2' in text
    app.health_report = {'score': 60, 'items': [{'label': 'Scale', 'score': 40, 'severity': 'warn', 'status': 'Intermittent'},
                                                {'label': 'Temperature', 'score': 100, 'severity': 'good', 'status': 'Stable'}]}
    say(bot, '/doctor')
    text = mock.texts()[-1]
    assert 'Scale — Intermittent (40)' in text and 'Temperature' not in text and 'http://tools.test/diagnose.html' in text

    say(bot, '/profile')
    assert 'Classic 9 bar' in mock.texts()[-1] and 'Bloom 8 s' in mock.texts()[-1]

    # /profiles: favourites; all: every brew profile without utility ones; select only after Yes
    say(bot, '/profiles')
    assert len(buttons()) == 1 and buttons()[0].startswith('p:') and buttons()[0].endswith('.0'), buttons()
    say(bot, '/profiles all')
    btns = buttons()
    assert len(btns) == 2 and btns[0].endswith('.0') and btns[1].endswith('.1') and btns[0].split('.')[0] == btns[1].split('.')[0], btns   # p:<token of the list>.<index>
    tap(bot, 'p:0000.1')   # a button of another list (or an older message without the token) is refused
    assert 'That list is old' in mock.texts()[-1] and app.selects == [] and not any('Select' in t for t in mock.texts()[-1:])
    say(bot, '/profiles all')
    tap(bot, buttons()[1])
    assert 'Select Bloom?' in mock.texts()[-1] and app.selects == []
    tap(bot, buttons()[0])
    assert app.selects == ['bloom'] and 'Bloom is selected' in mock.texts()[-1]

    # /wake: confirmation first, then the mode, then the ready watch
    say(bot, '/wake')
    assert app.modes == [] and 'Switch GaggiMate to Brew?' in mock.texts()[-1]
    tap(bot, buttons()[0])
    assert app.modes == [1] and woke == [1] and "I'll tell you when it is ready" in mock.texts()[-1]
    say(bot, '/sleep')
    tap(bot, buttons()[1])  # No
    assert app.modes == [1]
    # refused by the machine: said in words, nothing else
    app.busy = MachineBusy('a shot is running on the machine; switching the mode would stop it')
    say(bot, '/sleep')
    tap(bot, buttons()[0])
    assert mock.texts()[-1] == '⚠️ Not now — a shot is running on the machine; switching the mode would stop it.'
    # the machine did not switch (ok false): no "ready" watch is armed, and it is said so
    app.busy, app.mode_ok, woke[:] = None, False, []
    say(bot, '/wake')
    tap(bot, buttons()[0])
    assert woke == [] and 'did not switch to Brew' in mock.texts()[-1], mock.texts()[-1]
mock.close()
print('commands ok')
