"""Developer script (not a test: run_all.py skips it): the Viewer's details tabs (Phases, Diagnosis, PID) in a real browser on a phone, an iPad and a laptop, both themes, against a temporary
copy of the app with the sample shot (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_viewer_tabs.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: three tabs below the chart, one panel visible at a time, the table in Phases, the diagnosis in Diagnosis, the PID rows in PID, the keyboard (arrows, Home, End), the chosen tab
kept after a reload, 44 px tabs on touch, no horizontal overflow, the Details button of the result card opens Diagnosis, no console error."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('phone', 440, 956, True), ('ipad', 820, 1180, True), ('laptop', 1440, 900, False)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, w, h, touch in DEVICES:
            tag = f'{dev} {theme}'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch and w < 700, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            log = c.watch(pg)
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
            c.wait_logged(pg, '#detailCard:not([hidden])', log)
            visible = lambda: [pid for pid in ('tabPhases', 'tabDiagnosis', 'tabPid') if pg.locator(f'#{pid}').is_visible()]
            check(visible() == ['tabPhases'], f'{tag}: the Phases panel alone is shown at first ({visible()})')
            check(pg.locator('#tbTable tr').count() >= 3, f'{tag}: the phase table has its rows')
            below = pg.evaluate("document.getElementById('detailCard').getBoundingClientRect().top >= document.getElementById('chartCard').getBoundingClientRect().bottom - 1")
            check(below, f'{tag}: the tabs are below the chart')
            check(pg.locator('.gm-anchors').count() == 0 and pg.locator('.gm-fold-btn').count() == 0, f'{tag}: no anchor bar and no fold chevrons any more')
            if touch:
                for b in pg.locator('#vwTabs [role="tab"]').all():
                    bb = b.bounding_box()
                    check(bb['height'] >= 43.5 and bb['width'] >= 43.5, f'{tag}: a tab is at least 44 px ({bb["width"]:.0f}x{bb["height"]:.0f})')
            pg.locator('#tabBtnPid').click()
            check(visible() == ['tabPid'] and 'Kp' in pg.locator('#pidBody').inner_text() or 'No PID value' in pg.locator('#pidBody').inner_text(), f'{tag}: the PID tab shows the PID or says none was kept')
            pg.locator('#tabBtnDiagnosis').click()
            pg.wait_for_timeout(300)
            check(visible() == ['tabDiagnosis'] and pg.locator('#dxHost').inner_text().strip() != '', f'{tag}: the Diagnosis tab shows the diagnosis')
            # keyboard: arrows, Home, End
            pg.locator('#tabBtnDiagnosis').focus()
            pg.keyboard.press('ArrowRight')
            check(pg.locator('#tabBtnPid').get_attribute('aria-selected') == 'true' and pg.evaluate("document.activeElement.id") == 'tabBtnPid', f'{tag}: ArrowRight moves to PID and focuses it')
            pg.keyboard.press('ArrowRight')
            check(pg.locator('#tabBtnPhases').get_attribute('aria-selected') == 'true', f'{tag}: the arrows wrap around')
            pg.keyboard.press('End')
            check(pg.locator('#tabBtnPid').get_attribute('aria-selected') == 'true', f'{tag}: End goes to the last tab')
            pg.keyboard.press('Home')
            check(pg.locator('#tabBtnPhases').get_attribute('aria-selected') == 'true', f'{tag}: Home goes to the first tab')
            # remembered
            pg.locator('#tabBtnDiagnosis').click()
            pg.reload(); c.wait_logged(pg, '#detailCard:not([hidden])', log)
            check(pg.locator('#tabBtnDiagnosis').get_attribute('aria-selected') == 'true', f'{tag}: the chosen tab is kept after a reload')
            # the result card's Details button
            pg.locator('#tabBtnPhases').click()
            c.wait_logged(pg, '#resultCard:not([hidden])', log)
            pg.locator('#resultCard .sc-details').click()
            pg.wait_for_timeout(600)
            check(visible() == ['tabDiagnosis'], f'{tag}: Details opens the Diagnosis tab')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.locator('#detailCard').screenshot(path=str(OUT / f'{dev}-{theme}-diagnosis.png'))
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Viewer tabs work on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
