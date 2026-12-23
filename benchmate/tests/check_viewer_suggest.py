"""Developer script (not a test: run_all.py skips it): the shot editor's starting values in a real browser. An earlier shot with the same profile carries a coffee, dose, grind and
RPM; the later shot has an empty note. Opening its editor fills the yield from the measured weight and the rest from the earlier shot (outlined, with a line saying so); a shot
that already has values keeps them. Runs against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched).
Pictures go to OUT_DIR when given.

    python tests/check_viewer_suggest.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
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
    # a later shot of the same profile, with no note
    later = json.loads(json.dumps(SHOT))
    later['shot']['id'] = 258
    later['shot']['timestamp_iso_utc'] = '2099-01-01T08:00:00Z'
    later.pop('notes', None)
    later.pop('local_notes', None)
    (rig.copy / 'data' / 'shots' / 'shot-000258.json').write_text(json.dumps(later), encoding='utf-8')
    note = {'shot_id': 257, 'shot_ts': SHOT.get('timestamp'), 'notes': {'rating': 5, 'beanType': 'Costa Rica Finca San Calletano', 'doseIn': '19', 'doseOut': '37.2',
            'grindSetting': '21', 'grindRpm': '1400', 'balanceTaste': 'balanced', 'notes': 'jam'}}
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/shots/notes', data=json.dumps(note).encode(), headers={'Content-Type': 'application/json'}, method='POST'))
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 900)), ('upright', (440, 956))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('shot-viewer') + '?shot=shot-000258.json')
        pg.wait_for_selector('#headCard:not([hidden])')
        pg.wait_for_timeout(2000)
        pg.click('#ntEdit')
        pg.wait_for_selector('#fDoseIn')
        val = lambda i: pg.locator(i).input_value()
        weight = SHOT['shot']['final_weight_g']
        check(abs(float(val('#fDoseOut') or 0) - weight) < 0.06, f'{dev}: the yield is the measured weight ({val("#fDoseOut")!r} vs {weight})')
        check(val('#fDoseIn') == '19' and val('#fGrind') == '21' and val('#fRpm') == '1400', f'{dev}: dose, grind and RPM come from the earlier shot ({val("#fDoseIn")}, {val("#fGrind")}, {val("#fRpm")})')
        check(pg.locator('#ntForm [data-prefilled]').count() >= 4, f'{dev}: the filled-in fields are outlined ({pg.locator("#ntForm [data-prefilled]").count()})')
        check('#257' in pg.locator('.nt-pre-note').inner_text() and 'measured weight' in pg.locator('.nt-pre-note').inner_text(), f'{dev}: the line says where the values came from')
        check(pg.locator('#dlgStars [aria-pressed="true"]').count() == 0 and val('#fNotes') == '' and val('#fBalance') == '', f'{dev}: rating, balance and tasting notes are not carried over')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'suggest-{dev}.png'))
        pg.click('[data-close]')
        # the earlier shot keeps its own values (its note is full)
        pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
        pg.wait_for_selector('#headCard:not([hidden])')
        pg.wait_for_timeout(2000)
        pg.click('#ntEdit')
        pg.wait_for_selector('#fDoseIn')
        check(val('#fDoseIn') == '19' and val('#fDoseOut') == '37.2' and pg.locator('.nt-pre-note').count() == 0, f'{dev}: a shot with its own values keeps them and shows no line')
        check(not errors, f'{dev}: page errors {errors[:2]}')
        ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the editor starts with the measured yield and the last same-profile setup')
sys.exit(1 if failures else 0)
