"""Developer script (not a test: run_all.py skips it): Inventory -> Gear in a real browser at the eight phone / iPad sizes and a laptop, light and dark, with invented gear in a temporary copy
of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched) and sample shots put in as the script's answer to /api/insights.

    python tests/check_gear_page.py [OUT_DIR] [--light | --dark]   # pictures to OUT_DIR when given; one theme only (two runs side by side are faster); exit code 1 on a failure

Checks: a part shows what the shots say about it, a dose over a basket's range is said, Use this / Add / Edit / Delete / Import work, 44 px targets, no horizontal overflow, no console
error; then, once, an empty app, one bare item of each kind, two grinders, and shots that cannot be loaded."""
import json
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
THEMES = [t for t in ('light', 'dark') if f'--{t}' in sys.argv] or ['light', 'dark']
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items()}, 'laptop': (1440, 900)}
failures = []
check = lambda cond, what: None if cond else failures.append(what)
NOW = datetime.now().astimezone().replace(hour=9, minute=0, second=0, microsecond=0)
GEAR = [{'kind': 'grinder', 'name': 'Sample grinder', 'type': 'flat', 'burr_mm': 64, 'grind_scale': '0-90', 'ai_notes': 'Low fines.\nSecond line.'},
        {'kind': 'basket', 'name': 'Sample basket 18', 'type': 'precision', 'diameter_mm': 58.5, 'dose_min_g': 16, 'dose_max_g': 20},
        {'kind': 'basket', 'name': 'Sample <b>basket</b> with a long name', 'dose_min_g': 14, 'dose_max_g': 17},
        {'kind': 'screen', 'name': 'Sample screen', 'diameter_mm': 58.5, 'thickness_mm': 0.2},
        {'kind': 'scale', 'name': 'Sample scale', 'connection': 'bluetooth', 'resolution_g': 0.1}]
ROWS = [{'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'score_key': 'k', 'scored': True, 'tech_score': 88 + i % 12, 'timestamp_iso_utc': (NOW - timedelta(days=39 - i)).isoformat(), 'duration_s': 28,
         'final_weight_g': 46 if i == 7 else 36 + i % 3 * .2, 'target_g': 36 if i > 4 else None, 'profile_name': 'P', 'rating': 4 + i % 2, 'deleted': False,
         'notes': {} if i < 3 else {'beanType': f'Coffee {i // 14}', 'doseIn': str(18 + i % 2), 'grindSetting': str(10 + i % 4), 'grindRpm': '1200' if i % 3 else '900', 'basket': GEAR[1 + i % 2]['name'], 'puckScreen': 'Sample screen'}} for i in range(40)]
MEASURE = """() => { const vw = document.documentElement.clientWidth, out = []; if (document.documentElement.scrollWidth > vw) out.push('overflow ' + document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('#main button')) { const r = e.getBoundingClientRect(); if (r.width && (r.height < 43.5 || r.left < 0 || r.right > vw + .5)) out.push('button ' + e.textContent.trim().slice(0, 20) + ' ' + Math.round(r.height)); }
  for (const e of document.querySelectorAll('.ge-part, .ge-item, .ge-cols .ge-nums>span')) if (e.scrollWidth > e.clientWidth + 1) out.push('cut ' + e.textContent.trim().slice(0, 20)); return out; }"""

with c.Rig() as rig, sync_playwright() as p:
    base = f'http://127.0.0.1:{rig.port}'

    def call(path, body=None, method=None):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers={'Content-Type': 'application/json'}, method=method or ('POST' if body is not None else 'GET'))
        return json.loads(urllib.request.urlopen(req, timeout=10).read() or b'{}')

    def reset(items):
        for it in call('/api/equipment')['items']:
            call(f"/api/equipment/items/{it['id']}", method='DELETE')
        for it in items:
            call('/api/equipment/items', it)

    browser = p.chromium.launch()

    def page(size, theme, rows=ROWS, status=200):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size != 'laptop', has_touch=size != 'laptop')
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        pg.set_default_timeout(8000)
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.route('**/api/insights', lambda r: r.fulfill(status=status, content_type='application/json', body=json.dumps({'shots': rows, 'engine': 'e'} if status == 200 else {'error': 'broken'})))
        with pg.expect_response('**/api/beans'):
            pg.goto(rig.url('gear'))
        pg.wait_for_selector('.ge-part')
        pg.wait_for_timeout(200)
        return ctx, pg, errors

    text = lambda pg, sel: pg.locator(sel).inner_text()
    for theme in THEMES:
        for size in SIZES:
            tag = f'{size} {theme}'
            reset(GEAR)
            ctx, pg, errors = page(size, theme)
            check(pg.locator('.ge-part').count() == 4 and pg.locator('[data-kind=basket][aria-pressed=true]').count() == 1, f'{tag}: four parts, the basket first')
            check('Sample <b>basket</b> with a long name' in text(pg, '#evidence') and '19 of 19 shots in the Sample <b>basket</b> with a long name had more than its 17 g' in text(pg, '#evidence'), f'{tag}: names are text, a dose over the range is said')
            check(pg.evaluate("[...document.querySelectorAll('.ge-strip')].every(e => Math.abs(e.firstElementChild.viewBox.baseVal.width - e.clientWidth) <= 1)"), f'{tag}: a drawing is drawn at its own width')
            check('3 shots name no basket' in text(pg, '#evidence'), f'{tag}: the shots without a basket are counted')
            for kind, want in (('basket', 'Sample basket 18'), ('grinder', '1200 rpm'), ('screen', 'Used with'), ('scale', '34 of 35 shots')):
                pg.click(f'.ge-part[data-kind={kind}]')
                check(want in text(pg, '#evidence'), f'{tag}: {kind} says {want}: {text(pg, "#evidence")[:200]}')
                check(pg.evaluate('document.activeElement.dataset.kind') == kind, f'{tag}: the focus stays on the {kind}')
                for m in pg.evaluate(MEASURE):
                    failures.append(f'{tag} {kind}: {m}')
                if OUT:
                    OUT.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(OUT / f'gear-{size}-{theme}-{kind}.png'), full_page=True)
            pg.click('.ge-part[data-kind=basket]')
            pg.locator('[data-item]').nth(1).click()
            check('On the shelf' in text(pg, '#one'), f'{tag}: the other basket is on the shelf')
            pg.click('#one [data-act=use]')
            pg.wait_for_function("document.querySelector('#one .ge-state').textContent === 'In use'")
            check('with a long name' in text(pg, '.ge-part[data-kind=basket]') and pg.locator('#one [data-act=use]').count() == 0, f'{tag}: Use this puts it in the setup')
            check(not errors, f'{tag}: {errors[:2]}')
            ctx.close()

    # once: add, edit, delete, import
    reset(GEAR)
    ctx, pg, errors = page('pro-portrait', THEMES[0])
    pg.click('.ge-part[data-kind=screen]')
    pg.click('#addBtn')
    pg.fill('#fName', 'New screen')
    pg.click('#itemForm button[type=submit]')
    pg.wait_for_function("document.querySelector('#one h2').textContent === 'New screen'")
    pg.click('#one [data-act=edit]')
    pg.fill('#f_thickness_mm', '1.7')
    pg.click('#itemForm button[type=submit]')
    pg.wait_for_function("document.querySelector('#one').textContent.includes('1.7 mm')")
    pg.click('#one [data-act=delete]')
    pg.click('.gm-confirm [data-ok]')
    pg.wait_for_function("document.querySelector('#one h2').textContent === 'Sample screen'")
    pg.set_input_files('#importFile', files=[{'name': 'g.json', 'mimeType': 'application/json', 'buffer': json.dumps([{'kind': 'grinder', 'name': 'Second grinder'}, GEAR[0]]).encode()}])
    pg.wait_for_function("document.querySelector('#gearNote').textContent.startsWith('Imported 1 item, 1 already here')")
    pg.click('.ge-part[data-kind=grinder]')
    check('does not say which grinder' in text(pg, '#evidence') and pg.locator('[data-item]').count() == 2, 'two grinders: both to pick, and the shots cannot tell them apart')
    check(not errors, f'the forms: {errors[:2]}')
    ctx.close()

    for what, items, rows, status in (('nothing yet', [], [], 200), ('bare items', [{'kind': k, 'name': f'Bare {k}'} for k in ('grinder', 'basket', 'screen', 'scale')], [], 200), ('no shots', GEAR, [], 500)):
        reset(items)
        ctx, pg, errors = page('mini-portrait', THEMES[0], rows, status)
        for kind in ('grinder', 'basket', 'screen', 'scale'):
            pg.click(f'.ge-part[data-kind={kind}]')
            said = text(pg, '#main')
            check('NaN' not in said and 'undefined' not in said and 'null' not in said and 'Infinity' not in said, f'{what}, {kind}: {said[:300]}')
            check(text(pg, '#evidence').strip() != '', f'{what}, {kind}: the panel says something')
            check(status == 200 or 'Could not load the shots' in said, f'{what}, {kind}: the failure is said')
            for m in pg.evaluate(MEASURE):
                failures.append(f'{what} {kind}: {m}')
        check(bool(items) or 'No basket yet' in (pg.click('.ge-part[data-kind=basket]') or text(pg, '#evidence')), f'{what}: it says so')
        check(not errors, f'{what}: {errors[:2]}')
        ctx.close()
    browser.close()

print('\n'.join(failures) if failures else 'Gear page check passed.')
sys.exit(1 if failures else 0)
