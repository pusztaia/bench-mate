"""Developer script (not a test: run_all.py skips it): Shots -> Insights in a real browser at the eight phone / iPad sizes and a laptop, light and dark, with sample shots put in as the
script's answer to /api/insights (four coffees, one shot without a coffee) on a temporary copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_insights_page.py [OUT_DIR] [--light | --dark]   # pictures to OUT_DIR when given; one theme only (two runs side by side are faster); exit code 1 on a failure

Checks: a lane per coffee on the chart's own time axis, a picked coffee applies to the recipe, the spend and the coach (and off again), a pressed dot names its shot with a link, the weeks and days say
what they hold, money / grams, 44 px targets, no horizontal overflow, no console error; then, once, an empty app and a kept coach answer that opens its coffee."""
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
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items() if 'portrait' in k or 'landscape' in k}, 'laptop': (1440, 900)}
failures = []
check = lambda cond, what: None if cond else failures.append(what)
NAMES = ['Sample Kenya', 'Sample Brazil with a long name', 'Sample Peru']
NOW = datetime.now().astimezone().replace(hour=9, minute=0, second=0, microsecond=0)


def answer(route, body, status=200):
    route.fulfill(status=status, content_type='application/json', body=json.dumps(body))


with c.Rig() as rig, sync_playwright() as p:
    ids = []
    for i, name in enumerate(NAMES):
        bean = {'enabled': True, 'category': 'normal', 'name': name, 'roaster': 'Test Roasters', 'origins': [{'country': name.split()[1], 'percent': 100}], 'price': 6000 if i else None, 'currency': 'HUF',
                'pack_weight_g': 250, 'brew': {'dose_g': 18}, 'bags': [{'weight_g': 250, 'status': 'open'}]}
        req = urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': bean}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
        ids.append(json.loads(urllib.request.urlopen(req, timeout=10).read())['id'])
    rows = []
    for i in range(48):
        k = i // 16
        notes = {'bean_id': ids[k], 'doseIn': '18', 'doseOut': str(36 + i % 4), 'grindSetting': str(12 + i % 3)} if i != 40 else {}
        rows.append({'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'score_key': 'k', 'scored': True, 'tech_score': 48 if i == 20 else 88 + i % 12, 'timestamp_iso_utc': (NOW - timedelta(hours=14 * (47 - i))).isoformat(),
                     'duration_s': 27 + i % 5, 'final_weight_g': 36, 'profile_name': 'P', 'rating': 4 + i % 2, 'deleted': False, 'notes': notes})
    kept = {'answers': [{'bean_id': ids[0], 'mode': 'review', 'created_at': NOW.isoformat(), 'headline': 'Grind 13 gave the best cups.'}]}
    rec = {'bean_id': ids[0], 'mode': 'review', 'created_at': NOW.isoformat(), 'context_key': 'old', 'shot_ids': [900, 901, 902], 'model': 'mock',
           'answer': {'headline': 'Grind 13 gave the best cups.', 'what_happened': 'It ran slower.', 'try_next': ['Stay at 13.'], 'recipe': {'grind': '13', 'dose_g': 18, 'changed': 'grind', 'based_on_shots': [901]}, 'caveat': ''}}
    browser = p.chromium.launch()

    def page(size, theme, shots=rows, rng='30'):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size != 'laptop', has_touch=size != 'laptop')
        ctx.add_init_script(c.theme_script(theme))
        ctx.add_init_script(f"localStorage.setItem('gm-insights-range', '{rng}')")
        pg = ctx.new_page()
        pg.set_default_timeout(8000)
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.route('**/api/insights', lambda route: answer(route, {'shots': shots, 'engine': 'e'}))
        pg.route('**/api/coach', lambda route: answer(route, kept))
        pg.route('**/api/coach/**', lambda route: answer(route, rec) if 'mode=review' in route.request.url and ids[0] in route.request.url else answer(route, {'error': 'none'}, 404))
        pg.goto(rig.url('shot-insights'))
        pg.wait_for_function("document.getElementById('heroWord').textContent !== 'Loading…'")
        return ctx, pg, errors

    for size in SIZES:
        for theme in THEMES:
            tag = f'{size} {theme}'
            ctx, pg, errors = page(size, theme)
            pg.wait_for_selector('.wm-svg')
            check([x.split('\n')[0] for x in pg.locator('.in-lane .in-name').all_inner_texts()] == [NAMES[2], NAMES[1], NAMES[0], 'No coffee noted'], f'{tag}: a lane per coffee, the newest first')
            # the lanes stand on the chart's axis: the first dot is above the first mark of its lane
            off = pg.evaluate("""() => { const c = document.querySelector('#trendChart circle').getBoundingClientRect(), r = [...document.querySelectorAll('.in-lane')][2].querySelector('rect').getBoundingClientRect();
                return Math.abs(c.x + c.width / 2 - r.x - r.width / 2) }""")
            check(off < 2, f'{tag}: a lane is {off:.0f} px off the chart')
            check(pg.locator('#recipe .rc:not(.head)').count() == 4, f'{tag}: a recipe per coffee')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{size}-{theme}.png'), full_page=True)
            pg.evaluate("document.querySelector('#trendChart').scrollIntoView({block: 'center'})")
            dot = pg.locator('#trendChart circle[data-file="shot-000920.json"]').bounding_box()
            pg.mouse.click(dot['x'] + dot['width'] / 2 + 5, dot['y'] + dot['height'] / 2 + 4)
            check('execution 48' in pg.locator('#shotSay').inner_text() and pg.locator('#shotSay a').get_attribute('href') == 'shot-viewer.html?shot=shot-000920.json', f'{tag}: a press beside a dot names its shot')
            pg.locator('.in-lane').nth(1).click()
            check(pg.locator('#heroWord').inner_text() == NAMES[1] and pg.locator('.in-lane[aria-pressed="true"]').count() == 1, f'{tag}: a lane picks the coffee')
            check(pg.locator('#recipe .rc-vals').count() == 1 and pg.locator('#recipe svg circle').count() == 16, f'{tag}: its recipe and its grind, shot by shot')
            check(NAMES[1] in pg.locator('#weekSay').inner_text() and NAMES[2] not in pg.locator('#spendTable').inner_text(), f'{tag}: its spend')
            check(pg.locator('#coachModes').is_visible() and pg.locator('.co-kept').count() == 0, f'{tag}: the coach is about it')
            wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
            check(pg.evaluate(wide) <= 1, f'{tag}: horizontal overflow with a coffee picked')
            pg.locator('#allCoffees').click()
            check(pg.locator('#recipe .rc:not(.head)').count() == 4 and pg.locator('#allCoffees').is_hidden(), f'{tag}: all coffees again')
            pg.locator('#spendUnits [data-unit="grams"]').click()
            pg.locator('#spendChart .in-hit').last.click()
            check(' g' in pg.locator('#weekSay').inner_text() and 'HUF' not in pg.locator('#weekSay').inner_text(), f'{tag}: the week in grams')
            pg.locator(f'#heat [data-day="{NOW:%Y-%m-%d}"]').click()
            check(NAMES[2] in pg.locator('#daySay').inner_text(), f'{tag}: a day says what was brewed')
            small = pg.evaluate("[...document.querySelectorAll('#main :is(button,summary,input)')].filter(e => e.offsetWidth && e.getBoundingClientRect().height < 43.5).map(e => e.id || e.className || e.textContent)")
            check(not small, f'{tag}: a target under 44 px ({small[:3]})')
            check(pg.evaluate(wide) <= 1, f'{tag}: horizontal overflow')
            check(not errors, f'{tag}: console errors: {errors[:2]}')
            ctx.close()

    # a kept answer opens its coffee, also when its shots are older than the range (the first coffee's are three weeks old)
    ctx, pg, errors = page('laptop', 'light', rng='7')
    pg.locator('.co-kept').click()
    pg.wait_for_selector('.co-headline')
    check(pg.locator('#heroWord').inner_text() == NAMES[0] and pg.locator('#ranges [aria-pressed="true"]').inner_text() == 'All', 'a kept answer picks its coffee and shows its shots')
    check('ask again' in pg.locator('#coachAnswer').inner_text() and pg.locator('.co-recipe .changed').inner_text().split() == ['Grind', '13'], 'the kept answer, its changed value and that it is out of date')
    pg.locator('#query').fill('brazil')
    pg.wait_for_function(f"document.getElementById('heroWord').textContent !== '{NAMES[0]}'")
    check(pg.locator('button.in-lane').count() == 1, 'the filter finds an origin and lets go of a coffee it hides')
    pg.locator('#query').fill('')
    pg.wait_for_function("document.querySelectorAll('button.in-lane').length === 3")
    pg.locator('.in-map .wm-chip').first.click()
    check(pg.locator('#query').input_value() != '' and pg.locator('button.in-lane').count() == 1, 'a country goes to the filter')
    pg.locator('.in-map .wm-chip').first.click()
    check(pg.locator('#query').input_value() == '', 'the same country again clears it')
    check(not errors, f'the coach and the filter: {errors[:2]}')
    ctx.close()
    ctx, pg, errors = page('pro-portrait' if 'pro-portrait' in SIZES else next(iter(SIZES)), 'light', shots=[])
    check(pg.locator('#heroWord').inner_text() == 'No shots yet.' and not errors, f'no shots: said so, no error ({errors[:2]})')
    if OUT:
        pg.screenshot(path=str(OUT / 'empty.png'), full_page=True)
    browser.close()

print('\n'.join('FAIL ' + f for f in failures) or 'Insights page check passed.')
sys.exit(1 if failures else 0)
