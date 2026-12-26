"""Notifications (bot_notify.py): new shots -> the questionnaire (never the old ones at the first start), ready
after a Wake (or given up after 30 min), offline after 1 min and back, backflush due once a day after 08:00,
new firmware once per version, the weekly digest, each switchable."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_notify as bn
import bot_questionnaire as bq
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from shot_list import shot_list_rows
from mock_telegram import CHAT, TOKEN, MockTelegram

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
clock = {'t': 3_000_000.0}
now = {'now': datetime(2026, 10, 17, 9, 0)}  # a Saturday

with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    for sid in range(100, 140):
        app.add(make_shot(sid, minutes_ago=600))  # old, unrated shots before the bot was switched on
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 's.json'), settings={'on': True},
                 clock=lambda: clock['t'], now=lambda: now['now'])
    q = bq.Questionnaire(bot, app)
    nt = bn.Notifier(bot, app, q)

    # first start: the newest shot becomes the mark, nothing is asked
    nt.on_synced()
    assert bot.state['last_shot_id'] == 139 and mock.sent() == []
    app.add(make_shot(140))
    nt.on_synced({'created': 1})
    assert bot.state['q']['sid'] == 140 and bot.state['last_shot_id'] == 140
    nt.on_synced({'created': 0})
    assert len([t for t in mock.texts() if t.startswith('☕ Shot #140')]) == 1  # once per shot
    bot.settings['notify']['shot'] = False
    app.add(make_shot(141))
    nt.on_synced()
    assert bot.state['last_shot_id'] == 141 and bot.state['queue'] == []
    bot.settings['notify']['shot'] = True

    # a shot whose file cannot be read yet is not marked as dealt with: the next sync offers it (the later ones wait behind it)
    app.add(make_shot(142))
    app.add(make_shot(143, notes={'rating': 4}))
    readable = app.shot
    app.shot = lambda sid: None if sid == 142 else readable(sid)
    nt.on_synced()
    assert bot.state['last_shot_id'] == 141 and 142 not in bot.state['queue']
    app.shot = readable
    nt.on_synced()
    # 140 is open and nobody answered it: the newer 142 is asked now, 140 waits at the end of the queue; the rated 143 is ruled out for good
    assert bot.state['last_shot_id'] == 143 and bot.state['q']['sid'] == 142 and bot.state['queue'] == [140]
    nt.on_synced()
    assert bot.state['q']['sid'] == 142 and bot.state['queue'] == [140]
    # a questionnaire already answered in part is not pushed aside: the next shot waits behind it
    bot.state['q'] = {**bot.state['q'], 'answers': {'rating': 4}}
    app.add(make_shot(144))
    nt.on_synced()
    assert bot.state['q']['sid'] == 142 and bot.state['queue'] == [140, 144] and bot.state['last_shot_id'] == 144
    # the open one is finished: the queue runs in order (140 first, 144 after it)
    q._done()
    assert bot.state['q']['sid'] == 140 and bot.state['queue'] == [144]

    # ready after a Wake from the bot
    nt.expect_ready()
    nt.tick()
    assert not any('Ready' in t for t in mock.texts())
    app.heat = {'stable': True, 'last': {'state': 'settled', 'target_c': 93.0, 'total_s': 400}}
    nt.tick()
    assert mock.texts()[-1] == '🔥 Ready — 93.0 °C, stable (6 min 40 s)' and bot.state['wake_requested'] is None
    nt.tick()
    assert len([t for t in mock.texts() if t.startswith('🔥 Ready')]) == 1
    app.heat = {'stable': False, 'last': None}
    nt.expect_ready()
    clock['t'] += bn.READY_GIVE_UP_S + 1
    nt.tick()
    assert 'not stable after 30 min' in mock.texts()[-1]

    # offline after 1 min, back once
    assert bn.OFFLINE_S == 60, 'the owner wants to hear it after a minute'
    app.up = False
    nt.tick()
    clock['t'] += bn.OFFLINE_S - 10
    nt.tick()
    assert not any('not reachable' in t for t in mock.texts())
    clock['t'] += 20
    nt.tick()
    nt.tick()
    assert len([t for t in mock.texts() if 'GaggiMate not reachable since' in t]) == 1
    app.up = True
    nt.tick()
    assert mock.texts()[-1] == '🟢 GaggiMate is back online.'

    # the link tells the notifier the moment it is up: the message goes out at once, without a tick, and only once
    sent_before = len(mock.texts())
    nt.link_came_up()
    assert len(mock.texts()) == sent_before, 'no "back online" without an offline message before it'
    app.up = False
    clock['t'] += 10
    nt.tick()
    clock['t'] += bn.OFFLINE_S + 1
    nt.tick()
    assert 'not reachable since' in mock.texts()[-1]
    app.up = True
    nt.link_came_up()
    assert mock.texts()[-1] == '🟢 GaggiMate is back online.'
    n = len(mock.texts())
    nt.link_came_up()
    nt.tick()
    assert len(mock.texts()) == n, 'once'
    bot.settings['notify']['offline'] = False
    app.up = False
    clock['t'] += 10
    nt.tick()
    clock['t'] += bn.OFFLINE_S + 1
    nt.tick()
    app.up = True
    nt.link_came_up()
    assert len(mock.texts()) == n, 'switched off: nothing is sent'
    bot.settings['notify']['offline'] = True
    nt.tick()
    # a stopped bot is not written to by a late link event
    bot.stopping.set()
    app.up = False
    clock['t'] += 10
    nt.tick()
    clock['t'] += bn.OFFLINE_S + 1
    nt.tick()
    app.up = True
    n = len(mock.texts())
    nt.link_came_up()
    assert len(mock.texts()) == n
    bot.stopping.clear()
    nt.tick()

    # backflush due: once a day, after 08:00
    app.clean = {'backflush': {'due': True, 'shots_since': 42}}
    now['now'] = datetime(2026, 10, 17, 7, 30)
    nt.tick()
    assert not any('Backflush due' in t for t in mock.texts())
    now['now'] = datetime(2026, 10, 17, 8, 5)
    nt.tick()
    nt.tick()
    assert [t for t in mock.texts() if 'Backflush due' in t] == ['🧽 Backflush due — 42 shots since the last one.']
    assert bot.state['marks']['bf_sent'] == '2026-10-17'

    # new firmware: once per version
    app.ota_info = {'latestVersion': '1.9.1', 'displayVersion': '1.9.0', 'displayUpdateAvailable': True, 'controllerUpdateAvailable': False}
    now['now'] = datetime(2026, 10, 18, 8, 10)
    nt.tick()
    nt.tick()
    assert [t for t in mock.texts() if 'firmware' in t] == ['⬆️ New GaggiMate firmware: 1.9.1 (you have 1.9.0).\nUpdate it on Diagnose → Update and backup: http://tools.test/diagnose.html#update']

    # weekly digest: off by default; on -> Sunday 20:00, once a week
    now['now'] = datetime(2026, 10, 18, 20, 5)
    nt.tick()
    assert not any(t.startswith('📊') for t in mock.texts())
    bot.settings['notify']['digest'] = True
    bot.settings['quiet'] = {'from': '22:00', 'to': '07:00'}
    nt.tick()
    nt.tick()
    assert len([t for t in mock.texts() if t.startswith('📊')]) == 1

    # a backflush that becomes due later the same day (after a not-due check) is still sent, once
    app.clean = {'backflush': {'due': False, 'shots_since': 5}}
    now['now'] = datetime(2026, 10, 19, 8, 30)
    nt.tick()
    assert not any('shots since the last one' in t and '5 shots' in t for t in mock.texts())
    app.clean = {'backflush': {'due': True, 'shots_since': 45}}
    nt.tick()  # same hour: not checked again
    assert not any('45 shots' in t for t in mock.texts())
    now['now'] = datetime(2026, 10, 19, 9, 10)
    nt.tick()
    nt.tick()
    now['now'] = datetime(2026, 10, 19, 10, 10)
    nt.tick()
    assert [t for t in mock.texts() if '45 shots' in t] == ['🧽 Backflush due — 45 shots since the last one.']
    assert bot.state['marks']['bf_sent'] == '2026-10-19'
    # Ready also after the machine woke by itself (its own schedule, its button): Standby -> Brew seen on the link, not only after /wake
    bot.state['wake_requested'] = None
    ready_before = len([t for t in mock.texts() if t.startswith('🔥 Ready')])
    app.heat = {'stable': False, 'last': None}
    app.live_status = {'connected': True, 'status': {'m': 0}}
    nt.tick()
    assert bot.state['wake_requested'] is None, 'standby: nothing awaited'
    app.live_status = {'connected': True, 'status': {'m': 1}}
    nt.tick()
    assert bot.state['wake_requested'] is not None, 'Standby -> Brew: Ready is awaited'
    app.heat = {'stable': True, 'last': {'state': 'settled', 'target_c': 93.0, 'total_s': 300}}
    nt.tick()
    nt.tick()
    assert len([t for t in mock.texts() if t.startswith('🔥 Ready')]) == ready_before + 1, 'Ready once after the wake'
    nt2 = bn.Notifier(bot, app, q)  # a restart while in Brew: no earlier mode known, nothing awaited
    bot.tickers.remove(nt2.tick)
    nt2.tick()
    assert bot.state['wake_requested'] is None
    app.live_status = {'connected': True, 'status': {'m': 1}}
    app.up = False  # no fresh status: the mode is not known
    nt.tick()
    app.up = True

    # machine warnings: the water tank and the scale battery, after 30 s, once while they last; ignored levels and the rest never
    def warns(*items):
        app.live_status = {'connected': True, 'status': {'m': 1, 'warn': [{'k': k, 'l': l, 'a': a} for k, l, a in items]}}
    warned = lambda: [t for t in mock.texts() if t.startswith(('💧', '🪫'))]
    warns(('water', 1, True), ('scaleBattery', 0, True), ('temperature', 2, True), ('scaleConnected', 1, True), ('flush', 1, True))
    nt.tick()
    assert warned() == [], 'not before 30 s'
    clock['t'] += 31
    nt.tick()
    nt.tick()
    assert warned() == ['💧 Water tank low — refill it.'], warned()
    warns(('water', 1, False), ('scaleBattery', 2, True))
    nt.tick()
    clock['t'] += 31
    nt.tick()
    assert warned()[-1] == '🪫 Scale battery low — charge it.', warned()
    warns(('water', 2, True), ('scaleBattery', 2, True))
    nt.tick()
    clock['t'] += 31
    nt.tick()
    assert warned().count('💧 Water tank low — refill it.') == 2 and warned().count('🪫 Scale battery low — charge it.') == 1, 'again after it cleared, not while it lasts'
    bot.settings['notify']['warn'] = False
    warns(('water', 1, False))
    nt.tick()
    warns(('water', 1, True))
    nt.tick()
    clock['t'] += 31
    nt.tick()
    assert warned().count('💧 Water tank low — refill it.') == 2, 'switched off'
    bot.settings['notify']['warn'] = True

    # back to Standby (or Steam) before Ready: the wait ends without a word, no "not stable after 30 min"
    ready_n = lambda: len([t for t in mock.texts() if t.startswith('🔥 Ready')])
    gave_up = lambda: len([t for t in mock.texts() if 'not stable' in t])
    bot.state['wake_requested'] = None
    app.heat = {'stable': False, 'last': None}
    for m in (0, 1):
        app.live_status = {'connected': True, 'status': {'m': m}}
        nt.tick()
    assert bot.state['wake_requested'] is not None
    before = gave_up()
    app.live_status = {'connected': True, 'status': {'m': 0}}
    nt.tick()
    assert bot.state['wake_requested'] is None, 'back to Standby: nothing awaited any more'
    clock['t'] += 3600
    nt.tick()
    assert gave_up() == before
    # after /wake the mode may still read Standby for a moment: that does not end the wait
    nt.expect_ready()
    nt.tick()
    assert bot.state['wake_requested'] is not None, '/wake: Standby still on the link'
    bot.state['wake_requested'] = None

    # an automatic wake-up in quiet hours: its Ready is dropped (not held for the morning); after your own /wake it still goes
    now['now'] = datetime(2026, 10, 20, 6, 0)
    n = ready_n()
    for m in (0, 1):
        app.live_status = {'connected': True, 'status': {'m': m}}
        nt.tick()
    app.heat = {'stable': True, 'last': {'state': 'settled', 'target_c': 93.0, 'total_s': 300}}
    nt.tick()
    assert ready_n() == n and bot.state['wake_requested'] is None and not any(o.get('kind') == 'ready' for o in bot.state['outbox']), 'nothing at 06:00'
    nt.expect_ready()
    nt.tick()
    assert ready_n() == n + 1, 'your /wake: Ready in quiet hours too'
    # ...and its "not stable after 30 min" is dropped in quiet hours as well
    app.heat = {'stable': False, 'last': None}
    for m in (0, 1):
        app.live_status = {'connected': True, 'status': {'m': m}}
        nt.tick()
    assert bot.state['wake_requested'] is not None and bot.state['wake_auto']
    before = gave_up()
    clock['t'] += bn.READY_GIVE_UP_S + 1
    nt.tick()
    assert gave_up() == before and bot.state['wake_requested'] is None, 'no give-up ping at night'
mock.close()
# after a reset of the machine the numbers start again: the newest shot is the latest start time, not the highest number
with tempfile.TemporaryDirectory() as tmp:
    shots, notes = Path(tmp) / 'shots', Path(tmp) / 'notes'
    shots.mkdir(), notes.mkdir()
    for sid, ts in ((373, '2026-11-01T07:00:00Z'), (374, '2026-11-02T07:00:00Z'), (8, '2026-12-05T07:00:00Z'), (7, '2026-12-04T07:00:00Z')):
        (shots / f'shot-{sid:06d}.json').write_text(json.dumps({'shot': {'id': sid, 'timestamp_iso_utc': ts}}), encoding='utf-8')
    assert [r['id'] for r in shot_list_rows(shots, notes)] == [373, 374, 7, 8]

    mock = MockTelegram()  # its own: the blocks above leave theirs down
    os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
    app = FakeApp()
    app.add(make_shot(374, minutes_ago=3000))
    state = BotState(Path(tmp) / 's.json')
    state['last_shot_id'] = 374   # the mark as 1.5.86 left it (no time)
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, state, settings={'on': True}, clock=lambda: clock['t'])
    q = bq.Questionnaire(bot, app)
    nt = bn.Notifier(bot, app, q)
    app.add(make_shot(7, minutes_ago=2000))
    app.add(make_shot(8, minutes_ago=2))
    nt.on_synced()
    assert bot.state['q']['sid'] == 8 and bot.state['last_shot_id'] == 8 and bot.state['queue'] == []   # 7 is stale
    q.cmd_last('')
    assert mock.texts()[-1].startswith('☕ Shot #8'), mock.texts()[-1]
    q._done()
    del app.shots[8]   # the marked shot deleted: the mark's time still holds
    app.add(make_shot(9, minutes_ago=1))
    nt.on_synced()
    assert bot.state['q']['sid'] == 9 and bot.state['last_shot_id'] == 9


print('notify ok')
