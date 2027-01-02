"""Developer script (not a test: run_all.py skips it): Shots -> Analysis in a real browser at the eight phone / iPad sizes, a laptop and a 4K desktop, light and dark, with the sample shots of
sample_data.py on a temporary copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_analysis_page.py [OUT_DIR] [--light | --dark]   # pictures to OUT_DIR when given; one theme only (two runs side by side are faster); exit code 1 on a failure

Checks: nothing wider than the screen, no cut text, 44 px targets, no text under 12 px and no console error in every view; the head row; then, once: the sentence, the letters and the four charts, the
shared readout, a figure's trend, the figures of the note (ground coffee, grind), four shots at most, the group's choice sheet, the table (search, Unrated, sorting, pins, ticks), a profile opens its
shots, the addresses of before 1.6.24, Back, a shot that cannot be read and an app without shots."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
THEMES = [t for t in ('light', 'dark') if f'--{t}' in sys.argv] or ['light', 'dark']
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items()}, 'laptop': (1440, 900), 'k4': (2560, 1440)}
MOUSE = ('laptop', 'k4')
failures = []
check = lambda cond, what: None if cond else failures.append(what)
MEASURE = """() => {
  const out = [], vw = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > vw) out.push('wider than the screen: ' + document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('#main *')) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || e.closest('svg, .sr-only, .st-pages')) continue;
    if (r.right > vw + 1) out.push('off the screen: ' + e.className);
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 2 && s.display !== 'inline' && !e.matches('#profiles, #figures, #rows, .cp-open')) out.push('cut: ' + e.className + ' ' + e.textContent.trim().slice(0, 24));
    if (matchMedia('(pointer:coarse)').matches && e.matches('button, summary, input, .an-pick a') && !e.matches('a') && r.height < 43.5) out.push('small: ' + e.className + ' ' + Math.round(r.height));
    if (!e.childElementCount && e.textContent.trim() && parseFloat(s.fontSize) < 12) out.push('tiny: ' + e.textContent.trim().slice(0, 20));
  }
  if (/NaN|undefined|null|Infinity/.test(document.getElementById('main').innerText)) out.push('a value that is none');
  return [...new Set(out)].slice(0, 6);
}"""


with c.Rig() as rig, sync_playwright() as p:
    sample_data.seed(rig.copy / 'data', rig.port)
    for i, f in enumerate(sorted((rig.copy / 'data' / 'shots').glob('shot-*.json'))):   # the sample shots share one curve: make each a little different
        d = json.loads(f.read_text(encoding='utf-8'))
        for s in d['samples']:
            s['pressure_bar'] = round((s['pressure_bar'] or 0) * (0.86 + (i * 5 % 7) * 0.04), 2)
        f.write_text(json.dumps(d), encoding='utf-8')
    browser = p.chromium.launch()
    waiting = []   # the requests without an answer, said when a page does not draw

    def page(size, theme='light', hash_='', before=None):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size not in MOUSE, has_touch=size not in MOUSE)
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        pg.set_default_timeout(8000)
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        waiting.clear()
        pg.on('request', lambda r: waiting.append(r))
        for done in ('requestfinished', 'requestfailed'):
            pg.on(done, lambda r: waiting.remove(r) if r in waiting else None)
        if before:
            before(pg)
        pg.goto(rig.url('shot-analysis') + hash_)
        return ctx, pg, errors

    def drawn(pg):   # the picked shots and the group behind them are read
        try:
            pg.wait_for_selector('.an-chart svg .an-line', state='attached', timeout=15000)
        except Exception as e:
            raise SystemExit(f'no chart: "{pg.locator("#say").inner_text()}", status "{pg.locator("#status").inner_text()}", {pg.url}, unanswered: {[r.url for r in waiting]}') from e
        pg.wait_for_load_state('networkidle')

    def two_firmwares(pg):   # every other shot with another firmware (firmware_log.py)
        def rows(route):
            answer = route.fetch()
            data = answer.json()
            for i, row in enumerate(data['shots']):
                row['firmware'] = {'display': ('v1.10.0-25-ga224bdb7', 'v1.10.0-53-g1b5cd28e')[i % 2], 'controller': 'v1.10.0-25-ga224bdb7'}
            route.fulfill(response=answer, json=data)
        pg.route('**/api/insights', rows)

    for size in SIZES:
        for theme in THEMES:
            tag = f'{size} {theme}'
            ctx, pg, errors = page(size, theme, before=two_firmwares, hash_='#view=compare&cmp=shot-000257.json,shot-000256.json')
            drawn(pg)
            said = pg.locator('#sayNote').inner_text()
            check(said.startswith('Different firmware: A v1.10.0-'), f'{tag}: the firmware is not told apart: {said}')

            def look(name, pg=pg, tag=tag, size=size, theme=theme):
                pg.wait_for_timeout(150)
                for x in pg.evaluate(MEASURE):
                    failures.append(f'{tag} {name}: {x}')
                if OUT:
                    OUT.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(OUT / f'{size}-{theme}-{name}.png'), full_page=True)

            head = pg.evaluate("""() => { const r = s => { const b = document.querySelector(s).getBoundingClientRect(); return b.height ? [Math.round(b.top), Math.round(b.height), Math.round(b.left)] : null; };
                return { views: r('#viewSwitch'), pages: r('.gm-page-head .gm-subnav') || r('.st-pages > summary'), sync: r('#syncBtn') }; }""")
            check(all(abs(head['views'][k] - head[o][k]) <= 1 for o in ('pages', 'sync') for k in (0, 1)), f'{tag}: the views, the Shots switch and Sync in one row, as tall as each other ({head})')
            check(head['sync'][2] > max(head['views'][2], head['pages'][2]), f'{tag}: Sync is the last')
            menu = pg.locator('.st-pages > summary')
            check(not menu.is_visible() or menu.evaluate('e => e.scrollWidth <= e.clientWidth'), f'{tag}: the page menu\'s name is cut')
            look('two')
            pg.click('[data-quick=last]') if pg.locator('[data-quick=last]').is_visible() else None
            pg.click('[data-figure]:nth-of-type(1)')
            pg.click('#figuresMore')
            if pg.locator('#shelfBtn').is_visible():
                pg.click('#shelfBtn')
            drawn(pg)
            check(pg.locator('.an-line.an-D').count() == 4, f'{tag}: four shots in four charts')
            check(pg.locator('.an-chart svg:visible').count() == (1 if SIZES[size][0] <= 700 else 4), f'{tag}: a phone upright shows one chart, the others four')
            check(pg.locator('.an-strip svg').first.bounding_box()['width'] > (90 if SIZES[size][0] > 700 else 280), f'{tag}: the dots of a figure have room')
            look('four')
            for _ in range(3):
                pg.locator('.an-row[aria-pressed=true]').last.click()
            drawn(pg)
            look('one')
            pg.click('#viewSwitch [data-view=shots]')
            look('shots')
            check(pg.evaluate("(t => t.scrollWidth <= t.parentElement.clientWidth - 2 * parseFloat(getComputedStyle(t.parentElement).paddingLeft) + 1)(document.getElementById('shotsTable'))"), f'{tag}: the table is wider than its panel')
            check(pg.locator('#shotsTable tbody b').first.bounding_box()['height'] < 30, f'{tag}: a date on one line')
            pg.click('#viewSwitch [data-view=profiles]')
            look('profiles')
            check(not errors, f'{tag}: page errors {errors[:2]}')
            ctx.close()

    # opening Analysis or the Viewer asks the machine for nothing, and Sync reads its profile list once
    for name in ('shot-analysis', 'shot-viewer'):
        asked = lambda: [m['tp'] for m in rig.machine.requests if m['tp'].startswith('req:profiles')]
        ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
        pg = ctx.new_page()
        before = len(asked())
        pg.goto(rig.url(name))
        pg.wait_for_load_state('networkidle')
        pg.wait_for_timeout(1500)
        check(len(asked()) == before, f'{name}: opening it asked the machine {asked()[before:]}')
        pg.click('#syncBtn')
        pg.wait_for_function("(() => { const b = document.getElementById('syncBtn'); return !b.classList.contains('busy') && /^Sync /.test(document.getElementById('status').textContent); })()", timeout=30000)
        check(asked()[before:] == ['req:profiles:list'], f'{name}: Sync asked the machine {asked()[before:]}')
        ctx.close()

    # once, on the laptop and on a phone: what the buttons do
    text = lambda pg, sel: pg.locator(sel).first.inner_text()
    ctx, pg, errors = page('laptop')
    drawn(pg)
    check(text(pg, '#say').startswith('Shot A ') and text(pg, '#say').endswith('.'), f'the comparison in a sentence ({text(pg, "#say")})')
    check(pg.locator('.an-pick').count() == 2 and pg.locator('.an-pick a').first.get_attribute('href') == 'shot-viewer.html?shot=257', 'two picked, each a link to the Viewer')
    check(pg.locator('.an-chart svg path.an-band').count() + pg.locator('.an-chart svg path.an-other').count() > 0, 'the other shots stand behind them')
    svg = pg.locator('.an-chart svg').first
    box = svg.bounding_box()
    pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + 60)
    check(pg.locator('.an-chart h3 .v').count() == 8 and ', at ' in text(pg, '.an-chart h3'), 'pointing at one chart reads all four')
    pg.mouse.move(5, 5)
    check(pg.locator('.an-chart h3 .v').count() == 0, 'and leaving it ends that')
    pg.click('#figuresMore')
    names = pg.locator('.an-fig b').all_inner_texts()
    check('Ground coffee' in names and 'Grind setting' in names and '18.0' in text(pg, '.an-fig[data-figure=dose]'), f'the note\'s ground coffee and grind are figures ({names})')
    pg.click('.an-fig[data-figure=time]')
    check(pg.locator('.an-trend svg').count() == 1 and pg.evaluate("document.activeElement.dataset.figure") == 'time', 'a figure opens shot by shot, the focus stays')
    pg.click('[data-phase=pressure_avg]')
    check('pressure' in text(pg, '#phaseTable thead'), 'the phases show another figure')
    pg.locator('#group + .cp-open').click()
    pg.locator('dialog[open] >> text=Every shot').click()
    drawn(pg)
    check('group=all' in pg.url and pg.locator('.an-row').count() == 9 and text(pg, '#rowsMore') == 'Show all 14 shots', 'every shot as the group, the first nine rows')
    pg.click('#rowsMore')
    check(pg.locator('.an-row').count() == 14, 'then all of them')
    pg.click('[data-quick=last]')
    pg.locator('.an-row[aria-pressed=false]').first.click()
    check(pg.locator('.gm-toast').is_visible() and pg.locator('.an-row[aria-pressed=true]').count() == 4, 'a fifth shot is refused, in words')
    # the table
    pg.click('[data-view=shots]')
    rows = pg.locator('#shotsTable tbody tr')
    check(rows.count() == 14 and text(pg, '#shotsTitle') == '14 shots' and text(pg, '#go') == 'Compare 4 shots', 'the table and the button that follows the ticks')
    pg.fill('#find', 'huila lever')
    few = rows.count()
    check(0 < few < 14, f'the search narrows the table ({few})')
    pg.fill('#find', '')
    pg.click('#unrated')
    check(text(pg, '#shotsTitle') == '0 shots' and 'No shot matches.' in text(pg, '#shotsTable'), 'Unrated: every sample shot has a rating')
    pg.click('#unrated')
    pg.click('[data-sort=time]')
    seconds = [int(x) for x in pg.locator('#shotsTable tbody td:nth-child(4)').all_inner_texts()]
    check(seconds == sorted(seconds, reverse=True) and pg.locator('th[aria-sort=descending]').count() == 1 and pg.evaluate("document.activeElement.dataset.sort") == 'time', f'a heading sorts ({seconds})')
    last = rows.last.get_attribute('data-row')
    rows.last.locator('.an-pin').click()
    pg.wait_for_load_state('networkidle')
    check(rows.first.get_attribute('data-row') == last and pg.locator('tr.on').count() == 4, 'a pin puts the shot on top and ticks nothing')
    pg.locator('tr.on').first.click()
    check(text(pg, '#go') == 'Compare 3 shots', 'a tap on a row takes it off')
    pg.click('#go')
    drawn(pg)
    check(pg.locator('.an-pick').count() == 3 and pg.locator('.an-row').first.get_attribute('data-pick') == last, 'Compare shows the three, the pinned shot first on the shelf')
    pg.go_back()
    check(pg.locator('#shotsView').is_visible(), 'Back returns to the table')
    # profiles
    pg.click('[data-view=profiles]')
    check(text(pg, '#profilesTitle') == '3 profiles, 14 shots' and pg.locator('button.an-prof svg circle').count() > 0, 'a row per profile with its shots as dots')
    name = pg.locator('button.an-prof').nth(1).get_attribute('data-profile')
    pg.locator('button.an-prof').nth(1).click()
    drawn(pg)
    check(name in text(pg, '#group + .cp-open') and pg.locator('.an-pick').count() == 2, 'a profile opens the comparison of its newest two')
    check(not errors, f'page errors {errors[:2]}')
    ctx.close()

    # the phone: a chart at a time; the addresses of before
    ctx, pg, errors = page('mini-portrait', hash_='#view=compare&cmp=shot-000257.json,shot-000256.json')
    drawn(pg)
    check('group=all' in pg.url and pg.locator('.an-pick').count() == 2, 'an old link with two profiles opens over every shot')
    pg.click('[data-curve=t]')
    check(pg.locator('.an-chart:visible h3').inner_text().startswith('Temperature'), 'the phone switches the curve')
    pg.click('#shelfBtn')
    check(pg.locator('.an-row').first.is_visible() and text(pg, '#shelfBtn') == 'Close the list', 'the list unfolds')
    for old, view in (('#view=list', 'shots'), ('#view=stats', 'profiles'), ('#view=shot&shot=shot-000250.json', 'compare'), ('#view=compare&cmp=shot-999999.json&group=p:Gone', 'compare')):
        pg.goto(rig.url('knowledge'))
        pg.goto(rig.url('shot-analysis') + old)
        pg.wait_for_function("v => location.hash.includes('view=' + v) && location.hash.includes('cmp=')", arg=view)
        check(pg.locator(f'#{view}View').is_visible(), f'{old} opens {view}')
        if 'shot=' in old:
            drawn(pg)
            check('shot=250' in pg.locator('.an-pick a').get_attribute('href') and pg.locator('.an-pick').count() == 1, 'the one shot of an old link')
    check(not errors, f'phone: page errors {errors[:2]}')
    ctx.close()

    # a shot that cannot be read, and no shots at all
    ctx, pg, errors = page('laptop', hash_='#view=compare&cmp=shot-000257.json', before=lambda pg: pg.route('**/api/shots/shot-000257.json*', lambda r: r.fulfill(status=500, content_type='application/json', body='{"error":"x"}')))
    pg.wait_for_function("document.getElementById('say').textContent === 'This shot could not be read.'")
    check(not pg.locator('#figuresPanel').is_visible() and not errors, f'an unreadable shot is said, nothing is drawn {errors[:1]}')
    ctx.close()
    ctx, pg, errors = page('laptop', before=lambda pg: pg.route('**/api/insights', lambda r: r.fulfill(status=200, content_type='application/json', body='{"shots":[]}')))
    pg.wait_for_function("document.getElementById('say').textContent === 'No shots yet'")
    for view, sel in (('shots', '#shotsTable'), ('profiles', '#profiles')):
        pg.click(f'[data-view={view}]')
        check('No shots' in text(pg, sel), f'an empty {view} view says so')
    check(not errors, f'empty: page errors {errors[:2]}')
    ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'Shots -> Analysis works at every size')
sys.exit(1 if failures else 0)
