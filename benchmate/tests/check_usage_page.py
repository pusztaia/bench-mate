"""Developer script (not a test: run_all.py skips it): Shots -> Usage in a real browser at the eight phone / iPad sizes and a laptop, light and dark, on a temporary copy of the app
(capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched). The shots are the script's answer to /api/insights, the milk is logged through the app's own API.

    python tests/check_usage_page.py [OUT_DIR] [--light | --dark]   # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: both panels over the same weeks, the range applies to both, a pressed week tells its coffees / its milk, money / grams, the colours named in a list, the weeks since the first drink,
side by side or one under the other, 44 px targets, no horizontal overflow, no console error; then an empty app and a milk that cannot be read."""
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
NAMES = ['Sample Kenya', 'Sample Brazil with a long name', 'Sample Peru']
NOW = datetime.now().astimezone().replace(hour=9, minute=0, second=0, microsecond=0)


def post(port, path, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


with c.Rig() as rig, sync_playwright() as p:
    ids = [post(rig.port, '/api/beans', {'bean': {'enabled': True, 'category': 'normal', 'name': name, 'roaster': 'Test Roasters', 'price': 6000 if i else None, 'currency': 'HUF', 'pack_weight_g': 250,
                                                  'brew': {'dose_g': 18}, 'bags': [{'weight_g': 250, 'status': 'open'}]}})['id'] for i, name in enumerate(NAMES)]
    # 48 shots in the last 28 days; the first 16 are of a coffee without a price
    rows = [{'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'timestamp_iso_utc': (NOW - timedelta(hours=14 * (47 - i))).isoformat(), 'duration_s': 27, 'final_weight_g': 36, 'profile_name': 'P',
             'rating': 4, 'deleted': False, 'notes': {'bean_id': ids[i // 16], 'doseIn': '18', 'doseOut': '36'}} for i in range(48)]
    # a drink every third day for 60 days (the first ones before the first shot), from a carton with a price, then one without
    for price in (450, None):
        post(rig.port, '/api/milk/cartons', {'name': 'Oat milk', 'volume_ml': 1500, 'currency': 'HUF', **({'price': price} if price else {})})
    for i in range(21):
        post(rig.port, '/api/milk/consume', {'drink': 'cappuccino' if i % 3 else 'cortado'})
    log = rig.copy / 'data' / 'milk-log.json'
    drinks = json.loads(log.read_text(encoding='utf-8'))
    seen = []
    for r in drinks:
        if r['drink_id'] not in seen:
            seen.append(r['drink_id'])
        r['at'] = (NOW - timedelta(days=3 * (20 - seen.index(r['drink_id'])))).isoformat(timespec='seconds')
    log.write_text(json.dumps(drinks), encoding='utf-8')
    browser = p.chromium.launch()

    def page(size, theme, shots=rows, milk=None):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size != 'laptop', has_touch=size != 'laptop')
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        pg.set_default_timeout(8000)
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.route('**/api/insights', lambda route: route.fulfill(json={'shots': shots, 'engine': 'e'}))
        if milk:
            pg.route('**/api/milk', lambda route: route.fulfill(**milk))
        pg.goto(rig.url('shot-usage'))
        pg.wait_for_selector('#milkChart > *')
        return ctx, pg, errors

    weeks = lambda pg: [pg.locator(f'#{i} .in-hit').count() for i in ('spendChart', 'milkChart')]
    for size in SIZES:
        for theme in THEMES:
            tag = f'{size} {theme}'
            ctx, pg, errors = page(size, theme)
            pg.wait_for_timeout(300)
            a, b = weeks(pg)
            check(a == b and a in (9, 10), f'{tag}: both panels have the weeks since the first drink ({a}, {b})')
            check([x for x in pg.locator('#spendList b').all_inner_texts()] == [NAMES[1], NAMES[2], 'Without a price'] or [x for x in pg.locator('#spendList b').all_inner_texts()] == [NAMES[2], NAMES[1], 'Without a price'], f'{tag}: the colours are named')
            check('Cappuccino' in pg.locator('#milkList').inner_text() and 'Cortado' in pg.locator('#milkList').inner_text(), f'{tag}: the milk by drink')
            left, right = (pg.locator('.us-grid > .panel').nth(i).bounding_box() for i in (0, 1))
            check((left['y'] == right['y']) == (SIZES[size][0] > 760), f'{tag}: side by side on an iPad and a sideways phone, one under the other on an upright one')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{size}-{theme}.png'), full_page=True)
            milk_all = pg.locator('#milkStats').inner_text()
            pg.locator('#ranges [data-range="7"]').click()
            check(weeks(pg) == [4, 4] and pg.locator('#milkStats').inner_text() != milk_all, f'{tag}: the range applies to both ({weeks(pg)})')
            pg.locator('#spendChart .in-hit').nth(2).click()
            check(NAMES[2] in pg.locator('#weekSay').inner_text() and 'HUF' in pg.locator('#weekSay').inner_text(), f'{tag}: a week names its coffees')
            pg.locator('#spendUnits [data-unit="grams"]').click()
            check(' g' in pg.locator('#weekSay').inner_text() and 'HUF' not in pg.locator('#weekSay').inner_text(), f'{tag}: the week in grams')
            pg.locator('#milkChart .in-hit').nth(1).click()
            check(' ml in ' in pg.locator('#milkSay').inner_text(), f'{tag}: a week tells its milk')
            pg.locator('#spendFold summary').click()
            check(pg.locator('#spendTable tbody tr').count() == 4, f'{tag}: the table')
            small = pg.evaluate("[...document.querySelectorAll('#main :is(button,summary,input)')].filter(e => e.offsetWidth && e.getBoundingClientRect().height < 43.5).map(e => e.id || e.className || e.textContent)")
            check(not small, f'{tag}: a target under 44 px ({small[:3]})')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            check(not errors, f'{tag}: console errors: {errors[:2]}')
            ctx.close()

    ctx, pg, errors = page('mini-portrait', 'light', milk={'status': 500, 'json': {'error': 'broken'}})
    check('Could not load the milk: broken' in pg.locator('#milkChart').inner_text() and pg.locator('#spendChart svg').count() == 1, 'a milk that cannot be read leaves the coffee')
    ctx.close()
    ctx, pg, errors = page('mini-portrait', 'light', shots=[], milk={'json': {'summary': {'weeks': []}}})
    check('No shots in these weeks.' in pg.locator('#spendChart').inner_text() and 'No drinks logged yet.' in pg.locator('#milkChart').inner_text() and not errors, f'nothing yet: said so, no error ({errors[:2]})')
    if OUT:
        pg.screenshot(path=str(OUT / 'empty.png'), full_page=True)
    ctx.close()
    browser.close()

print('\n'.join('FAIL ' + f for f in failures) or 'Usage page check passed.')
sys.exit(1 if failures else 0)
