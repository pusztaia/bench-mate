import testmode  # noqa: F401  (first: no connection off this computer)
import gzip
import json
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bean_import as bi
import page_fetch

# --- 1. Shopify-style page: JSON-LD Product whose description carries "Label: value" lines.
SHOPIFY = """<!doctype html><html><head><title>Guji Hambela | Example Roasters</title>
<meta property="og:site_name" content="Example Roasters">
<meta property="og:image" content="//cdn.example.com/guji.jpg">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"Example"},
{"@type":"Product","name":"Ethiopia Guji Hambela","brand":{"@type":"Brand","name":"Example Roasters"},
"description":"<p>Origin: Ethiopia<br>Region: Guji, Hambela<br>Process: Anaerobic Natural<br>Variety: Heirloom (74110, 74112)<br>Altitude: 1,950 – 2,200 masl<br>Tasting notes: Strawberry, jasmine and dark chocolate<br>Roast: Light</p>",
"offers":{"@type":"Offer","price":"16.50","priceCurrency":"EUR"}}]}</script>
</head><body><nav>Shop Origin stories About</nav><h1>Ethiopia Guji Hambela</h1></body></html>"""

bean, warnings = bi.extract_bean(SHOPIFY, 'https://example.com/products/guji')
assert bean['name'] == 'Ethiopia Guji Hambela', bean['name']
assert bean['roaster'] == 'Example Roasters'
assert bean['origins'] == [{'country': 'Ethiopia', 'percent': None}]
assert bean['region'] == 'Guji, Hambela'
assert bean['process'] == 'Anaerobic Natural'
assert (bean['base_process'], bean['fermentation']) == ('Natural', 'Anaerobic')
assert bean['variety'] == 'Heirloom (74110, 74112)'
assert (bean['altitude_min_m'], bean['altitude_max_m']) == (1950, 2200)
assert bean['tasting_notes'] == ['Strawberry', 'Jasmine', 'Dark chocolate'], bean['tasting_notes']
assert bean['roast_level'] == 1 and bean['roast'] == 'Light'
assert bean['price'] == 16.5 and bean['currency'] == 'EUR'
assert bean['image'] == 'https://cdn.example.com/guji.jpg'
assert bean['sources']['process'] == 'description'
assert warnings == []

# a very long unbroken name (a slug) must not stall the roast-level search (it took cubic time, and a regex holds the whole server)
t0 = time.monotonic()
bi.extract_bean('<title>' + 'a-' * 1000 + '</title><p>Brew method: ' + 'a-' * 1000 + '</p>')
assert time.monotonic() - t0 < 5, 'roast-level search too slow'
# the same for a long run of digits in the number searches (weight, recipe grams, a Fahrenheit temperature): quadratic before
import bean_parse
digits = '1' * 20000
t0 = time.monotonic()
bi.extract_bean(f'<title>{digits}</title>')
bean_parse.parse_recipe({'brew_recipe': digits, 'brew_temperature': digits})
assert time.monotonic() - t0 < 5, 'number searches too slow'
assert bean_parse.parse_weight_g('pack 1.5 kg') == 1500 and bean_parse.parse_weight_g('x.250g') == 250

# --- 2. Hungarian WooCommerce attribute table, roast date + pack size give a starting bag.
WOO = """<html><head><meta property="og:title" content="Kolumbia Huila – 250 g"></head><body>
<h1>Kolumbia Huila</h1>
<table class="woocommerce-product-attributes shop_attributes">
<tr><th>Származási ország</th><td><p>Kolumbia</p></td></tr>
<tr><th>Régió</th><td>Huila</td></tr>
<tr><th>Feldolgozás</th><td>Mosott</td></tr>
<tr><th>Fajta</th><td>Caturra, Castillo</td></tr>
<tr><th>Ízjegyek</th><td>karamell, zöldalma és mogyoró</td></tr>
<tr><th>Pörkölés</th><td>Közepesen világos (eszpresszó)</td></tr>
<tr><th>Tengerszint feletti magasság</th><td>1700 m</td></tr>
<tr><th>Kiszerelés</th><td>250 g</td></tr>
<tr><th>Pörkölés dátuma</th><td>2026. 09. 28.</td></tr>
</table></body></html>"""

bean, warnings = bi.extract_bean(WOO, 'https://porkolo.example.hu/termek/kolumbia')
assert bean['origins'][0]['country'] == 'Colombia'
assert bean['region'] == 'Huila'
assert (bean['base_process'], bean['fermentation']) == ('Washed', 'None')
assert bean['variety'] == 'Caturra, Castillo'
assert bean['tasting_notes'] == ['Karamell', 'Zöldalma', 'Mogyoró'], bean['tasting_notes']
assert bean['roast_level'] == 2 and bean['roast_profile'] == 'espresso'
assert bean['altitude_min_m'] == 1700
assert bean['pack_weight_g'] == 250
assert bean['bags'][0]['roast_date'] == '2026-09-28' and bean['bags'][0]['weight_g'] == 250
assert bean['roaster'] == 'porkolo.example.hu'
assert bean['sources']['country'] == 'table'

# --- 3. Accordion theme: a label line followed by its value line (Hungarian shop).
ACCORDION = """<html><body><h1>Etiópia Yirgacheffe</h1>
<div class="accordion"><div>Származás</div><div>Etiópia</div>
<div>Feldolgozás</div><div>natúr</div>
<div>Pörkölési fok</div><div>világos – filter</div>
<p><strong>Ízjegyek:</strong> citrom, fekete tea, bergamott</p></div></body></html>"""

bean, _ = bi.extract_bean(ACCORDION)
assert bean['origins'][0]['country'] == 'Ethiopia'
assert bean['base_process'] == 'Natural'
assert bean['roast_level'] == 1 and bean['roast_profile'] == 'filter'
assert bean['tasting_notes'] == ['Citrom', 'Fekete tea', 'Bergamott']

# --- 4. Several labels on one line (plain-text description), and pasted text.
INLINE = 'Kenya Nyeri AA. Country: Kenya Region: Nyeri Process: Washed Variety: SL28, SL34 Notes: blackcurrant, grapefruit'
bean, _ = bi.extract_bean(INLINE)
assert bean['origins'][0]['country'] == 'Kenya' and bean['region'] == 'Nyeri'
assert bean['variety'] == 'SL28, SL34' and bean['tasting_notes'] == ['Blackcurrant', 'Grapefruit']
result = bi.import_bean(text='Blend: Brazil & Ethiopia\nOrigin: Brazil, Ethiopia\nProcess: Natural\nRoast: dark')
assert [o['country'] for o in result['bean']['origins']] == ['Brazil', 'Ethiopia']
assert result['bean']['roast_level'] == 5 and result['source'] == 'pasted'

# --- 4b. Blend with one block per component + a recipe block (Square Mile style layout).
BLEND = """<html><body><h1>Red Brick</h1><div>RECIPE DETAILS</div>
<li>• Dose: 19 grams</li><li>• Brew temperature: 201ºF-202ºF/94ºC-94.5ºC</li><li>• Brew time: 28-32 sec</li><li>• Brew Ratio: 1:2</li>
<div>Coffee information</div>
<div>Roast Level</div><div>Medium</div><div>Country</div><div>Guatemala</div><div>Process</div><div>Washed</div>
<div>Variety</div><div>Pache, Caturra</div><div>Producer</div><div>Carlos Durán</div>
<div>Roast Level</div><div>Medium</div><div>Country</div><div>Ethiopia</div><div>Process</div><div>Washed</div>
<div>Variety</div><div>JARC 74110</div><div>Producer</div><div>Mensur Aba Hika</div></body></html>"""
bean, _ = bi.extract_bean(BLEND)
assert [o['country'] for o in bean['origins']] == ['Guatemala', 'Ethiopia']
assert bean['variety'] == 'Pache, Caturra / JARC 74110' and bean['process'] == 'Washed'
assert bean['producer'] == 'Carlos Durán / Mensur Aba Hika' and bean['roast_level'] == 3
assert bean['brew'] == {'temperature_c': 94.2, 'dose_g': 19.0, 'ratio': 2.0, 'time_s': 30, 'note': '', 'yield_g': 38.0}, bean['brew']
bean, _ = bi.extract_bean('<p>Adag: 18 g</p><p>Kifolyó mennyiség: 40 g</p><p>Hőmérséklet: 93 °C</p>')
assert bean['brew']['dose_g'] == 18 and bean['brew']['ratio'] == 2.22 and bean['brew']['temperature_c'] == 93

# --- 4c. WooCommerce variable product with Hungarian labels and a recipe (impresso.hu layout).
WOO_VAR = """<html><head><meta property="og:title" content="Nifty Fifty"><meta property="og:site_name" content="Impresso Micro Rostery"></head><body>
<p>Ízjegyek: Csokoládé, Meggy, Fekete tea</p><p>Ország: Ethiopia, Brazília</p><p>Régió: Yirgacheffe és Cerrado</p>
<p>Farm: Halo Beriti, Daterra</p><p>Variáns: Catuai, Heirloom, Wolisho</p><p>Feldolgozás: Natural</p><p>Fekvés: 1950 és 1000 masl</p>
<table class="variations"><tr><th class="label"><label>Pörkölés típusa</label></th><td class="value">
<select name="attribute_pa_porkoles-tipusa"><option value="">Válassz egy lehetőséget</option><option value="espresso" selected='selected'>Espresso</option></select>
<ul><li title="Espresso"><img alt="Espresso" src="x.png"></li></ul></td></tr>
<tr><th class="label"><label>Kiszerelés - szemes kávé</label></th><td class="value"><select><option value="">Válassz</option><option value="1000g">1000 g</option><option value="250g">250 g</option></select>
<ul><li>1000 g</li><li>250 g</li></ul><a>Törlés</a></td></tr></table>
<p>Elkészítési javaslatunk:</p><p>Espresso:</p><p>Bemenő: 18,5 g</p><p>Kijövő: 40 g</p><p>Vízhőfok: 93</p><p>Idő: 26 mp</p>
</body></html>"""
bean, warnings = bi.extract_bean(WOO_VAR, 'https://impresso.hu/termek/nifty-fifty-blend/')
assert bean['name'] == 'Nifty Fifty' and bean['roaster'] == 'Impresso Micro Rostery'
assert [o['country'] for o in bean['origins']] == ['Ethiopia', 'Brazil']
assert bean['variety'] == 'Catuai, Heirloom, Wolisho' and bean['base_process'] == 'Natural'
assert (bean['altitude_min_m'], bean['altitude_max_m']) == (1000, 1950)
assert bean['roast_profile'] == 'espresso' and bean['pack_weight_g'] == 250
assert bean['brew'] == {'temperature_c': 93.0, 'dose_g': 18.5, 'ratio': 2.16, 'time_s': 26, 'note': '', 'yield_g': 40.0}, bean['brew']
assert warnings == [], warnings

# --- 4d. Truncated JSON-LD description corrected by the page text; roast purpose from the link (casinomocca.com).
CASINO = """<html><head><script type="application/ld+json">{"@type":"Product","name":"Chelbesa","brand":"Casino Mocca",
"description":"producers: smallholders region: Gedeb, Yirgacheffe elevation: 2000 - 2300 m.a.s.l species and varietal: arabica, indigenous heirloom processing method: was",
"additionalProperty":[{"@type":"PropertyValue","name":"Origin","value":"ETHIOPIA"},{"@type":"PropertyValue","name":"Taste profile","value":"peach, black tea, lemonade"}]}</script></head>
<body><p>processing method: washed</p><p>fermentation: spontaneous</p></body></html>"""
bean, warnings = bi.extract_bean(CASINO, 'https://casinomocca.com/termek/chelbesa-2026/?cm_grind=espresso')
assert bean['process'] == 'washed (spontaneous)' and bean['base_process'] == 'Washed', bean['process']
assert bean['altitude'] == '2000 - 2300 m.a.s.l' and bean['variety'] == 'arabica, indigenous heirloom'
assert bean['tasting_notes'] == ['Peach', 'Black tea', 'Lemonade'] and bean['roast_profile'] == 'espresso'
assert bean['origins'][0]['country'] == 'Ethiopia' and warnings == []

# --- 4e. Data sheet without colons ("<span>Régió</span><span>Guji</span>"); menu words are not labels (bagira.coffee).
SHEET = """<html><body><nav><a>Omniroast</a><div>Sötét pörkölés</div><div>Egyéb</div></nav>
<h1>Ethiopia Halo Beriti - mosott</h1><h3>Adatlap</h3>
<div><span>Origó</span><span>Ethiopia</span></div><div><span>Régió</span><span>Guji, Oromia</span></div>
<div><span>Farm / állomás</span><span>Halo Beriti mosóállomás</span></div><div><span>Magasság</span><span>1.950–2.100 m</span></div>
<div><span>Fajta</span><span>Heirloom</span></div><div><span>Feldolgozás</span><span>mosott</span></div>
<div><span>Pörkölés</span><span>light</span></div><div><span>Ízjegyek</span><span>jázmin · bergamott · fekete tea</span></div>
<h3>Eszpresszó</h3><div><span>be</span><span>18 g</span></div><div><span>ki</span><span>38 g</span></div>
<div><span>idő</span><span>26–30 mp</span></div><div><span>víz</span><span>93 °C</span></div>
<h3>V60 / filter</h3><div><span>kávé</span><span>15 g</span></div><div><span>víz</span><span>94 °C</span></div></body></html>"""
bean, warnings = bi.extract_bean(SHEET)
assert bean['region'] == 'Guji, Oromia' and bean['farm'] == 'Halo Beriti mosóállomás'
assert (bean['altitude_min_m'], bean['altitude_max_m']) == (1950, 2100) and bean['variety'] == 'Heirloom'
assert bean['base_process'] == 'Washed' and bean['roast'] == 'light' and bean['roast_level'] == 1
assert bean['tasting_notes'] == ['Jázmin', 'Bergamott', 'Fekete tea']
assert bean['brew'] == {'temperature_c': 93.0, 'dose_g': 18.0, 'ratio': 2.11, 'time_s': 28, 'note': '', 'yield_g': 38.0}, bean['brew']
assert warnings == [], warnings

# --- 4f. Shop name in the title, roast degree vs. roast purpose, "Recept: 20g – 42g (1:2)" (twentyeight.hu).
TWENTYEIGHT = """<html><head><meta property="og:title" content="Twenty Eight - Gakenke">
<meta property="og:site_name" content="Twenty Eight by Hernyák Gábor"></head><body>
<p>Ország: Burundi</p><p>Régió: Kayanza</p><p>Feldolgozás: Száraz</p><p>Variánsok: Red Bourbon</p>
<p>Pörkölési profil: világos</p><p>Ízjegyek: Csipkebogyó, Citrus, Fehér tea</p>
<p>Recept espressohoz:</p><p>Recept: 20g – 42g (1:2)</p><p>Idő: 28 mp</p><p>Vízhőfok: 92 °C</p>
<p>Recept filterhez:</p><p>Recept: 13g – 200g</p><p>Vízhőfok: 92 °C</p>
<table class="variations"><tr><th><label>Pörkölési profil</label></th><td><select><option value="">Válassz</option>
<option value="filter" selected>filter</option></select></td></tr>
<tr><th><label>Kiszerelés</label></th><td><select><option value="">Válassz</option><option value="250" selected>250 gramm</option></select></td></tr></table>
</body></html>"""
bean, warnings = bi.extract_bean(TWENTYEIGHT)
assert bean['name'] == 'Gakenke' and bean['roaster'] == 'Twenty Eight by Hernyák Gábor'
assert bean['origins'][0]['country'] == 'Burundi' and bean['base_process'] == 'Natural'
assert bean['roast'] == 'világos' and bean['roast_level'] == 1 and bean['roast_profile'] == 'filter'
assert bean['pack_weight_g'] == 250 and bean['variety'] == 'Red Bourbon'
assert bean['brew'] == {'temperature_c': 92.0, 'dose_g': 20.0, 'ratio': 2.0, 'time_s': 28, 'note': '', 'yield_g': 42.0}, bean['brew']
assert warnings == [], warnings

# --- 5. Nothing recognised -> a warning instead of an error.
bean, warnings = bi.extract_bean('<html><body><h1>Gift card</h1><p>Give the gift of coffee.</p></body></html>')
assert bean['name'] == 'Gift card' and warnings and 'paste the page text' in warnings[0]

# --- 6. Fetch guard: only public http(s) pages.
for url in ('http://127.0.0.1/', 'http://localhost:8765/api/beans', 'http://192.0.2.68/api/settings',
            'http://[::1]/', 'http://169.254.169.254/latest/meta-data/', 'ftp://example.com/x',
            'http://user:pw@example.com/', ''):
    try:
        bi.import_bean(url)
        raise AssertionError(f'expected BeanImportError for {url!r}')
    except bi.BeanImportError:
        pass


# --- 7. Real HTTP fetch (local server; the public-address check is bypassed for the test only).
class Shop(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/old':
            self.send_response(301)
            self.send_header('Location', '/products/guji')
            self.end_headers()
            return
        if self.path == '/products/guji':
            body = gzip.compress(SHOPIFY.encode())
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == '/image.png':
            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.end_headers()
            self.wfile.write(b'\x89PNG')
            return
        self.send_response(403)
        self.end_headers()


shop = ThreadingHTTPServer(('127.0.0.1', 0), Shop)
threading.Thread(target=shop.serve_forever, daemon=True).start()
original_check = page_fetch._check_public_host
page_fetch._check_public_host = lambda host, port: '127.0.0.1'
try:
    base = f'http://127.0.0.1:{shop.server_address[1]}'
    result = bi.import_bean(base + '/old')
    assert result['bean']['name'] == 'Ethiopia Guji Hambela' and result['bean']['url'] == base + '/products/guji'
    for path, needle in (('/blocked', 'HTTP 403'), ('/image.png', 'not a web page')):
        try:
            bi.import_bean(base + path)
            raise AssertionError('expected BeanImportError')
        except bi.BeanImportError as e:
            assert needle in str(e), e
finally:
    page_fetch._check_public_host = original_check
    shop.shutdown()

# --- 8. Inventory store: sanitising, ids, round trip.
with tempfile.TemporaryDirectory() as tmp:
    beans_dir = Path(tmp)
    stored = bi.save_bean(beans_dir, {
        'name': 'Kolumbia Huila', 'roaster': 'Pörkölő', 'image': 'javascript:alert(1)', 'url': 'https://x.example/k',
        'origins': [{'country': 'Colombia', 'percent': '70'}, {'country': 'Brazil'}], 'roast_level': 9,
        'base_process': 'Washed', 'fermentation': 'Bogus', 'tasting_notes': 'caramel, apple',
        'bags': [{'roast_date': '2026-09-28', 'weight_g': 250, 'status': 'open', 'usage': [{'at': 'x', 'g': 18}, {'g': -3}]}],
        'evil': '<script>', 'brew': {'dose_g': 18, 'ratio': 2.2, 'temperature_c': 300},
    })
    assert stored['id'].startswith('kolumbia-huila-') and stored['created_at']
    assert stored['image'] == '' and stored['url'] == 'https://x.example/k'
    assert stored['origins'] == [{'country': 'Colombia', 'percent': 70.0}, {'country': 'Brazil', 'percent': None}]
    assert stored['species'] == 'Blend' and stored['roast_level'] is None and stored['fermentation'] is None
    assert stored['tasting_notes'] == ['Caramel', 'Apple'] and 'evil' not in stored
    # negative entries are manual corrections from the editor; the UI clamps the total at 0
    assert stored['bags'][0]['usage'] == [{'at': 'x', 'g': 18.0}, {'at': '', 'g': -3.0}]
    assert stored['bags'][0]['status'] == 'open'
    assert stored['brew']['temperature_c'] is None and stored['brew']['ratio'] == 2.2
    stored['notes'] = 'great as espresso'
    again = bi.save_bean(beans_dir, stored)
    assert again['id'] == stored['id'] and again['created_at'] == stored['created_at']
    assert [b['id'] for b in bi.list_beans(beans_dir)] == [stored['id']]
    assert bi.load_bean(beans_dir, stored['id'])['notes'] == 'great as espresso'
    for bad in ('../server', 'a/b', 'UPPER', ''):
        try:
            bi.load_bean(beans_dir, bad)
            raise AssertionError(f'expected ValueError for {bad!r}')
        except ValueError:
            pass
    try:
        bi.save_bean(beans_dir, {'id': 'missing-123', 'name': 'x'})
        raise AssertionError('expected FileNotFoundError')
    except FileNotFoundError:
        pass
    try:
        bi.save_bean(beans_dir, {'name': ' '})
        raise AssertionError('expected ValueError')
    except ValueError:
        pass
    assert bi.delete_bean(beans_dir, stored['id'])['ok'] and bi.list_beans(beans_dir) == []
    assert json.dumps(bi.library_meta())

# a coffee without bags can keep its roast date itself; a malformed date is dropped
assert bi.sanitise_bean({'name': 'A', 'roast_date': '2026-09-20'})['roast_date'] == '2026-09-20'
assert bi.sanitise_bean({'name': 'A', 'roast_date': '20/09'})['roast_date'] == ''

# brew recommendation: the ratio as 1:2.25 or a number; the missing one of ratio / yield is worked out


def brew(b):
    return bi.sanitise_bean({'name': 'A', 'brew': b})['brew']


assert brew({'dose_g': 19, 'ratio': '1:2.25'})['ratio'] == 2.25 and brew({'dose_g': 19, 'ratio': '1:2.25'})['yield_g'] == 42.8
assert brew({'dose_g': 19, 'ratio': '1/2,1'})['ratio'] == 2.1 and brew({'ratio': 2.25})['yield_g'] is None  # no dose
assert brew({'dose_g': 19, 'yield_g': 42.1}) | {} == {**brew({'dose_g': 19, 'yield_g': 42.1}), 'ratio': 2.22}
both = brew({'dose_g': 19, 'ratio': 2.22, 'yield_g': 42.1})
assert both['ratio'] == 2.22 and both['yield_g'] == 42.1  # a typed yield is not rounded away
assert brew({'dose_g': 19, 'ratio': '2:1'})['ratio'] is None and brew({'dose_g': 19, 'ratio': 'abc'})['yield_g'] is None
assert brew({'dose_g': 19, 'yield_g': 900})['yield_g'] is None  # out of range

# a bag in stock needs a weight: the import makes a bag only with one, the Beans page's save refuses one without
dated = bi.import_bean(text='Kenya Kiambu AA\nOrigin: Kenya\nRoast date: 2026-09-28\nProcess: Washed')['bean']
assert dated['bags'] == [] and dated['roast_date'] == '2026-09-28', (dated['bags'], dated['roast_date'])
weighed = bi.import_bean(text='Kenya Kiambu AA\nOrigin: Kenya\nRoast date: 2026-09-28\nWeight: 250 g')['bean']
assert [(b['weight_g'], b['roast_date'], b['status']) for b in weighed['bags']] == [(250, '2026-09-28', 'unopened')]
with tempfile.TemporaryDirectory() as tmp:
    beans = Path(tmp)
    live = {'name': 'No weight', 'bags': [{'weight_g': 250, 'status': 'open'}, {'weight_g': None, 'status': 'unopened'}]}
    try:
        bi.save_bean(beans, live, require_bag_weights=True)
    except ValueError as e:
        assert 'bag 2 has no weight' in str(e), e
    else:
        raise AssertionError('a bag in stock without a weight was saved')
    assert not list(beans.glob('*.json')), 'nothing stored'
    emptied = {'name': 'Old bag', 'bags': [{'weight_g': None, 'status': 'empty'}, {'weight_g': 250, 'status': 'open'}]}
    assert bi.save_bean(beans, emptied, require_bag_weights=True)['bags'][0]['status'] == 'empty', 'an empty bag needs none'
    assert bi.save_bean(beans, live)['bags'][1]['weight_g'] is None, 'other callers (a rated shot) still save an older bag'

    import server  # noqa: E402  (the route: POST /api/beans asks for the weights)
    handler = type('H', (), {'server': type('S', (), {'beans_dir': beans})()})()
    try:
        server.Handler.post_bean(handler, {'bean': live})
    except ValueError:
        pass
    else:
        raise AssertionError('POST /api/beans saved a bag without a weight')

# JSON file of this app's coffees (POST /api/beans/import-json): new ones added, the library's own kept
with tempfile.TemporaryDirectory() as tmp:
    beans = Path(tmp) / 'beans'
    mine = bi.save_bean(beans, {'name': 'Huila', 'roaster': 'Kaffe', 'tasting_notes': ['plum']})
    exported = json.loads(json.dumps(bi.list_beans(beans)))  # a backup of the library
    exported[0]['tasting_notes'] = ['changed in the file']
    other = {'id': 'yirga-abc123', 'name': 'Yirgacheffe', 'roaster': 'Kaffe', 'created_at': '2026-01-02T03:04:05Z',
             'origins': [{'country': 'Ethiopia', 'percent': None}], 'bags': [{'weight_g': 250, 'status': 'open'}], 'unknown': 1}
    result = bi.import_beans(beans, exported + [other, {'name': 'huila ', 'roaster': 'KAFFE'}, {'roaster': 'x'}, 'text', other])
    assert result['imported'] == [{'id': 'yirga-abc123', 'name': 'Yirgacheffe'}], result
    assert [s['reason'] for s in result['skipped']] == ['already in the library', 'already in the library (same name and roaster)',
                                                         'a bean needs at least a name', 'not a coffee', 'already in the library'], result['skipped']
    assert bi.load_bean(beans, mine['id'])['tasting_notes'] == ['plum'], 'an existing coffee is never overwritten'
    added = bi.load_bean(beans, 'yirga-abc123')
    assert added['created_at'] == '2026-01-02T03:04:05Z' and added['bags'][0]['weight_g'] == 250 and 'unknown' not in added, added
    for bad in ([], {'name': 'x'}, [{}] * (bi.IMPORT_JSON_MAX + 1)):
        try:
            bi.import_beans(beans, bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f'accepted {bad!r:.40}')

    import server  # noqa: E402
    assert server.Handler._route(server.Handler.POST_ROUTES, '/api/beans/import-json')[0] is server.Handler.post_beans_import_json

# a bag keeps its own price (1.5.81); none, or nonsense, is None
kept = bi.sanitise_bean({'name': 'x', 'bags': [{'weight_g': 250, 'price': 4200.456}, {'weight_g': 250}, {'weight_g': 250, 'price': -1}, {'weight_g': 250, 'price': 'dear'}]})
assert [b['price'] for b in kept['bags']] == [4200.46, None, None, None], kept['bags']

print('Bean import / coffee library test passed.')
