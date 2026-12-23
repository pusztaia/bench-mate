"""Final-review fixes of the Telegram bot: a shot synced by anyone reaches the questionnaire; stale shots are not
offered; a second tap leaves the result message alone; a history wipe does not silence the bot; the test-message
route never returns the token."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_notify as bn
import bot_questionnaire as bq
import history_sync
import server
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from mock_telegram import CHAT, TOKEN, MockTelegram, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
clock = {'t': 4_000_000.0}


def make(tmp, app):
    Path(tmp).mkdir(parents=True, exist_ok=True)
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 'state.json'), settings={'on': True}, clock=lambda: clock['t'])
    q = bq.Questionnaire(bot, app)
    return bot, q, bn.Notifier(bot, app, q)


def tap(bot, data, n=[1000]):
    n[0] += 1
    bot.handle_update(press(n[0], data, message_id=bot.state['q']['mid'] if bot.state['q'] else 101))
    return n[0]


STALE_MIN = bq.EXPIRE_S // 60 + 30

with tempfile.TemporaryDirectory() as tmp:
    # 2. stale shots are not offered (offer and the queue walk)
    app = FakeApp()
    bot, q, nt = make(tmp + '/a', app)
    app.add(make_shot(10, minutes_ago=STALE_MIN))
    assert q.offer(10) is False and bot.state['q'] is None and mock.sent() == []
    app.add(make_shot(11, minutes_ago=5))
    app.add(make_shot(12, minutes_ago=STALE_MIN))
    app.add(make_shot(13, minutes_ago=3))
    assert q.offer(11) and bot.state['q']['sid'] == 11
    bot.state['queue'] = [12, 13]  # 12 went stale while 11 was open
    q.skip()
    assert bot.state['q']['sid'] == 13 and bot.state['queue'] == []
    q.skip()

    # 5. a history wipe: ids restart below last_shot_id; follow the new newest, offer nothing, then offer the next
    app2 = FakeApp()
    bot2, q2, nt2 = make(tmp + '/b', app2)
    app2.add(make_shot(3))
    bot2.state['last_shot_id'] = 300
    sent = len(mock.sent())
    nt2.on_synced()
    assert bot2.state['last_shot_id'] == 3 and bot2.state['q'] is None and len(mock.sent()) == sent
    app2.add(make_shot(4))
    nt2.on_synced()
    assert bot2.state['q']['sid'] == 4

    # 3. double Save / double Yes: the result text stays, nothing is written twice, the toast goes by answerCallbackQuery
    app3 = FakeApp()
    bot3, q3, _ = make(tmp + '/c', app3)
    app3.add(make_shot(20))
    q3.offer(20)
    for d in ('q:r:4', 'q:t:balanced', 'q:c:0', 'q:g:same', 'q:d:same', 'q:n:none'):
        tap(bot3, d)
    mid = bot3.state['q']['mid']
    tap(bot3, 'q:s:machine')
    result = mock.texts()[-1]
    assert 'Saved' in result and len(app3.saves) == 1, result
    edits = len(mock.sent('editMessageText'))
    n = 2000
    bot3.handle_update(press(n, 'q:s:machine', message_id=mid))
    assert len(app3.saves) == 1 and mock.texts()[-1] == result and len(mock.sent('editMessageText')) == edits
    toast = mock.sent('answerCallbackQuery')[-1]
    assert toast['callback_query_id'] == f'cb{n}' and 'over' in toast['text']
    assert len([p for p in mock.sent('answerCallbackQuery') if p['callback_query_id'] == f'cb{n}']) == 1  # answered once

    ran = []
    bot3.actions['mode'] = lambda arg: ran.append(arg) or 'Brew mode - I will tell you'
    bot3.ask_confirm('mode', 'Brew', 'Switch?')
    yes = mock.sent()[-1]['reply_markup']['inline_keyboard'][0][0]['callback_data']
    bot3.handle_update(press(2100, yes, message_id=170))
    shown = mock.texts()[-1]
    bot3.handle_update(press(2101, yes, message_id=170))
    assert ran == ['Brew'] and mock.texts()[-1] == shown and 'expired' in mock.sent('answerCallbackQuery')[-1]['text']

# 1. a shot arriving through a sync that BrewEndSync did not start reaches on_synced once (the shared job's completion)
with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    bot, q, nt = make(tmp, app)
    app.add(make_shot(30, minutes_ago=100))
    nt.on_synced()  # the first start marks the newest
    srv = type('Srv', (), {})()
    srv.archive_dir, srv.shots_dir = Path(tmp) / 'a', Path(tmp) / 's'
    srv.archive_job_lock, srv.archive_job = threading.Lock(), {'state': 'idle'}
    srv.telegram, srv.telegram_notifier = bot, nt
    srv.sync_listeners = [lambda result: srv.telegram_notifier.on_synced(result) if getattr(srv, 'telegram', None) else None]
    real = history_sync.sync_history

    def fake_sync(host, archive_dir, **kw):
        app.add(make_shot(31))  # the Viewer's sync brought it
        return {'total_active': 1, 'created': 1, 'skipped': 0, 'errors': []}
    history_sync.sync_history = fake_sync
    try:
        ok, _ = history_sync.start_archive_job(srv, '127.0.0.1:9')
        assert ok
        for _ in range(100):
            if bot.state['q'] is not None:
                break
            threading.Event().wait(0.05)
        assert bot.state['q'] and bot.state['q']['sid'] == 31
        srv.archive_job = {'state': 'idle'}
        history_sync._run_archive_job(srv, '127.0.0.1:9', 0)  # a second sync
        sync = server.BrewEndSync(srv, None)  # BrewEndSync's own notify stays harmless
        sync.on_synced.append(nt.on_synced)
        sync._notify({'created': 1})
        # a listener that raises does not fail the sync
        srv.sync_listeners = [lambda r: 1 / 0]
        srv.archive_job = {'state': 'idle'}
        history_sync._run_archive_job(srv, '127.0.0.1:9', 0)
        assert srv.archive_job['state'] == 'done'
    finally:
        history_sync.sync_history = real
    assert len([t for t in mock.texts() if t.startswith('☕ Shot #31')]) == 1  # offered once

# 4. the test-message route: a token with a space never comes back
with tempfile.TemporaryDirectory() as tmp:
    srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    srv.data_dir = Path(tmp)
    bad = 'SECRET TOKEN:abc'
    srv.telegram = tb.Bot(ta.Api(bad), CHAT, FakeApp(), BotState(Path(tmp) / 's.json'), settings={'on': True})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    req = urllib.request.Request(f'http://127.0.0.1:{srv.server_address[1]}/api/telegram/test', data=b'{}',
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            status, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode()
    assert 'SECRET' not in text and 'abc' not in text, text
    assert json.loads(text).get('ok') is False
    srv.shutdown()
mock.close()
print('final fixes ok')
