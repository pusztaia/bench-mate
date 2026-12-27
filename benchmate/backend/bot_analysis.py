"""Analysis on Telegram: /explain (the AI explanation of a shot, on request only, the same kept answer as the
Viewer's), /digest (the last 7 days, worked out here, no AI) and /bag (the coffee library's stock)."""
from collections import Counter
from datetime import date, datetime, timedelta

import shot_epoch
import shot_notes

SENT_NOTE = "Sends this shot's summary (no address, no raw samples) to your AI service."
HINTS = {'sour': 'try a finer grind first', 'bitter': 'try a coarser grind first', 'thin': 'try a finer grind or a higher dose',
         'dry': 'try a coarser grind first', 'sweet': 'keep the recipe'}
LOW_G = 50


def _when(row):
    try:
        return datetime.fromisoformat(str(row.get('timestamp_iso_utc')).replace('Z', '+00:00')).astimezone().replace(tzinfo=None)
    except ValueError:
        return None


def _grams(value):
    try:
        return float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0


def _avg(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return sum(values) / len(values) if values else None


def digest_text(rows, now):
    week = [r for r in rows if (w := _when(r)) and now - timedelta(days=7) <= w <= now]
    before = [r for r in rows if (w := _when(r)) and now - timedelta(days=14) <= w < now - timedelta(days=7)]
    if not week:
        return '📊 Last 7 days — no shots.'
    rated = [r for r in week if r.get('rating')]
    lines = [f'📊 Last 7 days — {len(week)} shots' + (f' ({len(week) - len(rated)} not rated)' if len(rated) < len(week) else '')]
    avg_rating, avg_score, prev = _avg([r['rating'] for r in rated]), _avg([r.get('tech_score') for r in week]), _avg([r.get('tech_score') for r in before])
    parts = []
    if avg_rating is not None:
        parts.append(f'Avg ★{avg_rating:.1f}')
    if avg_score is not None:
        trend = '' if prev is None else f' (prev. week {prev:.0f} {"↑" if avg_score > prev else "↓" if avg_score < prev else "="})'
        parts.append(f'avg execution {avg_score:.0f}{trend}')
    if parts:
        lines.append(' · '.join(parts))
    if rated:
        best = max(rated, key=lambda r: (r['rating'], r.get('tech_score') or 0))
        n = best.get('notes') or {}
        bits = [f"#{shot_epoch.number(best['id'])} ★{best['rating']}", n.get('beanType'),
                f"{best['duration_s']:.0f} s" if isinstance(best.get('duration_s'), (int, float)) else None,
                f"1:{n['ratio']}" if n.get('ratio') else None]
        lines.append('Best: ' + ' · '.join(b for b in bits if b))
    used = Counter()
    for r in week:
        n = r.get('notes') or {}
        if n.get('beanType') and _grams(n.get('doseIn')):
            used[n['beanType']] += _grams(n['doseIn'])
    if used:
        lines.append(f'Coffee used: {sum(used.values()):g} g · ' + ', '.join(f'{name} {g:g} g' for name, g in used.most_common()))
    issues = Counter((r.get('notes') or {}).get('balanceTaste') for r in week)
    issues.pop('balanced', None)
    issues.pop(None, None)
    issues.pop('', None)
    if issues:
        issue, count = issues.most_common(1)[0]
        lines.append(f'Most common taste issue: {issue} ({count}×) → {HINTS.get(issue, "change one thing at a time")}')
    return '\n'.join(lines)


def bag_text(beans, now):
    lines = []
    for bean in beans:
        left = shot_notes._stock(bean)
        if left <= 0:
            continue
        open_bags = [b for b in bean.get('bags') or [] if b.get('status') == 'open'] or (bean.get('bags') or [])
        roast = (open_bags[0].get('roast_date') if open_bags else '') or bean.get('roast_date') or ''
        doses = [float(u['g']) for b in bean.get('bags') or [] for u in b.get('usage') or [] if u.get('shot') and u.get('g')][-5:]
        name = bean.get('name') or '?'
        if bean.get('roaster'):
            name += f" ({bean['roaster']})"
        bits = [f'{name} — {left:g} g' + (' ⚠ low' if left < LOW_G else '')]
        try:
            bits.append(f'roasted {(now.date() - date.fromisoformat(roast)).days} days ago')
        except ValueError:
            pass
        if doses:
            bits.append(f'about {int(left // (sum(doses) / len(doses)))} shots')
        lines.append(' · '.join(bits))
    return '🫘 Coffee in stock\n' + '\n'.join(lines) if lines else 'No coffee in stock in the library.'


def explain_text(record, stale):
    x = record.get('explanation') or {}
    lines = [f"💡 {x.get('headline', '')}", x.get('what_happened', ''), x.get('taste_link', '')]
    if x.get('options'):
        lines += ['What to try, by what you want:'] + [f"{chr(65 + i)}) If you want {o['goal']}: {o['advice']}" for i, o in enumerate(x['options'])]
    elif x.get('try_next'):
        lines += ['Try next:'] + [f'{i}. {t}' for i, t in enumerate(x['try_next'], 1)]
    if x.get('caveat'):
        lines.append(x['caveat'])
    lines.append(f"{record.get('model') or 'AI'}" + (f" · {x['confidence']} confidence" if x.get('confidence') else '') + ' · a suggestion, not a measurement')
    if stale:
        lines.append('Your rating, notes or the diagnosis changed since this was written.')
    return '\n'.join(line for line in lines if line)


def install(bot, app):
    def latest_id():
        rows = [r for r in app.shot_rows() if not r.get('deleted')]
        return rows[-1]['id'] if rows else None

    def explain(sid, force=False):
        if not app.ai_status().get('enabled'):
            return bot.send('AI is not set up in BenchMate (Settings → AI).')
        if sid is None or app.shot(sid) is None:
            return bot.send(f'Shot #{shot_epoch.number(sid)} is not here — /last shows the latest one.')
        if not bot.state['explain_note_shown']:
            bot.send(SENT_NOTE)
            bot.state['explain_note_shown'] = True
        try:
            out = app.explain(sid, force=force)
        except Exception as e:
            return bot.send(f"⚠️ No explanation: {e}")
        record = out.get('record')
        if record is None:
            return bot.send('No explanation came back.')
        if out.get('stale'):
            return bot.send(explain_text(record, True) + '\n— changed since', [[('Ask again', f'e:again:{sid}')]])
        return bot.send(explain_text(record, False), [[('Ask again', f'e:again:{sid}')]])

    def cmd_explain(args):
        if not args.strip():
            return explain(latest_id())
        try:
            asked = int(args.strip().lstrip('#'))
        except ValueError:
            return bot.send('Usage: /explain or /explain 258')
        sid = shot_epoch.local_of(app.shot_rows(), asked)
        if sid is None:
            return bot.send(f'Shot #{asked} is not here — /last shows the latest one.')
        return explain(sid)

    def on_explain(payload, _mid):
        again = payload.startswith('again:')
        try:
            sid = int(payload[6:] if again else payload)
        except ValueError:
            return None
        return explain(sid, force=again)

    bot.register('explain', cmd_explain, 'the AI explanation of the last shot (or e.g. /explain 258)')
    bot.register('digest', lambda _a: bot.send(digest_text(app.insights_rows(), bot.now())), 'your last 7 days in espresso')
    bot.register('bag', lambda _a: bot.send(bag_text(app.beans(), bot.now())), 'how much coffee is left')
    bot.on_callback('e', on_explain)
