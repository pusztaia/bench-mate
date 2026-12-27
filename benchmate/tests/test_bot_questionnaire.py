"""The post-shot questionnaire (bot_questionnaire.py) with a fake app and the mock Telegram: skipped shots, the
steps and their buttons, typed values checked, both saves, the stock line, queue, /skip, /fix, /last, expiry, a
restart in the middle, and a rating saved in the Viewer meanwhile."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_questionnaire as bq
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from mock_telegram import CHAT, TOKEN, MockTelegram, message, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
clock = {'t': 2_000_000.0}


def make(tmp, app):
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 'state.json'), settings={'on': True}, clock=lambda: clock['t'])
    return bot, bq.Questionnaire(bot, app)


def last():
    return mock.texts()[-1]


def buttons():
    calls = [p for m, p, _ in mock.calls if m in ('sendMessage', 'editMessageText')]
    return [b['callback_data'] for row in calls[-1].get('reply_markup', {}).get('inline_keyboard', []) for b in row]


def tap(bot, data, n=[100]):
    n[0] += 1
    bot.handle_update(press(n[0], data, message_id=bot.state['q']['mid'] if bot.state['q'] else 101))


def say(bot, text, n=[500]):
    n[0] += 1
    bot.handle_update(message(n[0], text))


with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    app.add(make_shot(250, minutes_ago=60, notes={'rating': 4, 'bean_id': 'guji', 'beanType': 'Ethiopia Guji', 'grindSetting': '12', 'doseIn': '18'}))
    bot, q = make(tmp, app)

    # skipped: utility run, too short, already rated, unknown
    assert not q.offer(app.add(make_shot(251, utility=True))['shot']['id'])
    assert not q.offer(app.add(make_shot(252, duration=6))['shot']['id'])
    assert not q.offer(250)
    assert not q.offer(999)
    assert mock.sent() == []

    # a new shot: summary, diagnosis line, link, the rating buttons
    app.add(make_shot(262))
    assert q.offer(262)
    text = last()
    assert text.startswith('☕ Shot #262 · ') and 'Classic 9 bar' in text
    assert '28.4 s · 18 g → 36.6 g (1:2.03) · peak 9.1 bar · 93.0 °C' in text, text
    assert 'Execution 84 · Next: Grind 1 step finer' in text and 'http://tools.test/shot-viewer.html?shot=262' in text
    assert buttons() == ['q:r:1', 'q:r:2', 'q:r:3', 'q:r:4', 'q:r:5', 'q:r:skip', 'q:r:test']

    # a second shot while nobody has answered the first: the newer one is asked now, the open one waits at the end of the queue
    app.add(make_shot(263))
    assert q.offer(263) and bot.state['queue'] == [262] and bot.state['q']['sid'] == 263
    assert last().startswith('☕ Shot #263 · ')
    # (the same the other way round gives the state the rest of this test goes on from: 262 open, 263 waiting)
    assert q.offer(262) and bot.state['queue'] == [263] and bot.state['q']['sid'] == 262

    tap(bot, 'q:r:4')
    assert 'Taste?' in last() and 'q:t:sour' in buttons() and 'q:t:none' in buttons()
    tap(bot, 'q:t:sour')
    assert 'Coffee?' in last() and buttons()[:2] == ['q:c:0', 'q:c:1'] and 'q:c:other' in buttons()
    tap(bot, 'q:c:0')
    assert 'Grind?' in last() and buttons() == ['q:g:same', 'q:g:-1', 'q:g:+1', 'q:g:type']
    tap(bot, 'q:g:-1')
    assert 'Dose in?' in last() and buttons() == ['q:d:same', 'q:d:type']
    # typed values are checked: refused with the reason, then accepted
    tap(bot, 'q:d:type')
    say(bot, 'lots')
    assert 'must be a number of grams' in last() and bot.state['q']['step'] == 'dose'
    say(bot, '250')
    assert 'between 0 and 200' in last()
    say(bot, '18,5')
    assert 'Notes?' in last() and bot.state['q']['answers']['doseIn'] == '18.5'
    tap(bot, 'q:n:type')
    say(bot, 'chocolate, a bit thin')
    text = last()
    assert text.startswith('Shot #262 — ★4 · sour · Ethiopia Guji (Roaster X) · grind 11 · 18.5 g → 36.6 g'), text
    assert 'Notes: chocolate, a bit thin' in text and 'Stock: 18.5 g from Ethiopia Guji → 213.5 g left' in text
    assert buttons() == ['q:s:machine', 'q:s:tools', 'q:s:fav', 'q:s:back', 'q:s:cancel']
    # the Favourite button: a press marks the shot at once (nothing is written to the machine), a second press unmarks, the label follows, the step stays
    saves_before, modes_before = len(app.saves), len(app.modes)
    labels = lambda: [b['text'] for row in [p for m, p, _ in mock.calls if m in ('sendMessage', 'editMessageText')][-1]['reply_markup']['inline_keyboard'] for b in row]
    assert '♥ Favourite' in labels() and '♥ Favourite ✓' not in labels()
    tap(bot, 'q:s:fav')
    assert app.favorites == {262} and '♥ Favourite ✓' in labels() and bot.state['q']['step'] == 'summary' and bot.state['q']['favorite'] is True
    assert (len(app.saves), len(app.modes)) == (saves_before, modes_before), 'no save, nothing for the machine'
    tap(bot, 'q:s:fav')
    assert app.favorites == set() and '♥ Favourite ✓' not in labels() and bot.state['q']['favorite'] is False
    tap(bot, 'q:s:fav')
    assert app.favorites == {262}
    # a restart reads the same state
    bot2, q2 = make(tmp, app)
    assert bot2.state['q']['favorite'] is True
    tap(bot, 'q:s:back')
    assert 'Notes?' in last()
    tap(bot, 'q:n:type')
    say(bot, 'chocolate, a bit thin')

    # Save & write to GaggiMate: the form as the Viewer sends it, written to the machine
    tap(bot, 'q:s:machine')
    sid, notes, write = app.saves[-1]
    assert (sid, write) == (262, True)
    assert app.favorites == {262}, 'saving keeps the favourite'
    assert notes['rating'] == 4 and notes['balanceTaste'] == 'sour' and notes['bean_id'] == 'guji'
    assert notes['grindSetting'] == '11' and notes['doseIn'] == '18.5' and notes['doseOut'] == '36.6' and notes['notes'] == 'chocolate, a bit thin'
    assert any('Saved · written to GaggiMate' in t for t in mock.texts()[-3:])
    # a poor shot (sour): the next step and the Explain button
    assert any('Next: Grind 1 step finer' in t for t in mock.texts()[-2:])
    nexts = [p for m, p in mock.delivered if p['text'].startswith('Next:')]  # R2: not the last call (the queued shot may follow)
    assert 'e:262' in [b['callback_data'] for row in nexts[-1]['reply_markup']['inline_keyboard'] for b in row]
    # the queued shot comes next
    assert bot.state['q']['sid'] == 263 and bot.state['queue'] == [] and last().startswith('☕ Shot #263')

    # /skip drops it; nothing queued: no questionnaire
    say(bot, '/skip')
    assert bot.state['q'] is None and 'Skipped shot #263' in last()

    # /fix 262: its current values are the Same buttons; Save in BenchMate only
    say(bot, '/fix 262')
    assert bot.state['q']['sid'] == 262 and bot.state['q']['fix']
    tap(bot, 'q:r:5')
    tap(bot, 'q:t:balanced')
    tap(bot, 'q:c:0')
    assert 'Same: 11' in str(mock.calls[-1][1])
    tap(bot, 'q:g:same')
    tap(bot, 'q:d:same')
    tap(bot, 'q:n:none')
    tap(bot, 'q:s:tools')
    assert app.saves[-1][2] is False and app.saves[-1][1]['rating'] == 5 and app.saves[-1][1]['grindSetting'] == '11'
    assert 'Saved in BenchMate' in last() and 'GaggiMate' not in last().split('Saved in BenchMate')[1][:20]

    # no measured weight: dose out is asked
    app.add(make_shot(264, weight=None))
    q.offer(264)
    for data in ('q:r:3', 'q:t:balanced', 'q:c:1', 'q:g:same', 'q:d:same'):
        tap(bot, data)
    assert 'Dose out?' in last()
    tap(bot, 'q:o:type')
    say(bot, '40')
    tap(bot, 'q:n:none')
    assert '18.5 g → 40 g' in last()
    # a rating saved in the Viewer meanwhile: asked before overwriting
    app.local[264] = {'rating': 2, 'saved_at': '2026-10-17T09:45:00+00:00'}
    tap(bot, 'q:s:tools')
    assert 'Rated in BenchMate at' in last() and buttons() == ['q:x:over', 'q:x:keep']
    tap(bot, 'q:x:keep')
    assert app.saves[-1][0] != 264 and "Kept the rating saved in BenchMate" in last()

    # Other coffee: typed name searched in the library, else a free name
    app.add(make_shot(265))
    q.offer(265)
    tap(bot, 'q:r:4')
    tap(bot, 'q:t:balanced')
    tap(bot, 'q:c:other')
    say(bot, 'cerr')
    assert bot.state['q']['answers']['bean_id'] == 'cerrado'
    # a press on an old questionnaire's message is refused
    before = last()
    bot.handle_update(press(900, 'q:g:same', message_id=1))
    assert last() == before and 'This questionnaire is over' in mock.sent('answerCallbackQuery')[-1]['text']  # a toast, no edit

    # a restart in the middle continues (state file), and expiry after 6 h drops it silently
    bot2, q2 = make(tmp, app)
    assert bot2.state['q']['sid'] == 265 and bot2.state['q']['step'] == 'grind'
    sent_before = len(mock.texts())
    clock['t'] += bq.EXPIRE_S + 1
    q2.tick()
    assert bot2.state['q'] is None and len(mock.texts()) == sent_before

    # /last: the latest shot and whether it is rated
    say(bot2, '/last')
    assert last().startswith('☕ Shot #265') and 'Not rated yet' in last() and 'q:start:265' in buttons()

    # low stock line
    app.coffee_list[1]['left_g'] = 55.0
    app.add(make_shot(266))
    q2.offer(266)
    for data in ('q:r:4', 'q:t:balanced', 'q:c:1', 'q:g:same', 'q:d:same', 'q:n:none', 'q:s:tools'):
        tap(bot2, data)
    assert any('⚠ Brazil Cerrado: 36.5 g left' in t for t in mock.texts()[-3:])
    # review focus: an open questionnaire and its queue survive a restart; refused typed text asks again
    app.add(make_shot(267))
    app.add(make_shot(268))
    q2.offer(267)
    with q2.state.lock:
        q2.state['queue'] = [268]    # a shot that ended meanwhile waits (a new shot only goes first when nothing of the open question was answered)
    bot3, q3 = make(tmp, app)
    assert bot3.state['q']['sid'] == 267 and bot3.state['queue'] == [268]
    for data in ('q:r:4', 'q:t:balanced', 'q:c:0', 'q:g:same', 'q:d:type'):
        tap(bot3, data)
    for typed in ('18,5g', '0', 'abc', '250'):
        say(bot3, typed)
        assert 'type it again' in last() and bot3.state['q']['step'] == 'dose' and 'doseIn' not in bot3.state['q']['answers'], typed
    say(bot3, '/skip')
    assert bot3.state['q']['sid'] == 268 and bot3.state['queue'] == []
    # a queued shot rated in the Viewer meanwhile is not asked about
    app.add(make_shot(269))
    with q3.state.lock:
        q3.state['queue'] = [269]    # waiting behind the open one
    app.shots[269]['notes']['rating'] = 3
    say(bot3, '/skip')
    assert bot3.state['q'] is None
    # a shot ending while one questionnaire hands over to the next (its Telegram send held): nothing is lost, one is open
    import threading
    for n in (270, 271, 272):
        app.add(make_shot(n))
    q3.offer(270)
    with q3.state.lock:
        q3.state['queue'] = [271]
    entered, release = threading.Event(), threading.Event()
    real_send = bot3.api.send_message

    def held_send(chat, text, buttons=None):
        if text.startswith('☕ Shot #271'):
            entered.set()
            assert release.wait(5)
        return real_send(chat, text, buttons)

    bot3.api.send_message = held_send
    skipper = threading.Thread(target=say, args=(bot3, '/skip'))
    skipper.start()
    assert entered.wait(5)
    offerer = threading.Thread(target=q3.offer, args=(272,))
    offerer.start()
    offerer.join(0.3)
    assert offerer.is_alive()  # waits for the hand-over instead of starting its own questionnaire
    release.set()
    skipper.join(5)
    offerer.join(5)
    bot3.api.send_message = real_send
    assert bot3.state['q']['sid'] == 272 and bot3.state['queue'] == [271]   # 271 was still unanswered: the newer 272 is asked, 271 waits
    say(bot3, '/skip')
    assert bot3.state['q']['sid'] == 271 and bot3.state['queue'] == []
    say(bot3, '/skip')
    assert bot3.state['q'] is None
    # the Favourite button when the app cannot mark the shot (its file is gone): it says so, changes nothing and the questionnaire stays open
    app.add(make_shot(290))
    assert q3.offer(290)
    for data in ('q:r:4', 'q:t:balanced', 'q:c:1', 'q:g:same', 'q:d:same', 'q:n:none'):
        tap(bot3, data)
    del app.shots[290]
    tap(bot3, 'q:s:fav')
    assert 'Not marked' in last() and 290 not in app.favorites and bot3.state['q']['step'] == 'summary' and not bot3.state['q'].get('favorite')
    say(bot3, '/skip')
    # 🧪 Test shot on the first question: marks it a test (BenchMate only), says so, nothing is saved, the next shot is asked
    app.add(make_shot(291))
    app.add(make_shot(292))
    assert q3.offer(291) and q3.offer(292)
    asked = bot3.state['q']['sid']
    waiting = 291 if asked == 292 else 292
    tap(bot3, 'q:r:test')
    assert asked in app.tests and app.local.get(asked) is None, (app.tests, app.local.get(asked))
    assert any(f'Shot #{asked}: marked as a test' in t for t in mock.texts()[-3:]), mock.texts()[-3:]
    assert bot3.state['q'] and bot3.state['q']['sid'] == waiting
    say(bot3, '/skip')
    # a shot already marked as a test is not offered
    app.add(make_shot(293))
    app.tests.add(293)
    assert q3.offer_why(293) == (False, 'marked as a test')
mock.close()
print('questionnaire ok')
