"""Developer script (not a test: run_all.py skips it): the Beans editor's Bags (a table from 1041 px, a card per bag below) never scrolls sideways, and the bag in use with a
price of its own shows it, on a desktop, both iPad sides and both iPhone sides, against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and
data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_bag_table.py [OUT_DIR]        # exit code 1 on a failure"""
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
BEAN = {'name': 'Two bags', 'roaster': 'R', 'price': 4200, 'currency': 'HUF', 'pack_weight_g': 250,
        'bags': [{'weight_g': 250, 'roast_date': '2026-11-01', 'status': 'empty'}, {'weight_g': 250, 'price': 4900, 'roast_date': '2026-12-01', 'status': 'open'}]}

with c.Rig() as rig, sync_playwright() as p:
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': BEAN}).encode(),
                                                  headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    b, wk = p.chromium.launch(), p.webkit.launch()   # the narrow phone in WebKit, the iPhone's engine
    for dev, size, touch in (('desktop', (1280, 800), False), ('narrowest-table', (1041, 800), False), ('ipad-l', (1180, 820), True), ('ipad', (820, 1180), True),
                             ('upright', (440, 956), True), ('narrow', (393, 852), True), ('sideways', (956, 440), True)):
        ctx = (wk if dev == 'narrow' else b).new_context(viewport={'width': size[0], 'height': size[1]}, is_mobile=touch, has_touch=touch)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('beans'))
        pg.wait_for_selector('[data-act="edit"]', state='attached', timeout=10000)
        pg.evaluate("document.querySelector('[data-act=\"edit\"]').click()")
        pg.wait_for_selector('#bagRows input[data-k="price"]', timeout=8000)
        pg.locator('.bags-table').scroll_into_view_if_needed()
        pg.wait_for_timeout(300)
        m = pg.evaluate("""() => { const t = document.querySelector('.bags-table'), i = [...document.querySelectorAll('#bagRows input[data-k="price"]')];
          return { client: t.clientWidth, scroll: t.scrollWidth, values: i.map(x => x.value), ph: i.map(x => x.placeholder) }; }""")
        check(m['scroll'] <= m['client'] + 1, f'{dev}: the bags need a sideways scroll bar {m}')
        check(m['values'] == ['', '4900'] and m['ph'] == ['4200', '4200'], f'{dev}: the bag prices {m}')
        out = pg.evaluate("""() => [...document.querySelectorAll('#bagRows input, #bagRows select, #bagRows .cp-open')].filter(e => e.offsetWidth).filter(e => {
          const r = e.getBoundingClientRect(), c = e.closest('td').getBoundingClientRect(); return r.left < c.left - 1 || r.right > c.right + 1; }).map(e => e.dataset.k || e.textContent)""")
        check(not out, f'{dev}: a field runs into the next one {out}')
        # the weight is chosen in the sheet: a usual size, or any other
        weight = '#bagRows tr[data-i="1"] input[data-k="weight_g"]'
        pg.click(weight + ' + .cp-open'); pg.click('#cpSheet[open] .cp-row[data-id="500"]')
        check(pg.input_value(weight) == '500', f'{dev}: 500 g was not taken')
        pg.click(weight + ' + .cp-open'); pg.fill('#cpSheet .cp-own input', '340'); pg.click('#cpSheet .cp-own button')
        check(pg.input_value(weight) == '340' and pg.locator(weight + ' + .cp-open').inner_text() == '340 g', f'{dev}: an own weight was not taken')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.screenshot(path=str(OUT / f'bags-{dev}.png'))
        ctx.close()
    b.close(); wk.close()
print('FAIL: ' + '; '.join(failures) if failures else 'bag table ok')
sys.exit(1 if failures else 0)
