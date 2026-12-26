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
GEAR = [{'kind': 'grinder', 'name': 'Sample flat-burr grinder', 'type': 'flat', 'burr_mm': 64},
        {'kind': 'basket', 'name': 'Precision basket 18 g', 'type': 'precision', 'diameter_mm': 58.5, 'dose_min_g': 16, 'dose_max_g': 19, 'ai_notes': 'Straight walls, fast flow: grind a little finer than for the 20 g basket.'},
        {'kind': 'basket', 'name': 'Precision basket 20 g', 'type': 'precision', 'diameter_mm': 58.5, 'dose_min_g': 18, 'dose_max_g': 22},
        {'kind': 'screen', 'name': 'Puck screen 58.5 mm', 'diameter_mm': 58.5, 'thickness_mm': 0.8}, {'kind': 'scale', 'name': 'Bluetooth scale', 'connection': 'bluetooth', 'resolution_g': 0.1}]
# the Gear page's shots: the script's own answer to /api/insights
SHOTS = [{'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'score_key': 'k', 'scored': True, 'tech_score': 84 + i * 7 % 13, 'timestamp_iso_utc': f'{day(40 - i)}T07:10:00Z', 'duration_s': 28, 'final_weight_g': 38 + (i * 3 % 7 - 3) / 10,
          'target_g': 38, 'profile_name': 'Sample', 'rating': 4 + (i % 3 > 0), 'deleted': False, 'notes': {'beanType': BEANS[i % 3]['name'], 'grindSetting': str(10 + i % 3 * 2 + i % 4 / 2), 'puckScreen': 'Puck screen 58.5 mm',
          'basket': f'Precision basket {20 if i % 4 == 0 else 18} g', 'doseIn': str((20 if i % 4 == 0 else 18) + (i * 5 % 4 - 1) / 2)}} for i in range(40)]


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with c.Rig() as rig, sync_playwright() as p:
        for bean in BEANS:
            post(rig.port, '/api/beans', {'bean': {'enabled': True, 'category': 'normal', 'brew': {}, **bean}})
        for item in GEAR:
            saved = post(rig.port, '/api/equipment/items', item)
            if saved.get('kind') != 'basket' or 'Precision basket 18 g' == saved.get('name'):
                post(rig.port, '/api/equipment/active', {'kind': saved['kind'], 'id': saved['id']})
        for name, n, best in (('Plant milk barista', 6, 160), ('Whole milk 3.5 %', 3, 40)):
            post(rig.port, '/api/milk/cartons', {'name': name, 'volume_ml': 1000, 'price': 450, 'currency': 'HUF', 'expires_on': day(-best), **({'count': n} if n > 1 else {})})
        days = [11, 11, 10, 9, 9, 8, 6, 6, 5, 4, 3, 3, 3, 2, 1, 1, 0]   # one drink on each of these days ago
        post(rig.port, '/api/milk/cartons/open', {'id': next(x['id'] for x in json.loads(urllib.request.urlopen(f'http://127.0.0.1:{rig.port}/api/milk').read())['cartons'] if x['name'].startswith('Plant'))})
        for i in range(len(days)):
            post(rig.port, '/api/milk/consume', {'drink': 'cappuccino' if i % 3 else 'cortado'})
        log = rig.copy / 'data' / 'milk-log.json'
        rows, seen = json.loads(log.read_text(encoding='utf-8')), []
        for r in rows:
            if r['drink_id'] not in seen:
                seen.append(r['drink_id'])
            i = len(seen) - 1
            r['at'] = f"{day(days[i])}T0{7 + (i > 0 and days[i] == days[i - 1])}:{(i * 13) % 60:02d}:00+01:00"
        log.write_text(json.dumps(rows), encoding='utf-8')
        for f in (rig.copy / 'data' / 'milk').glob('*.json'):   # opened and finished on the days of its drinks
            carton, at = json.loads(f.read_text(encoding='utf-8')), [r['at'] for r in rows if r['carton_id'] == json.loads(f.read_text(encoding='utf-8'))['id']]
            if at:
                carton.update(opened_at=at[0][:10], **({'emptied_at': at[-1]} if carton['status'] == 'empty' else {}))
                f.write_text(json.dumps(carton), encoding='utf-8')
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={'width': 1400, 'height': 900})
        ctx.add_init_script(c.theme_script('light'))
        for page, file in (('beans', 'beans'), ('gear', 'gear'), ('milk', 'milk')):
            pg = ctx.new_page()
            if page == 'gear':
                pg.route('**/api/insights', lambda r: r.fulfill(json={'shots': SHOTS, 'engine': 'sample'}))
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
