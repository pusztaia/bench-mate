"""Developer script (not a test: run_all.py skips it): the Beans page's flavour wheel in a real browser, on an iPhone upright and sideways and on an iPad, both
themes, against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_flavor_wheel.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)

BEANS = [
    {'name': 'Kirinyaga PB', 'roaster': 'Test Roasters', 'tasting_notes': ['Raspberry', 'blueberry jam', 'Dark choc', 'citrus', 'Floral', 'tutti frutti']},
    {'name': 'Plain', 'roaster': 'Test Roasters', 'tasting_notes': ['tutti frutti', '<img src=x onerror=alert(1)>']},
    {'name': 'No notes', 'roaster': 'Test Roasters', 'tasting_notes': []},
]


def seed(rig):
    for b in BEANS:
        body = json.dumps({'bean': {**b, 'enabled': True, 'origins': [], 'bags': [], 'brew': {}, 'category': 'normal'}}).encode()
        req = urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=body, headers={'Content-Type': 'application/json'}, method='POST')   # POST /api/beans = post_bean
        urllib.request.urlopen(req, timeout=10).read()


def opened(browser, rig, size, theme):
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
    ctx.add_init_script(c.theme_script(theme))
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.on('dialog', lambda d: (errors.append('an alert fired'), d.dismiss()))
    pg.goto(rig.url('beans'))
    pg.wait_for_selector('.bean-row')
    pg.wait_for_timeout(800)
    return ctx, pg, errors


def shot(pg, name):
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(OUT / f'{name}.png'))   # the screen as it is (a full-page shot would resize the page, and a sideways phone is a short screen)


with c.Rig() as rig, sync_playwright() as p:
    seed(rig)
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('upright', (440, 956)), ('sideways', (956, 440)), ('ipad', (820, 1180))):
            tag = f'{dev} {theme}'
            ctx, pg, errors = opened(b, rig, size, theme)
            c.open_bean(pg, 'No notes')
            check(pg.locator('.wheel-btn').count() == 0, f'{tag}: no wheel button on a coffee without notes')
            c.open_bean(pg, 'Kirinyaga')
            btn = pg.locator('.wheel-btn').first
            box = btn.bounding_box()
            check(box['width'] >= 43.5 and box['height'] >= 43.5, f'{tag}: the button is 44 px')
            btn.scroll_into_view_if_needed()
            shot(pg, f'{dev}-{theme}-card')
            btn.click()
            dlg = pg.locator('#wheelDialog')
            check(dlg.is_visible() and pg.locator('#wheelChart svg').count() == 1, f'{tag}: the dialog opens with the wheel')
            check(pg.locator('#wheelChart path.fw-lit').count() >= 6, f'{tag}: the matched wedges and their parents are marked')
            check(pg.locator('#wheelChart svg.fw-dim').count() == 1 and pg.locator('#wheelChart path.fw-idle').count() == 0, f'{tag}: the wheel is in colour and the rest steps back (nothing grey)')
            rows = pg.locator('.wheel-row')
            check(rows.count() == 5, f'{tag}: five matched notes listed ({rows.count()})')
            check(pg.locator('#wheelRest .tag').count() == 1, f'{tag}: one note is not on the wheel')
            check('group' in ' '.join(pg.locator('.wheel-row span').all_inner_texts()), f'{tag}: a group-level match (citrus, Floral) says so')
            # the language: Hungarian names, remembered; the panel opens on a row
            pg.locator('#wheelDialog [data-lang="hu"]').click()
            check(pg.locator('.crumb').first.inner_text() == 'Mind', f'{tag}: the root crumb is Hungarian')
            check(pg.evaluate("localStorage.getItem('gm-flavour-lang')") is None, f'{tag}: the dialog does not keep the language (it always opens in English)')
            pg.locator('.wheel-row').first.click()
            pg.wait_for_function("document.querySelector('#wheelDetail .fc-name')", timeout=5000)
            check('Kategória' in pg.locator('#wheelDetail').inner_text() or 'Csoport' in pg.locator('#wheelDetail').inner_text() or 'Íz' in pg.locator('#wheelDetail').inner_text(), f'{tag}: the card speaks Hungarian')
            pg.locator('#wheelDialog [data-lang="en"]').click()
            check(pg.locator('.crumb').first.inner_text() == 'All' and 'Kategória' not in pg.locator('#wheelDetail').inner_text(), f'{tag}: back to English')
            pg.locator('.crumb').first.click()
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            d = dlg.bounding_box()
            if dev != 'ipad':   # a phone: the dialog fills the screen (the wheel dialog is declared after dialog.modal, which has the same weight)
                check(d['width'] >= size[0] - 1 and d['height'] >= size[1] - 1, f'{tag}: the dialog fills the screen ({d["width"]:.0f}x{d["height"]:.0f} of {size})')
            else:
                check(d['width'] <= 900.5, f'{tag}: the dialog is at most 900 px wide ({d["width"]:.0f})')
            shot(pg, f'{dev}-{theme}-wheel')
            # a wedge is picked (the wheel stays whole), the crumb returns
            pg.locator('#wheelChart path[data-id="fruity"]').first.dispatch_event('click')
            check(pg.locator('.crumb').count() == 2 and pg.locator('#wheelChart path[data-id="fruity/berry"]').count() == 1, f'{tag}: a tap on Fruity picks it and the wheel stays whole')
            shot(pg, f'{dev}-{theme}-zoom')
            check(pg.evaluate("document.activeElement && document.activeElement.closest('dialog') !== null && document.activeElement.tagName !== 'BODY'"), f'{tag}: after a pick the focus stays in the dialog')
            pg.locator('.crumb').first.click()
            check(pg.evaluate("document.activeElement && document.activeElement.classList.contains('crumb')"), f'{tag}: after a crumb the focus is on a crumb')
            check(pg.locator('.crumb').count() == 1, f'{tag}: the first crumb goes back to the whole wheel')
            # a row picks its note
            rows.first.click()
            check(pg.evaluate("document.activeElement && document.activeElement.classList.contains('wheel-row')"), f'{tag}: after a row the focus is on a row')
            check(pg.locator('#wheelChart path.fw-on').count() >= 1 and pg.locator('#wheelChart path.fw-pick').count() == 0, f'{tag}: a row lights its way down, with no outline')
            # the keyboard: Tab reaches a wedge, Enter zooms into it and the focus stays in the dialog
            pg.locator('.crumb').first.click()   # back to the whole wheel (a row zoomed into a family)
            pg.locator('#wheelChart path[data-id="fruity"]').first.focus()
            pg.keyboard.press('Enter')
            check(pg.locator('.crumb').count() == 2, f'{tag}: Enter on a wedge picks it')
            check(pg.evaluate("document.activeElement && document.activeElement.closest('dialog') !== null && document.activeElement.tagName !== 'BODY'"), f'{tag}: after Enter the focus stays in the dialog')
            pg.locator('.crumb').first.click()
            # Esc closes and focus returns to the card's button
            pg.keyboard.press('Escape')
            check(dlg.is_hidden(), f'{tag}: Esc closes the dialog')
            check(pg.evaluate("document.activeElement && document.activeElement.classList.contains('wheel-btn')"), f'{tag}: focus returns to the card')
            # the hostile note is text, not markup
            c.open_bean(pg, 'Plain')
            pg.click('.wheel-btn')
            check('<img' not in pg.locator('#wheelRest').inner_html() and pg.locator('#wheelRest img').count() == 0, f'{tag}: a hostile note stays text')
            check(pg.locator('#wheelRest').inner_text().count('None of the notes is on the wheel yet.') == 1, f'{tag}: the none-matched line')
            pg.keyboard.press('Escape')
            check(not errors, f'{tag}: console errors {errors[:2]}')
            ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the flavour wheel behaves on the iPhone (upright and sideways) and the iPad, both themes')
sys.exit(1 if failures else 0)
