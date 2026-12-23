"""The equipment routes (/api/equipment…) and the store behind them, against a temporary data folder. No machine is involved."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import equipment_store  # noqa: E402
import server  # noqa: E402


def call(port, path, body=None, method=None):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json'}, method=method or ('POST' if body is not None else 'GET'))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


with tempfile.TemporaryDirectory() as tmp:
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = Path(tmp)
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        # empty start
        status, body = call(port, '/api/equipment')
        assert status == 200 and body == {'items': [], 'active': {'grinder': '', 'basket': '', 'screen': '', 'scale': ''}}, body

        # a grinder: texts trimmed, numbers rounded, unknown fields dropped, the first of a kind is in use
        status, g = call(port, '/api/equipment/items', {'kind': 'grinder', 'name': '  DF64 v2 ', 'type': 'flat', 'burr_mm': '64,04',
                                                         'burr_material': 'AlTiN', 'burr_profile': 'Sweet Lab geometry, low fines', 'grind_scale': '0-90', 'colour': 'red',
                                                         'ai_notes': 'Low RPM: fewer fines. "Quote" <b>tag</b>\nsecond line'})
        assert status == 200 and g['name'] == 'DF64 v2' and g['burr_mm'] == 64.0 and 'colour' not in g, g
        assert g['id'].startswith('grinder-') and g['created_at'] and '</b>' in g['ai_notes'], g
        assert g['burr_profile'] == 'Sweet Lab geometry, low fines', g
        assert call(port, '/api/equipment/items', {'kind': 'grinder', 'name': 'long', 'burr_profile': 'x' * 61})[0] == 400
        assert call(port, '/api/equipment')[1]['active']['grinder'] == g['id']

        # baskets: two of them, the second is not in use
        status, b1 = call(port, '/api/equipment/items', {'kind': 'basket', 'name': 'IMS B682', 'type': 'precision', 'diameter_mm': 58,
                                                          'dose_min_g': 16, 'dose_max_g': '18'})
        assert status == 200 and (b1['dose_min_g'], b1['dose_max_g']) == (16.0, 18.0), b1
        status, b2 = call(port, '/api/equipment/items', {'kind': 'basket', 'name': 'The Single', 'dose_min_g': 7, 'dose_max_g': 12})
        assert status == 200 and call(port, '/api/equipment')[1]['active']['basket'] == b1['id']
        assert call(port, '/api/equipment/active', {'kind': 'basket', 'id': b2['id']})[1]['active']['basket'] == b2['id']
        assert call(port, '/api/equipment/active', {'kind': 'basket', 'id': g['id']})[0] == 400, 'an id of another kind'
        assert call(port, '/api/equipment/active', {'kind': 'basket', 'id': 'basket-zzzzzz'})[0] == 404
        assert call(port, '/api/equipment/active', {'kind': 'mixer', 'id': ''})[0] == 400

        # a puck screen; the setup as the AI gets it: only what is in use, no ids
        status, s1 = call(port, '/api/equipment/items', {'kind': 'screen', 'name': 'IMS DS58.5', 'diameter_mm': 58.5, 'thickness_mm': '0.2', 'material': '316'})
        assert status == 200 and s1['thickness_mm'] == 0.2, s1
        setup = equipment_store.current_setup(Path(tmp))
        assert set(setup) == {'grinder', 'basket', 'puck_screen'} and setup['basket']['name'] == 'The Single', setup
        assert all('id' not in v and 'kind' not in v and 'created_at' not in v for v in setup.values()), setup

        # a scale: how it is connected, its capacity, resolution and response time; in use when it is the first; sent as "scale"
        status, sc = call(port, '/api/equipment/items', {'kind': 'scale', 'name': 'BOOKOO Themis Ultra', 'connection': 'bluetooth', 'capacity_g': '2000',
                                                          'resolution_g': '0,1', 'response_ms': 100, 'ai_notes': 'Flow rate display.'})
        assert status == 200 and sc['id'].startswith('scale-') and (sc['capacity_g'], sc['resolution_g'], sc['response_ms']) == (2000.0, 0.1, 100.0), sc
        assert call(port, '/api/equipment')[1]['active']['scale'] == sc['id']
        setup = equipment_store.current_setup(Path(tmp))
        assert set(setup) == {'grinder', 'basket', 'puck_screen', 'scale'} and setup['scale']['connection'] == 'bluetooth' and 'id' not in setup['scale'], setup
        for bad in ({'kind': 'scale', 'name': 'x', 'connection': 'infrared'}, {'kind': 'scale', 'name': 'x', 'capacity_g': 50000},
                    {'kind': 'scale', 'name': 'x', 'resolution_g': 5}, {'kind': 'scale', 'name': 'x', 'response_ms': 1}):
            assert call(port, '/api/equipment/items', bad)[0] == 400, bad
        assert call(port, f"/api/equipment/items/{sc['id']}", method='DELETE')[0] == 200 and 'scale' not in equipment_store.current_setup(Path(tmp))

        # an update by id replaces the fields; the kind cannot change; an empty value removes a field
        status, g2 = call(port, '/api/equipment/items', {'id': g['id'], 'kind': 'grinder', 'name': 'DF64 v2', 'burr_mm': '', 'type': 'conical'})
        assert status == 200 and g2['id'] == g['id'] and 'burr_mm' not in g2 and g2['type'] == 'conical' and g2['created_at'] == g['created_at'], g2
        assert call(port, '/api/equipment/items', {'id': g['id'], 'kind': 'basket', 'name': 'x'})[0] == 400
        assert call(port, '/api/equipment/items', {'id': 'grinder-zzzzzz', 'name': 'x'})[0] == 404, 'edited after another tab deleted it'

        # bad input is a 400 and writes nothing
        before = (Path(tmp) / 'equipment.json').read_text(encoding='utf-8')
        for bad in ({'kind': 'grinder'}, {'kind': 'grinder', 'name': 'x' * 41}, {'kind': 'mixer', 'name': 'x'},
                    {'kind': 'grinder', 'name': 'x', 'type': 'laser'}, {'kind': 'grinder', 'name': 'x', 'burr_mm': 5},
                    {'kind': 'basket', 'name': 'x', 'dose_min_g': 20, 'dose_max_g': 10}, {'kind': 'basket', 'name': 'x', 'diameter_mm': 'wide'},
                    {'kind': 'screen', 'name': 'x', 'thickness_mm': 9}, {'kind': 'screen', 'name': 'x', 'ai_notes': 'n' * 601}):
            assert call(port, '/api/equipment/items', bad)[0] == 400, bad
        assert (Path(tmp) / 'equipment.json').read_text(encoding='utf-8') == before

        # the 20-item limit per kind
        for i in range(19):
            assert call(port, '/api/equipment/items', {'kind': 'screen', 'name': f'S{i}'})[0] == 200
        assert call(port, '/api/equipment/items', {'kind': 'screen', 'name': 'one too many'})[0] == 400

        # deleting the item in use clears it (no jump); a second delete is a 404
        assert call(port, f"/api/equipment/items/{s1['id']}", method='DELETE') == (200, {'deleted': s1['id']})
        assert call(port, '/api/equipment')[1]['active']['screen'] == ''
        assert 'puck_screen' not in equipment_store.current_setup(Path(tmp))
        assert call(port, f"/api/equipment/items/{s1['id']}", method='DELETE')[0] == 404

        # an unreadable file is kept as .bad and the store starts empty; an entry that fails validation is skipped
        (Path(tmp) / 'equipment.json').write_text('{not json', encoding='utf-8')
        assert call(port, '/api/equipment')[1]['items'] == [] and (Path(tmp) / 'equipment.json.bad').is_file()
        (Path(tmp) / 'equipment.json').write_text(json.dumps({'items': [{'id': 'grinder-aaaaaa', 'kind': 'grinder', 'name': 'ok'},
                                                                         {'id': 'basket-bbbbbb', 'kind': 'basket', 'name': 'bad', 'diameter_mm': 999},
                                                                         'junk'], 'active': {'grinder': 'grinder-aaaaaa', 'basket': 'basket-bbbbbb'}}), encoding='utf-8')
        body = call(port, '/api/equipment')[1]
        assert [i['id'] for i in body['items']] == ['grinder-aaaaaa'] and body['active'] == {'grinder': 'grinder-aaaaaa', 'basket': '', 'screen': '', 'scale': ''}, body

        # review fixes: a list where an id belongs does not break every request; a second bad file does not overwrite the first backup;
        # a text over its limit is refused, not cut
        (Path(tmp) / 'equipment.json').write_text(json.dumps({'items': [], 'active': {'grinder': [], 'basket': {'a': 1}}}), encoding='utf-8')
        status, body = call(port, '/api/equipment')
        assert status == 200 and body['active'] == {'grinder': '', 'basket': '', 'screen': '', 'scale': ''}, (status, body)
        (Path(tmp) / 'equipment.json').write_text('{first', encoding='utf-8')
        call(port, '/api/equipment')
        (Path(tmp) / 'equipment.json').write_text('{second', encoding='utf-8')
        call(port, '/api/equipment')
        backups = sorted(Path(tmp).glob('equipment.json.bad*'))
        assert len(backups) >= 2 and {b.read_text(encoding='utf-8') for b in backups} >= {'{first', '{second'}, [b.name for b in backups]
        assert call(port, '/api/equipment/items', {'kind': 'screen', 'name': 'm', 'material': 'x' * 41})[0] == 400
        assert call(port, '/api/equipment/items', {'kind': 'grinder', 'name': 'g', 'grind_scale': 'x' * 61})[0] == 400
        assert call(port, '/api/equipment/items', {'kind': 'screen', 'name': 'm', 'material': 'x' * 40})[0] == 200

        # JSON import: a list of items (or {"items": [...]}), ids and dates are made here, the first of a kind is in use,
        # the same kind + name again is skipped, one bad item refuses the whole file and writes nothing
        for f in Path(tmp).glob('equipment.json*'):
            f.unlink()
        batch = [{'kind': 'basket', 'name': 'B682', 'type': 'precision', 'dose_min_g': 16, 'dose_max_g': 18, 'id': 'basket-evil', 'created_at': 'x'},
                 {'kind': 'basket', 'name': 'The Single', 'dose_min_g': '7', 'dose_max_g': '12'},
                 {'kind': 'grinder', 'name': 'DF64', 'burr_mm': '64,0', 'ai_notes': 'Low RPM'}]
        status, r = call(port, '/api/equipment/import', {'items': batch})
        assert status == 200 and r['added'] == 3 and r['skipped'] == 0 and all(i['id'] != 'basket-evil' and i['created_at'] != 'x' for i in r['items']), r
        body = call(port, '/api/equipment')[1]
        assert [i['name'] for i in body['items']] == ['B682', 'The Single', 'DF64'] and body['active']['basket'] == r['items'][0]['id'], body
        status, r = call(port, '/api/equipment/import', {'items': batch + [{'kind': 'screen', 'name': 'DS58.5', 'diameter_mm': 58.5}]})
        assert status == 200 and r['added'] == 1 and r['skipped'] == 3, r
        assert equipment_store.import_items(Path(tmp), [{'kind': 'screen', 'name': 'plain list'}])['added'] == 1, 'the page wraps a plain list; the store takes both'
        before = (Path(tmp) / 'equipment.json').read_text(encoding='utf-8')
        for bad in ({'items': []}, {'items': 'x'}, {'items': ['x']}, {'items': [{'kind': 'screen', 'name': 'ok2'}, {'kind': 'basket', 'name': 'bad', 'diameter_mm': 999}]},
                    {'items': [{'kind': 'mixer', 'name': 'x'}]}, {'items': [{'kind': 'screen', 'name': 'n'}] * 61}):
            status, r = call(port, '/api/equipment/import', bad)
            assert status == 400, (bad, status, r)
        assert 'item 2' in call(port, '/api/equipment/import', {'items': [{'kind': 'screen', 'name': 'ok2'}, {'kind': 'basket', 'name': 'bad', 'diameter_mm': 999}]})[1]['error']
        assert (Path(tmp) / 'equipment.json').read_text(encoding='utf-8') == before, 'nothing written for a refused file'
    finally:
        httpd.shutdown()
print('Equipment test passed.')
