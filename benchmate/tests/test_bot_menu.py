"""The bot's /menu (buttons for the commands, never a machine write), /heatup and /pid (read only: what BenchMate has collected), with a fake app and the mock Telegram."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_analysis
import bot_commands as bc
import bot_questionnaire
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from mock_telegram import CHAT, TOKEN, MockTelegram, message, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
n = [0]


def say(bot, text):
    n[0] += 1
    bot.handle_update(message(n[0], text))


def tap(bot, data):
    n[0] += 1
    bot.handle_update(press(n[0], data))


def T(i=-1):
    """The last text without its leading icon (the icons are tested in test_bot_icons.py)."""
    t = mock.texts()[i]
    return t.split(' ', 1)[1] if t and ord(t[0]) > 0x2000 and ' ' in t else t


def last_markup():
    calls = [p for m, p, _ in mock.calls if m in ('sendMessage', 'editMessageText')]
    return calls[-1].get('reply_markup', {}).get('inline_keyboard', [])


SETTLED = {'state': 'settled', 'reason': '', 'target_c': 93.0, 'mode': 1, 'start_c': 25.0, 'peak_c': 93.8, 'started_at_utc': '2026-11-06T20:00:00Z', 'from_start': True,
           'reached': True, 'overshoot_c': 0.8, 'settle_s': 40, 'total_s': 400, 'since_peak_s': None, 'elapsed_s': 440, 'hp_avg': 62.4, 'hp_max': 100.0, 'hp_saturated_s': 120}

with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    app.add(make_shot(258))
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 's.json'), settings={'on': True})
    bc.install(bot, app)
    bot_analysis.install(bot, app)
    bot_questionnaire.Questionnaire(bot, app)

    # ---- /menu: two buttons a row, every one a command that only reads; Wake and Sleep are not on it
    say(bot, '/menu')
    assert mock.texts()[-1].splitlines()[0] == 'Menu'
    markup = last_markup()
    kb = [[b['callback_data'] for b in row] for row in markup]
    assert kb == [['m:status', 'm:doctor'], ['m:last', 'm:profiles'], ['m:bag', 'm:digest'], ['m:pid', 'm:heatup']], kb
    labels = [b['text'] for row in markup for b in row]
    assert [l.split(' ', 1)[1] for l in labels] == ['Status', 'Doctor', 'Last shot', 'Profiles', 'Coffee left', 'This week', 'PID', 'Heat-up'], labels
    assert all('wake' not in d and 'sleep' not in d for row in kb for d in row)
    # /start and /help open the same menu; every entry has its icon and a short description (the text the command was registered with)
    for cmd in ('/start', '/help', '/menu'):
        say(bot, cmd)
        text = mock.texts()[-1]
        assert text.splitlines()[0] == 'Menu' and [[b['callback_data'] for b in row] for row in last_markup()] == kb, cmd
    lines = text.splitlines()
    assert '☕ Status — Mode, temperature, connectivity' in lines and '🩺 Doctor — The health check and the bot itself' in lines, lines
    assert '🫘 Coffee left — How much coffee is left' in lines and '📊 This week — Your last 7 days in espresso' in lines
    assert any(l.startswith('🎛️ PID — The PID in effect') for l in lines) and '🌡️ Heat-up — The heat-up in progress, or the last one' in lines
    assert any(l.startswith('⏱️ Last shot — ') for l in lines) and any(l.startswith('📋 Profiles — ') for l in lines)
    typed = lines[lines.index('Type:') + 1:]
    assert any(l.startswith("☀️ /wake — Turn the machine on (Brew)") for l in typed) and '💤 /sleep — Back to standby' in typed, typed
    assert any(l.startswith('💡 /explain — ') for l in typed) and any(l.startswith('✏️ /fix — ') for l in typed) and any(l.startswith('⏭️ /skip — ') for l in typed)
    assert '🎯 /profile — The selected profile' in typed, typed
    assert all(l.startswith(('☀️', '💤', '💡', '✏️', '⏭️', '🎯')) for l in typed if l), typed       # what is on a button is not listed again under Type:
    assert '/menu' not in text and '/start' not in text and '/help' not in text and len(text) < 1500, text
    # a command with no icon of its own gets the plain one
    bot.register('ping', lambda _a: bot.send('pong'), 'answers pong')
    say(bot, '/help')
    assert '🔹 /ping — Answers pong' in mock.texts()[-1].splitlines()

    # a press runs the command; an old menu works as well (no state); a command the menu does not offer does nothing
    tap(bot, 'm:status')
    assert 'GaggiMate ·' in T() and 'Standby' in T()
    tap(bot, 'm:last')
    assert '#258' in T()
    before = len(mock.texts())
    tap(bot, 'm:wake')
    tap(bot, 'm:sleep')
    tap(bot, 'm:nonsense')
    tap(bot, 'm:')
    assert app.modes == [] and all('not on the menu' in t for t in mock.texts()[before:]) and len(mock.texts()) == before + 4, mock.texts()[before:]

    # ---- /heatup
    say(bot, '/heatup')
    assert T().startswith('No heat-up seen yet'), T()
    app.heat = {'current': {**SETTLED, 'state': 'settling', 'reached': False, 'overshoot_c': None, 'peak_c': None, 'total_s': None, 'settle_s': None, 'elapsed_s': 130,
                            'hp_avg': None, 'hp_max': None, 'hp_saturated_s': None, 'start_c': 71.0},
                'last': None, 'stable': False, 'stable_s': None, 'band_c': 1.0, 'hold_s': 60}
    say(bot, '/heatup')
    assert T().splitlines()[0] == 'Heating up: 71.0 → 93.0 °C · 2 min 10 s' and 'Not at the target yet.' in T(), T()
    app.heat['current'] = {**app.heat['current'], 'reached': True, 'peak_c': 93.8, 'overshoot_c': 0.8, 'since_peak_s': 12}
    say(bot, '/heatup')
    assert 'Peak 93.8 °C (+0.8 °C), settling for 12 s' in T(), T()
    app.heat = {'current': None, 'last': SETTLED, 'stable': True, 'stable_s': 185, 'band_c': 1.0, 'hold_s': 60}
    say(bot, '/heatup')
    text = T()
    assert 'Stable at the target for 3 min 5 s' in text, text
    assert 'Last heat-up: 25.0 → 93.0 °C in 6 min 40 s · overshoot 0.8 °C · settled 40 s after the peak' in text, text
    assert 'Heater: avg 62 % · max 100 % · 120 s at full power' in text, text
    app.heat = {'current': None, 'last': {**SETTLED, 'state': 'interrupted', 'reason': 'the mode changed'}, 'stable': False, 'stable_s': None}
    say(bot, '/heatup')
    assert 'interrupted (the mode changed)' in T() and 'Stable' not in T(), T()
    app.heat = {'current': None, 'last': {**SETTLED, 'overshoot_c': None, 'settle_s': None, 'hp_avg': None}, 'stable': False, 'stable_s': None}
    say(bot, '/heatup')
    assert T() == 'Last heat-up: 25.0 → 93.0 °C in 6 min 40 s', T()   # what is not known is left out

    # ---- /pid: the PID in effect, the last settled heat-up, the last shot's heater (read only; no AI, no machine)
    say(bot, '/pid')
    assert T().startswith('PID: not seen yet'), T()
    app.pid = {'pid': {'pid': '58.397,1.027,249.055,0', 'values': {'kp': 58.397, 'ki': 1.027, 'kd': 249.055, 'kf': 0.0}, 'seen_since_utc': '2026-11-06T20:34:00Z', 'source': 'settings', 'assumed': False},
               'heatup': {**SETTLED, 'rest': {'sd': 0.12, 'p2p': 0.5, 'mean_error': 0.0, 'hp_avg': 20.0, 'n': 300}},
               'shot': {'id': 258, 'started_at_utc': '2026-11-06T20:50:00Z', 'pid_changed': False,
                        'heater': {'hp_avg': 55.2, 'hp_max': 100.0, 'hp_saturated_s': 12, 'hp_at_min_temp': 74.0, 'min_ct': 91.2}}}
    say(bot, '/pid')
    text = T()
    assert text.splitlines()[0].startswith('PID: Kp 58.397 · Ki 1.027 · Kd 249.055 · Kff 0 · seen since ') and 'Nov' in text.splitlines()[0], text
    assert 'Last heat-up: 25.0 → 93.0 °C in 6 min 40 s · overshoot 0.8 °C · settled 40 s after the peak · rest ripple 0.5 °C' in text, text
    assert 'Last shot #258: heater avg 55 % · max 100 % · 12 s at full power' in text and 'Coldest 91.2 °C with the heater at 74 %' in text, text
    assert 'changed while' not in text and text.endswith('Details: http://tools.test/diagnose.html'), text
    app.pid['shot']['pid_changed'] = True
    say(bot, '/pid')
    assert 'The PID changed while it ran.' in T()
    app.pid['shot'] = {'id': 259, 'started_at_utc': '2026-11-06T21:50:00Z', 'pid_changed': False, 'heater': None}
    app.pid['heatup'] = None
    say(bot, '/pid')
    text = T()
    assert 'Last shot #259: no heater record' in text and 'No settled heat-up kept yet' in text, text
    app.pid['shot'] = None
    say(bot, '/pid')
    assert 'Last shot' not in T()
    tap(bot, 'm:pid')
    assert T().startswith('PID: Kp 58.397'), T()
    # every answer fits in one message
    assert all(len(t) < 1500 for t in mock.texts())
mock.close()
print('bot menu ok')
