"""Developer script (not a test: run_all.py skips it): the folding cards and the anchor bar of the Viewer, Diagnose and Profiles pages in a real
browser, on a phone and on an iPad, against a local mock (see capture_pages.py; it never touches the real machine, Pi or data/).

    python tests/check_folds.py        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

PHONE, IPAD = (440, 956), (1180, 820)
FOLDED = "[...document.querySelectorAll('.gm-fold')].map(s => (s.id || 'x') + ':' + (s.classList.contains('gm-folded') ? 'F' : 'O')).join(' ')"
failures = []


def check(cond, what):
    if not cond:
        failures.append(what)


def page(browser, rig, name, size, query='', theme='light'):
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=True, has_touch=True)
    ctx.add_init_script(c.theme_script(theme))
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.goto(rig.url(name) + query)
    pg.wait_for_timeout(2500)
    return ctx, pg, errors


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('phone', PHONE), ('ipad', IPAD)):
            tag = f'{dev} {theme}'
            # (the Viewer has tabs since 1.5: tests/check_viewer_tabs.py)
            # (Diagnose has tabs since 1.5: tests/check_diagnose_tabs.py)
            # ---- Profiles
            ctx, pg, errors = page(b, rig, 'generator', size, theme=theme)
            if dev == 'phone':
                check(pg.evaluate(FOLDED).startswith('sec-coffee:O sec-radar:F sec-flavour:F sec-curve:F sec-name:F'), f'{tag} profiles: the start state {pg.evaluate(FOLDED)}')
                pg.click('.gm-anchors a[data-anchor=flavour]'); pg.wait_for_timeout(900)
                check(pg.evaluate(FOLDED).startswith('sec-coffee:F sec-radar:F sec-flavour:O'), f'{tag} profiles: one step at a time ({pg.evaluate(FOLDED)})')
                check('Washed' in pg.evaluate("document.querySelector('#sec-coffee .gm-fold-sum').textContent"), f'{tag} profiles: the folded step says what was picked')
                check(not pg.is_visible('.gen-savebar'), f'{tag} profiles: the save bar shows with nothing to save')
                pg.evaluate("document.querySelector('.layout').dispatchEvent(new Event('input', {bubbles: true}))"); pg.wait_for_timeout(300)
                check(pg.is_visible('.gen-savebar'), f'{tag} profiles: the save bar after a change on an upright phone')
                nav = pg.evaluate('innerHeight'); top = pg.evaluate("document.querySelector('.gen-savebar').getBoundingClientRect().bottom")
                check(abs(nav - top) <= 1, f'{tag} profiles: the save bar sits at the bottom of the screen ({top} vs {nav})')
            else:
                check(' F' not in ' ' + pg.evaluate(FOLDED).replace(':', ' '), f'{tag} profiles: everything open on a wide screen ({pg.evaluate(FOLDED)})')
                check(not pg.is_visible('.gen-savebar'), f'{tag} profiles: no save bar on a wide screen')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag} profiles: horizontal overflow')
            check(not errors, f'{tag} profiles errors: {errors[:2]}')
            ctx.close()
    # a phone held sideways: no save bar
    ctx, pg, errors = page(b, rig, 'generator', (956, 440))
    check(not pg.is_visible('.gen-savebar'), 'landscape phone profiles: no save bar')
    ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'folds fine on the phone and the iPad, both themes')
sys.exit(1 if failures else 0)
