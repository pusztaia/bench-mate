"""Developer script (not a test: run_all.py skips it): Shots -> Analysis -> Compare, the table shows the ground coffee and the grind of each shot (from its rating
note) with the difference to the first one, on a laptop and an iPad, against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are
never touched). Pictures go to OUT_DIR when given.

    python tests/check_compare_table.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
FIX = Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json'


def post(rig, path, body):
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()


with c.Rig() as rig, sync_playwright() as p:
    # a second shot: the same curve, another id and time
    d = json.loads(FIX.read_text(encoding='utf-8'))
    d['shot'].update(id=258, timestamp=d['shot']['timestamp'] + 3600, timestamp_iso_utc='2026-10-08T05:35:58Z')
    (rig.copy / 'data' / 'shots' / 'shot-000258.json').write_text(json.dumps(d), encoding='utf-8')
    post(rig, '/api/shots/notes', {'shot_id': 257, 'shot_ts': '2026-10-08T04:35:58Z', 'notes': {'rating': 4, 'doseIn': '19', 'grindSetting': '21'}})
    post(rig, '/api/shots/notes', {'shot_id': 258, 'shot_ts': '2026-10-08T05:35:58Z', 'notes': {'rating': 5, 'doseIn': '18,5', 'grindSetting': '20.5'}})
    time.sleep(0.3)
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 900)), ('ipad', (1180, 820))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('shot-analysis') + '#view=compare&cmp=shot-000257.json,shot-000258.json')
        pg.wait_for_selector('#cmpTable tbody tr', timeout=20000)
        pg.wait_for_timeout(800)
        rows = pg.evaluate("[...document.querySelectorAll('#cmpTable tbody tr')].map(tr => [...tr.children].map(td => td.textContent.replace(/\s+/g, ' ').trim()))")
        labels = [r[0] for r in rows]
        check(labels[:2] == ['Ground coffee g', 'Grind'], f'{dev}: the first rows are {labels[:3]}')
        if len(rows) > 1:
            check(rows[0][1] == '19.0' and rows[0][2].startswith('18.5') and '-0.5' in rows[0][2], f'{dev}: ground coffee row {rows[0]}')
            check(rows[1][1] == '21' and rows[1][2].startswith('20.5') and '-0.5' in rows[1][2], f'{dev}: grind row {rows[1]}')
        check('Time s' in labels, f'{dev}: the other figures are gone')
        check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'{dev}: scrolls sideways')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.locator('#cmpTable').scroll_into_view_if_needed()
            pg.screenshot(path=str(OUT / f'compare-table-{dev}.png'))
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'compare table ok')
sys.exit(1 if failures else 0)
