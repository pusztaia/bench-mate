"""A questionnaire whose first message never reached the chat (Telegram down longer than the outbox keeps it) must not block the
later shots: it is asked once more, and if that is not answered either, the queue moves on."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_questionnaire as bq
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from mock_telegram import CHAT, TOKEN, MockTelegram

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
clock = {'t': 3_000_000.0}
with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 's.json'), settings={'on': True},
                 clock=lambda: clock['t'], now=lambda: datetime(2026, 11, 5, 9, 0))
    q = bq.Questionnaire(bot, app)
    for sid in (316, 317):
        app.add(make_shot(sid))
    assert q.offer(316)
    with bot.state.lock:
        bot.state['queue'] = [317]   # a shot that ended meanwhile waits (a question nobody answered is not pushed aside by a new shot unless it is untouched: see test_bot_notify)
    assert bot.state['q']['sid'] == 316 and bot.state['queue'] == [317]
    # the first message was lost: the questionnaire has no message id and nobody answered
    with bot.state.lock:
        bot.state['q'] = {**bot.state['q'], 'mid': None}
    sent = len(mock.sent())
    q.tick()
    assert len(mock.sent()) == sent and bot.state['q']['sid'] == 316        # not long enough ago: wait
    clock['t'] += bq.UNDELIVERED_S + 1
    q.tick()
    assert len(mock.sent()) == sent + 1 and bot.state['q']['sid'] == 316 and bot.state['q']['retried']   # asked once more
    assert bot.state['queue'] == [317]
    with bot.state.lock:
        bot.state['q'] = {**bot.state['q'], 'mid': None}
    clock['t'] += bq.UNDELIVERED_S + 1
    q.tick()
    assert bot.state['q']['sid'] == 317 and bot.state['queue'] == []        # still no answer: on to the next shot
    # a delivered question (it has a message id) is left alone however long it waits
    clock['t'] += bq.UNDELIVERED_S + 1
    sent = len(mock.sent())
    q.tick()
    assert len(mock.sent()) == sent and bot.state['q']['sid'] == 317
mock.close()
print('undelivered ok')
