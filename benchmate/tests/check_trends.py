"""Developer script (not a test: run_all.py skips it): the Trends card of the Diagnosis tab in a real browser, on a laptop and an iPhone, both themes, against a temporary copy of the
app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Shots of two profiles are added to the sample; it checks
- the "Last N" list is in order (10, 20, 40, All) and the profile list names both profiles with their counts,
- the button says "Load history" and carries one pictogram,
- choosing a profile loads and shows only that profile's shots (chart table and counts), choosing "All profiles" shows them all,
- nothing overflows. Pictures go to OUT_DIR when given.

    python tests/check_trends.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
SHOT = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))

def sheet_pick(pg, value):   # the trend's profile is chosen in the sheet: its button stands after the hidden select
    pg.click('[data-dx="trend-profile"] + .cp-open')
    pg.click(f'#cpSheet[open] .cp-row[data-id="{value}"]')


with c.Rig() as rig, sync_playwright() as p:
    # 257 is "Kirinyaga PB B68"; add five more of it and five of "Modern Sweet", a day apart
    for n in range(10):
        s = json.loads(json.dumps(SHOT))
        s['shot']['id'] = 300 + n
        s['shot']['timestamp_iso_utc'] = f'2099-01-{n + 1:02d}T08:00:00Z'
        if n % 2:
            s['shot']['profile_name'] = 'Modern Sweet'
            s['shot']['profile_id'] = 'modern-sweet'
        s.pop('notes', None)
        s.pop('local_notes', None)
        (rig.copy / 'data' / 'shots' / f'shot-{300 + n:06d}.json').write_text(json.dumps(s), encoding='utf-8')
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('laptop', (1280, 900)), ('upright', (440, 956))):
            tag = f'{dev} {theme}'
            ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
            pg.wait_for_selector('#headCard:not([hidden])')
            pg.get_by_role('tab', name='Diagnosis').or_(pg.get_by_text('Diagnosis', exact=True)).first.click()
            pg.wait_for_selector('[data-dx="trend-limit"]', timeout=15000)
            limits = pg.locator('[data-dx="trend-limit"] option').all_inner_texts()
            check(limits == ['Last 10', 'Last 20', 'Last 40', 'All'], f'{tag}: the list is not in order: {limits}')
            profiles = pg.locator('[data-dx="trend-profile"] option').all_inner_texts()
            check(profiles[0] == 'All profiles' and any(x.startswith('Modern Sweet (5)') for x in profiles) and any(x.startswith('Kirinyaga PB B68 (6)') for x in profiles), f'{tag}: the profiles: {profiles}')
            btn = pg.locator('[data-dx="trend-load"]')
            check(btn.inner_text().strip() == 'Load history' and btn.locator('svg').count() == 1, f'{tag}: the button reads {btn.inner_text()!r} with {btn.locator("svg").count()} pictograms')
            sheet_pick(pg, 'Modern Sweet')
            pg.select_option('[data-dx="trend-limit"]', 'all')
            btn.click()
            pg.wait_for_function("document.querySelectorAll('.dx-trend-box').length >= 4 || document.querySelector('.dx-trend-summary')", timeout=20000)
            pg.wait_for_function("document.querySelector('[data-dx=\"trend-load\"]') && !document.querySelector('[data-dx=\"trend-load\"]').disabled", timeout=20000)
            rows = pg.locator('.dx-table').last.locator('tbody tr')
            names = {r.locator('td').nth(2).inner_text() for r in rows.all()}
            check(rows.count() == 5 and names == {'Modern Sweet'}, f'{tag}: a profile filter shows only that profile ({rows.count()} rows, {names})')
            pg.select_option('[data-dx="trend-limit"]', '10')
            sheet_pick(pg, '')
            pg.click('[data-dx="trend-load"]')
            pg.wait_for_function("document.querySelector('[data-dx=\"trend-load\"]') && !document.querySelector('[data-dx=\"trend-load\"]').disabled", timeout=20000)
            check(pg.locator('.dx-table').last.locator('tbody tr').count() == 10, f'{tag}: all profiles, last 10 -> {pg.locator(".dx-table").last.locator("tbody tr").count()} rows')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            # a long profile name widens the profile select: the controls must still stay inside their card (the iPhone case of 1.5.97)
            pg.evaluate("document.querySelector('[data-dx=\"trend-profile\"]').add(new Option('A long profile name of the kind people give them (34)', 'x'))")
            out = pg.evaluate("""() => { const head = document.querySelector('.dx-trend-controls').parentElement.getBoundingClientRect().right;
              return [...document.querySelectorAll('.dx-trend-controls, .dx-trend-controls > *')].filter(e => e.getBoundingClientRect().right > head + 1).length; }""")
            check(out == 0, f'{tag}: the Trends controls stay inside the card ({out} stick out)')
            check(not errors, f'{tag}: page errors {errors[:2]}')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.locator('.dx-panel-head', has_text='Trends').first.scroll_into_view_if_needed()
                pg.screenshot(path=str(OUT / f'trends-{dev}-{theme}.png'))
            ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the Trends card: ordered list, short button, profile filter')
sys.exit(1 if failures else 0)
