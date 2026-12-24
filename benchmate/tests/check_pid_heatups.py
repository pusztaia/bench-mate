"""Developer script (not a test: run_all.py skips it): the "Last 20 heat-ups" card of Diagnose -> PID in a real browser, on an iPad in both orientations,
against synthetic heat-ups and curves written into the temporary copy's own data folder (see capture_pages.py; the real machine, the Pi and data/ are never touched).

    python tests/check_pid_heatups.py [OUT_DIR]   # exit code 1 on a failure; a picture of the flushes card per size and theme into OUT_DIR"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

COLS = ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr']
PID = '58.397,1.027,249.055,0.83'
N = 25            # heat-ups kept: the card shows the newest 20
COOL = 20        # the index of a cool-down (it carries the cool-down mark)
NO_CURVE = 22     # the index of one of the newest 20 whose curve file is gone (pruned)
failures = []
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
if OUT:
    OUT.mkdir(parents=True, exist_ok=True)


def check(cond, what):
    if not cond:
        failures.append(what)


def started(i):
    return f'2026-11-{i + 1:02d}T07:00:00Z'


def curve(i, target=93.0):
    rows, hp = [], 100.0
    for t in range(0, 121):
        x = t - 3.0
        s = 0 if x <= 0 else x - 8.0 * (1 - math.exp(-x / 8.0))
        temp = min(25.0 + 1.2 * s, target + 1)
        if temp >= target - 6:
            hp = 40.0
        rows.append([t, round(temp + 0.05 * math.sin(t * 1.7), 2), target, hp, 0.0, 0.0, 0.0])
    return {'kind': 'heatup', 'started_at_utc': started(i), 'target_c': target, 'interval_s': 1.0, 'columns': COLS, 'samples': rows, 'pid': PID}


def seed(rig, n):
    """n settled heat-ups (the rows of heatups.json) and their curves, except one; one PID in the history."""
    data = rig.copy / 'data'
    d = data / 'pid-curves'
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob('*.json'):
        old.unlink()
    rows = []
    for i in range(n):
        rows.append({'started_at_utc': started(i), 'finished_at_utc': started(i), 'mode': 'brew', 'target_c': 93.0, 'start_c': 25.0, 'peak_c': 93.8, 'overshoot_c': 0.8, 'settle_s': 40,
                     'total_s': 130, 'from_start': True, 'hp_avg': 40.0, 'hp_max': 100.0, 'hp_saturated_s': 90, 'rest': {'sd': 0.3, 'p2p': 1.2, 'mean_error': 0.1, 'hp_avg': 5.0, 'n': 60}, 'pid': PID})
        if i == COOL:
            rows[-1].update({'start_c': 97.0, 'overshoot_c': 0.0, 'settle_s': 0})   # a cool-down: a mark beside the time
        if i != NO_CURVE:
            (d / f'heatup-{started(i).replace("-", "").replace(":", "")}.json').write_text(json.dumps(curve(i)), encoding='utf-8')
    (data / 'heatups.json').write_text(json.dumps(rows), encoding='utf-8')
    flushes = [{'started_at_utc': f'2026-12-24T09:{i:02d}:00Z', 'duration_s': 10.0, 'target_c': 93.0, 'pre_c': 93.0, 'min_c': 88.0, 'drop_c': 5.0, 'recover_s': 30 + i,
                'overshoot_c': 0.4, 'hp_avg': 70.0, 'hp_saturated_s': 20, 'pid': PID} for i in range(n and 3)]   # three flushes when there are heat-ups, none otherwise
    (data / 'flushes.json').write_text(json.dumps(flushes), encoding='utf-8')
    (data / 'pid-history.json').write_text(json.dumps([{'pid': PID, 'seen_at_utc': '2026-11-01T06:00:00Z', 'source': 'settings'}]), encoding='utf-8')


def opened(browser, rig, size, theme):
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=True, has_touch=True)
    ctx.add_init_script(c.theme_script(theme))
    pg = ctx.new_page()
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
    pg.goto(rig.url('diagnose'))
    pg.wait_for_timeout(2500)
    return ctx, pg, errors


def open_pid(pg):
    pg.click('#tabBtnPid')   # the PID tab fires the gm-fold event the page listens to (the curves are read then)
    pg.wait_for_timeout(2500)


def is_open(pg):
    return pg.locator('#pidHeatups').get_attribute('open') is not None


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('ipad landscape', (1180, 820)), ('ipad portrait', (820, 1180))):
            tag = f'{dev} {theme}'
            seed(rig, N)
            ctx, pg, errors = opened(b, rig, size, theme)
            open_pid(pg)
            card = pg.locator('#pidHeatups')
            check(card.count() == 1, f'{tag}: the card is there')
            check(not is_open(pg), f'{tag}: folded at first')
            check('Last 20 heat-ups' in card.locator('summary').inner_text(), f'{tag}: the summary says 20')
            pg.click('#pidHeatups > summary')
            check(is_open(pg), f'{tag}: the summary opens it')
            buttons = pg.locator('#pidHeatups [data-heat]')
            check(buttons.count() == 20, f'{tag}: 20 rows, not {buttons.count()}')
            check(buttons.first.get_attribute('data-heat') == started(N - 1) and buttons.last.get_attribute('data-heat') == started(N - 20), f'{tag}: newest first')
            check(pg.locator('#pidHeatups .pid-heat-curve').count() == 0, f'{tag}: no curve before a press')
            check('58.4 · 1.03 · 249' in card.inner_text(), f'{tag}: the PID in effect')
            # a press opens that heat-up's curve, a second press closes it
            buttons.first.click()
            check(pg.locator('#pidHeatups .pid-heat-curve .pid-heat-chart .meas').count() == 1, f'{tag}: the curve opens')
            check(pg.locator('#pidHeatups .pid-heat-curve .pid-heat-chart .target').count() == 1 and pg.locator('#pidHeatups .pid-heat-curve .pid-heat-chart .heater').count() == 1, f'{tag}: target and heater in the chart')
            check(pg.locator('#pidHeatups [data-heat]').first.get_attribute('aria-expanded') == 'true', f'{tag}: aria-expanded is true')
            box = pg.locator('#pidHeatups .pid-heat-chart').bounding_box()
            check(box is not None and box['width'] > 200 and box['x'] + box['width'] <= size[0] + 1, f'{tag}: the chart fits the screen: {box}')
            # only one at a time; the one without a curve says so
            pg.locator(f'#pidHeatups [data-heat="{started(NO_CURVE)}"]').click()
            check(pg.locator('#pidHeatups .pid-heat-curve').count() == 1 and 'No curve is kept' in pg.locator('#pidHeatups .pid-heat-curve').inner_text(), f'{tag}: a pruned curve says so')
            # a refresh draws the section again: the card stays open and on the same heat-up
            pg.click('#pidReload')
            pg.wait_for_timeout(2500)
            check(is_open(pg) and pg.locator('#pidHeatups .pid-heat-curve').count() == 1, f'{tag}: open state survives a refresh')
            pg.locator(f'#pidHeatups [data-heat="{started(NO_CURVE)}"]').click()
            check(pg.locator('#pidHeatups .pid-heat-curve').count() == 0, f'{tag}: a second press closes the curve')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            # the Started column keeps its left edge and the cool-down mark does not touch the time button (1.6.10)
            first = pg.evaluate("""() => { const b = document.querySelector('#pidHeatups tbody tr .pid-heat-btn').getBoundingClientRect(), c = document.querySelector('#pidHeatups tbody tr .pid-cmp-box').getBoundingClientRect();
              const tag = document.querySelector('#pidHeatups .pid-when .pid-note'), t = tag && tag.getBoundingClientRect(), tb = tag && tag.previousElementSibling.getBoundingClientRect();
              return { btnLeft: b.left, boxRight: c.right, gap: tag ? t.left - tb.right : null, tagTop: tag ? Math.abs((t.top + t.bottom) / 2 - (tb.top + tb.bottom) / 2) : null }; }""")
            check(first['btnLeft'] - first['boxRight'] < 40, f'{tag}: the time button is far from its tick {first}')
            check(first['gap'] is not None and first['gap'] >= 4 and first['tagTop'] < 6, f'{tag}: the cool-down mark touches the time button {first}')
            if OUT:
                pg.screenshot(path=str(OUT / f'pid-heatups-{dev.replace(" ", "-")}-{theme}.png'))
            # comparing (1.6.9): tick three, Compare draws them on one chart with a legend, a fifth cannot be ticked, Clear empties it
            boxes = pg.locator('#pidHeatups [data-cmp]')
            check(boxes.count() == 20 and pg.locator('#pidHeatups [data-cmp-open]').is_disabled(), f'{tag}: {boxes.count()} ticks, Compare locked before two are ticked')
            for i in (0, 1, 3):   # (row 2 is the heat-up whose curve was pruned)
                boxes.nth(i).check()
            check(pg.locator('#pidHeatups [data-cmp-open]').inner_text().startswith('Compare (3)'), f'{tag}: the Compare button counts the ticks')
            pg.locator('#pidHeatups [data-cmp-open]').click()
            check(pg.locator('#pidCompare .pid-cmp-chart .meas').count() == 3 and pg.locator('#pidCompare .pid-cmp-chart .heater').count() == 3 and pg.locator('#pidCompare .pid-cmp-legend li').count() == 3, f'{tag}: the compare chart has three curves and a legend')
            ch = pg.locator('#pidCompare .pid-cmp-chart').bounding_box()
            check(ch['width'] > 250 and ch['x'] >= 0 and ch['x'] + ch['width'] <= size[0] + 1, f'{tag}: the compare chart does not fit {ch}')
            colours = pg.evaluate("[...document.querySelectorAll('#pidCompare .pid-cmp-chart .meas')].map(p => getComputedStyle(p).stroke)")
            check(len(set(colours)) == 3 and all(c.startswith('rgb') for c in colours), f'{tag}: three different series colours {colours}')
            boxes.nth(2).check()   # the fourth, the one without a curve: named in the legend, not drawn
            check('no curve kept' in pg.locator('#pidCompare .pid-cmp-legend').inner_text(), f'{tag}: the legend names the heat-up without a curve')
            check(pg.locator('#pidHeatups [data-cmp]:not(:checked)[disabled]').count() == 16, f'{tag}: the other sixteen are locked at four')
            check(pg.locator('#pidCompare .pid-cmp-chart .meas').count() == 3 and pg.locator('#pidCompare .pid-cmp-legend li').count() == 4, f'{tag}: three curves drawn, four in the legend')
            if OUT:
                pg.evaluate("document.getElementById('pidCompare').scrollIntoView({block: 'center'})"); pg.wait_for_timeout(300)
                pg.screenshot(path=str(OUT / f'pid-compare-{dev.replace(" ", "-")}-{theme}.png'))
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow with the comparison')
            pg.locator('#pidHeatups [data-cmp-clear]').click()
            check(pg.locator('#pidCompare').count() == 0 and pg.locator('#pidHeatups [data-cmp]:checked').count() == 0 and pg.locator('#pidHeatups [data-cmp]:disabled').count() == 0, f'{tag}: Clear empties the comparison')
            # the flushes card (1.6.9): folded, three rows newest first, opens, survives a refresh, no overflow
            fc = pg.locator('#pidFlushes')
            check(fc.count() == 1 and fc.get_attribute('open') is None and 'Last 3 flushes' in fc.locator('summary').inner_text(), f'{tag}: the flushes card is there, folded')
            pg.click('#pidFlushes > summary')
            rows_ = pg.locator('#pidFlushes tbody tr')
            check(rows_.count() == 3 and '5.0 °C' in rows_.first.inner_text() and '32 s' in rows_.first.inner_text(), f'{tag}: the flush rows {rows_.count()}')
            pg.click('#pidReload')
            pg.wait_for_selector('#pidFlushes')
            check(pg.locator('#pidFlushes').get_attribute('open') is not None, f'{tag}: the flushes card stays open after a refresh')
            if OUT:
                pg.evaluate("document.getElementById('pidFlushes').scrollIntoView({block: 'center'})"); pg.wait_for_timeout(300); pg.screenshot(path=str(OUT / f'pid-flushes-{dev.replace(" ", "-")}-{theme}.png'))
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow with the flushes card')
            check(not errors, f'{tag}: console errors {errors[:2]}')
            ctx.close()
            # nothing kept: one sentence, no table
            seed(rig, 0)
            ctx, pg, errors = opened(b, rig, size, theme)
            open_pid(pg)
            pg.click('#pidHeatups > summary')
            text = pg.locator('#pidHeatups').inner_text()
            pg.click('#pidFlushes > summary')
            check('No flush is kept yet' in pg.locator('#pidFlushes').inner_text() and pg.locator('#pidFlushes table').count() == 0, f'{tag}: no flushes: one sentence')
            check('No heat-up is kept yet' in text and pg.locator('#pidHeatups table').count() == 0, f'{tag}: empty: {text[:100]!r}')
            check(not errors, f'{tag}: console errors when empty {errors[:2]}')
            ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the heat-ups card behaves on the iPad (both orientations, both themes)')
sys.exit(1 if failures else 0)
