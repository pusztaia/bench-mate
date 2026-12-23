"""Developer script (not a test: run_all.py skips it): the grouped Settings dialog in a real browser (an iPhone upright, a sideways iPhone, an iPad, a desktop),
against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_settings_structure.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
DEVICES = (('upright', (440, 956), True), ('sideways', (956, 440), True), ('ipad', (820, 1180), True), ('desktop', (1400, 1000), False))
ORDER = ['gaggimate', 'coffee', 'ai', 'telegram', 'appearance', 'location', 'data']

with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for dev, size, mobile in DEVICES:
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=mobile, has_touch=mobile)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.goto(rig.url('beans'))
        pg.wait_for_timeout(1000)
        pg.evaluate("try{localStorage.removeItem('gm-settings-tab')}catch(e){}")
        pg.click('#settingsBtn') if pg.locator('#settingsBtn').is_visible() else (pg.click('.gm-menu-btn'), pg.click('.gm-menu-settings'))
        pg.wait_for_timeout(500)
        tabs = pg.eval_on_selector_all('.gm-set-tab', 'els => els.map(e => e.dataset.tab)')
        check(tabs == ORDER, f'{dev}: the order of the tabs {tabs}')
        check(pg.locator('.gm-set-tab[aria-selected="true"]').get_attribute('data-tab') == 'gaggimate', f'{dev}: the first tab opens first')
        titles = pg.locator('.gm-set-grp')
        phone = pg.evaluate('innerWidth') <= 640
        if phone:
            check(all(not titles.nth(i).is_visible() for i in range(titles.count())), f'{dev}: no group titles on a phone')
        else:
            check(titles.all_inner_texts() == ['Machine', 'Services', 'This device', 'This server'], f'{dev}: group titles {titles.all_inner_texts()}')
            check(pg.locator('.gm-set-nav [role=presentation]').count() == 4, f'{dev}: titles are presentation')
        # arrow keys run through the tabs, over the group titles
        pg.locator('.gm-set-tab[data-tab="coffee"]').click()
        pg.locator('.gm-set-tab[data-tab="coffee"]').press('ArrowDown')
        check(pg.locator('.gm-set-tab[aria-selected="true"]').get_attribute('data-tab') == 'ai', f'{dev}: ArrowDown crosses the group border')
        pg.keyboard.press('End')
        check(pg.locator('.gm-set-tab[aria-selected="true"]').get_attribute('data-tab') == ORDER[-1], f'{dev}: End goes to the last tab ({ORDER[-1]})')
        # every panel in the same build; no overflow, controls 44 px high on a touch screen
        for t in ORDER:
            pg.click(f'#gmSetTab-{t}')
            pg.wait_for_timeout(150)
            panel = pg.locator(f'#gmSetPanel-{t}')
            check(panel.locator('h3').count() == 1 and panel.locator('.gm-set-lead').count() == 1, f'{dev}/{t}: title and lead')
            check(panel.evaluate('e => e.scrollWidth - e.clientWidth') <= 1, f'{dev}/{t}: panel overflow')
            if t in ('gaggimate', 'coffee', 'location', 'ai') and mobile:
                for f in panel.locator('.gm-set-item input:not(.gm-switch), .gm-set-item select').all():
                    check(f.bounding_box()['height'] >= 43.5, f'{dev}/{t}: a field is 44 px')
            if OUT and t in ('ai', 'gaggimate', 'location'):
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'{dev}-{t}.png'))
        # the AI tab: services, then Behaviour with the shots and the wait
        pg.click('#gmSetTab-ai')
        pg.wait_for_selector('.gm-ai-row', state='attached')
        heads = pg.locator('#gmSetPanel-ai h4').all_inner_texts()
        check(heads == ['Order of asking', 'Behaviour'], f'{dev}: AI sections {heads}')
        check(pg.locator('#gmAiTimeout').input_value() == '300', f'{dev}: the wait shows 300')
        check(pg.locator('.gm-ai-row .gm-ai-timeout').count() == 0, f'{dev}: no wait on the card')
        # a typed host is still saved (the id and the saving code are unchanged)
        pg.click('#gmSetTab-gaggimate')
        pg.fill('#gmHost', '127.0.0.1:9')
        pg.press('#gmHost', 'Enter')
        pg.wait_for_timeout(800)
        check(not errors, f'{dev}: console errors {errors[:2]}')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: horizontal overflow')
        ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the grouped Settings behaves on iPhone, iPad and desktop')
sys.exit(1 if failures else 0)
