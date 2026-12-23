"""INVENTED sample data for pictures of the app (capture_overview.py): coffees with bags and ratings, a fortnight of shots with notes, milk cartons and drinks, gear.
Nothing here is real: the names are made up and the shots are copies of the one sample shot of tests/fixtures with other dates, weights and times.
seed(app_data, port) writes into a TEMPORARY app copy's data folder and its running local server, never into a real data/."""
import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'backend'))
import bean_import  # noqa: E402
import shot_notes  # noqa: E402

NOW = datetime.now(timezone.utc)


def day(n):
    return (NOW - timedelta(days=n)).strftime('%Y-%m-%d')


def call(port, path, body=None, method=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method=method or ('POST' if body is not None else 'GET'))
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b'{}')


BEANS = [
    {'name': 'Kirinyaga PB', 'roaster': 'North Star Roasters', 'region': 'Kirinyaga', 'farm': 'Kiriani', 'altitude': '1700-1900 m', 'variety': 'SL28, SL34', 'process': 'Washed', 'base_process': 'Washed',
     'roast': 'Light', 'roast_level': 1, 'roast_profile': 'espresso', 'species': 'Arabica', 'origins': [{'country': 'Kenya', 'percent': 100}], 'score': 87, 'my_rating': 9,
     'tasting_notes': ['blackcurrant', 'grapefruit', 'brown sugar'], 'price': 5200, 'pack_weight_g': 250, 'currency': 'HUF', 'category': 'specialty',
     'brew': {'temperature_c': 94, 'dose_g': 18, 'ratio': 2.3, 'yield_g': 41, 'time_s': 32},
     'my_aspects': {'acidity': 8, 'body': 5, 'sweetness': 7, 'bitterness': 2, 'aftertaste': 7, 'balance': 8},
     'bags': [{'weight_g': 250, 'status': 'open', 'roast_date': day(16), 'opened_at': day(9),
               'usage': [{'at': day(8) + 'T07:30:00Z', 'g': 18}, {'at': day(6) + 'T07:40:00Z', 'g': 18}, {'at': day(3) + 'T07:35:00Z', 'g': 18}]}]},
    {'name': 'Huila Pink Bourbon', 'roaster': 'Copper Bean Lab', 'region': 'Huila', 'farm': 'La Esperanza', 'altitude': '1750 m', 'variety': 'Pink Bourbon', 'process': 'Natural',
     'base_process': 'Natural', 'roast': 'Light-medium', 'roast_level': 2, 'roast_profile': 'omni', 'species': 'Arabica', 'origins': [{'country': 'Colombia', 'percent': 100}],
     'score': 88, 'my_rating': 8, 'tasting_notes': ['strawberry', 'jasmine', 'honey'], 'price': 6400, 'pack_weight_g': 200, 'currency': 'HUF', 'category': 'specialty',
     'brew': {'temperature_c': 93, 'dose_g': 18, 'ratio': 2.2, 'yield_g': 40, 'time_s': 30},
     'bags': [{'weight_g': 200, 'status': 'unopened', 'roast_date': day(10)}]},
    {'name': 'Daily House Blend', 'roaster': 'Harbour Coffee', 'region': 'Brazil / Guatemala', 'variety': 'Bourbon, Catuai', 'process': 'Washed', 'roast': 'Medium', 'roast_level': 4,
     'roast_profile': 'espresso', 'species': 'Blend', 'origins': [{'country': 'Brazil', 'percent': 60}, {'country': 'Guatemala', 'percent': 40}], 'my_rating': 6,
     'tasting_notes': ['cocoa', 'hazelnut', 'caramel'], 'price': 3100, 'pack_weight_g': 1000, 'currency': 'HUF', 'brew': {'temperature_c': 94, 'dose_g': 18, 'ratio': 2.0, 'yield_g': 36, 'time_s': 28},
     'bags': [{'weight_g': 1000, 'status': 'open', 'roast_date': day(21), 'opened_at': day(14), 'usage': [{'at': day(d) + 'T07:30:00Z', 'g': 18} for d in range(13, 0, -1)]}]},
    {'name': 'Gesha Village Lot 14', 'roaster': 'North Star Roasters', 'region': 'Bench Maji', 'altitude': '1950 m', 'variety': 'Gesha', 'process': 'Washed', 'base_process': 'Washed',
     'roast': 'Light', 'roast_level': 1, 'roast_profile': 'filter', 'species': 'Arabica', 'origins': [{'country': 'Ethiopia', 'percent': 100}], 'score': 90, 'my_rating': 10,
     'tasting_notes': ['bergamot', 'peach', 'tea'], 'price': 11800, 'pack_weight_g': 100, 'currency': 'HUF', 'category': 'specialty',
     'bags': [{'weight_g': 100, 'status': 'empty', 'roast_date': day(45), 'opened_at': day(38)}]},
    {'name': 'Cerrado Natural', 'roaster': 'Harbour Coffee', 'region': 'Cerrado Mineiro', 'variety': 'Yellow Catuai', 'process': 'Natural', 'base_process': 'Natural', 'roast': 'Medium-dark',
     'roast_level': 5, 'roast_profile': 'espresso', 'species': 'Arabica', 'origins': [{'country': 'Brazil', 'percent': 100}], 'my_rating': 7, 'tasting_notes': ['dark chocolate', 'almond'],
     'price': 3900, 'pack_weight_g': 500, 'currency': 'HUF', 'bags': [{'weight_g': 500, 'status': 'unopened', 'roast_date': day(6)}]},
]

PROFILES = ['Kirinyaga PB B68', 'Huila lever 9 bar', 'Blooming house blend']
RATINGS = [4, 3, 5, 2, 5, 2, 4, 4]
BALANCE = ['balanced', 'sour', 'balanced', 'bitter', 'balanced', 'balanced', 'sour', 'balanced']
SHOT_NOTES = ['jammy, long finish', 'a bit thin', 'sweet and clean', 'channelled early', 'best one this week', 'too fast, sour', 'syrupy', 'good with milk']

GEAR = [
    {'kind': 'grinder', 'name': 'Flat burr grinder 64 mm', 'type': 'flat', 'burr_mm': 64, 'burr_material': 'coated steel', 'burr_profile': 'low fines', 'grind_scale': '0-90, 1 step', 'espresso_range': '8-14'},
    {'kind': 'grinder', 'name': 'Conical hand grinder', 'type': 'conical', 'burr_mm': 48, 'burr_material': 'steel'},
    {'kind': 'basket', 'name': 'Precision 18 g basket', 'type': 'precision', 'diameter_mm': 58.5, 'dose_min_g': 16, 'dose_max_g': 20},
    {'kind': 'screen', 'name': 'Puck screen 58 mm', 'diameter_mm': 58, 'thickness_mm': 1.7, 'material': 'stainless steel'},
    {'kind': 'scale', 'name': 'Bluetooth espresso scale', 'connection': 'bluetooth', 'capacity_g': 2000, 'resolution_g': 0.1, 'response_ms': 100},
]


def seed(app_data, port):
    data = Path(app_data)
    beans_dir, notes_dir, shots_dir = data / 'beans', data / 'notes', data / 'shots'
    saved = [bean_import.save_bean(beans_dir, b) for b in BEANS]
    base = json.loads((HERE / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))
    shots_dir.mkdir(parents=True, exist_ok=True)
    for i, sid in enumerate(range(244, 258)):
        shot = json.loads(json.dumps(base))
        when = NOW - timedelta(days=(257 - sid) * 1.1, hours=(sid % 3) * 2)
        s = shot['shot']
        s.update({'id': sid, 'timestamp': int(when.timestamp()), 'timestamp_iso_utc': when.strftime('%Y-%m-%dT%H:%M:%SZ'), 'profile_name': PROFILES[i % 3],
                  'duration_s': round(28 + (i * 7) % 11 + 0.4, 3), 'final_weight_g': round(36 + (i * 5) % 9 + 0.6, 1)})
        s['duration_ms'] = int(s['duration_s'] * 1000)
        (shots_dir / f'shot-{sid:06d}.json').write_text(json.dumps(shot), encoding='utf-8')
        bean = saved[[0, 0, 2, 0, 1, 2, 0][i % 7]]
        notes = shot_notes.sanitise({'rating': 5 if sid == 257 else RATINGS[i % 8], 'balanceTaste': BALANCE[i % 8], 'doseIn': '18', 'doseOut': str(s['final_weight_g']),
                                     'grindSetting': str(8 + (i % 3) * 0.5), 'beanType': bean['name'], 'notes': SHOT_NOTES[i % 8]})
        notes['bean_id'] = bean['id']
        shot_notes.save_local(notes_dir, sid, notes, s['timestamp_iso_utc'])
    # milk: two cartons, a few drinks
    call(port, '/api/milk/cartons', {'name': 'Fresh milk 2.8 %', 'volume_ml': 1000, 'price': 450, 'currency': 'HUF', 'expires_on': day(-5)})
    call(port, '/api/milk/cartons', {'name': 'Barista oat drink', 'volume_ml': 1000, 'price': 890, 'currency': 'HUF', 'expires_on': day(-30)})
    for drink in ('cappuccino', 'cortado', 'cappuccino', 'cortado', 'cappuccino'):
        call(port, '/api/milk/consume', {'drink': drink})
    # gear: the first of each kind is in use
    used = set()
    for it in GEAR:
        made = call(port, '/api/equipment/items', it)
        item = made.get('item', made)
        if it['kind'] not in used and item.get('id'):
            call(port, '/api/equipment/active', {'kind': it['kind'], 'id': item['id']})
            used.add(it['kind'])
