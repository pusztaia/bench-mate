"""Developer script (not a test: run_all.py skips it): Inventory -> Beans, the list and the chosen coffee, in a real browser on phones, an iPad and a laptop, light and dark, with six
sample coffees seeded into a temporary copy of the app through its own API (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_beans_list.py [OUT_DIR] [--real]   # pictures to OUT_DIR when given; --real: the coffees of data_real/ (copied) instead of the samples (size checks only); exit code 1 on a failure

Checks: the groups and their order; the lane only on a coffee in stock with a roast date; side by side from 761 x 501 px, else the coffee is a screen of its own with a way back (‹ All coffees and the
browser's Back) to the same place; the figures; the last shots (the shot list is the script's answer); a rating saved and cleared; Hide and Show; the search; an empty library; 44 px targets on touch; no horizontal overflow; no
console error."""
import datetime
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

DEVICES = [('mini', 375, 812, True), ('phone', 440, 956, True), ('phone-land', 956, 440, True), ('ipad', 820, 1180, True), ('ipad-land', 1180, 820, True), ('laptop', 1440, 900, False)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)
day = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


def bag(roast, weight, used=0, status='open'):
    return {'id': 'b' + roast.replace('-', ''), 'roast_date': roast, 'weight_g': weight, 'batch': '', 'opened_at': roast if status != 'unopened' else '', 'status': status,
            'usage': [{'at': day(1) + 'T08:00:00', 'g': used, 'shot': 257}] if used else []}


BEANS = [
    {'name': 'Kenya Kirinyaga PB', 'roaster': 'Test Roasters', 'base_process': 'Washed', 'roast_level': 1, 'origins': [{'country': 'Kenya', 'percent': 100}], 'tasting_notes': ['Hibiscus', 'Rosehip', 'Black tea'],
     'image': 'https://img.test/label.svg', 'bags': [bag(day(9), 250, 40), bag(day(2), 250, 0, 'unopened')], 'price': 5200, 'pack_weight_g': 250, 'currency': 'HUF', 'brew': {'dose_g': 18, 'yield_g': 40, 'time_s': 28}, 'my_dose_g': 18, 'my_rating': 8},
    {'name': 'Colombia Manos Juntas', 'roaster': 'Test Roasters', 'base_process': 'Natural', 'fermentation': 'Anaerobic', 'origins': [{'country': 'Colombia', 'percent': 100}], 'tasting_notes': ['Blueberry jam', 'Mango'],
     'bags': [bag(day(30), 250, 225)], 'category': 'specialty', 'score': 87, 'brew': {'dose_g': 18}},
    {'name': 'Ethiopia Guji', 'roaster': 'Other Roasters', 'base_process': 'Natural', 'origins': [{'country': 'Ethiopia', 'percent': 100}], 'bags': [bag(day(4), 1000, 0, 'unopened')]},
    {'name': 'Finished Good', 'roaster': 'Local', 'url': 'https://roaster.test/good', 'my_rating': 9, 'origins': [{'country': 'Peru', 'percent': 100}], 'bags': [bag(day(90), 250, 250, 'empty')]},
    {'name': 'Finished Plain', 'roaster': 'Local', 'my_rating': 6, 'origins': [{'country': 'Peru', 'percent': 100}], 'bags': [bag(day(80), 250, 250, 'empty')]},
    {'name': 'Hidden One', 'roaster': 'Local', 'enabled': False, 'bags': [bag(day(12), 250)]},
    {'name': 'House blend', 'roaster': 'Local', 'origins': [{'country': 'Brazil', 'percent': 60}, {'country': 'Colombia', 'percent': 40}], 'bags': []},
]

REAL = Path(__file__).resolve().parents[1] / 'data_real' / 'beans'   # the owner's own coffees (untracked, never committed): a COPY goes into the temporary app, the originals are only read
USE_REAL = '--real' in sys.argv and REAL.is_dir()
OUT = Path(next((a for a in sys.argv[1:] if not a.startswith('--')), '')) if any(not a.startswith('--') for a in sys.argv[1:]) else None

SHOTS = [{'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'timestamp_iso_utc': f'2026-12-{1 + i:02d}T08:00:00Z', 'duration_s': 28, 'final_weight_g': 40, 'dose_g': 18, 'grind': '12',
          'coffee': 'Kenya Kirinyaga PB', 'tech_score': 80 + i, 'scored': True, 'score_key': 'k', 'deleted': i == 7, 'curve': {'p': [0, 9, 6], 'w': [0, 10, 40]}} for i in range(8)]   # eight, one deleted


with c.Rig() as rig, sync_playwright() as p:
    if USE_REAL:
        import shutil
        dest = rig.copy / 'data' / 'beans'
        dest.mkdir(parents=True, exist_ok=True)
        for f in REAL.glob('*.json'):
            shutil.copy(f, dest / f.name)
    for bean in ([] if USE_REAL else BEANS):
        body = json.dumps({'bean': {'enabled': True, 'category': 'normal', 'brew': {}, **bean}}).encode()
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    browser = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, w, h, touch in DEVICES:
            tag = f'{dev} {theme}'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch and w < 700, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            ctx.route('https://img.test/**', lambda r: r.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="200" height="300"><rect width="200" height="300" fill="#a0522d"/></svg>'))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            if not USE_REAL:
                pg.route('**/api/shots', lambda r: r.fulfill(content_type='application/json', body=json.dumps(SHOTS)))
            pg.goto(rig.url('beans'))
            pg.wait_for_selector('.bean-row', timeout=15000)
            pg.wait_for_timeout(500)
            narrow = w <= 760 or h <= 500
            flat = lambda: pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1
            detail = pg.locator('article.bean')
            check(flat(), f'{tag}: the list does not widen the page')
            check(detail.is_visible() == (not narrow), f'{tag}: the coffee stands beside the list only where there is room')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'), full_page=True)
            if not USE_REAL:
                names = pg.evaluate("[...document.querySelectorAll('#rows h2, #rows summary, #rows .br-name b')].map(e => e.textContent)")
                check(names == ['Open now', 'Colombia Manos Juntas', 'Kenya Kirinyaga PB', 'Waiting, unopened', 'Ethiopia Guji', 'No bags tracked', 'House blend',
                                'Finished, best first', 'Finished Good', 'Finished Plain', 'Hidden from stock (1)', 'Hidden One'], f'{tag}: the groups {names}')
                check(pg.locator('#rows .lane').count() == 4 and not pg.locator('.bean-row', has_text='Hidden One').is_visible(), f'{tag}: a lane on each coffee in stock, the hidden one folded')
                c.open_bean(pg, 'Kenya')
                text = detail.inner_text()
                for want in ('Kenya Kirinyaga PB', 'At peak for 26 more days', '460 g', '+1 bag waiting (2 d)', '374', '8/ 10', '7 in all, average execution score 83', '#906', '18 → 40.0 g'):
                    check(want in text.replace('\n', '') or want in text, f'{tag}: {want!r} is on the coffee')
                check(pg.locator('.bean-shot').count() == 6 and pg.locator('.bean-shot').first.get_attribute('href') == 'shot-viewer.html?shot=shot-000906.json', f'{tag}: the last six shots, newest first')
                check(pg.locator('article.bean .bean-pic img').count() == 1, f'{tag}: its picture')
                if OUT:
                    pg.screenshot(path=str(OUT / f'{dev}-{theme}-coffee.png'), full_page=True)
                check(flat(), f'{tag}: the coffee does not widen the page')
                if touch and w <= 960:
                    for sel in ('[data-act="profile"]', '[data-act="edit"]', '[data-act="toggle"]', '.rate-dot', '.water summary', '.working summary'):
                        bb = detail.locator(sel).first.bounding_box()
                        check(bb['height'] >= 43.5, f'{tag}: {sel} is at least 44 px high ({bb["height"]:.0f})')
                # a rating is saved, the same number again clears it
                detail.locator('[data-act="rate"][data-v="7"]').click()
                pg.wait_for_selector('.rate-dot[data-v="7"][aria-pressed="true"]', timeout=5000)
                pg.wait_for_timeout(750)   # a double tap sets, it does not clear
                detail.locator('[data-act="rate"][data-v="7"]').click()
                pg.wait_for_selector('.rate-dot[data-v="7"][aria-pressed="false"]', timeout=5000)
                detail.locator('[data-act="rate"][data-v="8"]').click()
                pg.wait_for_selector('.rate-dot[data-v="8"][aria-pressed="true"]', timeout=5000)
                # Hide moves it to the folded group, Show brings it back
                detail.locator('[data-act="toggle"]').click()
                pg.wait_for_selector('.badge:has-text("Hidden from stock")', timeout=5000)
                check('Hidden from stock (2)' in pg.locator('#rows').text_content(), f'{tag}: Hide moves the coffee')
                detail.locator('[data-act="toggle"]').click()
                pg.wait_for_selector('.badge:has-text("Hidden from stock")', state='detached', timeout=5000)
                if narrow:   # the two ways back: the button and the browser's Back; the list is where it was
                    pg.click('.bean-back')
                    pg.wait_for_selector('.bean-row', state='visible')
                    check(not detail.is_visible(), f'{tag}: back to the list')
                    pg.locator('.bean-row', has_text='Finished Plain').scroll_into_view_if_needed()
                    at = pg.evaluate('scrollY')
                    pg.locator('.bean-row', has_text='Finished Plain').dispatch_event('click')   # (a click would scroll away from the toast)
                    check(pg.evaluate('scrollY') == 0 and not pg.locator('#search').is_visible(), f'{tag}: the coffee opens at its top')
                    pg.go_back()
                    pg.wait_for_selector('.bean-row', state='visible')
                    check(abs(pg.evaluate('scrollY') - at) < 2 and pg.url.endswith('beans.html'), f'{tag}: Back returns to the same place ({at} -> {pg.evaluate("scrollY")})')
                c.open_bean(pg, 'Finished Good')
                check('Buy it again' in detail.inner_text() and detail.locator('.fresh').count() == 0 and 'Shots pulled' in detail.inner_text(), f'{tag}: a finished coffee')
                pg.reload()
                pg.wait_for_selector('article.bean', state='attached')
                check('Finished Good' in detail.text_content() and detail.is_visible(), f'{tag}: a reload keeps the coffee')
                if narrow:
                    pg.click('.bean-back')
                pg.fill('#search', 'hidden')
                check(pg.locator('.bean-row').count() == 1 and pg.locator('.bean-row').is_visible(), f'{tag}: a search opens the hidden group')
                pg.fill('#search', 'nothing like this')
                check('No coffee matches' in pg.locator('#rows').inner_text(), f'{tag}: an empty search says so')
                check(flat(), f'{tag}: no horizontal overflow')
                pg.route('**/api/beans', lambda r: r.fulfill(content_type='application/json', body='[]'))
                pg.reload()
                pg.wait_for_selector('#emptyLibrary', state='visible', timeout=5000)
                check(not pg.locator('#twoPane').is_visible() and not pg.locator('#worldMap').is_visible(), f'{tag}: an empty library shows only the message')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Beans list and the chosen coffee work on the phones, the iPad and the laptop')
sys.exit(1 if failures else 0)
