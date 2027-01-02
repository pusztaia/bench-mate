"""Developer script (not a test: run_all.py skips it): Shots -> Viewer, the shot's one card (name with the coffee under it, the PID at the top right, the numbers, the
rating row with the edit pencil) above the chart, on a laptop, an iPad and an iPhone, against a temporary copy of the app (see capture_pages.py; the real machine,
the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_viewer_card.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
SHOT = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))

with c.Rig() as rig, sync_playwright() as p:
    seen = rig.copy / 'data' / 'firmware.json'   # the real server asked the (mock) machine for its versions and kept them (firmware_log.py)
    for _ in range(40):
        if seen.exists():
            break
        time.sleep(0.25)
    check(seen.exists() and [r['display'] for r in json.loads(seen.read_text(encoding='utf-8'))] == ['v1.10.0'], 'the machine\'s firmware was not kept')
    note = {'shot_id': 257, 'shot_ts': SHOT.get('timestamp'), 'notes': {'rating': 5, 'beanType': 'Costa Rica Finca San Calletano', 'doseIn': '19', 'doseOut': '37.2',
            'grindSetting': '21', 'balanceTaste': 'balanced', 'notes': 'RPM 1400'}}
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/shots/notes', data=json.dumps(note).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    drinks = [{'id': 'cortado', 'name': 'Cortado', 'ml': 60}, {'id': 'cappuccino', 'name': 'Cappuccino', 'ml': 120}, {'id': 'flat-white', 'name': 'Flat white', 'ml': 130}]
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/milk/presets', data=json.dumps({'presets': drinks}).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    for bean in ({'name': 'Honduras Las Calaveras', 'roaster': 'Casino Mocca', 'process': 'washed', 'bags': [{'weight_g': 250, 'roast_date': '2026-12-01', 'status': 'open'}]},
                 {'name': 'Costa Rica Finca San Calletano', 'roaster': 'Casino Mocca', 'process': 'honey', 'bags': [{'weight_g': 30, 'status': 'open'}]}):
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': bean}).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/milk/cartons', data=json.dumps({'name': 'Barista oat drink', 'volume_ml': 1000, 'count': 2}).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    for path, body in (('cartons', {'name': 'Opened milk', 'volume_ml': 1000, 'count': 2}), ('shot', {'shot_id': '1', 'shot_ts': '2026-12-01T08:00:00Z', 'drink': 'cortado', 'milk': 'Opened milk', 'open_new': True})):
        urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/milk/{path}', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    b = p.chromium.launch()
    # a shot opened right after it was pulled: 'not known' gives way to the version by itself, the open popover stays
    pg = b.new_page(viewport={'width': 375, 'height': 812})
    asked = []

    def late(route):
        answer = route.fetch()
        data = answer.json()
        asked.append(1)
        data['shot']['timestamp_iso_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - 40))
        route.fulfill(response=answer, json={**data, 'firmware': {'display': 'v9', 'controller': 'v9'} if len(asked) > 2 else None})
    pg.route('**/api/shots/shot-000257.json*', late)
    pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
    pg.wait_for_selector('#headCard:not([hidden])')
    pg.locator('#pidIcon').click()
    first = pg.locator('#pidPop').inner_text()
    pg.wait_for_function("document.getElementById('shotFirmware').textContent.includes('v9')", timeout=15000)
    check('not known' in first and 'v9' in pg.locator('#pidPop').inner_text() and pg.locator('#pidPop').is_visible(), f'the late firmware is not in the open popover: {first!r}')
    check('v9' in pg.evaluate("document.getElementById('pidBody').textContent"), 'the late firmware is not on the PID tab')
    pg.close()
    for dev, size in (('laptop', (1280, 900)), ('ipad', (820, 1180)), ('upright', (440, 956)), ('narrow', (390, 844)), ('mini', (375, 812)), ('sideways', (956, 440))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        if dev == 'mini':   # a shot whose firmware is known, the controller on another one; the others show the server's own answer: not known
            def known(route):
                answer = route.fetch()
                route.fulfill(response=answer, json={**answer.json(), 'firmware': {'display': 'v1.10.0-53-ga224bdb7', 'controller': 'v1.10.0-25-g37ae7f67'}})
            pg.route('**/api/shots/shot-000257.json*', known)
        pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
        pg.wait_for_selector('#headCard:not([hidden])')
        pg.wait_for_timeout(2500)
        pg.locator('.vw-recipe > summary').click()
        card = pg.locator('#headCard')
        text = card.inner_text() + pg.locator('#notesCard').inner_text()
        fw = pg.locator('#shotFirmware').inner_text().split('\n')
        check(fw == ['Firmware', 'v1.10.0-53-ga224bdb7, controller v1.10.0-25-g37ae7f67' if dev == 'mini' else 'not known'], f'{dev}: the firmware {fw}')
        for gone in ('Final weight', 'Brew delay', 'Samples'):
            check(gone not in text, f'{dev}: {gone!r} is still on the card')
        for want in ('Execution', 'Time', 'Yield', 'Ratio', 'Grind', 'Cost', 'Recipe and tools', 'Ground coffee', 'Balance', 'Tasting notes', 'RPM 1400', 'Stop reason'):
            check(want in text, f'{dev}: {want!r} missing from the card')
        check(pg.locator('#shotTitle').inner_text() == 'Costa Rica Finca San Calletano' and '#257' in pg.locator('#shotMeta').inner_text(), f'{dev}: the coffee is the heading: {pg.locator("#shotTitle").inner_text()!r}')
        # order: the coffee, the line under it, the figures and the rating row (PID, pencil) beside or under them, the chart
        m = pg.evaluate("""() => { const r = id => document.getElementById(id).getBoundingClientRect(), card = r('headCard');
          return { title: r('shotTitle'), coffee: r('shotMeta'), pid: r('pidIcon'), facts: r('shotFacts'), stars: r('ntStars'), edit: r('ntEdit'),
                   chart: r('chartCard'), card, titleSize: parseFloat(getComputedStyle(document.getElementById('shotTitle')).fontSize),
                   noteFold: !!document.querySelector('#notesCard.gm-fold'), notesLink: !!document.querySelector('.gm-anchors a[data-anchor=notes]') }; }""")
        check(m['coffee']['top'] >= m['title']['bottom'] - 1 and m['facts']['top'] >= m['coffee']['bottom'], f'{dev}: the name, the line under it and the figures are out of order')
        check(m['pid']['top'] > m['coffee']['bottom'] and abs(m['pid']['top'] - m['edit']['top']) < 12 and m['pid']['right'] <= m['edit']['left'], f'{dev}: the PID is not beside the edit pencil {m["pid"]}')
        check(m['stars']['top'] > m['coffee']['bottom'] and m['chart']['top'] >= m['card']['bottom'] - 1, f'{dev}: the rating row or the chart is out of place')
        # the rating row (1.5.84): five icons without a frame; on a phone one line, none over another
        row = pg.evaluate(r"""() => [...document.querySelectorAll('#rateRow .nt-head button:not(.cp-open)')].filter(e => e.offsetWidth).map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
          return { id: e.id || e.dataset.drink || e.className, x: r.x, y: r.y + r.height / 2, w: r.width, h: r.height,
                   framed: parseFloat(s.borderTopWidth) > 0 && !/rgba\(.*, 0\)|transparent/.test(s.borderTopColor) && e.getAttribute('aria-pressed') !== 'true' }; })""")
        check(len(row) == 5, f'{dev}: {len(row)} buttons in the rating row, want 5')   # (the drink and the milk brand are list buttons, .cp-open)
        check(not [b['id'] for b in row if b['framed']], f'{dev}: framed buttons in the rating row {[b["id"] for b in row if b["framed"]]}')
        if size[0] < 761:
            line = sorted(row, key=lambda b: b['x'])
            check(max(b['y'] for b in row) - min(b['y'] for b in row) < 8, f'{dev}: the rating row is not one line')
            check(all(a['x'] + a['w'] <= b['x'] + 0.5 for a, b in zip(line, line[1:])), f'{dev}: buttons over each other {[(b["id"], round(b["x"]), round(b["w"])) for b in line]}')
            low = 44 if size[0] >= 440 else 38
            check(all(b['w'] >= low - 0.5 and b['h'] >= 43.5 for b in row), f'{dev}: small targets {[(b["id"], round(b["w"]), round(b["h"])) for b in row]}')
        check(m['edit']['top'] > m['coffee']['bottom'] and m['edit']['width'] >= 39.5, f'{dev}: the edit pencil is not in the rating row {m["edit"]}')
        check(pg.locator('#dlJson').count() == 0 and pg.locator('#delShot').count() == 0, f'{dev}: JSON / Delete are still on the card')
        check(m['titleSize'] >= 20, f'{dev}: the name is the heading ({m["titleSize"]}px)')
        check(not m['noteFold'] and not m['notesLink'], f'{dev}: the rating row still folds or has a Notes link')
        check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), f'{dev}: scrolls sideways')
        # the drink (1.6.9) is one button that opens a list: No drink, then the drinks with their pictogram and the milk of two at the right
        db = pg.locator('#milkRow .drink-open')
        check(db.count() == 1 and db.inner_text() == 'Drink' and db.bounding_box()['height'] >= 43.5, f'{dev}: the drink button {db.count()} {db.inner_text()!r}')
        bb = pg.locator('#milkBrand + .cp-open').bounding_box()
        db_box = db.bounding_box()
        check(db_box['x'] + db_box['width'] <= pg.viewport_size['width'] and (db_box['y'] + db_box['height'] <= bb['y'] + 1 or db_box['x'] + db_box['width'] <= bb['x'] + 0.5), f'{dev}: the drink button is over the milk brand')
        # 1.6.15: a chosen drink carries its name: the button grows with it, never over the heart beside it
        pg.evaluate("document.querySelector('#milkRow .drink-open span').textContent = 'Flat white'")
        db_box, fav = db.bounding_box(), pg.locator('#ntFav').bounding_box()
        check(pg.evaluate("(e => e.scrollWidth <= e.clientWidth + 1)(document.querySelector('#milkRow .drink-open'))") and (db_box['x'] + db_box['width'] <= fav['x'] + 0.5 or fav['x'] + fav['width'] <= db_box['x'] + 0.5 or db_box['y'] + db_box['height'] <= fav['y'] + 1 or fav['y'] + fav['height'] <= db_box['y'] + 1), f'{dev}: the drink name runs over the heart')
        # 1.6.32: the chevron, where there is one, stands beside the name, never on it
        ARROW = "(e => getComputedStyle(e).backgroundImage === 'none' || e.querySelector('span').getBoundingClientRect().right <= e.getBoundingClientRect().right - 24)(document.querySelector('#milkRow .drink-open'))"
        pg.evaluate("document.querySelector('#milkRow .drink-open span').textContent = 'Cappuccino'")
        check(pg.evaluate(ARROW), f'{dev}: the chevron is on the drink name')
        if size[0] <= 760:   # with its pictogram (24 px), as when it is chosen
            pg.evaluate("document.querySelector('#milkRow .drink-open').insertAdjacentHTML('afterbegin', '<svg id=\"probe\" width=\"24\" height=\"24\"></svg>')")
            check(pg.evaluate("Math.abs(document.querySelector('#ntEdit').getBoundingClientRect().y - document.querySelector('#milkRow .drink-open').getBoundingClientRect().y) < 8"), f'{dev}: the pencil fell to a second line')
            pg.evaluate("document.getElementById('probe').remove()")
        pg.evaluate("document.querySelector('#milkRow .drink-open span').textContent = 'Drink'")
        db.click()
        rows = pg.locator('#cpSheet[open] .cp-row')
        check(rows.count() == 4 and 'No drink' in rows.nth(0).inner_text(), f'{dev}: the drink list has {rows.count()} rows')
        cap = pg.locator('#cpSheet[open] .cp-row[data-id="cappuccino"]')
        check('Cappuccino' in cap.inner_text() and '240 ml' in cap.inner_text() and '2 × 120 ml' in cap.inner_text() and cap.locator('svg').count() == 1, f'{dev}: the cappuccino row {cap.inner_text()!r}')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'viewer-drink-{dev}.png'))
        pg.locator('#cpSheet .cp-close').click()
        # the milk brand is chosen in the same sheet, with the open carton's milk at the right
        pg.click('#milkBrand + .cp-open')
        milk = pg.locator('#cpSheet[open] .cp-row[data-id="Barista oat drink"]')
        check(milk.count() == 1 and '2 sealed' in milk.inner_text() and ' ml' not in milk.inner_text(), f'{dev}: the milk sheet does not show the cartons')
        opened = pg.locator('#cpSheet[open] .cp-row[data-id="Opened milk"]').inner_text()
        check('1 open' in opened and '1 sealed' in opened and '880 ml' in opened, f'{dev}: the open carton is not shown {opened!r}')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'viewer-milk-{dev}.png'))
        milk.click()
        check(pg.locator('#milkBrand + .cp-open').inner_text() == 'Barista oat drink', f'{dev}: the picked milk is not on the button')
        pg.click('#milkBrand + .cp-open')
        pg.click('#cpSheet[open] .cp-row[data-id=""]')
        pg.click('#milkBrand + .cp-open')   # a pick made on one shot does not follow to another one
        pg.click('#cpSheet[open] .cp-row[data-id="Barista oat drink"]')
        other = pg.evaluate("""async () => { const { createMilk } = await import('./viewer/milk.js');
          const row = document.createElement('div'), brand = document.createElement('select');
          const m = createMilk({ row, brand }, { ask: async () => false });
          const at = (id, ts) => ({ row: {}, norm: { shot: { id, timestamp_iso_utc: ts } } });
          await m.show(at('1', '2026-12-01T08:00:00Z')); const first = brand.value;
          await m.show(at('2', '2026-12-02T08:00:00Z')); return [first, brand.value]; }""")
        check(other == ['Opened milk', ''], f'{dev}: the milk of one shot is shown on another {other}')
        pg.click('#milkBrand + .cp-open')
        pg.click('#cpSheet[open] .cp-row[data-id=""]')
        # a long profile name in the diagnosis' select does not widen the page (1.5.113 did, on a phone)
        pg.click('#tabBtnDiagnosis')
        pg.wait_for_selector('[data-dx="profile"] + .cp-open')
        pg.evaluate("() => { const s = document.querySelector('[data-dx=profile]'); s.add(new Option('Honduras Las Calaveras · Modern Sweet Espresso [AI] v2', 'x', true, true)); }")
        check(pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1 && [...document.querySelectorAll('.dx > *')].every(e => e.getBoundingClientRect().right <= document.querySelector('.dx').getBoundingClientRect().right + 1)"), f'{dev}: a long profile name widens the diagnosis')
        pg.click('[data-dx="profile"] + .cp-open')   # the profile is chosen in the sheet
        check(pg.locator('#cpSheet[open] .cp-row').count() >= 1, f'{dev}: the profile sheet did not open')
        pg.locator('#cpSheet .cp-close').click()
        # at rest the sync line says nothing and takes no room; the buttons are all there
        check(pg.evaluate("document.getElementById('status').textContent.trim() === '' && getComputedStyle(document.getElementById('status')).display === 'none'"), f'{dev}: the idle sync line is not hidden')
        check(pg.locator('#syncBtn').is_visible() and pg.locator('.st-more > summary').is_visible(), f'{dev}: the Sync icon or the ⋯ menu is missing')
        pg.locator('.st-more > summary').click()   # Open files / Open folder are in the head row's ⋯ menu (2026-11-27)
        check(all(pg.locator(f'#{i}').is_visible() for i in ('openFiles', 'openFolder')), f'{dev}: Open files / Open folder are missing from the ⋯ menu')
        pg.locator('.st-more > summary').click()
        if dev == 'laptop':
            pg.click('#syncBtn')
            pg.wait_for_function("document.getElementById('status').textContent.trim() !== ''", timeout=15000)
            check(pg.locator('#status').is_visible(), f'{dev}: the sync message does not show')
        sv = pg.evaluate("(() => { const e = document.getElementById('shotSaved'), c = document.getElementById('headCard').getBoundingClientRect(), r = e.getBoundingClientRect(); return { shown: !e.hidden, tools: e.querySelectorAll('.tools-ico').length, right: c.right - r.right, top: r.top - c.top }; })()")
        check(sv['shown'] and sv['tools'] == 1 and sv['right'] < 40 and sv['top'] < 40 and 'Saved here only' not in text, f'{dev}: the Saved mark is not at the top right {sv}')
        check(pg.locator('#notesCard [data-act=write]').count() == 0, f'{dev}: the Write button is still on the card')
        # the pencil opens the editor: JSON and Delete are in it, and the grinder RPM can be typed
        pg.click('#ntEdit')
        pg.wait_for_selector('#dialog[open] #fRpm')
        check(pg.locator('#dialog [data-act=json]').is_visible() and pg.locator('#dialog [data-act=del]').is_visible(), f'{dev}: JSON / Delete are not in the editor')
        # (1.5.155) the buttons at the foot stay in sight while the form is not scrolled to its end: Save was below the screen on a phone
        foot_y = pg.evaluate("(() => { const d = document.getElementById('dialog'); d.scrollTop = 0; const r = d.querySelector('.vw-dlg-actions').getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; })()")
        check(foot_y[1] <= foot_y[2] + 1 and foot_y[0] >= 0, f'{dev}: the editor buttons are out of sight at the top of the form {foot_y}')
        if size[0] < 1000:   # iOS zooms in on a field under 16 px and stays zoomed: on a touch screen every field is at least 16 px
            small = pg.evaluate("[...document.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=file]), select, textarea')].filter(e => parseFloat(getComputedStyle(e).fontSize) < 16).map(e => e.id || e.outerHTML.slice(0, 60))")
            check(not small, f'{dev}: fields under 16 px {small}')
        # the coffee is chosen in a sheet: it opens over the editor, a row picks and closes it
        pg.click('#fBeanBtn')
        pg.wait_for_selector('#coffeePick[open] .cp-none')
        box = pg.evaluate("(() => { const r = document.getElementById('coffeePick').getBoundingClientRect(); return [r.left, r.right - innerWidth, r.top, r.bottom - innerHeight]; })()")
        check(box[0] >= 0 and box[1] <= 1 and box[2] >= 0 and box[3] <= 1, f'{dev}: the coffee sheet is off the screen {box}')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'viewer-coffee-{dev}.png'))
        first = pg.locator('#coffeePick .cp-row').first
        name = first.locator('b').inner_text() if first.count() else None
        (first if name else pg.locator('#coffeePick .cp-none')).click()
        check(not pg.locator('#coffeePick').is_visible() and pg.locator('#dialog').is_visible(), f'{dev}: picking a coffee did not return to the editor')
        check((name or 'Not from the library') in pg.locator('#fBeanBtn').inner_text(), f'{dev}: the picked coffee is not on the button')
        for field, value in (('fBasket', ''), ('fScreen', ''), ('fBalance', 'bitter')):   # the short lists use the same sheet
            pg.click(f'#{field}Btn')
            pg.click(f'#coffeePick[open] .cp-row[data-id="{value}"]')
            check(not pg.locator('#coffeePick').is_visible() and pg.input_value(f'#{field}') == value, f'{dev}: {field} was not picked in the sheet')
        check(pg.locator('#fBalanceBtn').inner_text() == 'bitter', f'{dev}: the balance is not on its button')
        pg.fill('#fRpm', '1400')
        x = pg.evaluate("(() => { const d = document.getElementById('dialog'); d.scrollTop = d.scrollHeight; const b = d.getBoundingClientRect(), r = d.querySelector('.gm-close').getBoundingClientRect(); return [b.right - r.right, r.top - b.top, r.width]; })()")
        check(x[0] < 30 and 0 <= x[1] < 30 and x[2] == 44, f'{dev}: the ✕ of the editor is not at the top right once scrolled {x}')
        check(pg.evaluate("document.querySelector('#dialog').getBoundingClientRect().right <= innerWidth + 1"), f'{dev}: the editor is wider than the screen')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'viewer-editor-{dev}.png'))
        # the buttons at the foot of a dialog sit at the right (after 1.5.62): the editor's and the help sheet's
        foot = """(sel) => { const a = document.querySelector(sel + ' .vw-dlg-actions'), f = a.getBoundingClientRect(), pad = parseFloat(getComputedStyle(a).paddingRight), rows = {};
          for (const b of a.querySelectorAll('button')) { const r = b.getBoundingClientRect(); (rows[Math.round(r.top / 10)] ||= []).push(r); }
          return Object.values(rows).map(rs => { rs.sort((x, y) => x.left - y.left); const gaps = rs.slice(1).map((r, i) => r.left - rs[i].right);
            return [Math.round(rs[0].left - f.left), Math.round(f.right - pad - rs.at(-1).right), Math.round(Math.max(0, ...gaps))]; }); }"""
        rows = pg.evaluate(foot, '#dialog')   # per row of buttons: [left gap, right gap, widest gap between two buttons]
        check(all(r[1] <= 2 and r[2] <= 16 for r in rows), f'{dev}: the buttons of the editor are not together at the right ({rows})')
        if size[0] < 761:   # (1.5.85) on a phone the editor's five buttons stand in one row, inside the dialog, none cut
            acts = pg.evaluate("""() => { const d = document.querySelector('#dialog').getBoundingClientRect();
              return [...document.querySelectorAll('#dialog .vw-dlg-actions button')].map(e => { const r = e.getBoundingClientRect();
                return { x: r.x, y: r.y + r.height / 2, w: r.width, h: r.height, inside: r.left >= d.left && r.right <= d.right + 0.5, cut: e.scrollWidth > e.clientWidth + 1, name: e.getAttribute('aria-label') || e.innerText.trim() }; }); }""")
            line = sorted(acts, key=lambda a: a['x'])
            check(len(acts) == 4 and max(a['y'] for a in acts) - min(a['y'] for a in acts) < 8, f'{dev}: the editor buttons are not one row {[(a["name"], round(a["x"]), round(a["y"])) for a in acts]}')
            check(all(a['x'] + a['w'] <= b_['x'] + 0.5 for a, b_ in zip(line, line[1:])), f'{dev}: editor buttons over each other')
            check(all(a['inside'] and not a['cut'] and a['w'] >= 39.5 and a['h'] >= 43.5 and a['name'] for a in acts), f'{dev}: an editor button is small, cut, outside or nameless {[(a["name"], round(a["w"]), round(a["h"]), a["inside"], a["cut"]) for a in acts]}')
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(150)
        pg.keyboard.press('?')
        pg.wait_for_selector('#help[open] .gm-close')
        x = pg.evaluate("(() => { const d = document.getElementById('help').getBoundingClientRect(), r = document.querySelector('#help .gm-close').getBoundingClientRect(); return [d.right - r.right, r.top - d.top, r.width, r.height]; })()")
        check(x[0] < 30 and x[1] < 30 and x[2] == 44 and x[3] == 44, f'{dev}: the ✕ of the help sheet is not at the top right {x}')
        pg.keyboard.press('Escape')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.screenshot(path=str(OUT / f'viewer-card-{dev}.png'))
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'viewer card ok')
sys.exit(1 if failures else 0)
