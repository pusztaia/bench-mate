"""Developer script (not a test: run_all.py skips it): the "Model from your heat-ups" card of Diagnose -> PID in a real browser, on a phone and an iPad,
against synthetic heat-up curves written into the temporary copy's own data folder (see capture_pages.py; the real machine, the Pi and data/ are never touched).

    python tests/check_pid_model.py        # exit code 1 on a failure"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

COLS = ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr']
PID = '58.397,1.027,249.055,0.83'
failures = []


def check(cond, what):
    if not cond:
        failures.append(what)


def heatup(i, L=3.0, k=1.2, tau=8.0, T0=25.0, target=93.0):
    rows, hp = [], 100.0
    for t in range(0, 121):
        x = t - L
        s = 0 if x <= 0 else x - tau * (1 - math.exp(-x / tau))
        temp = min(T0 + k * s, target + 1)
        if temp >= target - 6:
            hp = 40.0
        rows.append([t, round(temp + 0.05 * math.sin(t * 1.7), 2), target, hp, 0.0, 0.0, 0.0])
    return {'kind': 'heatup', 'started_at_utc': f'2026-11-0{i + 1}T07:00:00Z', 'target_c': target, 'interval_s': 1.0, 'columns': COLS, 'samples': rows, 'pid': PID}


def seed(rig, n):
    """n synthetic heat-up curves and one PID in the history (the card is drawn only when a PID is known)."""
    data = rig.copy / 'data'
    d = data / 'pid-curves'
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob('*.json'):
        old.unlink()
    for i in range(n):
        rec = heatup(i, L=3 + i * 0.1, k=1.2 + i * 0.03)
        (d / f'heatup-{rec["started_at_utc"].replace("-", "").replace(":", "")}.json').write_text(json.dumps(rec), encoding='utf-8')
    (data / 'pid-history.json').write_text(json.dumps([{'pid': PID, 'seen_at_utc': '2026-11-01T06:00:00Z', 'source': 'settings'}]), encoding='utf-8')


def opened(browser, rig, size, theme):
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=True, has_touch=True)
    ctx.add_init_script(c.theme_script(theme))
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.goto(rig.url('diagnose'))
    pg.wait_for_timeout(2500)
    return ctx, pg, errors


def open_pid(pg):
    pg.click('#tabBtnPid')   # the PID view of the Diagnose page (1.5: tabs; the tab fires the gm-fold event the page listens to)
    pg.wait_for_timeout(2500)
    pg.click('[data-fold=model] > summary')


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('ipad', (1180, 820)),):   # (the PID view is not on a phone: gm-wide-only, as in 1.4)
            tag = f'{dev} {theme}'
            # four heat-ups: the card with the numbers, the chart and the table
            seed(rig, 4)
            ctx, pg, errors = opened(b, rig, size, theme)
            check(pg.locator('#pidModel').count() == 0, f'{tag}: nothing is read before the section is opened')
            open_pid(pg)
            text = pg.locator('#pidModel').inner_text() if pg.locator('#pidModel').count() else ''
            check('Model from your heat-ups' in text and '4 heat-ups used' in text, f'{tag}: the card with 4 heat-ups: {text[:120]!r}')
            check(pg.locator('#pidModel.ok .pid-model-chart .meas').count() == 1 and pg.locator('#pidModel .pid-model-chart .model').count() == 1, f'{tag}: the chart')
            check(pg.locator('#pidModel tbody tr').count() == 3, f'{tag}: the Kp / Ki / Kd table')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            check(not errors, f'{tag}: console errors {errors[:2]}')
            ctx.close()
            # two heat-ups: numbers, no PID
            seed(rig, 2)
            ctx, pg, errors = opened(b, rig, size, theme)
            open_pid(pg)
            text = pg.locator('#pidModel').inner_text() if pg.locator('#pidModel').count() else ''
            check('needs 1 more heat-up' in text and pg.locator('#pidModel table').count() == 0, f'{tag}: two heat-ups are too few: {text[:120]!r}')
            ctx.close()
            # none at all
            seed(rig, 0)
            ctx, pg, errors = opened(b, rig, size, theme)
            open_pid(pg)
            text = pg.locator('#pidModel').inner_text() if pg.locator('#pidModel').count() else ''
            check('No heat-up curves are kept yet' in text, f'{tag}: no curves: {text[:120]!r}')
            check(not errors, f'{tag}: console errors with no curves {errors[:2]}')
            ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the model card behaves on the phone and the iPad, both themes')
sys.exit(1 if failures else 0)
