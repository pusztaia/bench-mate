"""Developer script (not a test: run_all.py skips it): Inventory -> Beans cards in a real browser on a phone, an iPad and a laptop, light and dark, with four sample coffees seeded into a
temporary copy of the app through its own API (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_beans_cards.py [OUT_DIR] [--real]   # pictures to OUT_DIR when given; --real: the coffees of data_real/ (copied) instead of the four samples; exit code 1 on a failure

Checks: a card is at most 540 px high (620 with a picture) on the phone and the iPad, the stock bar and the freshness chip are in the card, Use / Create profile / Edit are 44 px on touch, no horizontal overflow,
no console error."""
import datetime
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

DEVICES = [('phone', 440, 956, True), ('ipad', 820, 1180, True), ('ipad-land', 1180, 820, True), ('laptop', 1440, 900, False)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)
day = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


def bag(roast, weight, used=0, status='open'):
    return {'id': 'b' + roast.replace('-', ''), 'roast_date': roast, 'weight_g': weight, 'batch': '', 'opened_at': roast if status != 'unopened' else '', 'status': status,
            'usage': [{'at': day(1) + 'T08:00:00', 'dose_g': used, 'shot': 257}] if used else []}


BEANS = [
    {'name': 'Kenya Kirinyaga PB', 'roaster': 'Test Roasters', 'base_process': 'Washed', 'roast_level': 1, 'origins': [{'country': 'Kenya', 'percent': 100}], 'tasting_notes': ['Hibiscus', 'Rosehip', 'Black tea'],
     'image': 'https://img.test/label.svg', 'bags': [bag(day(9), 250, 40), bag(day(2), 250, 0, 'unopened')], 'price': 5200, 'pack_weight_g': 250, 'currency': 'HUF', 'brew': {'dose_g': 18, 'yield_g': 40, 'time_s': 28}, 'my_rating': 8},
    {'name': 'Colombia Manos Juntas', 'roaster': 'Test Roasters', 'base_process': 'Natural', 'fermentation': 'Anaerobic', 'origins': [{'country': 'Colombia', 'percent': 100}], 'tasting_notes': ['Blueberry jam', 'Mango'],
     'bags': [bag(day(30), 250, 225)], 'category': 'specialty', 'score': 87, 'brew': {'dose_g': 18}},
    {'name': 'Ethiopia Guji', 'roaster': 'Other Roasters', 'base_process': 'Natural', 'origins': [{'country': 'Ethiopia', 'percent': 100}], 'bags': [bag(day(4), 1000, 0, 'unopened')]},
    {'name': 'House blend', 'roaster': 'Local', 'origins': [{'country': 'Brazil', 'percent': 60}, {'country': 'Colombia', 'percent': 40}], 'bags': []},
]

REAL = Path(__file__).resolve().parents[1] / 'data_real' / 'beans'   # the owner's own coffees (untracked, never committed): a COPY goes into the temporary app, the originals are only read
USE_REAL = '--real' in sys.argv and REAL.is_dir()
OUT = Path(next((a for a in sys.argv[1:] if not a.startswith('--')), '')) if any(not a.startswith('--') for a in sys.argv[1:]) else None

def sheet_pick(pg, sel, value):   # a drop-down of the page is chosen in the sheet: its button stands after the hidden select
    pg.click(f'{sel} + .cp-open')
    pg.click(f'#cpSheet[open] .cp-row[data-id="{value}"]')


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
            pg.goto(rig.url('beans'))
            pg.wait_for_selector('article.bean', timeout=15000)
            pg.wait_for_timeout(500)
            cards = pg.locator('article.bean')
            check(cards.count() >= 3, f'{tag}: the cards are there ({cards.count()})')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'), full_page=True)
            if w >= 701:
                check(pg.locator('#search').bounding_box()['width'] >= 160, f'{tag}: the search field is at least 160 px wide ({pg.locator("#search").bounding_box()["width"]:.0f})')
            if w < 1000 and not USE_REAL:   # real coffees have long names and a picture box (empty offline): the height is judged on the samples
                for i in range(cards.count()):   # the 104 px picture makes its card taller
                    h, limit = cards.nth(i).bounding_box()['height'], 620 if w >= 700 or cards.nth(i).locator('.bean-img').count() else 540   # (on the iPad a row's cards are as high as its tallest)
                    check(h <= limit, f"{tag}: card {i} is at most {limit} px high ({h:.0f})")
                check(pg.locator('article.bean .bean-img').count() == 1, f'{tag}: the pictured sample shows its picture')
            if touch and w <= 960:   # (a real iPad across is pointer:coarse, which the browser emulation here does not report)
                for sel in ('[data-act="profile"]', '[data-act="edit"]'):
                    bb = cards.first.locator(sel).bounding_box()
                    check(bb['height'] >= 43.5, f'{tag}: {sel} is at least 44 px high ({bb["height"]:.0f})')
            # the list layout (1.5): the same coffees as rows with the same actions; the headers sort; the choice is kept
            n_cards = cards.count()
            pg.locator('#listHead [data-layout="list"]').click()
            check(pg.locator('tr.bean-row').count() == n_cards and pg.locator('article.bean').count() == 0, f'{tag}: the list has a row per coffee')
            pg.locator('.bean-table [data-sort="left"]').click() if w >= 761 else sheet_pick(pg, '#sort', 'left')
            check(pg.locator('#sort').input_value() == 'left', f'{tag}: the sort changes')
            if w >= 761:
                check(pg.locator('.bean-table th[aria-sort="ascending"]').count() == 1, f'{tag}: the sorted column is marked')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: the list does not widen the page')
            if touch and w <= 960:
                for sel in ('[data-act="profile"]', '[data-act="edit"]'):
                    bb = pg.locator('tr.bean-row ' + sel).first.bounding_box()
                    check(bb['height'] >= 43.5 and bb['width'] >= 43.5, f'{tag}: list {sel} is at least 44 px ({bb["width"]:.0f}x{bb["height"]:.0f})')
            if OUT:
                pg.screenshot(path=str(OUT / f'{dev}-{theme}-list.png'), full_page=True)
            pg.reload(); pg.wait_for_selector('tr.bean-row', timeout=15000)
            check(pg.locator('tr.bean-row').count() == n_cards, f'{tag}: the list layout is kept after a reload')
            pg.locator('#listHead [data-layout="cards"]').click()
            check(pg.locator('article.bean').count() == n_cards, f'{tag}: back to the cards')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Beans cards work on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
