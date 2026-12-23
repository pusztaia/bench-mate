"""Developer script (not a test: run_all.py skips it): the Profiles studio in three panes (1.5) in a real browser on a laptop, an iPad sideways and upright and a phone, light and dark, against a temporary
copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_profiles_panes.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: from 1180 px wide the coffee, the flavour (radar and values) and the result (figures, curve, name and Save) are three columns, side by side and in that order, the result stays in view when the page
scrolls, and Save is in the result; narrower everything is one column (the steps fold on a phone and an iPad upright); no horizontal overflow; no console error."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('laptop', 1440, 900, False), ('ipad-sideways', 1180, 820, True), ('ipad-upright', 820, 1180, True), ('phone', 440, 956, True)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)
X = "(id) => { const r = document.getElementById(id).getBoundingClientRect(); return { x: r.x, y: r.y, r: r.right, w: r.width }; }"

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, w, h, touch in DEVICES:
            tag = f'{dev} {theme}'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            pg.goto(rig.url('generator'))
            pg.wait_for_selector('#sec-coffee', timeout=15000)
            pg.wait_for_timeout(1200)
            coffee, radar, flavour, curve, name = (pg.evaluate(X, i) for i in ('sec-coffee', 'sec-radar', 'sec-flavour', 'sec-curve', 'sec-name'))
            if w >= 1180:
                check(coffee['r'] <= radar['x'] + 2 and radar['r'] <= curve['x'] + 2, f'{tag}: three columns in the order coffee | flavour | result')
                check(abs(radar['x'] - flavour['x']) <= 2 and abs(curve['x'] - name['x']) <= 2, f'{tag}: the radar and the values share a column, the curve and the name share one')
                check(flavour['y'] >= radar['y'] + 100, f'{tag}: the values come after the radar')
                check(name['y'] > curve['y'], f'{tag}: Save (the name card) is in the result, under the curve')
                pg.evaluate('window.scrollTo(0, 500)')
                pg.wait_for_timeout(300)
                after = pg.evaluate(X, 'sec-curve')
                check(after['y'] >= 0 and after['y'] <= 120, f'{tag}: the result stays in view when the page scrolls ({after["y"]:.0f})')
            else:
                check(abs(coffee['x'] - radar['x']) <= 2 and abs(radar['x'] - curve['x']) <= 2, f'{tag}: one column')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not errors, f'{tag}: console errors {errors[:2]}')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'))
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Profiles studio works in three panes on the laptop and the iPad sideways, in one column elsewhere')
sys.exit(1 if failures else 0)
