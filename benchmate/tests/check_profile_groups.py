"""Developer script (not a test: run_all.py skips it): Your profiles -> Saved here by coffee in a real browser (an iPhone and an iPad), against a temporary copy of
the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_profile_groups.py [OUT_DIR]        # exit code 1 on a failure"""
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
PROFILES = [  # oldest first: the file's time is its change time
    ('eth-v2-old', 'Ethiopia Halo Beriti - Scale V2'), ('kenya-kii', 'Kenya Kii AA - Scale V1'), ('eth-bd', 'Ethiopia Halo Beriti · Bloom & Decline'),
    ('eth-v2', 'Ethiopia Halo Beriti - Scale V2'), ('cr-old', 'Costa Rica Finca San Calletano · Modern Sweet'), ('cr-new', 'Costa Rica Finca San Calletano · Modern Sweet'),
    ('imp', 'Imp Manos Juntas 18.5g 43g g10 94.5C Scale'), ('pid', 'PID Calibration v2.1')]


def seed(rig, file, label):
    p = {'label': label, 'type': 'pro', 'temperature': 90, 'description': '', 'phases': [{'name': 'A', 'phase': 'brew', 'valve': 1, 'duration': 10, 'temperature': 90, 'transition': {'type': 'instant', 'duration': 0, 'adaptive': True}, 'pump': {'target': 'flow', 'pressure': 0, 'flow': 2}}]}
    body = json.dumps({'filename': f'{file}.json', 'profile': p}).encode()
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/profiles/generated', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    time.sleep(0.05)


with c.Rig() as rig, sync_playwright() as p:
    for f, l in PROFILES:
        seed(rig, f, l)
    b = p.chromium.launch()
    for dev, size in (('upright', (440, 956)), ('ipad', (820, 1180))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.goto(rig.url('generator'))
        pg.wait_for_selector('#savedList li.coffeeHead', state='attached')
        pg.locator('a[data-anchor="profiles"]').click()   # the list is in the Profiles pop-up (after 1.5.60)
        pg.wait_for_selector('#savedList li.coffeeHead')
        pg.wait_for_timeout(500)
        heads = pg.locator('#savedList li.coffeeHead span:first-child').all_inner_texts()
        check(heads == ['Costa Rica Finca San Calletano', 'Ethiopia Halo Beriti', 'Kenya Kii AA'], f'{dev}: headings {heads}')
        check(pg.locator('#savedList li.older').count() == 2 and pg.locator('#savedList li.older:visible').count() == 0, f'{dev}: older versions are folded')
        toggles = pg.locator('#savedList .verToggle')
        check(toggles.count() == 2 and 'versions' in toggles.first.inner_text(), f'{dev}: two toggles')
        check(toggles.first.bounding_box()['height'] >= 23.5, f'{dev}: the toggle is tall enough')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.locator('#savedList').screenshot(path=str(OUT / f'{dev}-folded.png'))
        toggles.first.click()
        check(pg.locator('#savedList li.older:visible').count() == 1 and toggles.first.get_attribute('aria-expanded') == 'true', f'{dev}: a tap shows the older version')
        # the older version has its own buttons and the Edit opens that file
        old = pg.locator('#savedList li.older:visible')
        check(old.locator('.savedEdit').count() == 1 and old.locator('.savedSend').count() == 0, f'{dev}: older version has only the pencil')
        if OUT:
            pg.locator('#savedList').screenshot(path=str(OUT / f'{dev}-open.png'))
        toggles.first.click()
        check(pg.locator('#savedList li.older:visible').count() == 0, f'{dev}: a second tap folds it')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: horizontal overflow')
        check(not errors, f'{dev}: console errors {errors[:2]}')
        ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the saved profiles are grouped on the iPhone and the iPad')
sys.exit(1 if failures else 0)
