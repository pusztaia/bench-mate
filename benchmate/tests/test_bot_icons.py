"""The bot's small icons: one at the start of a message, always the same meaning (a lamp for the state of the machine, a warning for a failure, a question mark for a
confirmation); the menu buttons carry one as well. The wording after the icon is unchanged."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_analysis
import bot_commands as bc
import bot_notify as bn
import bot_questionnaire
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from mock_telegram import CHAT, TOKEN, MockTelegram, message, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
n = [0]
clock = {'t': 3_000_000.0}


def say(bot, text):
    n[0] += 1
    bot.handle_update(message(n[0], text))


def tap(bot, data):
    n[0] += 1
    bot.handle_update(press(n[0], data))


class MachineBusy(Exception):
    pass


def buttons():
    calls = [p for m, p, _ in mock.calls if m in ('sendMessage', 'editMessageText')]
    return [b['callback_data'] for row in calls[-1].get('reply_markup', {}).get('inline_keyboard', []) for b in row]


with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    app.add(make_shot(258))
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 's.json'), settings={'on': True}, clock=lambda: clock['t'], now=lambda: datetime(2026, 10, 17, 9, 0))
    bc.install(bot, app)
    bot_analysis.install(bot, app)
    q = bot_questionnaire.Questionnaire(bot, app)
    nt = bn.Notifier(bot, app, q)

    # commands
    app.live_status = {'connected': True, 'status': {'m': 1, 'ct': 92.4, 'tt': 93.0, 'sys': {'s': 'ready'}}}
    say(bot, '/status')
    assert mock.texts()[-1].startswith('☕ GaggiMate · Brew'), mock.texts()[-1]
    app.up, app.live_status = False, {'connected': False, 'status': {}}
    say(bot, '/status')
    assert mock.texts()[-1].startswith('🔴 GaggiMate not reachable at'), mock.texts()[-1]
    app.up, app.live_status = True, {'connected': True, 'status': {'m': 0, 'ct': 93.0, 'tt': 93.0}}
    say(bot, '/doctor')
    assert mock.texts()[-1].startswith('🩺 '), mock.texts()[-1]
    say(bot, '/heatup')
    assert mock.texts()[-1].startswith('🌡️ '), mock.texts()[-1]
    say(bot, '/pid')
    assert mock.texts()[-1].startswith('🎛️ '), mock.texts()[-1]
    say(bot, '/bag')
    assert mock.texts()[-1].startswith('🫘 Coffee in stock'), mock.texts()[-1]
    say(bot, '/digest')
    assert mock.texts()[-1].startswith('📊 '), mock.texts()[-1]

    # a failure: a warning in front, the wording kept
    app.busy = MachineBusy('a shot is running on the machine; switching the mode would stop it')
    say(bot, '/sleep')
    assert mock.texts()[-1].startswith('❓ Switch GaggiMate to Standby?'), mock.texts()[-1]      # a confirmation is a question
    tap(bot, buttons()[0])
    assert mock.texts()[-1] == '⚠️ Not now — a shot is running on the machine; switching the mode would stop it.', mock.texts()[-1]
    app.busy = Exception('boom')
    say(bot, '/sleep')
    tap(bot, buttons()[0])
    assert mock.texts()[-1] == '⚠️ Not switched: boom', mock.texts()[-1]
    app.busy = None
    app.profiles = [{'id': 'p9', 'label': 'Classic 9 bar', 'selected': True, 'favorite': True}]
    app.select_profile = lambda pid: (_ for _ in ()).throw(RuntimeError('machine said no'))
    say(bot, '/profiles')
    tap(bot, buttons()[0])
    tap(bot, buttons()[0])
    assert mock.texts()[-1] == '⚠️ Not selected: machine said no', mock.texts()[-1]

    # the notifications
    app.heat = {'stable': False, 'last': None}
    nt.expect_ready()
    clock['t'] += bn.READY_GIVE_UP_S + 1
    nt.tick()
    assert mock.texts()[-1].startswith('⚠️ GaggiMate is not stable after 30 min'), mock.texts()[-1]
    app.heat = {'stable': True, 'last': {'target_c': 93.0, 'total_s': 400}}
    nt.expect_ready()
    nt.tick()
    assert mock.texts()[-1].startswith('🔥 Ready'), mock.texts()[-1]
    app.up = False
    nt.tick()
    clock['t'] += bn.OFFLINE_S + 1
    nt.tick()
    assert mock.texts()[-1].startswith('🔴 GaggiMate not reachable since'), mock.texts()[-1]
    app.up = True
    nt.tick()
    assert mock.texts()[-1] == '🟢 GaggiMate is back online.', mock.texts()[-1]
    app.clean = {'backflush': {'due': True, 'shots_since': 42}}
    app.ota_info = {'latestVersion': '2.0.0', 'displayVersion': '1.9.0', 'displayUpdateAvailable': True, 'controllerUpdateAvailable': False}
    bot.now = lambda: datetime(2026, 10, 17, 10, 5)
    nt.tick()
    assert mock.texts()[-2] == '🧽 Backflush due — 42 shots since the last one.', mock.texts()[-2:]
    assert mock.texts()[-1].startswith('⬆️ New GaggiMate firmware: 2.0.0'), mock.texts()[-1]

    # the menu: an icon on every button, the same as the message it opens
    say(bot, '/menu')
    labels = [b['text'] for row in [p for m, p, _ in mock.calls if m == 'sendMessage'][-1]['reply_markup']['inline_keyboard'] for b in row]
    assert labels == ['☕ Status', '🩺 Doctor', '⏱️ Last shot', '📋 Profiles', '🫘 Coffee left', '📊 This week', '🎛️ PID', '🌡️ Heat-up'], labels
mock.close()
print('bot icons ok')
