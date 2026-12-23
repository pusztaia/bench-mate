"""Developer script (not a test: run_all.py skips it): the Viewer's Shot chart on an iPhone, upright and on its side, both themes, against a temporary copy of the app
with the sample shot (see capture_pages.py; the real machine, the Pi and data/ are never touched). The curves and the phases sit behind two buttons that open a list,
a row of tiny icons above the chart shows the curves that are on, and the wide layout (iPad, computer) keeps the legend. Pictures go to OUT_DIR when given.

    python tests/check_viewer_chart_phone.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []


def check(cond, what):
    if not cond:
        failures.append(what)


def opened(browser, rig, size, theme, touch=True):
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch)
    ctx.add_init_script(c.theme_script(theme))
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
    pg.wait_for_selector('#cvLegend .legend-toggle', state='attached')
    pg.wait_for_timeout(1200)
    return ctx, pg, errors


def shot(pg, name):
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        pg.evaluate("() => document.getElementById('chartCard').scrollIntoView({ block: 'start' })")
        pg.screenshot(path=str(OUT / f'{name}.png'))   # the screen as it is (a full-page or element shot would resize the page: a sideways phone is a short screen)


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('upright', (440, 956)), ('sideways', (956, 440))):
            tag = f'iPhone {dev} {theme}'
            ctx, pg, errors = opened(b, rig, size, theme)
            pg.locator('#chartCard').scroll_into_view_if_needed()
            vis = lambda sel: pg.locator(sel).first.is_visible()
            check(vis('.vw-cbar') and not vis('#cvLegend') and not vis('.vw-phasebar'), f'{tag}: two buttons instead of the legend and the phase bar')
            check(pg.locator('.vw-cbtn').count() == 2 and all(pg.locator('.vw-cbtn').nth(i).bounding_box()['height'] >= 43.5 for i in range(2)), f'{tag}: the buttons are 44 px high')
            summary = pg.locator('.vw-cbtn[data-pop="curves"] small').inner_text()
            check('/' in summary and pg.locator('.vw-pop[data-for="curves"]').is_hidden(), f'{tag}: closed at first, with a count: {summary!r}')
            strip0 = pg.locator('.vw-strip .vw-mini').count()
            check(strip0 >= 6, f'{tag}: the icon row shows the curves that are on ({strip0})')
            shot(pg, f'{dev}-{theme}-closed')

            # Curves: opens a list, a switch changes the chart, the icon row and the count; the list stays open
            pg.click('.vw-cbtn[data-pop="curves"]')
            pop = pg.locator('.vw-pop[data-for="curves"]')
            check(pop.is_visible() and pg.locator('.vw-cbtn[data-pop="curves"]').get_attribute('aria-expanded') == 'true', f'{tag}: the Curves list opens')
            box, card = pop.bounding_box(), pg.locator('#chartCard').bounding_box()
            check(box['x'] >= card['x'] - 1 and box['x'] + box['width'] <= card['x'] + card['width'] + 1, f'{tag}: the list stays inside the card')
            check(all(r.bounding_box()['height'] >= 43.5 for r in pop.locator('.vw-prow').all()), f'{tag}: the rows are 44 px high')
            shot(pg, f'{dev}-{theme}-curves')
            row = pop.locator('.vw-prow[data-key="pressure"]') if pop.locator('.vw-prow[data-key="pressure"]').count() else pop.locator('.vw-prow[role="switch"]').nth(2)
            was = row.get_attribute('aria-checked')
            row.click()
            check(row.get_attribute('aria-checked') != was, f'{tag}: a row switches')
            check(pop.is_visible(), f'{tag}: the list stays open after a switch')
            check(pg.locator('.vw-strip .vw-mini').count() != strip0, f'{tag}: the icon row follows the switch')
            check(pg.locator('.vw-cbtn[data-pop="curves"] small').inner_text() != summary, f'{tag}: the count follows the switch')
            pg.keyboard.press('Escape')
            check(pop.is_hidden(), f'{tag}: Escape closes the list')

            # Phase: a list of phases, one tap picks and closes
            pg.click('.vw-cbtn[data-pop="phase"]')
            ph = pg.locator('.vw-pop[data-for="phase"]')
            check(ph.is_visible() and ph.locator('.vw-prow').count() >= 2, f'{tag}: the Phase list opens')
            check(pg.locator('.vw-pop[data-for="curves"]').is_hidden(), f'{tag}: one list at a time')
            shot(pg, f'{dev}-{theme}-phase')
            ph.locator('.vw-prow').nth(2).click()
            check(ph.is_hidden(), f'{tag}: a phase closes its list')
            check(pg.locator('.vw-cbtn[data-pop="phase"] small').inner_text() not in ('', 'all'), f'{tag}: the Phase button names the phase')
            check(pg.locator('#cvPhase').inner_text().startswith('Phase: 2'), f'{tag}: the chart zoomed to that phase ({pg.locator("#cvPhase").inner_text()!r})')
            # a tap outside closes a list
            pg.click('.vw-cbtn[data-pop="curves"]')
            pg.mouse.click(size[0] / 2, 8)
            check(pg.locator('.vw-pop[data-for="curves"]').is_hidden(), f'{tag}: a tap outside closes the list')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            check(not errors, f'{tag}: console errors {errors[:2]}')
            ctx.close()
    # wide (iPad landscape, computer): the legend and the phase bar stay, the two buttons are not there
    ctx, pg, errors = opened(b, rig, (1180, 820), 'light')
    check(pg.locator('#cvLegend').is_visible() and pg.locator('.vw-phasebar').is_visible() and not pg.locator('.vw-cbar').is_visible(), 'iPad: the legend and the phase bar are unchanged')
    check(not errors, f'iPad: console errors {errors[:2]}')
    ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the Shot chart is compact on the iPhone and unchanged on the iPad')
sys.exit(1 if failures else 0)
