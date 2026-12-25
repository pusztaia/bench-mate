"""Developer script (not a test: run_all.py skips it): the shared tool row above the Shots list (shots/navigator.js) on Shots -> Viewer and Shots -> Analysis in a
real browser on a phone, an iPad and a laptop, against a temporary copy of the app with the sample shots (capture_pages.py's Rig; the real machine, the Pi and the
real data/ are never touched). Analysis has no Select chip (its rows have the Compare ticks).

    python tests/check_navigator.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: on Analysis from 761 px one row (search, the two filters, the count and the chips) with the sort menu hidden (the table's headings sort); on a phone and on the Viewer the stacked
rows (search and sort, the two filters, the count and the chips); 44 px controls on touch; no horizontal overflow; the search, the Unrated chip and the sort
really change the table rows or cards; Select opens the batch bar (Viewer). No console error."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('mini', 375, 812, True), ('phone', 440, 956, True), ('ipad', 820, 1180, True), ('laptop', 1440, 900, False)]   # the narrowest screen is 375 px (1.5.157: the Select chip stays in the row)
failures = []
check = lambda cond, what: None if cond else failures.append(what)

with c.Rig() as rig, sync_playwright() as p:
    sample_data.seed(rig.copy / 'data', rig.port)   # fourteen invented shots with ratings, so the list, the filters and the sort have something to work on
    browser = p.chromium.launch()
    for page_name in ('shot-viewer', 'shot-analysis'):
        for dev, w, h, touch in DEVICES:
            tag = f'{page_name} {dev}'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch and w < 700, has_touch=touch)
            ctx.add_init_script(c.theme_script('light'))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            pg.goto(rig.url(page_name))
            pg.wait_for_selector('#stList [data-key]', timeout=15000)
            pg.wait_for_load_state('networkidle')
            # the owner's real library has hundreds of shots: the longest count and chip texts must still fit the row
            pg.evaluate("document.getElementById('libCount').textContent = '230 / 230 shots'; document.getElementById('libUnrated').textContent = 'Unrated 13'")
            box = lambda sel: pg.locator(sel).bounding_box()
            centre = lambda bb: bb['y'] + bb['height'] / 2
            viewer = page_name == 'shot-viewer'   # the Viewer has the Select chip; Analysis has none
            search, prof, cof, count, unrated = (box(s) for s in ('#libSearch', '#libProfile + .cp-open', '#libCoffee + .cp-open', '#libCount', '#libUnrated'))
            sel = box('#selectBtn') if viewer else None
            if w >= 761 and not viewer:   # (1.6.17: the Viewer's list is a column beside the shot, its tool row stacked as on a phone)
                check(not pg.locator('#libSort').is_visible(), f'{tag}: the sort menu is hidden (the headings sort)')
                row = [search, prof, cof, count, unrated] + ([sel] if viewer else [])
                check(all(abs(centre(b) - centre(search)) < 6 for b in row), f'{tag}: search, filters, count and chips share one row')
                check(search['x'] < prof['x'] < cof['x'] < count['x'] < unrated['x'] and (not viewer or unrated['x'] < sel['x']), f'{tag}: in the order search, profile, coffee, count, chips')
            else:
                sort = box('#libSort')
                check(abs(search['y'] - sort['y']) < 3 and search['x'] < sort['x'], f'{tag}: search and sort share a row')
                check(abs(prof['y'] - cof['y']) < 3 and prof['y'] > search['y'] + search['height'] - 1, f'{tag}: the two filters share the next row')
                check(count['y'] > prof['y'] + prof['height'] - 1 and (abs(centre(count) - centre(unrated)) < 6 or dev == 'ipad' and count['y'] < unrated['y']), f'{tag}: the count and the chips come last, on one line (in the narrow column of an iPad upright the count above them)')
                check(not viewer or (sel['x'] > unrated['x'] and abs(centre(sel) - centre(unrated)) < 6), f'{tag}: the Select chip is in the chip row')
            if touch:
                for name, bb in (('search', search), ('profile', prof), ('coffee', cof), ('unrated', unrated)) + ((('select', sel),) if viewer else ()) + ((('sort', box('#libSort')),) if w < 761 or viewer else ()):
                    check(bb['height'] >= 43.5, f'{tag}: the {name} control is at least 44 px high ({bb["height"]:.0f})')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')

            menu = w < 761 or viewer   # sorted with the menu, not with headings
            item = '#stList .st-shot' if viewer else '#stList .st-card' if w < 761 else '#stList .st-row'
            keys = lambda: pg.eval_on_selector_all(item, 'els => els.map(e => e.dataset.key)')
            start = keys()
            total = len(start)
            check(total >= 10, f'{tag}: the list has the sample shots ({total})')
            pg.fill('#libSearch', '250')
            pg.wait_for_timeout(300)
            check(0 < len(keys()) < total, f'{tag}: the search narrows the list ({len(keys())} of {total})')
            pg.fill('#libSearch', '')
            pg.wait_for_timeout(300)
            if menu:
                pg.select_option('#libSort', 'time')
            else:
                pg.locator('button.st-sort[data-sort="time"]').click()
            pg.wait_for_timeout(300)
            check(keys() != start and sorted(keys()) == sorted(start), f'{tag}: the sort reorders the list')
            if menu:
                pg.select_option('#libSort', 'newest')
            else:
                pg.locator('button.st-sort[data-sort="newest"]').first.click()
            pg.wait_for_timeout(300)
            check(keys() == start, f'{tag}: back to newest first')
            pg.locator('#libUnrated').click()
            pg.wait_for_timeout(300)
            check(pg.locator('#libUnrated').get_attribute('aria-pressed') == 'true' and len(keys()) == 0, f'{tag}: the Unrated chip toggles and filters ({len(keys())} rated shots left)')
            pg.locator('#libUnrated').click()
            pg.wait_for_timeout(300)
            check(len(keys()) == total, f'{tag}: the Unrated chip off shows them all again')
            if viewer:
                pg.locator('#selectBtn').click()
                pg.wait_for_timeout(300)
                check(pg.locator('#selectBtn').get_attribute('aria-pressed') == 'true' and pg.locator('#batchBar').is_visible(), f'{tag}: Select opens the batch bar')
                pg.locator('#selectBtn').click()
            else:
                check(pg.locator('#selectBtn').count() == 0, f'{tag}: no Select chip on Analysis')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.locator('#listView').screenshot(path=str(OUT / f'{page_name}-{dev}.png'))
            check(not [e for e in errors if 'Failed to load resource' not in e], f'{tag}: console errors: {errors[:2]}')
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the shared tool row works on Shots -> Viewer and Analysis on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
