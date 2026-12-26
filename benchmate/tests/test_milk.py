"""The milk routes (/api/milk…) against a temporary data folder: a full day with cartons, drinks, undo and deletes; bad input is a 400
and writes nothing; an unknown id is a 404. No machine is involved."""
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

import server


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
        status, body = call(port, '/api/milk')
        assert status == 200 and body['cartons'] == [] and [p['id'] for p in body['presets']] == ['cortado', 'cappuccino'], body
        assert call(port, '/api/milk/cartons', {'name': '', 'volume_ml': 1000})[0] == 400
        assert call(port, '/api/milk/cartons', {'name': 'x', 'volume_ml': 5})[0] == 400
        status, carton = call(port, '/api/milk/cartons', {'name': 'Mizo 2.8 %', 'volume_ml': 1000, 'price': 450, 'currency': 'HUF', 'expires_on': '2099-11-20'})
        assert status == 200 and carton['status'] == 'sealed', carton
        status, drink = call(port, '/api/milk/consume', {'drink': 'cappuccino'})
        assert status == 200 and drink['rows'][0]['ml'] == 85 and drink['rows'][0]['carton_id'] == carton['id'], drink
        status, body = call(port, '/api/milk')
        c = body['cartons'][0]
        assert c['status'] == 'open' and c['left_ml'] == 915 and body['summary']['drink_count'] == 1, body
        assert body['summary']['cost'][0]['currency'] == 'HUF' and body['summary']['cost'][0]['total'] == 38.25, body['summary']['cost']
        assert call(port, '/api/milk/consume', {'drink': 'latte'})[0] == 400
        assert call(port, '/api/milk/consume', {'drink': 'other', 'ml': 5000})[0] == 400
        assert call(port, '/api/milk/consume', {'drink': 'other', 'ml': 120})[0] == 200
        # a preset drink with its own amount this once: the name stays, the preset does not change
        status, once = call(port, '/api/milk/consume', {'drink': 'cortado', 'ml': 65})
        assert status == 200 and once['rows'][0]['ml'] == 65 and once['rows'][0]['name'] == 'Cortado', once
        assert call(port, '/api/milk/consume', {'drink': 'cortado', 'ml': 5000})[0] == 400
        assert [p['ml'] for p in call(port, '/api/milk')[1]['presets']] == [50, 85]
        assert call(port, f"/api/milk/log/{once['drink_id']}", method='DELETE')[0] == 200
        # undo one drink, then a drink that does not exist
        assert call(port, f"/api/milk/log/{drink['drink_id']}", method='DELETE') == (200, {'undone': drink['drink_id'], 'rows': 1})
        assert call(port, '/api/milk/log/drink-zzzzzz', method='DELETE')[0] == 404
        assert call(port, '/api/milk')[1]['cartons'][0]['left_ml'] == 880
        # presets
        status, body = call(port, '/api/milk/presets', {'presets': [{'name': 'Cortado', 'ml': 50}, {'name': 'Cappuccino', 'ml': 85}, {'name': 'Latte', 'ml': 200}]})
        assert status == 200 and [p['id'] for p in body['presets']] == ['cortado', 'cappuccino', 'latte'], body
        assert call(port, '/api/milk/presets', {'presets': []})[0] == 400
        assert call(port, '/api/milk/consume', {'drink': 'latte'})[0] == 200
        # open, out of milk, delete
        status, second = call(port, '/api/milk/cartons', {'name': 'Second', 'volume_ml': 500})
        assert call(port, '/api/milk/cartons/open', {'id': second['id']})[1]['status'] == 'open'
        assert call(port, '/api/milk/cartons/empty', {'id': second['id']})[1]['status'] == 'empty'
        assert call(port, '/api/milk/cartons/open', {'id': second['id']})[0] == 400      # an empty carton cannot be opened
        assert call(port, '/api/milk/cartons/empty', {'id': 'milk-nope00'})[0] == 404
        assert call(port, '/api/milk/cartons/not..an..id', method='DELETE')[0] == 400
        assert call(port, f"/api/milk/cartons/{second['id']}", method='DELETE') == (200, {'deleted': second['id']})
        assert call(port, f"/api/milk/cartons/{second['id']}", method='DELETE')[0] == 404
        # editing: a smaller volume than was taken is refused, nothing changes
        status, body = call(port, '/api/milk/cartons', {'id': carton['id'], 'name': 'Mizo', 'volume_ml': 200})
        assert status == 400 and 'already used' in body['error'], body
        assert call(port, '/api/milk')[1]['cartons'][0]['name'] == 'Mizo 2.8 %'
        # the milk left in an open carton, typed by hand
        status, mizo = call(port, '/api/milk/cartons', {'name': 'Hand', 'volume_ml': 1000})
        assert call(port, '/api/milk/cartons/left', {'id': mizo['id'], 'left_ml': 300})[0] == 400          # still sealed
        call(port, '/api/milk/cartons/open', {'id': mizo['id']})
        status, body = call(port, '/api/milk/cartons/left', {'id': mizo['id'], 'left_ml': 420})
        assert status == 200 and next(c for c in call(port, '/api/milk')[1]['cartons'] if c['id'] == mizo['id'])['left_ml'] == 420, body
        assert call(port, '/api/milk/cartons/left', {'id': mizo['id'], 'left_ml': 5000})[0] == 400
        assert call(port, '/api/milk/cartons/left', {'id': 'milk-nope00', 'left_ml': 5})[0] == 404
        call(port, f"/api/milk/cartons/{mizo['id']}", method='DELETE')
        # several cartons at once, the stock by type, a drink on a shot
        status, body = call(port, '/api/milk/cartons', {'name': 'Oat', 'volume_ml': 1000, 'count': 3})
        assert status == 200 and body['created'] == 3, body
        assert call(port, '/api/milk/cartons', {'name': 'Oat', 'volume_ml': 1000, 'count': 99})[0] == 400
        oat = [x for x in call(port, '/api/milk')[1]['types'] if x['name'] == 'Oat'][0]
        assert (oat['full'], oat['started']) == (3, 0), oat
        status, body = call(port, '/api/milk/shots')
        assert status == 200 and body['shots'] == {} and [p['id'] for p in body['presets']] == ['cortado', 'cappuccino', 'latte'], body
        status, body = call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': 'cortado'})
        assert status == 200 and body['drink'] == 'cortado', body
        assert call(port, '/api/milk/shots')[1]['shots']['259|2026-10-27T06:22:00Z']['name'] == 'Cortado'
        assert 'Oat' in call(port, '/api/milk/shots')[1]['brands']
        # the Oat cartons are all sealed: the shot asks before it opens one, and nothing changes until it is answered
        status, body = call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': 'cortado', 'milk': 'Oat'})
        assert status == 200 and body['needs_new_carton']['name'] == 'Oat' and body['needs_new_carton']['remaining_ml'] == 100.0 and len(body['needs_new_carton']['cartons']) == 3, body
        assert call(port, '/api/milk/shots')[1]['shots']['259|2026-10-27T06:22:00Z']['milk'] == ''
        status, body = call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': 'cortado', 'milk': 'Oat', 'open_new': True})
        assert status == 200 and body['milk'] == 'Oat' and call(port, '/api/milk/shots')[1]['shots']['259|2026-10-27T06:22:00Z']['milk'] == 'Oat'
        status, body = call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': 'cortado', 'milk': 'Oat', 'ml': 120})   # typed by hand
        assert status == 200 and body['ml'] == 120 and call(port, '/api/milk/shots')[1]['shots']['259|2026-10-27T06:22:00Z']['ml'] == 120, body
        assert call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': 'cortado', 'milk': 'Oat', 'ml': 'lots'})[0] == 400
        assert call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': 'latte-xyz'})[0] == 400
        assert call(port, '/api/milk/shot', {'shot_id': '', 'drink': 'cortado'})[0] == 400
        assert call(port, '/api/milk/shot', {'shot_id': '259', 'shot_ts': '2026-10-27T06:22:00Z', 'drink': None})[1]['drink'] is None
        assert call(port, '/api/milk/shots')[1]['shots'] == {}
        # the data is in the data folder, nothing else
        assert sorted(p.name for p in Path(tmp).iterdir()) == ['milk', 'milk-log.json', 'milk-settings.json']
    finally:
        httpd.shutdown()

print('Milk routes test passed.')
