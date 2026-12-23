"""Developer script (not a test: run_all.py skips it): the Knowledge tab (the flavour wheel and Coffee water) in the top bar, in a real browser, on an iPhone 16 Pro Max
(portrait, landscape), an iPad 10th gen, a laptop and a narrow 360 px phone, both themes, against a temporary copy of the app (capture_pages.Rig).
Every tab is inside the bar and at least 44 px on a finger; on the 440 px iPhone the tabs fit without scrolling; on the 360 px phone the bar scrolls
and the current tab is in view; the Knowledge tab opens the flavour wheel and is current there and on Coffee water; Inventory has no Knowledge.
Pictures go to OUT_DIR when given.

    python tests/check_library_nav.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
DEVICES = (('iphone', (440, 956)), ('iphone-land', (956, 440)), ('ipad', (820, 1180)), ('laptop', (1280, 900)), ('narrow', (360, 780)))
TABS = """() => [...document.querySelectorAll('.gm-nav a')].filter(a => getComputedStyle(a).display !== 'none').map(a => {
  const r = a.getBoundingClientRect(), n = a.closest('.gm-nav').getBoundingClientRect();
  return {label: a.textContent.trim(), cur: a.getAttribute('aria-current') === 'page', h: r.height, inside: r.left >= n.left - 1 && r.right <= n.right + 1};
})"""

with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in DEVICES:
            mob = size[0] < 1000
            ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=mob, has_touch=mob)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            for page, current in (('beans', 'Inventory'), ('knowledge', 'Knowledge'), ('coffee-water', 'Knowledge')):
                tag = f'{dev} {theme} {page}'
                pg.goto(rig.url(page))
                pg.wait_for_selector('.gm-nav a', state='attached')
                pg.wait_for_timeout(300)
                phone = size[0] <= 760 or size[1] <= 520
                if phone:
                    check(not pg.locator('.gm-nav').is_visible(), f'{tag}: the menu is closed')
                    pg.click('.gm-menu-btn')
                tabs = pg.evaluate(TABS)
                labels = [t['label'] for t in tabs]
                want = ['Dashboard', 'Shots', 'Profiles', 'Inventory', 'Knowledge', 'Diagnose', 'Info']
                check(labels == want, f'{tag}: tabs {labels}')
                check([t['label'] for t in tabs if t['cur']] == [current], f'{tag}: current tab {[t["label"] for t in tabs if t["cur"]]}')
                check(all(t['inside'] for t in tabs if t['cur']), f'{tag}: the current tab is in view')
                check(all(t['inside'] for t in tabs), f'{tag}: every tab fits')
                if phone:
                    check(pg.locator('.gm-menu-settings').is_visible() and not pg.locator('#settingsBtn').is_visible(), f'{tag}: Settings is in the menu')
                    pg.keyboard.press('Escape')
                    check(not pg.locator('.gm-nav').is_visible(), f'{tag}: Escape closes the menu')
                if mob:
                    check(all(t['h'] >= 44 for t in tabs), f'{tag}: 44 px tabs {[(t["label"], round(t["h"])) for t in tabs if t["h"] < 44]}')
                check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
                subnav = pg.locator('.gm-subnav[aria-label="Inventory"]')
                if page == 'beans':
                    check('Knowledge' not in subnav.inner_text(), f'{tag}: no Knowledge in Inventory')
                else:
                    check(subnav.count() == 0, f'{tag}: no Inventory switch on the Knowledge pages')
                if OUT and theme == 'light' or OUT and dev in ('iphone', 'narrow'):
                    OUT.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(OUT / f'{page}-{dev}-{theme}.png'))
            # the Knowledge tab opens the flavour wheel
            pg.goto(rig.url('beans'))
            pg.wait_for_selector('.gm-nav a', state='attached')
            if size[0] <= 760 or size[1] <= 520:
                pg.click('.gm-menu-btn'); pg.click('.gm-menu-settings')
                check(pg.locator('#settingsBtn').count() == 1 and pg.locator('.gm-settings').is_visible(), f'{dev} {theme}: the menu opens Settings')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                check(pg.evaluate("document.activeElement.classList.contains('gm-menu-btn')"), f'{dev} {theme}: the focus returns to the menu button')
                pg.click('.gm-menu-btn')
            pg.locator('.gm-nav a', has_text='Knowledge').click()
            pg.wait_for_url('**/knowledge.html')
            check(not errors, f'{dev} {theme}: page errors {errors[:2]}')
            ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'Knowledge is a top-bar tab (the flavour wheel and Coffee water), on every device')
sys.exit(1 if failures else 0)
