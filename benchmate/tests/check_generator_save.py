"""Developer script (not a test: run_all.py skips it): Profiles -> the generator's last step is one card, Name, description & save, with only a Save button (no Send to
GaggiMate, no JSON); Save keeps the profile under Your profiles, where Send is. On a laptop, an iPad and an iPhone (upright), against a temporary copy of the app
(see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_generator_save.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)

with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 900)), ('ipad', (820, 1180)), ('upright', (440, 956))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('generator'))
        pg.wait_for_selector('#sec-name')
        pg.wait_for_timeout(600)
        check(pg.locator('#sec-save').count() == 0, f'{dev}: the old Save or send card is there')
        check(pg.locator('.step').count() == 3 or pg.locator('.cardHead .step').count() == 3, f'{dev}: expected three numbered steps, got {pg.locator(".step").count()}')
        check(pg.locator('#sec-name #saveGenerated').count() == 1, f'{dev}: Save is not in the Name card')
        check(pg.locator('#sendToMachine, #downloadJson, #copyJson').count() == 0, f'{dev}: a Send or JSON button is left')
        if dev == 'laptop':
            check(pg.locator('#saveGenerated').is_visible(), f'{dev}: Save not visible')   # on a narrow screen the step is folded until opened (an accordion)
        else:
            pg.locator('#sec-name .gm-fold-btn').click()
            pg.wait_for_timeout(300)
            check(pg.locator('#saveGenerated').is_visible(), f'{dev}: Save not visible after opening step 3')
        check('Name, description' in pg.locator('#sec-name h2').inner_text(), f'{dev}: title {pg.locator("#sec-name h2").inner_text()}')
        check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{dev}: scrolls sideways')
        if dev == 'upright':
            check(not pg.locator('#genSave').is_visible(), f'{dev}: the save bar shows with nothing to save')
            pg.evaluate("document.querySelector('.layout').dispatchEvent(new Event('input', {bubbles: true}))")
            pg.wait_for_timeout(200)
            check(pg.locator('#genSave').is_visible() and pg.locator('#genSend, #genJson').count() == 0, f'{dev}: the save bar should hold only Save')
        # Save keeps the profile; the saved row has Send
        pg.evaluate("document.querySelector('#saveGenerated').click()")
        pg.wait_for_timeout(1200)
        if dev == 'upright':
            pg.wait_for_timeout(4200)
            check(not pg.locator('#genSave').is_visible(), f'{dev}: the save bar stays after the save')
        check(pg.locator('.savedEdit').count() >= 1 and pg.locator('.savedSend').count() == 0, f'{dev}: the saved profile has no pencil ({pg.locator("#status").inner_text()})')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.locator('#sec-name').scroll_into_view_if_needed()
            pg.screenshot(path=str(OUT / f'generator-save-{dev}.png'))
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'generator save ok')
sys.exit(1 if failures else 0)
