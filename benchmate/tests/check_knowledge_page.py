"""Developer script (not a test: run_all.py skips it): the two Knowledge pages (the flavour wheel with the library's coffees, the Coffee water calculator) in a real browser at the eight
phone / iPad sizes, a laptop and a 4K desktop, light and dark, with the sample coffees of sample_data.py on a temporary copy of the app (capture_pages.py's Rig; the real machine, the Pi and the
real data/ are never touched).

    python tests/check_knowledge_page.py [OUT_DIR] [--light | --dark | --once]   # pictures to OUT_DIR when given; one theme, or the actions only (parts to run side by side); exit code 1 on a failure

Checks: nothing wider than the screen, no cut text, 44 px targets, no text under 12 px, no numbers of the rim over each other and no console error; then, once: a coffee, a wedge, a family, the
search, Hungarian, the keyboard, a hostile coffee, the grams for every recipe and bottle, the taste steps, the address of a recipe, a library that is empty and one that cannot be read."""
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
ONCE = '--once' in sys.argv   # the actions only, without the round of sizes
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items()}, 'laptop': (1440, 900), 'k4': (2560, 1440)}
THEMES = [] if ONCE else [t for t in ('light', 'dark') if f'--{t}' in sys.argv] or ['light', 'dark']
MOUSE = ('laptop', 'k4')
failures = []
check = lambda cond, what: None if cond else failures.append(what)
MEASURE = """() => {
  const out = [], vw = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > vw) out.push('wider than the screen: ' + document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('#main *')) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || e.closest('svg') || e.matches('.gm-page-title')) continue;
    if (r.right > vw + 1 || r.left < -1) out.push('off the screen: ' + e.className);
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 2 && s.display !== 'inline' && (s.overflowX !== 'visible' || !e.childElementCount || e.matches('button, a, p'))) out.push('cut: ' + e.className + ' ' + e.textContent.trim().slice(0, 24));
    if (matchMedia('(pointer:coarse)').matches && e.matches('button, summary, input, .kn-btn, .kn-link') && r.height < 43.5) out.push('small: ' + e.className + ' ' + Math.round(r.height));
    if (!e.childElementCount && e.textContent.trim() && parseFloat(s.fontSize) < 12) out.push('tiny: ' + e.textContent.trim().slice(0, 20));
  }
  const marks = [...document.querySelectorAll('.fw-mark circle')].map(m => m.getBoundingClientRect());
  if (marks.some((a, i) => marks.some((b, j) => j > i && Math.hypot(a.x - b.x, a.y - b.y) < a.width - 0.5))) out.push('two numbers of the rim cover each other');
  const mark = document.querySelector('.fw-mark text');
  if (mark && mark.getBoundingClientRect().height < 11) out.push('a number of the rim is too small: ' + mark.getBoundingClientRect().height.toFixed(1) + ' px, wheel ' + document.getElementById('wpMain').clientWidth);
  if (/NaN|undefined|null|Infinity/.test(document.getElementById('main').innerText)) out.push('a value that is none');
  return [...new Set(out)].slice(0, 6);
}"""
HOSTILE = {'name': '<img src=x onerror=alert(1)>', 'roaster': 'Test', 'tasting_notes': ['<b>bold</b>', 'raspberry'], 'enabled': True, 'origins': [], 'bags': [], 'brew': {}, 'category': 'normal'}


def grams(pg):
    return [float(x) for x in re.findall(r'([\d.]+)\s*g\b', pg.locator('#salts').inner_text())][:2]


with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()

    def page(name, size, theme='light', query='', before=None):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size not in MOUSE, has_touch=size not in MOUSE)
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        pg.set_default_timeout(8000)
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('dialog', lambda d: (errors.append('an alert fired'), d.dismiss()))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        if before:
            before(pg)
        pg.goto(rig.url(name) + query)
        pg.wait_for_load_state('networkidle')
        return ctx, pg, errors

    # before anything is in the library
    ctx, pg, errors = page('knowledge', 'laptop')
    check(pg.locator('#say').inner_text() == 'Flavour wheel' and not pg.locator('#coffeesBox').is_visible() and pg.locator('.kn-fam').count() == 9, 'empty library: the wheel and its families stand alone')
    check('Inventory' in pg.locator('#sub').inner_text(), 'empty library: it says where the notes come from')
    check(not pg.evaluate(MEASURE) and not errors, f'empty library: {pg.evaluate(MEASURE)} {errors[:2]}')
    pg.goto(rig.url('coffee-water'))
    pg.wait_for_load_state('networkidle')
    check(not pg.locator('#suitsBox').is_visible() and pg.locator('#say').inner_text().startswith('Balanced water'), 'empty library: the calculator starts with Balanced')
    ctx.close()

    sample_data.seed(rig.copy / 'data', rig.port)
    for size in SIZES:
        for theme in THEMES:
            for name in ('knowledge', 'coffee-water'):
                tag = f'{size} {theme} {name}'
                ctx, pg, errors = page(name, size, theme)

                def look(what, pg=pg, tag=tag, size=size, theme=theme, name=name):
                    pg.wait_for_timeout(120)
                    for x in pg.evaluate(MEASURE):
                        failures.append(f'{tag} {what}: {x}')
                    if OUT:
                        OUT.mkdir(parents=True, exist_ok=True)
                        pg.screenshot(path=str(OUT / f'{name}-{size}-{theme}-{what}.png'), full_page=True)

                look('start')
                if name == 'knowledge':
                    pg.locator('#coffees .kn-row').first.click()
                    look('coffee')
                    pg.locator('#wpCard .kn-row').first.click()
                    look('flavour')
                    pg.locator('[data-lang-toggle]').click()
                    pg.fill('#wpSearch', 'csokol')
                    look('hungarian')
                    check(pg.locator('#hits .kn-chip').count() >= 1, f'{tag}: a Hungarian word is found')
                else:
                    pg.click('[data-litres="own"]')
                    pg.fill('#ownLitres', '1,5')
                    pg.click('#sharp')
                    for s in pg.locator('summary').all():
                        s.click()
                    look('tuned')
                check(not errors, f'{tag}: page errors {errors[:2]}')
                ctx.close()

    # the wheel, once with a mouse
    ctx, pg, errors = page('knowledge', 'laptop')
    rows = pg.locator('#coffees .kn-row')
    check(rows.count() == len(sample_data.BEANS) and rows.first.locator('b').inner_text() == 'Daily House Blend', 'the coffees, those with an open bag first')
    check(pg.locator('.fw-mark').count() > 5 and pg.locator('.kn-hub b').inner_text().isdigit(), 'numbers on the rim and the count in the centre')
    pg.locator('#coffees .kn-row', has_text='Kirinyaga').click()
    lit = pg.locator('#wpMain path.fw-on').count()
    check(lit >= 6 and pg.locator('#say').inner_text().startswith('Kirinyaga PB is '), f'a coffee keeps its flavours in colour ({lit})')
    check(pg.locator('#wpCard .kn-row').count() == 3, 'its three notes on the card')
    href = pg.locator('#wpCard a.kn-btn').get_attribute('href')
    check(re.fullmatch(r'coffee-water\.html\?water=[ABCD]', href or '') is not None, f'the link to its water ({href})')
    pg.locator('#coffees .kn-row[aria-pressed=true]').click()
    check(pg.locator('#wpMain svg.fw-dim').count() == 0 and pg.locator('.kn-fam').count() == 9, 'a second press puts it back')
    pg.locator('#wpMain path[data-id="fruity/berry"]').dispatch_event('click')
    check(pg.locator('#wpCard h2').inner_text() == 'Berry' and pg.locator('.kn-hub b').inner_text() == 'Berry', 'a wedge opens its card and says its name in the centre')
    check(pg.locator('#wpCard .kn-row').count() == 2, 'the two coffees with a berry (blackcurrant, strawberry)')
    pg.locator('#wpCard .kn-chip', has_text='Raspberry').click()
    check(pg.locator('#wpCard h2').inner_text() == 'Raspberry' and pg.locator('#wpCard .kn-other').inner_text() == 'Málna', 'inside it, a flavour with its Hungarian name')
    check([b.inner_text() for b in pg.locator('.kn-way button').all()] == ['Whole wheel', 'Fruity', 'Berry'], 'the way back')
    pg.locator('.kn-way button', has_text='Whole wheel').click()
    check(pg.locator('.kn-fam').count() == 9, 'the whole wheel')
    pg.locator('#wpMain path[data-id="floral"]').focus()
    pg.keyboard.press('Enter')
    check(pg.locator('#wpCard h2').inner_text() == 'Floral' and pg.evaluate("document.activeElement.dataset.id") == 'floral', 'Enter picks a wedge and the focus stays on it')
    pg.keyboard.press(' ')
    check(pg.locator('.kn-fam').count() == 9, 'Space puts it back')
    pg.locator('.kn-fam', has_text='Fruity').press('Enter')
    check(pg.evaluate("document.activeElement.id") == 'wpCard', 'after a button that is gone the focus is on the card')
    pg.fill('#wpSearch', 'mandarin')
    check(pg.locator('#hits .kn-chip').count() >= 1 and pg.locator('#wpMain path.fw-on').count() >= 2, "a roaster's word is found by where it lands")
    pg.fill('#wpSearch', 'zzzz')
    check('Nothing found' in pg.locator('#hits').inner_text(), 'nothing found is said')
    pg.fill('#wpSearch', '')
    pg.click('[data-lang-toggle]')
    pg.reload()
    pg.wait_for_load_state('networkidle')
    check(pg.locator('#coffeesTitle').inner_text() == 'A kávéid' and pg.evaluate('document.documentElement.lang') == 'hu' and pg.locator('#say').inner_text().startswith('A kávéid fő íze'), 'Hungarian is kept')
    pg.click('[data-lang-toggle]')
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': HOSTILE}).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    pg.reload()
    pg.wait_for_load_state('networkidle')
    pg.locator('#coffees .kn-row', has_text='<img').click()
    check(pg.locator('#main img').count() == 0 and '<b>bold</b>' in pg.locator('#wpCard').inner_text(), 'a hostile name and note stay text')
    check(not errors, f'the wheel: page errors {errors[:2]}')
    ctx.close()

    # the small wheel: a tap opens the family
    ctx, pg, errors = page('knowledge', 'mini-portrait')
    check(pg.locator('#wpMain [role=button]').count() == 0 and not pg.locator('#wpMain .fw-label').first.is_visible(), 'phone: a wheel without names')
    pg.locator('#wpMain path[data-id="fruity/berry"]').dispatch_event('click')
    check(pg.locator('#wpCard h2').inner_text() == 'Fruity', 'phone: a tap opens the family')
    ctx.close()

    # the calculator
    ctx, pg, errors = page('coffee-water', 'laptop', query='?water=D')
    check(grams(pg) == [0.86, 0.42] and pg.locator('[data-water=D].kn-recipe').get_attribute('aria-pressed') == 'true', f'the address picks the recipe ({grams(pg)})')
    for rid, want in (('A', [0.86, 0.25]), ('B', [0.92, 0.29]), ('C', [0.86, 0.34])):
        pg.click(f'.kn-recipe[data-water={rid}]')
        check(grams(pg) == want and all(f'{x:.2f}' in pg.locator('#steps').inner_text() for x in want), f'{rid}: {grams(pg)}, the steps say the same')
    pg.click('[data-litres="1"]')
    check(grams(pg) == [0.17, 0.07] and 'off' in pg.locator('#salts').inner_text(), f'one litre: {grams(pg)}, with the warning')
    pg.click('[data-litres="own"]')
    pg.fill('#ownLitres', '10')
    check(grams(pg) == [1.72, 0.67] and 'off' not in pg.locator('#salts').inner_text(), f'ten litres: {grams(pg)}')
    pg.fill('#ownLitres', '0')
    check(grams(pg) == [1.72, 0.67] and pg.locator('#ownLitres').get_attribute('aria-invalid') == 'true', 'a bottle of nothing is refused, the last grams stay')
    pg.click('[data-litres="5"]')
    for _ in range(3):
        pg.click('#sharp')
    check(grams(pg) == [0.86, 0.46] and pg.locator('#sharp').is_disabled() and 'adjusted' in pg.locator('#say').inner_text(), f'three steps up is the end ({grams(pg)})')
    pg.click('#back')
    check(grams(pg) == [0.86, 0.34] and not pg.locator('#back').is_visible(), 'back to the recipe')
    pg.locator('.kn-suit').first.click()
    check(pg.locator('.kn-suit').count() == len(sample_data.BEANS) + 1 and pg.locator('#main img').count() == 0, 'every coffee with its water, the hostile name as text')
    check(not errors, f'the calculator: page errors {errors[:2]}')
    ctx.close()

    # the library cannot be read: both pages still work
    fail = lambda pg: pg.route('**/api/beans', lambda r: r.fulfill(status=500, body='{"error":"x"}'))
    ctx, pg, errors = page('knowledge', 'laptop', before=fail)
    check('could not be read' in pg.locator('#sub').inner_text() and pg.locator('.kn-fam').count() == 9 and not errors, f'no library: the wheel says so ({errors[:2]})')
    ctx.close()
    ctx, pg, errors = page('coffee-water', 'laptop', before=fail)
    check(grams(pg) == [0.86, 0.34] and not errors, f'no library: the calculator works ({errors[:2]})')
    ctx.close()
    browser.close()

print('\n'.join(failures) if failures else 'the Knowledge pages behave at every size, both themes')
sys.exit(1 if failures else 0)
