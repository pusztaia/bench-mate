"""Developer script (not a test: run_all.py skips it): the AI explanation's follow-up questions in a real browser, on an iPhone
16 Pro Max (portrait, landscape), an iPad 10th gen and a laptop, both themes. The kept explanation and the follow-up answers
are given by the script (no AI is asked, nothing leaves the computer), against a temporary copy of the app (capture_pages.Rig).
Pictures go to OUT_DIR when given.

    python tests/check_explain_followup.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
SHOT = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))
EXPL = {'headline': 'A fast shot.', 'what_happened': 'The pressure peaked at 9 bar.', 'try_next': ['Grind finer'], 'confidence': 'medium', 'profile_changes': []}


def record(followups):
    return {'shot_id': 257, 'shot_ts': SHOT['shot'].get('timestamp_iso_utc', ''), 'context_key': 'x', 'model': 'Gemini',
            'created_at': '2026-11-10T08:00:00Z', 'explanation': EXPL, 'followups': followups}


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('iphone', (440, 956)), ('iphone-land', (956, 440)), ('ipad', (820, 1180)), ('laptop', (1280, 900))):
            tag = f'{dev} {theme}'
            mob = size[0] < 1000
            ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=mob, has_touch=mob)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors, kept, asked = [], {'f': []}, []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.route('**/api/explain/status', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'enabled': True, 'model': 'Gemini'})))
            pg.route('**/api/shots/explain/257*', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(record(kept['f']))))

            def answer(r):
                q = json.loads(r.request.post_data)['question']
                asked.append(q)
                if q == 'fail please':
                    return r.fulfill(status=502, content_type='application/json', body=json.dumps({'error': 'The AI is busy right now.'}))
                kept['f'] = kept['f'] + [{'question': q, 'answer': f'Answer to {q} <b>not bold</b>', 'model': 'gemini-test', 'created_at': 'x'}]
                r.fulfill(status=200, content_type='application/json', body=json.dumps(record(kept['f'])))
            pg.route('**/api/shots/explain/followup', answer)
            pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
            pg.wait_for_selector('#headCard:not([hidden])')
            pg.get_by_role('tab', name='Diagnosis').or_(pg.get_by_text('Diagnosis', exact=True)).first.click()
            pg.wait_for_selector('.dx-fu', timeout=15000)
            btns = pg.locator('[data-dx="followup"]')
            check(btns.count() == 4 and btns.first.inner_text() == 'Why?', f'{tag}: four buttons')
            if mob:
                small = [b_.inner_text() for b_ in btns.all() if b_.bounding_box()['height'] < 44]
                check(not small and pg.locator('#dxFuInput').bounding_box()['height'] >= 44, f'{tag}: 44 px targets {small}')
            tap = (lambda loc: loc.tap()) if mob else (lambda loc: loc.click())
            tap(btns.first)
            pg.wait_for_selector('.dx-fu-pair')
            check(asked == ['Why?'], f'{tag}: the button sent its question {asked}')
            pair = pg.locator('.dx-fu-pair').first.inner_text()
            check('Why?' in pair and '<b>not bold</b>' in pair and 'gemini-test' in pair, f'{tag}: the pair shows, as text {pair!r}')
            # an own question that fails: the error shows and the typed text stays
            pg.locator('#dxFuInput').fill('fail please')
            tap(pg.locator('[data-dx="followup-own"]'))
            pg.wait_for_selector('.dx-fu .dx-ai-error')
            check(pg.locator('#dxFuInput').input_value() == 'fail please', f'{tag}: typed text kept after an error')
            # an own question with Enter: answered, the field emptied
            pg.locator('#dxFuInput').fill('Is 93 °C right?')
            pg.locator('#dxFuInput').press('Enter')
            pg.wait_for_function("document.querySelectorAll('.dx-fu-pair').length === 2")
            check(pg.locator('#dxFuInput').input_value() == '', f'{tag}: field emptied after an answer')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.locator('.dx-ai').screenshot(path=str(OUT / f'followup-{dev}-{theme}.png'))
            # up to 8: then the limit line, no buttons, no field
            for i in range(6):
                tap(pg.locator('[data-dx="followup"]').nth(1))
                pg.wait_for_function(f"document.querySelectorAll('.dx-fu-pair').length === {3 + i}")
            check(pg.locator('.dx-fu-limit').inner_text() == '8 questions asked: Ask again starts a fresh explanation.', f'{tag}: limit line')
            check(pg.locator('[data-dx="followup"]').count() == 0 and pg.locator('#dxFuInput').count() == 0, f'{tag}: no controls after 8')
            # the ⓘ says what a follow-up sends
            tap(pg.locator('.dx-ai-info'))
            check('A follow-up question sends the same summary, the explanation and the questions and answers so far.' in pg.locator('#dxAiSends').inner_text(), f'{tag}: the ⓘ sentence')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
            check(not errors, f'{tag}: page errors {errors[:2]}')
            if OUT:
                pg.locator('.dx-ai').screenshot(path=str(OUT / f'followup-full-{dev}-{theme}.png'))
            ctx.close()
    # switching to another shot: the first shot's question error and typed text do not follow (laptop: back to the list, then the other row)
    later = json.loads(json.dumps(SHOT))
    later['shot']['id'] = 258
    later['shot']['timestamp_iso_utc'] = '2099-01-01T08:00:00Z'
    (rig.copy / 'data' / 'shots' / 'shot-000258.json').write_text(json.dumps(later), encoding='utf-8')
    ctx = b.new_context(viewport={'width': 1280, 'height': 900}, device_scale_factor=1)
    ctx.add_init_script(c.theme_script('light'))
    pg = ctx.new_page()
    pg.route('**/api/explain/status', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'enabled': True, 'model': 'Gemini'})))
    pg.route('**/api/shots/explain/followup', lambda r: r.fulfill(status=502, content_type='application/json', body=json.dumps({'error': 'The AI is busy right now.'})))
    pg.route('**/api/shots/explain/{257,258}*', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({**record([]), 'shot_id': int(r.request.url.split('/explain/')[1][:3])})))
    pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
    pg.wait_for_selector('#headCard:not([hidden])')
    pg.get_by_role('tab', name='Diagnosis').or_(pg.get_by_text('Diagnosis', exact=True)).first.click()
    pg.wait_for_selector('.dx-fu', timeout=15000)
    pg.locator('#dxFuInput').fill('typed on 257')
    pg.locator('[data-dx="followup-own"]').click()
    pg.wait_for_selector('.dx-fu .dx-ai-error')
    pg.locator('.st-back').click()   # ‹ List, then the other shot's row
    pg.locator('.st-row[data-key*="258"]').click()
    pg.wait_for_function("document.querySelector('#headCard')?.textContent.includes('258')", timeout=15000)
    pg.wait_for_selector('.dx-fu', timeout=15000)
    try:  # the panel of #258 is drawn after its data loads: wait until the field is empty and no error shows (or time out: the old state followed)
        pg.wait_for_function("document.querySelector('#dxFuInput')?.value === '' && !document.querySelector('.dx-ai .dx-ai-error')", timeout=8000)
    except Exception:
        check(False, f'shot switch: the typed text or the error stayed ({pg.locator("#dxFuInput").input_value()!r}, {pg.locator(".dx-ai .dx-ai-error").count()} error)')
    ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the AI explanation takes follow-up questions (buttons, own question, limit of 8)')
sys.exit(1 if failures else 0)
