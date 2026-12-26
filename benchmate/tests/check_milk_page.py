"""Developer script (not a test: run_all.py skips it): Inventory -> Milk in a real browser on a phone, an iPad and a laptop, light and dark, with sample cartons and drinks seeded into a
temporary copy of the app through its own API (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_milk_page.py [OUT_DIR] [--real]   # pictures to OUT_DIR when given; --real: the milk of data_real/ (copied) instead of the samples; exit code 1 on a failure

Checks: the open carton with its level, the shelf (one row per milk, the expired one first and marked, its buttons behind the row), one chart with a day / week switch, five days of drinks and the
older ones folded, touch targets, no horizontal overflow, no console error; then, once, a drink logged with one tap and with a one-off amount, Undo, and the expired carton left closed."""
import json
import shutil
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
REAL = Path(__file__).resolve().parents[1] / 'data_real'
USE_REAL = '--real' in sys.argv and REAL.is_dir()
DEVICES = [('phone', 440, 956, True), ('ipad', 820, 1180, True), ('laptop', 1440, 900, False)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)


def post(port, path, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


with c.Rig() as rig, sync_playwright() as p:
    if USE_REAL:
        for name in ('milk', 'milk-log.json', 'milk-logos.json', 'milk-settings.json'):
            src = REAL / name
            if src.is_dir():
                shutil.copytree(src, rig.copy / 'data' / name, dirs_exist_ok=True)
            elif src.exists():
                shutil.copy(src, rig.copy / 'data' / name)
    else:
        for name, n in (('Oat milk', 3), ('Whole milk 3.5 %', 1)):
            post(rig.port, '/api/milk/cartons', {'name': name, 'volume_ml': 1000, 'price': 450, 'currency': 'HUF', 'count': n} if n > 1 else {'name': name, 'volume_ml': 1000, 'price': 450, 'currency': 'HUF'})
        post(rig.port, '/api/milk/cartons', {'name': 'Coconut milk', 'volume_ml': 1000, 'expires_on': (date.today() - timedelta(days=30)).isoformat()})
        for i in range(8):
            post(rig.port, '/api/milk/consume', {'drink': 'cappuccino' if i % 3 else 'cortado'})
        log = rig.copy / 'data' / 'milk-log.json'   # one drink a day for eight days, so that the older days are folded
        rows = json.loads(log.read_text(encoding='utf-8'))
        for i, r in enumerate(rows):
            r['at'] = (datetime.now().astimezone() - timedelta(days=len(rows) - 1 - i)).isoformat(timespec='seconds')
        log.write_text(json.dumps(rows), encoding='utf-8')
    # a picture for one milk (a tall white-and-green carton), so its size on the cards can be checked
    if not USE_REAL:
        import base64, struct, zlib
        chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
        raw = (bytes(1) + bytes((44, 122, 88)) * 60) * 100   # 60 x 100, one filter byte per row
        png = bytes.fromhex('89504e470d0a1a0a') + chunk(b'IHDR', struct.pack('>IIBBBBB', 60, 100, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
        post(rig.port, '/api/milk/logo', {'name': 'Oat milk', 'image': 'data:image/png;base64,' + base64.b64encode(png).decode()})
    browser = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, w, h, touch in DEVICES:
            tag = f'{dev} {theme}'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch and w < 700, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            pg.goto(rig.url('milk'))
            pg.wait_for_selector('#cartons .type', timeout=15000)
            pg.wait_for_timeout(500)
            check(pg.locator('#openCarton .carton-pic').is_visible() and pg.locator('#openCarton .left').is_visible(), f'{tag}: the open carton and what is left')
            check(pg.locator('#sumLine b').count() == 2, f'{tag}: how much milk there is and how long it lasts')
            check(pg.locator('#drinks > .day').count() <= 5, f'{tag}: five days in view')
            if pg.locator('details.drinks-more').count():
                check(not pg.locator('details.drinks-more .drink').first.is_visible(), f'{tag}: the older drinks are folded')
            first = pg.locator('#cartons .type').first
            check('expired' in first.get_attribute('class') and 'Expired' in first.locator('.when').inner_text(), f'{tag}: the expired milk is first and says so')
            check(not first.locator('.acts').is_visible(), f'{tag}: the buttons of a row are behind it')
            first.locator('summary').click()
            check(first.locator('[data-act="discard"]').is_visible(), f'{tag}: an expired carton can be thrown out')
            pg.locator('#rangeSeg [data-range="weeks"]').click()
            check(pg.locator('#rangeSeg [data-range="weeks"]').get_attribute('aria-pressed') == 'true', f'{tag}: the week switch works')
            pg.locator('#rangeSeg [data-range="days"]').click()
            check(pg.locator('#consumption .bars').count() == 1, f'{tag}: one chart')
            small = pg.evaluate("[...document.querySelectorAll('#main :is(button,summary,input)')].filter(e => e.offsetWidth && e.getBoundingClientRect().height < 43.5).map(e => e.id || e.className || e.textContent)")
            check(not small, f'{tag}: a target under 44 px ({small[:3]})')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'), full_page=True)
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    if not USE_REAL:   # the buttons, once
        pg = browser.new_page(viewport={'width': 1440, 'height': 900})
        pg.goto(rig.url('milk') + '#log')
        left = lambda: int(pg.locator('#openCarton .left').inner_text().split()[0])
        pg.wait_for_selector('#openCarton .left')
        pg.wait_for_timeout(500)
        check(pg.evaluate("document.activeElement.dataset.drink") == 'cortado', '#log: the first drink button has the focus')
        was = left()
        pg.locator('[data-drink="cappuccino"]').click()
        pg.wait_for_function(f"parseInt(document.querySelector('#openCarton .left').textContent) === {was - 85}")
        pg.locator('#drinks [data-undo]').first.click()
        pg.wait_for_function(f"parseInt(document.querySelector('#openCarton .left').textContent) === {was}")
        pg.locator('[data-adjust="cortado"]').click()
        check(pg.locator('#otherBtn').inner_text().strip() == 'Log Cortado', 'the pencil names the button after the drink')
        pg.locator('#otherMl').fill('70')
        pg.locator('#otherMl').press('Enter')
        pg.wait_for_function(f"parseInt(document.querySelector('#openCarton .left').textContent) === {was - 70}")
        check(pg.locator('#otherBtn').inner_text().strip() == 'Log other', 'the one-off amount is for one drink')
        opened = pg.locator('#openCarton h3').inner_text()
        check(f'the next {opened}' in pg.locator('#nextNote').inner_text(), 'the next carton is of the same milk')
        for i in range(4):   # drink everything that is good: the expired carton stays closed
            post(rig.port, '/api/milk/consume', {'drink': 'other', 'ml': 1000})
        pg.reload()
        pg.wait_for_selector('#cartons .type.expired')
        check(pg.locator('#openCarton').inner_text() == '' and 'Only expired milk is left' in pg.locator('#nextNote').inner_text(), 'an expired carton is never opened by itself')
        rows = json.loads(log.read_text(encoding='utf-8'))   # a pause: the last drink was weeks ago
        for r in rows:
            r['at'] = (datetime.now().astimezone() - timedelta(days=30)).isoformat(timespec='seconds')
        log.write_text(json.dumps(rows), encoding='utf-8')
        pg.reload()
        pg.wait_for_selector('#consumption .hint')
        text = pg.locator('#consumption').inner_text().strip()
        check(text == 'No drinks in the last 14 days.', f'an empty period says so ({text!r})')
    browser.close()
print('\n'.join(failures) if failures else 'the Milk page works on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
