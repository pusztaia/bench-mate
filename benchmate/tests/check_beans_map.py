"""Developer script (not a test: run_all.py skips it): Inventory -> Beans, the coffee world map's *Show all* button, in a real browser on a laptop and a phone against a temporary copy of
the app with sample coffees seeded through its own API (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/check_beans_map.py        # exit code 1 on a failure

Checks: a country picked on the map (a chip) puts its name in the Search box and lists only its coffees, in stock or finished; *Show all* clears the search and hides itself; typing another search
hides the button; no console error."""
import datetime
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

DEVICES = [('laptop', 1440, 900, False), ('phone', 440, 956, True)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)
day = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


def bag(roast, weight, status='open'):
    return {'id': 'b' + roast.replace('-', ''), 'roast_date': roast, 'weight_g': weight, 'batch': '', 'opened_at': roast, 'status': status, 'usage': []}


BEANS = [
    {'name': 'Kenya Kirinyaga PB', 'roaster': 'Test Roasters', 'origins': [{'country': 'Kenya', 'percent': 100}], 'bags': [bag(day(9), 250)]},
    {'name': 'Colombia Manos Juntas', 'roaster': 'Test Roasters', 'origins': [{'country': 'Colombia', 'percent': 100}], 'bags': [bag(day(30), 250)]},
    {'name': 'House blend', 'roaster': 'Local', 'origins': [{'country': 'Brazil', 'percent': 100}], 'bags': [bag(day(40), 250, 'empty')]},   # the bag is empty: nothing in stock
]


with c.Rig() as rig, sync_playwright() as p:
    for bean in BEANS:
        body = json.dumps({'bean': {'enabled': True, 'category': 'normal', 'brew': {}, **bean}}).encode()
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    browser = p.chromium.launch()
    for dev, w, h, touch in DEVICES:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=touch, has_touch=touch)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
        pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
        pg.goto(rig.url('beans'))
        pg.wait_for_selector('.bean-row', timeout=15000)
        if not pg.locator('#worldMap').evaluate('e => e.open'):
            pg.locator('#worldMap > summary').click()
        pg.wait_for_selector('.wm-chip', timeout=15000)
        cards = pg.locator('.bean-row')
        check(cards.count() == 3 and pg.locator('#wmPick').is_hidden(), f'{dev}: every coffee, no Show all button before a pick ({cards.count()})')
        for country in ('Brazil', 'Kenya'):   # a finished coffee's country, then one in stock
            pg.locator(f'.wm-chip[data-country="{country}"]').click()
            check(pg.locator('#search').input_value() == country and cards.count() == 1, f'{dev}: {country} lists its one coffee ({cards.count()})')
            check(pg.locator('#wmPick').is_visible() and country in pg.locator('#wmPicked').inner_text(), f'{dev}: the button and {country} show')
            pg.locator('#wmShowAll').click()
            check(pg.locator('#search').input_value() == '' and cards.count() == 3 and pg.locator('#wmPick').is_hidden(), f'{dev}: Show all after {country}')
        # typing another search ends the pick
        pg.locator('.wm-chip[data-country="Kenya"]').click()
        pg.fill('#search', 'colombia')
        check(pg.locator('#wmPick').is_hidden(), f'{dev}: another search hides the button')
        if touch:
            pg.locator('.wm-chip[data-country="Kenya"]').click()
            bb = pg.locator('#wmShowAll').bounding_box()
            check(bb['height'] >= 43.5, f'{dev}: Show all is at least 44 px high ({bb["height"]:.0f})')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: no horizontal overflow')
        check(not [e for e in errors if 'Failed to load resource' not in e], f'{dev}: console errors: {errors[:2]}')
        ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'Show all on the Beans world map works on the laptop and the phone')
sys.exit(1 if failures else 0)
