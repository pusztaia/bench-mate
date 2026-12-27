"""Developer script (not a test: run_all.py skips it): Profiles in a real browser at the eight phone / iPad sizes and a laptop, light and dark, with invented profiles in a temporary
copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched) and sample shots put in as the script's answer to /api/insights.

    python tests/check_profiles_page.py [OUT_DIR] [--light | --dark]   # pictures to OUT_DIR when given; one theme only (two runs side by side are faster); exit code 1 on a failure

Checks: a profile shows its plan and what its shots say, a phone opens it as its own screen and Back returns, the new profile follows the coffee, the shape, a dragged point and a slider,
Save / Save and send / Save a copy / Delete / Select ask or keep as they should, ?bean= opens the new profile, 44 px targets, no overflow, no console error; once, an app with nothing."""
import json
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
THEMES = [t for t in ('light', 'dark') if f'--{t}' in sys.argv] or ['light', 'dark']
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items()}, 'laptop': (1440, 900)}
failures = []
check = lambda cond, what: None if cond else failures.append(what)
NOW = datetime.now().astimezone().replace(hour=9, minute=0, second=0, microsecond=0)
MEASURE = """() => { const vw = document.documentElement.clientWidth, out = []; if (document.documentElement.scrollWidth > vw) out.push('overflow ' + document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('#main :is(button, select, input, textarea)')) { const r = e.getBoundingClientRect(); if (!r.width || e.matches('.info-i, [type=checkbox], [type=range]') || (vw > 1300 && e.matches('[role=tab]'))) continue;
    if (r.height < 43.5 || r.left < 0 || r.right > vw + .5) out.push('control ' + (e.id || e.textContent.trim().slice(0, 24)) + ' ' + Math.round(r.height)); }
  if (/NaN|undefined|null/.test(document.getElementById('main').innerText)) out.push('NaN'); return out; }"""


def phase(name, seconds, **pump):
    return {'name': name, 'phase': 'brew', 'valve': 1, 'duration': seconds, 'temperature': 92, 'transition': {'type': 'instant', 'duration': 0, 'adaptive': True}, 'pump': {'target': 'pressure', 'pressure': 0, 'flow': 0, **pump}}


def profile(label, hold=9.0, **kw):
    return {'label': label, 'type': 'pro', 'temperature': 92, 'description': 'sample', 'phases': [phase('Soak', 8, pressure=2), {**phase('A very long name of a phase', 30, pressure=hold, flow=2.5), 'targets': [{'type': 'volumetric', 'operator': 'gte', 'value': 36}]}], **kw}


def shot(i, pid, name, **kw):
    return {'file': f'shot-{900 + i:06d}.json', 'id': 900 + i, 'score_key': 'k', 'scored': True, 'tech_score': 90, 'timestamp_iso_utc': (NOW - timedelta(days=30 - i)).isoformat(), 'duration_s': 27, 'final_weight_g': 36.2,
            'profile_id': pid, 'profile_name': name, 'profile_file': None, 'rating': 4, 'deleted': False, 'coffee': f'Coffee {i % 2}', 'notes': {}, 'curve': {'p': [0.2 * k for k in range(32)]}, **kw}


with c.Rig() as rig, sync_playwright() as p:
    base = f'http://127.0.0.1:{rig.port}'

    def call(path, body=None, method=None):
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method=method)
        return json.loads(urllib.request.urlopen(req, timeout=10).read())

    b = p.chromium.launch()

    def page(size, theme, path, rows=()):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, is_mobile=size[0] < 1300, has_touch=size[0] < 1300)
        ctx.add_init_script(c.theme_script(theme))
        ctx.set_default_timeout(8000)
        pg, errors = ctx.new_page(), []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.route('**/api/insights', lambda r: r.fulfill(json={'shots': list(rows)}))
        pg.goto(base + '/generator.html' + path)
        pg.wait_for_function("document.getElementById('one').children.length > 0 && !document.getElementById('one').innerText.includes('Reading')")
        return ctx, pg, errors

    # nothing kept at all
    ctx, pg, errors = page((375, 812), 'light', '')
    check('None read yet' in pg.locator('#machineList').inner_text() and 'Nothing saved yet' in pg.locator('#savedList').inner_text(), 'an empty app says what to do')
    check(not errors and not pg.evaluate(MEASURE), f'empty: {errors} {pg.evaluate(MEASURE)}')
    ctx.close()

    call('/api/sync/profiles', {})
    machine = [r for r in call('/api/profiles/library')['profiles'] if r['where'] == 'machine']
    assert machine, 'the mock machine has profiles'
    for name, prof in (('one', profile('Sample <b>one</b> · Bloom')), ('two', profile('Sample <b>one</b> · Bloom', 6.0)), ('power', {**profile('Power only'), 'phases': [{**phase('Go', 30), 'pump': 100}]})):
        call('/api/profiles/generated', {'filename': f'{name}.json', 'profile': prof})
    bean = call('/api/beans', {'bean': {'name': 'Huila Washed', 'roaster': 'Test Roaster', 'process': 'washed', 'base_process': 'Washed', 'roast_level': 1, 'bags': [{'weight_g': 250, 'status': 'open'}]}})
    bean_id = bean.get('id') or bean['bean']['id']
    first = next((m for m in machine if not m['utility']), machine[0])
    ROWS = [shot(i, first['id'], first['label']) for i in range(14)] + [shot(20, 'away', 'Old one'), shot(21, 'away', 'Old one')]

    def confirm(pg, yes):
        pg.locator('dialog[open] [data-ok]' if yes else 'dialog[open] [data-cancel]').click()

    for theme in THEMES:
        for dev, size in SIZES.items():
            tag, phone = f'{dev} {theme}', size[0] <= 700
            ctx, pg, errors = page(size, theme, '', ROWS)
            pg.wait_for_function("document.querySelector('#machineList').innerText.includes('14 shots')")
            item = pg.locator('#machineList .pr-item', has_text=first['label']).first
            item.click()
            one = pg.locator('#one')
            check('14 shots with Coffee 0, Coffee 1' in one.inner_text(), f'{tag}: what the shots say')
            check(one.locator('.pr-real').count() == 12 and one.locator('.pr-real.last').count() == 1, f'{tag}: the last 12 shots over the plan')
            bad = pg.evaluate(MEASURE)
            check(not bad, f'{tag}: chosen {bad}')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'profiles-{dev}-{theme}-one.png'))   # not the full page: that ends Chromium's touch emulation, and the sizes below need it
            if phone:
                check(not item.is_visible() and pg.evaluate("document.activeElement.classList.contains('pr-back')"), f'{tag}: a phone shows the profile alone')
                pg.go_back(); pg.wait_for_timeout(100)
                check(item.is_visible() and not one.is_visible(), f'{tag}: Back returns to the list')
            check(item.get_attribute('aria-pressed') == 'true', f'{tag}: the chosen row is marked')
            pg.locator('#foldIdle summary').click()
            check(pg.locator('#foldIdle .pr-item').count() == 3 and 'Sample <b>one</b>' in pg.locator('#foldIdle').inner_text() and 'Stops at 36 g' in pg.locator('#foldIdle').inner_text(), f'{tag}: saved, not brewed; the same name told apart; no markup from a name')
            pg.locator('#foldGone summary').click()
            pg.locator('#foldGone .pr-item').click()
            check('not its phases' in one.inner_text() and one.locator('[data-act]').count() == 0, f'{tag}: a gone profile without phases')
            if phone:
                pg.locator('.pr-back').click(); pg.wait_for_timeout(100)
            pg.locator('#tabBtnNew').click()
            pg.wait_for_function("document.getElementById('genName').textContent.startsWith('Huila Washed')")
            check(pg.locator('#shapes .pr-shape').count() == 3 and pg.locator('#shapes [aria-pressed=true]').count() == 1, f'{tag}: three shapes')
            bad = pg.evaluate(MEASURE)
            check(not bad, f'{tag}: new {bad}')
            boxes = pg.evaluate("['sec-coffee', 'sec-shape', 'sec-taste', 'sec-result'].map(i => { const r = document.getElementById(i).getBoundingClientRect(); return [r.x, r.y]; })")
            check([y for _, y in boxes] == sorted(y for _, y in boxes) if phone else boxes[0][0] == boxes[2][0] < boxes[1][0] == boxes[3][0], f'{tag}: the order of the panels {boxes}')
            if OUT:
                pg.screenshot(path=str(OUT / f'profiles-{dev}-{theme}-new.png'), full_page=True)
            check(not errors, f'{tag}: errors {errors[:2]}')
            ctx.close()

    # where to set the grinder: the shots first, the AI (answered by the script) for a coffee without any
    fresh = call('/api/beans', {'bean': {'name': 'A coffee <i>nobody</i> has brewed yet', 'roaster': 'Test Roaster', 'bags': []}})
    fresh_id = fresh.get('id') or fresh['bean']['id']
    call('/api/equipment/items', {'kind': 'grinder', 'name': 'Mill', 'grind_scale': '0-50'})
    call('/api/equipment/items', {'kind': 'grinder', 'name': 'A <b>hand</b> grinder with a long name', 'grind_scale': '0-90'})
    for name, lo, hi in (('Wide', 16, 22), ('Small', 7, 10)):
        call('/api/equipment/items', {'kind': 'basket', 'name': name, 'dose_min_g': lo, 'dose_max_g': hi})
    for name in ('Mesh', 'Fine'):
        call('/api/equipment/items', {'kind': 'screen', 'name': name})
    said = lambda i, grind, profile=first['label'], **n: shot(40 + i, first['id'], profile, notes={'bean_id': bean_id, 'grindSetting': grind, 'doseIn': '18', 'basket': 'Wide', 'puckScreen': 'Mesh', **n})
    GRIND = [*ROWS, shot(39, 'away', 'Old one', notes={'bean_id': bean_id, 'grindSetting': '11', 'doseIn': '18', 'basket': 'Wide'}), said(0, '12'), said(1, '10', grindRpm='900'), said(2, '9.5', balanceTaste='sour')]
    ANSWER = {'bean_id': fresh_id, 'profile': first['label'], 'grinder': 'Mill', 'basket': 'Small', 'screen': 'Fine', 'model': 'mock', 'created_at': NOW.isoformat(), 'answer': {'grind_setting': 11.5, 'rpm': 800, 'dose_g': 18, 'why': 'Close to <b>Huila</b>.', 'caveat': ''}}
    for theme in THEMES:
        for dev, size in SIZES.items():
            tag, asked = f'grinder {dev} {theme}', []
            ctx, pg, errors = page(size, theme, '', GRIND)
            pg.route('**/api/explain/status', lambda r: r.fulfill(json={'enabled': True}))
            pg.route('**/api/grind-start', lambda r: (asked.append(r.request.post_data_json), r.fulfill(json={**ANSWER, **{k: v for k, v in r.request.post_data_json.items() if k != 'context'}})) if r.request.method == 'POST' else r.fulfill(json={'answers': []}))
            pg.reload()
            pg.wait_for_function("document.querySelector('#machineList').innerText.includes('17 shots')")
            pg.locator('#machineList .pr-item', has_text=first['label']).first.click()
            box = pg.locator('#grind')
            text = box.inner_text()
            check('9.5' in text and '900 rpm' in text and 'one small step finer' in text and 'From 3 shots' in text and box.locator('.lane i').count() == 3, f'{tag}: the last setting {text!r}')
            bad = pg.evaluate(MEASURE)
            check(not bad, f'{tag}: known {bad}')
            shoot = lambda name: (box.scroll_into_view_if_needed(), pg.screenshot(path=str(OUT / f'grind-{dev}-{theme}-{name}.png'))) if OUT else None   # noqa: B023
            shoot('known')
            check(pg.locator('#grindScreen').input_value() == 'Mesh' and 'None of them' not in text, f'{tag}: the puck screen in use is chosen')
            pg.locator('#grindScreen').select_option('Fine')
            check('None of them names this puck screen together with the basket.' in box.inner_text(), f'{tag}: another puck screen')
            pg.locator('#grindScreen').select_option('')
            check('None of them' not in box.inner_text(), f'{tag}: no puck screen')
            pg.locator('#grindScreen').select_option('Fine')
            pg.locator('#grindBasket').select_option('Small')
            check('None of them names this basket or puck screen.' in box.inner_text() and "outside this basket's 7 to 10 g" in box.inner_text(), f'{tag}: another basket')
            pg.locator('#grindCoffee').select_option(fresh_id)
            check('No shot of this coffee yet' in box.inner_text() and not asked and pg.evaluate("document.activeElement.id") in ('grindCoffee', 'grindGrinder', 'grindBasket', 'grindScreen', '', 'one', 'grind') , f'{tag}: a new coffee asks nothing by itself')
            shoot('new')
            button = box.locator('[data-act=grind]')
            button.focus(); pg.keyboard.press('Enter')
            pg.wait_for_function("document.querySelector('#grind').innerText.includes('AI estimate')")
            check('11.5' in box.inner_text() and 'Close to <b>Huila</b>.' in box.inner_text() and pg.evaluate("document.activeElement.dataset.act") == 'grind', f'{tag}: the estimate, the keyboard stays')
            check(len(asked) == 1 and asked[0]['grinder'] == asked[0]['context']['equipment']['grinder']['name'] == 'Mill' and asked[0]['basket'] == 'Small' and asked[0]['screen'] == asked[0]['context']['equipment']['puck_screen']['name'] == 'Fine' and [o['grind_setting'] for o in asked[0]['context']['other_coffees']] == [9.5], f'{tag}: one request {asked}')
            bad = pg.evaluate(MEASURE)
            check(not bad, f'{tag}: estimate {bad}')
            shoot('ai')
            pg.locator('#grindGrinder').select_option(index=1)
            said_now = box.inner_text()
            check('No setting of your own for A <b>hand</b> grinder' in said_now and 'your shots count for Mill' in said_now and 'AI estimate' not in said_now and 'ended' not in said_now, f'{tag}: another grinder {said_now!r}')
            bad = pg.evaluate(MEASURE)
            check(not bad, f'{tag}: another grinder {bad}')
            shoot('other')
            button.click()
            pg.wait_for_function("!document.querySelector('#grind').innerText.includes('Asking')")
            check(len(asked) == 2 and asked[1]['context']['equipment']['grinder']['grind_scale'] == '0-90' and asked[1]['context']['other_coffees'] == [], f'{tag}: the other grinder is sent, without the settings of the first {asked[1:]}')
            pg.locator('#grindGrinder').select_option('Mill'); pg.locator('#grindCoffee').select_option(bean_id); pg.locator('#grindBasket').select_option('Wide')
            check(button.count() == 1 and 'the last setting of this coffee with your other profiles' in box.inner_text() and 'not your shots with this profile' in box.inner_text(), f'{tag}: a brewed coffee has the button too')
            button.click()
            pg.wait_for_function("document.querySelector('#grind').innerText.includes('AI estimate')")
            both = box.inner_text()
            check(both.index('9.5') < both.index('11.5') and 'Your last setting' in both, f'{tag}: the own setting stays first {both!r}')
            check(len(asked) == 3 and asked[2]['bean_id'] == bean_id and 'sour' not in str(asked[2]) and '9.5' not in str(asked[2]) and [(t['profile']['name'], t['shots'], t['grind_setting']) for t in asked[2]['context']['this_coffee']] == [('Old one', 1, 11)]
                  and asked[0]['context']['this_coffee'] == [], f'{tag}: the coffee with another profile is sent, its shots with this one are not {asked[2:]}')
            bad = pg.evaluate(MEASURE)
            check(not bad, f'{tag}: both {bad}')
            shoot('both')
            check(not errors, f'{tag}: errors {errors[:2]}')
            ctx.close()

    # the shots still on their way, or not read at all: no grinder section, so that nothing says or sends that there are none
    ctx, pg, errors = page((375, 812), THEMES[0], '', GRIND)
    pg.route('**/api/insights', lambda r: r.fulfill(status=500, json={'error': 'busy'}))
    pg.reload()
    pg.locator('#machineList .pr-item', has_text=first['label']).first.click()
    pg.wait_for_timeout(1500)
    pg.evaluate('window.gmProfilesReload()')
    pg.wait_for_timeout(500)
    check(pg.locator('#grind').count() == 1 and pg.locator('#grind').inner_html() == '', f'grinder without the shots: {pg.locator("#grind").inner_html()[:80]!r}')
    ctx.close()

    # once: the AI failing, none set up, and no coffee in the library
    for enabled, coffees, want in ((True, True, 'The AI did not answer: busy'), (False, True, 'An AI set up in Settings'), (True, False, 'Add your coffee on')):
        ctx, pg, errors = page((375, 812), THEMES[0], '', GRIND)
        pg.route('**/api/explain/status', lambda r: r.fulfill(json={'enabled': enabled}))   # noqa: B023
        pg.route('**/api/grind-start', lambda r: r.fulfill(status=502, json={'error': 'busy'}) if r.request.method == 'POST' else r.fulfill(json={'answers': []}))
        if not coffees:
            pg.route('**/api/beans', lambda r: r.fulfill(body='[]', content_type='application/json'))
        pg.reload()
        pg.wait_for_function("document.querySelector('#machineList').innerText.includes('17 shots')")
        pg.locator('#machineList .pr-item', has_text=first['label']).first.click()
        if coffees:
            pg.locator('#grindCoffee').select_option(fresh_id)
        if enabled and coffees:
            pg.locator('#grind [data-act=grind]').click()
            pg.wait_for_function("document.querySelector('#grind').innerText.includes('did not answer')")
        check(want in pg.locator('#grind').inner_text() and not pg.evaluate(MEASURE) and not errors, f'grinder, {want}: {pg.locator("#grind").inner_text()!r} {errors[:2]}')
        ctx.close()

    # once: what the buttons do
    ctx, pg, errors = page((1440, 900), THEMES[0], f'?bean={bean_id}', ROWS)
    writes = []
    pg.on('request', lambda r: writes.append(r.url.split('/api/')[1]) if r.method in ('POST', 'DELETE') and '/api/profiles' in r.url else None)
    pg.wait_for_function("document.getElementById('genName').textContent.startsWith('Huila Washed')")
    check(pg.locator('#new').is_visible() and pg.locator('#genBean').input_value() == bean_id, '?bean= opens the new profile with that coffee')
    before = pg.locator('#genFacts').inner_text()
    pg.locator('#radar').scroll_into_view_if_needed()
    spot = pg.locator('#radar .hit').first.bounding_box()
    centre = (spot['x'] + spot['width'] / 2, spot['y'] + spot['height'] / 2)
    pg.mouse.move(*centre); pg.mouse.down(); pg.mouse.move(centre[0], centre[1] + 60, steps=5); pg.mouse.up()
    check(pg.locator('#genFacts').inner_text() != before, 'a dragged point changes the profile')
    pg.locator('.pr-taste summary').click()
    slider = pg.locator('.flavourRange[data-kind="cupBp"]').nth(1)
    slider.focus(); pg.keyboard.press('Home'); pg.keyboard.press('ArrowRight')
    check(slider.input_value() == '0.1' and pg.evaluate("document.activeElement.dataset.axis") == slider.get_attribute('data-axis'), 'a slider keeps the keyboard while it moves')
    pg.locator('#matchCup').click()
    check(pg.locator('#genFacts').inner_text() == before, 'Back to the bean gives the first profile again')
    pg.locator('#shapesAll').click()
    check(pg.locator('#shapes .pr-shape').count() == 9, 'all the shapes')
    pg.locator('#shapes .pr-shape').nth(4).click()
    chosen = pg.locator('#shapes [aria-pressed=true] b').inner_text()
    check(pg.locator('#genName').inner_text().endswith(chosen), 'the chosen shape names the profile')
    pg.locator('#genBean').select_option('')
    check('Huila' not in pg.locator('#genName').inner_text(), 'no bean: set by hand')
    pg.locator('#genBean').select_option(bean_id)
    pg.wait_for_function("document.getElementById('genName').textContent.startsWith('Huila Washed')")
    pg.locator('#saveGenerated').click()
    pg.wait_for_function("document.getElementById('status').textContent.startsWith('Saved in BenchMate')")
    check(writes == ['profiles/generated'], f'Save only keeps it here {writes}')
    pg.locator('#tabBtnMine').click()
    check(pg.locator('#one .pr-name').inner_text().startswith('Huila Washed'), 'the saved profile is the chosen one')
    pg.locator('#one [data-act=send]').click(); confirm(pg, False); pg.wait_for_timeout(200)
    check(writes == ['profiles/generated'], f'Send asks first {writes}')
    pg.locator('#one [data-act=delete]').click(); confirm(pg, True)
    pg.wait_for_function("document.getElementById('status').textContent.startsWith('Deleted')")
    check(not any('Huila' in r['label'] for r in call('/api/profiles/library')['profiles']), 'Delete removes the saved one after the question')
    pg.locator('#machineList .pr-item', has_text=first['label']).first.click()
    if pg.locator('#one [data-act=copy]').count():
        pg.locator('#one [data-act=copy]').click()
        pg.wait_for_function("document.querySelector('.pr-where').textContent.startsWith('Saved in BenchMate')")
        check(any(r['where'] == 'saved' and r['label'] == first['label'] for r in call('/api/profiles/library')['profiles']), 'Save a copy here keeps it')
    # the mock machine cannot store a profile: the script answers the send
    pg.route('**/api/profiles/send', lambda r: r.fulfill(json={'ok': True, 'label': r.request.post_data_json['profile']['label'], 'id': 'new-id'}))
    pg.locator('#tabBtnNew').click()
    pg.locator('#saveSend').click(); confirm(pg, False); pg.wait_for_timeout(200)
    check('profiles/send' not in writes, f'Save and send asks before it sends {writes}')
    pg.locator('#saveSend').click()
    confirm(pg, True)
    pg.wait_for_function("document.getElementById('status').textContent.startsWith('Sent on GaggiMate')")
    confirm(pg, False)   # Select it now? Not now
    check(writes.count('profiles/send') == 1 and 'profiles/select' not in writes, f'one send, nothing selected {writes}')
    check(not errors, f'buttons: errors {errors[:2]}')
    ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the Profiles page works')
sys.exit(1 if failures else 0)
