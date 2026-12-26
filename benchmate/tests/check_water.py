"""Developer script (not a test: run_all.py skips it): the Knowledge tab's Coffee water page and the water fold-out on a Beans card in a real browser (an iPhone
and an iPad), against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_water.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)

BEANS = [{'name': 'Kenya Kirinyaga PB', 'roaster': 'Test Roasters', 'base_process': 'Washed', 'roast_level': 1, 'tasting_notes': ['Hibiscus', 'Rosehip', 'Black tea']},
         {'name': 'Colombia Manos Juntas', 'roaster': 'Test Roasters', 'base_process': 'Natural', 'fermentation': 'Anaerobic', 'tasting_notes': ['Blueberry jam', 'Mango']}]

with c.Rig() as rig, sync_playwright() as p:
    for bean in BEANS:
        body = json.dumps({'bean': {**bean, 'enabled': True, 'origins': [], 'bags': [], 'brew': {}, 'category': 'normal'}}).encode()
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    b = p.chromium.launch()
    for dev, size in (('upright', (440, 956)), ('ipad', (820, 1180))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('info'))
        pg.wait_for_selector('#writes')
        pg.wait_for_timeout(400)
        check(pg.locator('#water').count() == 0, f'{dev}: Coffee water is still on Info')
        check(all(pg.locator(f'#{i}.gm-folded').count() == 1 for i in ('writes', 'how', 'privacy')), f'{dev}: the three parts are not folded at first')
        check(pg.locator('#pages.gm-folded').count() == 0, f'{dev}: Pages must not fold')
        check(all(pg.locator(f'#{i}.gm-folded .gm-fold-sum').first.inner_text().strip() != '' and pg.locator(f'#{i} h2 svg').count() == 1 for i in ('writes', 'how', 'privacy')), f'{dev}: sentence or pictogram missing')
        check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{dev}: Info scrolls sideways when folded')
        if OUT:
            pg.screenshot(path=str(OUT / f'info-folded-{dev}.png'), full_page=True)
        pg.locator('#how .gm-fold-btn').click()
        check(pg.locator('#how.gm-folded').count() == 0 and pg.locator('#how li').first.is_visible(), f'{dev}: How it works did not open')
        pg.goto(rig.url('coffee-water'))
        pg.wait_for_selector('#water')
        pg.wait_for_timeout(400)
        check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{dev}: Coffee water scrolls sideways')
        check(pg.locator('.gm-subnav a[aria-current="page"]').inner_text().strip() == 'Coffee water', f'{dev}: the switch does not show Coffee water')
        check(pg.locator('#recipes button').count() == 4, f'{dev}: four recipes')
        if OUT:
            pg.locator('#water').screenshot(path=str(OUT / f'water-page-{dev}.png'))
        # the full backup lives in Settings -> BenchMate
        check(pg.locator('#backup').count() == 0, f'{dev}: the backup card is still on Info')
        pg.evaluate('gmOpenSettings()')
        pg.locator('#gmSetTab-app').click()
        pg.wait_for_timeout(700)
        check(pg.locator('#gmBkBtn').is_visible() and pg.locator('#gmBkBtn').get_attribute('href') == '/api/backup/download', f'{dev}: backup button missing in Settings -> BenchMate')
        check(pg.locator('#gmBkFiles').inner_text()[0].isdigit(), f'{dev}: backup facts not loaded: {pg.locator("#gmBkFiles").inner_text()}')
        check(pg.evaluate("(() => { const d = document.querySelector('dialog.gm-settings'); return d.scrollWidth <= d.clientWidth; })()"), f'{dev}: Settings scrolls sideways')
        if OUT:
            pg.screenshot(path=str(OUT / f'settings-data-{dev}.png'))
        pg.keyboard.press('Escape')
        pg.goto(rig.url('beans'))
        pg.wait_for_timeout(800)
        c.open_bean(pg)
        cards = pg.locator('details.water')
        check(cards.count() >= 1, f'{dev}: no water fold-out on a coffee')
        if cards.count():
            cards.first.locator('summary').click()
            check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{dev}: Beans scrolls sideways')
            check('Epsom' in cards.first.inner_text(), f'{dev}: grams missing')
            if OUT:
                cards.first.locator('xpath=ancestor::article').screenshot(path=str(OUT / f'water-bean-{dev}.png'))
        check(not errors, f'{dev}: page errors {errors}')
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'water ok')
sys.exit(1 if failures else 0)
