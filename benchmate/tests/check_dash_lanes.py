"""Developer script (not a test: run_all.py skips it): the Dashboard chart in three lanes in a real browser (an iPhone upright and sideways, an iPad, a desktop),
against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). The server's history is answered with a
sample shot, so the lanes have something to draw. Pictures go to OUT_DIR when given.

    python tests/check_dash_lanes.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
DEVICES = (('upright', (440, 956), True), ('sideways', (956, 440), True), ('ipad', (820, 1180), True), ('desktop', (1400, 1000), False))


def history():
    now, samples = 1_000_000, []
    for i in range(80):
        s = i * 0.5 - 40 + 14                     # seconds since the shot began; the last sample is 1.5 s before now
        t = now - int((79 - i) * 500) - 1500
        run = 1 if s >= 0 else 0
        pr = 0.2 if s < 0 else 9 * min(1, s / 3) - 0.04 * max(0, s - 3)
        samples.append({'t': t, 'm': 1, 'ct': 93 - (1.6 * math.sin(min(1, s / 20) * 2.8) if s > 0 else 0), 'tt': 93, 'pr': pr, 'pt': 9 if run else 0,
                        'fl': 0 if s < 0 else 2.0, 'tf': 2 if run else 0, 'cw': max(0, (s - 6) * 1.7), 'process': {'a': run}})
    return {'now': now, 'samples': samples}


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for dev, size, mobile in DEVICES:
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=mobile, has_touch=mobile)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.route('**/api/live/history', lambda route: route.fulfill(status=200, content_type='application/json', body=json.dumps(history())))
        pg.goto(rig.url('index'))
        pg.locator('#showLive').click()   # idle, the last shot stands there first (1.6.17)
        pg.wait_for_selector('#plot-pf path', timeout=15000)
        pg.wait_for_timeout(1500)
        check(pg.locator('.lane-plot').count() == 3 and all(pg.locator(f'#plot-{i} path').count() >= 1 for i in ('pf', 'temp', 'w')), f'{dev}: every lane draws')
        chips = pg.locator('.lane-chip')
        check(chips.count() == 4, f'{dev}: four header buttons ({chips.count()})')
        if mobile:
            check(all(chips.nth(i).bounding_box()['height'] >= 43.5 for i in range(4)), f'{dev}: the header buttons are 44 px')
        card = pg.locator('.history-card').bounding_box()
        chart = pg.locator('#historyChart').bounding_box()
        if dev == 'sideways':
            vh = pg.evaluate('innerHeight')
            check(card['y'] + card['height'] <= vh + 1, f'{dev}: the chart card is inside the screen ({card}, {vh})')
            check(chart['width'] >= 0.62 * size[0], f'{dev}: the chart takes the width beside the gauges ({chart["width"]})')
            check(pg.locator('.instruments').bounding_box()['x'] + pg.locator('.instruments').bounding_box()['width'] <= card['x'], f'{dev}: the gauges are beside the chart')
        heights = [pg.locator(f'.lane-{i}').bounding_box()['height'] for i in ('pf', 'temp', 'w')]
        mode = pg.evaluate("document.querySelector('.live-grid')?.dataset.dash || ''")
        if mode in ('brewing', 'brew', 'ready', 'heating', 'post'):   # (1.5: with no shot running the temperature lane gets the room; while a shot is on, the pressure lane is the tall one)
            check(heights[0] > heights[1] and heights[0] > heights[2], f'{dev}: the pressure lane is the tall one {heights} ({mode})')
        else:
            check(heights[1] > heights[0] and heights[1] > heights[2], f'{dev}: the temperature lane is the tall one with no shot running {heights} ({mode})')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'{dev}-lanes.png'))
        # hide a curve: its header button says so, its line is gone from the lane, a reload keeps it
        before = pg.locator('#plot-pf path').count()
        pg.locator('.lane-chip[data-series="pr"]').click()
        check(pg.locator('.lane-chip[data-series="pr"]').get_attribute('aria-pressed') == 'false', f'{dev}: the button says hidden')
        check(pg.locator('#plot-pf path').count() < before, f'{dev}: the line is gone')
        pg.locator('.lane-chip[data-series="pr"]').click()
        check(pg.locator('#plot-pf path').count() == before, f'{dev}: shown again')
        # the crosshair through the three lanes; the header numbers are those of that moment
        live = pg.locator('.lane-chip[data-series="fl"] b').inner_text()
        box = pg.locator('#plot-pf').bounding_box()
        pg.mouse.move(box['x'] + box['width'] * 0.3, box['y'] + box['height'] / 2)
        pg.wait_for_timeout(200)
        check(pg.locator('.lane-plot .cursor').count() == 3, f'{dev}: a crosshair in every lane ({pg.locator(".lane-plot .cursor").count()})')
        pg.mouse.move(2, 2)
        pg.wait_for_timeout(200)
        check(pg.locator('.lane-plot .cursor').count() == 0, f'{dev}: the crosshair goes when the pointer leaves')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: horizontal overflow')
        check(not errors, f'{dev}: console errors {errors[:2]}')
        ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the lanes behave on the iPhone, the iPad and the desktop')
sys.exit(1 if failures else 0)
