"""Analysis on Telegram (bot_analysis.py): /explain on request only (kept answer reused, Ask again, not set up), the
7-day digest's figures, /bag's stock lines."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bot_analysis as ba
import telegram_api as ta
import telegram_bot as tb
from bot_state import BotState
from fake_app import FakeApp, make_shot
from mock_telegram import CHAT, TOKEN, MockTelegram, message, press

mock = MockTelegram()
os.environ['BENCHMATE_TELEGRAM_URL'] = mock.url
NOW = datetime(2026, 10, 17, 21, 0)

# --- digest figures
def row(sid, day, rating, score, bean, dose, balance='balanced', duration=28, ratio='2.0'):
    return {'id': sid, 'timestamp_iso_utc': f'2026-10-{day:02d}T08:00:00Z', 'rating': rating, 'tech_score': score,
            'duration_s': duration, 'notes': {'beanType': bean, 'doseIn': dose, 'balanceTaste': balance, 'ratio': ratio}}

rows = [row(240, 5, 3, 70, 'Brazil Cerrado', '18'),              # the week before: the comparison
        row(259, 12, 5, 90, 'Ethiopia Guji', '18', ratio='2.0'),
        row(260, 13, 3, 80, 'Ethiopia Guji', '18', 'sour'),
        row(261, 14, 0, 75, 'Brazil Cerrado', '18', 'sour'),
        row(262, 16, 4, None, 'Ethiopia Guji', '18', 'bitter')]
text = ba.digest_text(rows, NOW)
assert text.startswith('📊 Last 7 days — 4 shots (1 not rated)'), text
assert 'Avg ★4.0 · avg execution 82 (prev. week 70 ↑)' in text, text
assert 'Best: #259 ★5 · Ethiopia Guji · 28 s · 1:2.0' in text
assert 'Coffee used: 72 g · Ethiopia Guji 54 g, Brazil Cerrado 18 g' in text
assert 'Most common taste issue: sour (2×) → try a finer grind first' in text
assert ba.digest_text([], NOW) == '📊 Last 7 days — no shots.'

# --- bag lines
beans = [{'name': 'Ethiopia Guji', 'roaster': 'Roaster X', 'bags': [{'status': 'open', 'weight_g': 250, 'roast_date': '2026-10-01',
          'usage': [{'g': 18, 'shot': 1}, {'g': 18, 'shot': 2}]}]},
         {'name': 'Brazil Cerrado', 'roaster': '', 'bags': [{'status': 'open', 'weight_g': 40, 'usage': [], 'roast_date': ''}]},
         {'name': 'Gone', 'bags': [{'status': 'empty', 'weight_g': 250, 'usage': []}]}]
text = ba.bag_text(beans, NOW)
assert 'Ethiopia Guji (Roaster X) — 214 g · roasted 16 days ago · about 11 shots' in text, text
assert 'Brazil Cerrado — 40 g ⚠ low' in text and 'Gone' not in text

# --- /explain: on request only, kept answer reused, ask again, not set up
EXPL = {'headline': 'A fast, slightly sour shot.', 'what_happened': 'Peaked at 9 bar.', 'taste_link': 'Fast flow fits sour.',
        'try_next': ['Grind 1 step finer', 'Keep 93 °C'], 'confidence': 'HIGH', 'caveat': ''}
import bot_analysis  # noqa: E402
_by_goal = bot_analysis.explain_text({'explanation': {'headline': 'h', 'options': [{'goal': 'more body', 'advice': 'Raise the dose by 1 g'}, {'goal': 'more flavour', 'advice': 'Grind coarser'}], 'try_next': []}}, False)
assert 'A) If you want more body: Raise the dose by 1 g' in _by_goal and 'B) If you want more flavour: Grind coarser' in _by_goal and 'Try next' not in _by_goal, _by_goal
with tempfile.TemporaryDirectory() as tmp:
    app = FakeApp()
    app.add(make_shot(262))
    bot = tb.Bot(ta.Api(TOKEN), CHAT, app, BotState(Path(tmp) / 's.json'), settings={'on': True})
    ba.install(bot, app)
    assert app.explains == []  # nothing asked by itself
    app.kept = {'record': {'model': 'gemini-test', 'explanation': EXPL}, 'stale': False, 'asked': True}
    bot.handle_update(message(1, '/explain'))
    texts = mock.texts()
    assert ba.SENT_NOTE in texts[-2] and app.explains == [(262, False)]
    assert texts[-1].startswith('💡 A fast, slightly sour shot.') and '1. Grind 1 step finer' in texts[-1] and 'gemini-test · HIGH confidence' in texts[-1]
    bot.handle_update(message(2, '/explain 262'))
    assert ba.SENT_NOTE not in mock.texts()[-2]  # said once
    app.kept = {'record': {'model': 'gemini-test', 'explanation': EXPL}, 'stale': True, 'asked': False}
    bot.handle_update(press(3, 'e:262'))
    assert 'changed since' in mock.texts()[-1]
    calls = [p for m, p, _ in mock.calls if m in ('sendMessage', 'editMessageText')]
    assert calls[-1]['reply_markup']['inline_keyboard'][0][0]['callback_data'] == 'e:again:262'
    bot.handle_update(press(4, 'e:again:262'))
    assert app.explains[-1] == (262, True)
    app.ai = {'enabled': False}
    bot.handle_update(message(5, '/explain'))
    assert mock.texts()[-1] == 'AI is not set up in BenchMate (Settings → AI).' and len(app.explains) == 4
    app.ai = {'enabled': True, 'model': 'gemini-test'}
    bot.handle_update(message(6, '/explain 999'))
    assert 'Shot #999 is not here' in mock.texts()[-1]
    # /digest and /bag through the bot
    app.rows = rows
    bot.handle_update(message(7, '/digest'))
    assert mock.texts()[-1].startswith('📊 Last 7 days')
    bot.handle_update(message(8, '/bag'))
    assert 'Ethiopia Guji' in mock.texts()[-1]
mock.close()
print('analysis ok')
