"""Developer script (not a test: run_all.py skips it): Profiles -> the profiles kept here and on the machine are a pop-up on every width (after 1.5.60; a drawer on a wide screen before), in a real browser
against a temporary copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_profiles_drawer.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks on the laptop, the iPad and the phone: the pop-up is closed and out of the tab order at first, the Profiles link opens it in the middle of the screen, Esc / Close / the
scrim close it, focus returns to the link, no horizontal overflow, no console error."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('laptop', 1440, 900, False), ('ipad-land', 1180, 820, True), ('ipad', 820, 1180, True), ('phone', 440, 956, True)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)

with c.Rig() as rig, sync_playwright() as p:
    # enough saved profiles that the pop-up scrolls (its title and Close must stay in reach)
    for i in range(24):
        prof = {'label': f'Coffee {i:02d} · Bloom', 'type': 'pro', 'temperature': 93, 'phases': [{'name': 'Main', 'phase': 'brew', 'valve': 1, 'duration': 30, 'temperature': 93,
                'transition': {'type': 'instant', 'duration': 0, 'adaptive': True}, 'pump': {'target': 'pressure', 'pressure': 9, 'flow': 0}}]}
        body = json.dumps({'filename': f'coffee-{i:02d}.json', 'profile': prof}).encode()
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/profiles/generated', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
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
            pg.goto(rig.url('generator'))
            pg.wait_for_selector('#sec-profiles', state='attached', timeout=15000)
            check(pg.locator('a[data-anchor="profiles"]').is_visible(), f'{tag}: the Profiles link is shown')
            check(not pg.locator('#sec-profiles').is_visible(), f'{tag}: the pop-up is closed at first (and out of the tab order)')
            pg.locator('a[data-anchor="profiles"]').click()
            pg.wait_for_timeout(350)
            check(pg.locator('#sec-profiles').is_visible() and pg.locator('a[data-anchor="profiles"]').get_attribute('aria-expanded') == 'true', f'{tag}: the link opens the pop-up')
            box = pg.evaluate("(() => { const b = document.getElementById('sec-profiles').getBoundingClientRect(); return [b.left, b.right, b.top, b.bottom]; })()")
            check(box[0] >= 0 and box[1] <= w and box[2] >= 0 and box[3] <= h and abs((box[0] + box[1]) / 2 - w / 2) <= 2, f'{tag}: the pop-up sits in the middle, inside the screen ({box})')
            check(pg.locator('#libTitle').inner_text().strip() == 'Profiles' and pg.locator('a[data-anchor="profiles"]').inner_text().strip() == 'Profiles', f'{tag}: it is called Profiles')
            check(pg.evaluate("document.activeElement.id") == 'libClose', f'{tag}: focus goes into the pop-up')
            check(pg.locator('#savedList, .savedList').first.is_visible(), f'{tag}: the saved list is in the pop-up')
            # both lists open the same window: switching does not move or resize it
            pg.locator('.lib-seg [data-lib="machine"]').click(); pg.wait_for_timeout(300)
            other = pg.evaluate("(() => { const b = document.getElementById('sec-profiles').getBoundingClientRect(); return [b.left, b.right, b.top, b.bottom]; })()")
            check(all(abs(x - y) <= 1 for x, y in zip(box, other)), f'{tag}: the GaggiMate list has another window size ({box} {other})')
            pg.locator('.lib-seg [data-lib="saved"]').click(); pg.wait_for_timeout(300)
            # scrolled to the bottom, Close is still on top at the pop-up's top right (after 1.5.63)
            reach = pg.evaluate("""() => { const box = document.getElementById('sec-profiles'); box.scrollTop = box.scrollHeight; const b = box.getBoundingClientRect(), c = document.getElementById('libClose').getBoundingClientRect();
              const hit = document.elementFromPoint(c.left + c.width / 2, c.top + c.height / 2); return { scrolled: box.scrollTop, top: Math.round(c.top - b.top), right: Math.round(b.right - c.right), hit: !!hit && !!hit.closest('#libClose') }; }""")
            check(reach['scrolled'] > 100 and reach['top'] < 40 and reach['right'] < 40 and reach['hit'], f'{tag}: Close is not in reach at the top right once the list is scrolled ({reach})')
            pg.wait_for_timeout(100)
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{theme}-popup.png'))
            pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
            check(not pg.locator('#sec-profiles').is_visible() and pg.evaluate("document.activeElement.dataset.anchor") == 'profiles', f'{tag}: Esc closes it and focus returns to the link')
            pg.locator('a[data-anchor="profiles"]').click(); pg.wait_for_timeout(350)
            pg.locator('#libScrim').click(position={'x': 3, 'y': 3}); pg.wait_for_timeout(350)   # the corner: a full pop-up leaves only its 8 px margin on a phone
            check(not pg.locator('#sec-profiles').is_visible(), f'{tag}: the scrim closes it')
            pg.locator('a[data-anchor="profiles"]').click(); pg.wait_for_timeout(350)
            pg.locator('#libClose').click(); pg.wait_for_timeout(350)
            check(not pg.locator('#sec-profiles').is_visible(), f'{tag}: Close closes it')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the profiles pop-up works on the laptop, the iPad and the phone')
sys.exit(1 if failures else 0)
