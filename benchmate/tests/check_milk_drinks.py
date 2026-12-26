"""Developer script (not a test: run_all.py skips it): Inventory -> Milk -> Drinks, a drink made on a shot shows that shot's data from its rating (coffee, stars, dose to
yield, grind) on a laptop and an iPhone, against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to
OUT_DIR when given.

    python tests/check_milk_drinks.py [OUT_DIR]        # exit code 1 on a failure"""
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


def post(rig, path, body):
    return json.loads(urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read())


with c.Rig() as rig, sync_playwright() as p:
    post(rig, '/api/milk/cartons', {'name': 'Molk Barista', 'volume_ml': 1000, 'price': 450, 'currency': 'HUF'})
    post(rig, '/api/shots/notes', {'shot_id': 257, 'shot_ts': '2026-10-08T04:35:58Z', 'notes': {'rating': 5, 'beanType': 'Costa Rica Finca San Calletano', 'doseIn': '19', 'doseOut': '37.2', 'grindSetting': '21'}})
    post(rig, '/api/milk/shot', {'shot_id': 257, 'shot_ts': '2026-10-08T04:35:58Z', 'drink': 'cappuccino', 'open_new': True})
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 900)), ('upright', (440, 956))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('milk'))
        pg.wait_for_selector('#drinks .drink')
        pg.wait_for_function("document.querySelector('#drinks .shotline')?.textContent.includes('Costa Rica')", timeout=15000)
        line = pg.locator('#drinks .shotline').first.inner_text().replace('\xa0', ' ')
        check(line.endswith('shot #257') and 'Costa Rica Finca San Calletano' in line and '★ 5' in line and '19 g → 37.2 g' in line and 'grind 21' in line, f'{dev}: the shot line is {line!r}')
        check(pg.locator('#drinks [data-undo]').count() == 1, f'{dev}: the Undo button is gone')
        check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'{dev}: scrolls sideways')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.locator('#drinksPanel').screenshot(path=str(OUT / f'milk-drinks-{dev}.png'))
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'milk drinks ok')
sys.exit(1 if failures else 0)
