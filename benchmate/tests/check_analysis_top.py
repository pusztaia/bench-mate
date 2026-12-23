"""Developer script (not a test: run_all.py skips it): the top of Shots -> Analysis (2026-11-27): the head row (title, Viewer | Analysis | Insights, the Sync icon after
the switch) with the Shot | Compare | Statistics switch at its left (after 1.5.58: one row), the idle sync line and the old note gone, then the tool row and the list's table right under them, on a laptop,
an iPad sideways and an iPad upright, against a temporary copy of the app with the sample shots (see capture_pages.py; the real machine, the Pi and data/ are never
touched). Pictures go to OUT_DIR when given.

    python tests/check_analysis_top.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)

with c.Rig() as rig, sync_playwright() as p:
    sample_data.seed(rig.copy / 'data', rig.port)
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 900)), ('ipad-sideways', (1180, 820)), ('ipad-upright', (820, 1180))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('shot-analysis'))
        pg.wait_for_selector('#viewSwitch')
        pg.wait_for_timeout(2500)
        check(pg.locator('#archiveInfo').count() == 0 and 'Analysis reads the shots synced here' not in pg.content(), f'{dev}: the note under the row is still there')
        check(pg.evaluate("document.getElementById('status').textContent.trim() === '' && getComputedStyle(document.getElementById('status')).display === 'none'"), f'{dev}: the idle sync line is not hidden: {pg.locator("#status").inner_text()!r}')
        m = pg.evaluate("""() => { const r = e => (typeof e === 'string' ? document.getElementById(e) : e).getBoundingClientRect(), head = r(document.querySelector('.gm-toprow')),
          sw = r('viewSwitch'), sync = r('syncBtn'), nav = r(document.querySelector('.gm-subnav')), tools = r('navBar'), list = r('stList');
          return { sw, sync, head, nav, tools, list, over: document.documentElement.scrollWidth > innerWidth + 1 }; }""")
        check(not m['over'], f'{dev}: scrolls sideways')
        check(m['sync']['top'] >= m['head']['top'] - 1 and m['sync']['bottom'] <= m['head']['bottom'] + 1, f'{dev}: the Sync icon is not in the head row')
        if size[0] >= 1000:
            check(m['sync']['left'] > m['nav']['right'], f'{dev}: the Sync icon is not after the page switch')
        check(m['sw']['top'] >= m['head']['top'] - 1 and m['sw']['bottom'] <= m['head']['bottom'] + 1 and (m['nav']['right'] < m['sw']['left'] if size[0] >= 1000 else m['sw']['right'] < m['nav']['left']), f'{dev}: the Shot | Compare | Statistics switch is not in the head row (from 1000 px right after the page switch, below it at the left)')
        check(m['head']['bottom'] <= m['tools']['top'] + 1 and m['tools']['top'] < m['head']['bottom'] + 30, f'{dev}: the tool row does not follow the head row (head bottom {m["head"]["bottom"]:.0f}, tools top {m["tools"]["top"]:.0f})')
        check(m['list']['top'] < m['tools']['bottom'] + 30, f'{dev}: the table does not start right under the tool row (list top {m["list"]["top"]:.0f}, tools bottom {m["tools"]["bottom"]:.0f})')
        # the switch works
        pg.click('#viewSwitch button[data-view="stats"]')
        pg.wait_for_timeout(300)
        check(pg.locator('#statsView').is_visible() and not pg.locator('#listView').is_visible(), f'{dev}: the switch does not change the view')
        pg.click('#viewSwitch button[data-view="shot"]')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.screenshot(path=str(OUT / f'analysis-top-{dev}.png'))
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'analysis top ok')
sys.exit(1 if failures else 0)
