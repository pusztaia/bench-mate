"""Developer script (not a test: run_all.py skips it): the Dashboard's three chart lanes on an iPad, upright and sideways, against a
temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). It checks that
- the lanes are in sync: every lane's drawing is exactly as large as its box (no lane is shrunk or shifted against the others),
- the scales follow the data (an idle machine: 0-2 bar, not 0-12),
Pictures go to OUT_DIR when given.

    python tests/check_dash_charts.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
LANES_JS = """() => ['pf', 'temp', 'w'].map(id => { const s = document.getElementById('plot-' + id), r = s.getBoundingClientRect(), vb = s.viewBox.baseVal;
  return { id, w: r.width, h: r.height, vw: vb.width, vh: vb.height, ticks: [...s.querySelectorAll('text')].map(t => t.textContent) }; })"""

with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for dev, (w, h) in (('portrait', (820, 1180)), ('landscape', (1180, 820))):
        for view in ('instruments',):
            tag = f'{dev} {view}'
            ctx = b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=True, has_touch=True)
            ctx.add_init_script(c.theme_script('light'))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.goto(rig.url('index'))
            pg.locator('#showLive').click()   # idle, the last shot stands there first (1.6.17)
            pg.wait_for_timeout(6000)
            pg.wait_for_timeout(1800)
            lanes = pg.evaluate(LANES_JS)
            for ln in lanes:
                check(abs(ln['w'] - ln['vw']) <= 1.5 and abs(ln['h'] - ln['vh']) <= 1.5, f'{tag}: the {ln["id"]} lane is drawn at {ln["vw"]:.0f}x{ln["vh"]:.0f} in a {ln["w"]:.0f}x{ln["h"]:.0f} box (out of sync)')
            check(len({round(ln['w']) for ln in lanes}) == 1, f'{tag}: the lanes are not equally wide')
            pf = lanes[0]['ticks']
            check('12' not in pf and '2.0' in pf, f'{tag}: an idle machine has a 0-2 pressure scale, not {pf}')
            check(not errors, f'{tag}: page errors {errors[:2]}')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'dash-{dev}-{view}.png'))
            ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the lanes are in sync, the scales follow the data, no page errors')
sys.exit(1 if failures else 0)
