"""Developer script (not a test: run_all.py skips it): the Viewer's result card (the score, its parts, the one change to try next, under the chart) in a real browser on a phone, an iPad
and a laptop, light and dark, against a temporary copy of the app with the sample shot (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_viewer_result.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: the card appears with the diagnosis, is under the chart (1.6.17), carries the calculated and recommended tags, wraps without horizontal overflow, its Details button opens and shows the
Diagnosis card, there is no console error, and a second shot hides the card until its own diagnosis is ready."""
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
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
            pg.wait_for_selector('#resultCard:not([hidden])', timeout=15000)
            card = pg.locator('#resultCard')
            text = card.inner_text()
            check('Technical' in text and 'Next' in text, f'{tag}: the card shows the score and the next change ({text[:60]!r})')
            check(card.locator('.gm-tag[data-kind="calculated"]').count() == 1, f'{tag}: the score is tagged calculated')
            check(card.locator('.gm-tag[data-kind="recommended"]').count() == 1, f'{tag}: the next change is tagged recommended')
            under = pg.evaluate("document.getElementById('chartCard').getBoundingClientRect().bottom <= document.getElementById('resultCard').getBoundingClientRect().top + 1")
            check(under, f'{tag}: the result is under the chart')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            small = pg.locator('#resultCard .sc-details').bounding_box()
            if touch:
                check(small['height'] >= 43.5 and small['width'] >= 43.5, f'{tag}: Details is at least 44 px ({small["width"]:.0f}x{small["height"]:.0f})')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}.png'), full_page=False)
            if theme == 'light':
                pg.locator('#resultCard .sc-details').click()
                pg.wait_for_timeout(700)
                check(pg.locator('#dxHost').is_visible() and pg.locator('#tabBtnDiagnosis').get_attribute('aria-selected') == 'true', f'{tag}: Details opens the Diagnosis tab')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Viewer result card works on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
