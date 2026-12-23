"""Developer script (not a test: run_all.py skips it): the README pictures of the Inventory pages (Beans, Gear, Milk and the world map), made with INVENTED data against a temporary copy of the app and its mock
machine (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched; never data_real/). The other README pictures (the Dashboard, Diagnose, Profiles, Shots and Settings) are
`python tests/capture_pages.py OUT_DIR --docs`.

    python tests/capture_readme.py OUT_DIR        # beans.png, gear.png, milk.png, worldmap.png (1400 px wide, the light theme)"""
import datetime
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

day = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


def post(port, path, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


def bag(roast, weight, used=0, status='open'):
    return {'id': 'b' + roast.replace('-', ''), 'roast_date': roast, 'weight_g': weight, 'batch': '', 'opened_at': roast if status != 'unopened' else '', 'status': status,
            'usage': [{'at': day(1) + 'T08:00:00', 'dose_g': used, 'shot': 257}] if used else []}


BEANS = [
    {'name': 'Kenya Kirinyaga AA', 'roaster': 'Sample Roasters', 'base_process': 'Washed', 'roast_level': 1, 'origins': [{'country': 'Kenya', 'percent': 100}], 'tasting_notes': ['Blackcurrant', 'Grapefruit', 'Cane sugar'],
     'bags': [bag(day(11), 250, 40), bag(day(3), 250, 0, 'unopened')], 'price': 5200, 'pack_weight_g': 250, 'currency': 'HUF', 'brew': {'dose_g': 18, 'yield_g': 40, 'time_s': 28}, 'my_rating': 8, 'category': 'specialty', 'score': 88},
    {'name': 'Colombia Pink Bourbon', 'roaster': 'Example Coffee', 'base_process': 'Natural', 'fermentation': 'Anaerobic', 'origins': [{'country': 'Colombia', 'percent': 100}], 'tasting_notes': ['Blueberry jam', 'Mango'],
     'bags': [bag(day(26), 250, 190)], 'price': 4900, 'pack_weight_g': 250, 'currency': 'HUF', 'brew': {'dose_g': 18}, 'my_rating': 9},
    {'name': 'Ethiopia Guji', 'roaster': 'Sample Roasters', 'base_process': 'Natural', 'origins': [{'country': 'Ethiopia', 'percent': 100}], 'bags': [bag(day(5), 1000, 0, 'unopened')], 'price': 15900, 'pack_weight_g': 1000, 'currency': 'HUF'},
    {'name': 'House blend', 'roaster': 'Local', 'origins': [{'country': 'Brazil', 'percent': 60}, {'country': 'Guatemala', 'percent': 40}], 'bags': [bag(day(18), 1000, 300)], 'price': 8900, 'pack_weight_g': 1000, 'currency': 'HUF'},
]
GEAR = [{'kind': 'grinder', 'name': 'Sample flat-burr grinder', 'type': 'flat', 'burr_mm': 64}, {'kind': 'basket', 'name': 'Precision basket 18 g'}, {'kind': 'basket', 'name': 'Precision basket 20 g'},
        {'kind': 'screen', 'name': 'Puck screen 58.5 mm'}, {'kind': 'scale', 'name': 'Bluetooth scale', 'connection': 'bluetooth'}]


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with c.Rig() as rig, sync_playwright() as p:
        for bean in BEANS:
            post(rig.port, '/api/beans', {'bean': {'enabled': True, 'category': 'normal', 'brew': {}, **bean}})
        for item in GEAR:
            saved = post(rig.port, '/api/equipment/items', item)
            if saved.get('kind') != 'basket' or 'Precision basket 18 g' == saved.get('name'):
                post(rig.port, '/api/equipment/active', {'kind': saved['kind'], 'id': saved['id']})
        for name, n in (('Plant milk barista', 3), ('Whole milk 3.5 %', 1)):
            post(rig.port, '/api/milk/cartons', {'name': name, 'volume_ml': 1000, 'price': 450, 'currency': 'HUF', **({'count': n} if n > 1 else {})})
        for i in range(14):
            post(rig.port, '/api/milk/consume', {'drink': 'cappuccino' if i % 3 else 'cortado'})
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={'width': 1400, 'height': 900})
        ctx.add_init_script(c.theme_script('light'))
        for page, file in (('beans', 'beans'), ('gear', 'gear'), ('milk', 'milk')):
            pg = ctx.new_page()
            pg.goto(rig.url(page))
            pg.wait_for_timeout(3000)
            pg.screenshot(path=str(out / f'{file}.png'), full_page=(page != 'beans'))
            if page == 'beans':
                pg.locator('#worldMap').scroll_into_view_if_needed()
                pg.wait_for_timeout(800)
                pg.locator('#worldMap').screenshot(path=str(out / 'worldmap.png'))
            pg.close()
        browser.close()


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
