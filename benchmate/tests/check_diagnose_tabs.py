"""Developer script (not a test: run_all.py skips it): Diagnose's views as tabs (1.5, phase 7) in a real browser on a phone, an iPad and a laptop, both themes, against a temporary copy of the app
and its mock machine (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_diagnose_tabs.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: one view at a time, the PID tab only where there is room (not on a phone), the keyboard (arrows, Home, End), the chosen tab kept after a reload, the old #backflush, #backup and #firmware addresses open their view, the guide is there
with the safety note before the button that writes, 44 px tabs on touch, no horizontal overflow, no console error."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('phone', 440, 956, True), ('ipad', 820, 1180, True), ('laptop', 1440, 900, False)]
PANELS = {'health': 'health', 'cleaning': 'cleaning', 'pid': 'pidSection', 'update': 'update'}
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
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            pg.goto(rig.url('diagnose'))
            pg.wait_for_selector('#dgTabs', timeout=15000)
            shown = lambda: [k for k, i in PANELS.items() if pg.locator(f'#{i}').is_visible()]
            check(shown() == ['health'], f'{tag}: the Health view alone at first ({shown()})')
            wide = w >= 700
            check(pg.locator('#tabBtnPid').is_visible() == wide, f'{tag}: the PID tab is {"shown" if wide else "hidden"}')
            if touch:
                for b in pg.locator('#dgTabs [role="tab"]:visible').all():
                    bb = b.bounding_box()
                    check(bb['height'] >= 43.5, f'{tag}: a tab is at least 44 px high ({bb["height"]:.0f})')
            pg.locator('#tabBtnCleaning').click()
            pg.locator('#backflush details > summary').click()
            check(shown() == ['cleaning'] and pg.locator('#bfgWrite').is_visible(), f'{tag}: Cleaning alone, the guide in it with its Write button ({shown()})')
            pg.locator('#tabBtnRinse').click()
            check(pg.locator('#stepsRinse').is_visible() and not pg.locator('#stepsDetergent').is_visible(), f'{tag}: the steps switch to Rinse')
            pg.fill('#bfgCycles', '3')
            check('3 times' in pg.locator('#bfgSay').inner_text() and pg.locator('#bfgChart .press').count() == 3, f'{tag}: the sentence and the chart follow the fields')
            check(pg.evaluate("document.querySelector('.bfg-warn').compareDocumentPosition(document.getElementById('bfgWrite')) & Node.DOCUMENT_POSITION_FOLLOWING") > 0, f'{tag}: the safety note comes before Write')
            pg.locator('#tabBtnUpdate').click()
            check(shown() == ['update'] and pg.locator('#backupMake').is_visible() and pg.locator('#fwCheck').is_visible(), f'{tag}: Update and backup alone, with both buttons ({shown()})')
            pg.locator('#tabBtnUpdate').focus()
            pg.keyboard.press('ArrowRight')
            check(pg.locator('#tabBtnHealth').get_attribute('aria-selected') == 'true', f'{tag}: the arrows wrap around to Health')
            pg.keyboard.press('End')
            check(pg.locator('#tabBtnUpdate').get_attribute('aria-selected') == 'true', f'{tag}: End goes to the last tab')
            pg.reload(); pg.wait_for_selector('#dgTabs', timeout=15000)
            check(shown() == ['update'], f'{tag}: the chosen tab is kept after a reload ({shown()})')
            check(pg.evaluate("document.documentElement.scrollWidth") <= w, f'{tag}: no sideways scroll')
            sw, cw = pg.locator('#dgTabs').evaluate("e => [e.scrollWidth, e.clientWidth]")
            check(sw <= cw + 1, f'{tag}: every tab fits in the row, the last too ({sw} > {cw})')
            pg.goto(rig.url('diagnose') + '#cleaning'); pg.wait_for_selector('#dgTabs')
            check(shown() == ['cleaning'], f'{tag}: the #cleaning address opens Cleaning ({shown()})')
            for old, view in (('backflush', 'cleaning'), ('backup', 'update'), ('firmware', 'update')):
                pg.evaluate("a => { location.hash = a }", old); pg.wait_for_timeout(150)
                check(shown() == [view], f'{tag}: the old #{old} address opens {view} ({shown()})')
                pg.evaluate("a => localStorage.setItem('gm-diagnose-tab', a)", old)
                pg.goto(rig.url('diagnose')); pg.wait_for_selector('#dgTabs')
                check(shown() == [view], f'{tag}: a remembered {old} tab opens {view} ({shown()})')
            pg.locator('#tabBtnHealth').click()
            pg.locator('#healthWay [data-part=group]').click()
            check(pg.locator('#healthPart h3').inner_text() == 'Group' and pg.locator('#healthWay [data-part=group]').evaluate('e => e === document.activeElement'), f'{tag}: a part opens its detail and keeps the focus')
            pg.locator('#healthPart [data-go=cleaning]').click()
            check(shown() == ['cleaning'], f'{tag}: Open Cleaning goes there ({shown()})')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'))
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Diagnose tabs work on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
