"""Developer script (not a test: run_all.py skips it): Beans -> a coffee's *What works* card and the Viewer's Favourite heart, in a real browser on a laptop and a phone, against a temporary
copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched). The coffee is seeded through the app's own API; the shots of the card are the
script's answer to /api/insights and /api/shots/favorites (28 shots, 7 per age window, 3 favourites); the Viewer part uses the real routes of the temporary copy.

    python tests/check_bean_working.py [OUT_DIR]      # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: the fold starts closed; opening it draws the counts, the recipe table (the latest shot outside), four age bars with the peak marked; with no favourites the card says what to do;
a failing route says it could not be read; no horizontal overflow; the fold is 44 px on touch; no console error. The Viewer's heart: visible, a click marks the shot (the temporary copy's
own list says so), it stays after a reload, a second click removes it; 44 px on touch."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

DEVICES = [('laptop', 1440, 900, False), ('phone', 440, 956, True)]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)

NAME = 'Kenya Kirinyaga PB'
BEAN = {'enabled': True, 'category': 'normal', 'name': NAME, 'roaster': 'Test Roasters', 'origins': [{'country': 'Kenya', 'percent': 100}], 'brew': {'dose_g': 18},
        'bags': [{'id': 'b1', 'roast_date': '2026-10-01', 'weight_g': 250, 'batch': '', 'opened_at': '2026-10-01', 'status': 'open', 'usage': []}]}


def shot_row(i):
    day = 1 + i
    dose = 17.5 + (i % 3) * 0.5 if i < 3 else 19.5
    return {'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'score_key': 'k', 'scored': True, 'tech_score': [80, 95, 85, 70][i // 7], 'timestamp_iso_utc': f'2026-10-{day:02d}T08:00:00Z' if day <= 31 else f'2026-11-{day - 31:02d}T08:00:00Z',
            'duration_s': 28, 'final_weight_g': 2 * dose, 'profile_name': 'P', 'rating': 0, 'deleted': False,
            'notes': {'beanType': NAME, 'doseIn': str(dose), 'doseOut': str(2 * dose), 'grindSetting': '12'}}


ROWS = [shot_row(i) for i in range(28)]
FAVS = [r['file'] for r in ROWS[:3]]


def answer(route, status, body):
    route.fulfill(status=status, content_type='application/json', body=json.dumps(body))


with c.Rig() as rig, sync_playwright() as p:
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': BEAN}).encode(),
                                                  headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    browser = p.chromium.launch()
    for dev, w, h, touch in DEVICES:
        for mode in ('full', 'none', 'error'):
            ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=touch, has_touch=touch)
            ctx.add_init_script(c.theme_script('light'))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            if mode == 'error':
                pg.route('**/api/insights', lambda route, request: answer(route, 500, {'error': 'boom'}))
            else:
                pg.route('**/api/insights', lambda route, request, mode=mode: answer(route, 200, {'shots': ROWS if mode == 'full' else [], 'engine': 'e'}))
            pg.route('**/api/shots/favorites', lambda route, request, mode=mode: answer(route, 200, {'favorites': FAVS if mode == 'full' else []}))
            tag = f'{dev} {mode}'
            pg.goto(rig.url('beans'))
            pg.wait_for_selector('.bean-row', timeout=15000)
            c.open_bean(pg)
            pg.wait_for_selector('details[data-working]', timeout=15000)
            fold = pg.locator('details[data-working]').first
            check(not fold.evaluate('e => e.open'), f'{tag}: the fold starts closed')
            if touch:
                bb = fold.locator('summary').bounding_box()
                check(bb['height'] >= 43.5, f'{tag}: the fold line is at least 44 px high ({bb["height"]:.0f})')
            fold.locator('summary').click()
            pg.wait_for_selector('.wk-card', timeout=10000)
            text = fold.inner_text()
            if mode == 'full':
                check('28 shots, 3 favourites, 28 scored' in text, f'{tag}: the counts ({text[:120]!r})')
                check(pg.locator('.wk-table tbody tr').count() >= 4, f'{tag}: the recipe table has its rows')
                check('outside' in text, f'{tag}: the latest shot is outside the window')
                check(pg.locator('li.wk-bucket').count() == 4 and pg.locator('li.wk-bucket.peak').count() == 1, f'{tag}: four age bars, one peak ({pg.locator("li.wk-bucket").count()})')
                check('Best execution at 7–13 days after roasting' in text, f'{tag}: the peak in words')
                check('not how it tasted' in text, f'{tag}: what the score is')
                if OUT:
                    OUT.mkdir(parents=True, exist_ok=True)
                    fold.scroll_into_view_if_needed()
                    pg.screenshot(path=str(OUT / f'bean-working-{dev}.png'), full_page=True)
            elif mode == 'none':
                check('mark at least 3 shots as favourites' in text and 'Add a roast date' not in text, f'{tag}: the empty states in words ({text[:160]!r})')
            else:
                check('could not be read' in text and 'boom' in text, f'{tag}: a failing route says so ({text[:120]!r})')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not errors, f'{tag}: console errors: {errors[:2]}')
            ctx.close()

        # the Viewer's heart, against the temporary copy's real routes
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=touch, has_touch=touch)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
        pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
        pg.wait_for_selector('#ntFav:not([hidden])', timeout=15000)
        heart = pg.locator('#ntFav')
        favs = lambda: json.loads(urllib.request.urlopen(f'http://127.0.0.1:{rig.port}/api/shots/favorites', timeout=10).read())['favorites']
        tag = f'{dev} viewer'
        check(heart.get_attribute('aria-pressed') == 'false' and favs() == [], f'{tag}: not a favourite at first')
        if touch:
            bb = heart.bounding_box()
            check(bb['height'] >= 43.5 and bb['width'] >= 43.5, f'{tag}: the heart is at least 44 px ({bb["width"]:.0f}x{bb["height"]:.0f})')
        heart.click()
        pg.wait_for_function("document.getElementById('ntFav').getAttribute('aria-pressed') === 'true'", timeout=10000)
        check(favs() == ['shot-000257.json'], f'{tag}: the temporary copy lists the favourite ({favs()})')
        pg.reload()
        pg.wait_for_selector('#ntFav:not([hidden])', timeout=15000)
        pg.wait_for_function("document.getElementById('ntFav').getAttribute('aria-pressed') === 'true'", timeout=10000)
        check(pg.locator('#ntFav').get_attribute('aria-label') == 'Remove from favourites', f'{tag}: it stays after a reload')
        pg.locator('#ntFav').click()
        pg.wait_for_function("document.getElementById('ntFav').getAttribute('aria-pressed') === 'false'", timeout=10000)
        check(favs() == [], f'{tag}: a second click removes it')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
        check(not errors, f'{tag}: console errors: {errors[:2]}')
        ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the What works card and the Favourite heart work on the laptop and the phone')
sys.exit(1 if failures else 0)
