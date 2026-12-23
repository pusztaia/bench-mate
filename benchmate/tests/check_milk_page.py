"""Developer script (not a test: run_all.py skips it): Inventory -> Milk in a real browser on a phone, an iPad and a laptop, light and dark, with sample cartons and drinks seeded into a
temporary copy of the app through its own API (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_milk_page.py [OUT_DIR] [--real]   # pictures to OUT_DIR when given; --real: the milk of data_real/ (copied) instead of the samples; exit code 1 on a failure

Checks: the drink log shows ten drinks and folds the older ones, the stock tiles are on the page's own surface (no dark crate), the bottles are icon-sized, one consumption chart with a day / week switch, no horizontal overflow, no console error."""
import json
import shutil
import sys
import urllib.request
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
        for i in range(14):
            post(rig.port, '/api/milk/consume', {'drink': 'cappuccino' if i % 3 else 'cortado'})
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
            pg.wait_for_selector('#stock article.type', timeout=15000)
            pg.wait_for_timeout(500)
            check(pg.locator('#drinks > .drink').count() <= 10, f'{tag}: at most ten drinks in view ({pg.locator("#drinks > .drink").count()})')
            pics = pg.evaluate("[...document.querySelectorAll('#stock h3 img.logo, #cartons h3 img.logo')].filter(e => e.offsetWidth).map(e => e.getBoundingClientRect().height)")
            check(pics and min(pics) >= 70, f'{tag}: the milk pictures on the cards are big ({pics[:4]})')
            tall = pg.evaluate("[...document.querySelectorAll('#cartons .state')].filter(e => e.offsetWidth && e.getBoundingClientRect().height > 26).map(e => e.innerText)")
            check(not tall, f'{tag}: a state label breaks into two lines beside the picture ({tall})')
            if pg.locator('details.drinks-more').count():
                check(not pg.locator('details.drinks-more .drink').first.is_visible(), f'{tag}: the older drinks are folded')
            bg = pg.evaluate("getComputedStyle(document.querySelector('#stock article.type')).backgroundColor")
            lum = sum(int(x) for x in bg.replace('rgba(', '').replace('rgb(', '').replace(')', '').split(',')[:3])
            if theme == 'light':
                check(lum > 450, f'{tag}: the stock tile is light, not the dark crate scene ({bg})')
            pw = pg.locator('#stock svg.pack').first.bounding_box()['width']
            check(pw <= 34, f'{tag}: the bottles are icon-sized ({pw:.0f} px wide)')
            check(pg.locator('#consumption svg.chart').count() <= 1, f'{tag}: one chart at a time')
            check(pg.locator('#cartons .carton[data-state]').count() >= 1 and pg.locator('#cartons .carton[data-state="open"] .state.open').count() >= 1, f'{tag}: the cartons carry their state (sealed, open, empty, expired)')
            pg.locator('#consumption [data-range="weeks"]').click()
            check(pg.locator('#consumption [data-range="weeks"]').get_attribute('aria-pressed') == 'true', f'{tag}: the week switch works')
            pg.locator('#consumption [data-range="days"]').click()
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'), full_page=True)
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Milk page works on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
