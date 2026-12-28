"""Developer script (not a test: run_all.py skips it): the generator's follow-up questions about an AI suggestion in a real browser, at
the eight target sizes, both themes. The status, the kept suggestion and the answers are given by the script (no AI is asked, nothing leaves
the computer), against a temporary copy of the app (capture_pages.Rig). Pictures go to OUT_DIR when given.

    python tests/check_generator_followup.py [OUT_DIR]        # exit code 1 on a failure"""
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
SIZES = [(375, 812), (393, 852), (440, 956), (820, 1180)]
SIZES += [(h, w) for w, h in SIZES]
ANSWER = {'headline': 'A longer bloom.', 'reasoning': 'The fruit likes it.', 'archetype': 'Lever Style', 'ratio': 2.1, 'dose_g': 18, 'dose_note': '',
          'cup_flavour': {}, 'bean_flavour_adjust': {}, 'grind_advice': '', 'grinder': {}, 'based_on_shots': [], 'confidence': 'medium', 'caveat': '', 'dropped': []}


def record(followups, ratio=2.1):
    return {'bean_id': 'x', 'basis': 'bean', 'shot_ids': [], 'context_key': 'x', 'current': {}, 'model': 'gemini-test',
            'created_at': '2026-11-10T08:00:00Z', 'answer': {**ANSWER, 'ratio': ratio}, 'followups': followups}


with c.Rig() as rig, sync_playwright() as p:
    req = urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': {'name': 'Huila Washed', 'bags': [{'weight_g': 250, 'status': 'open'}]}}).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    bean = json.loads(urllib.request.urlopen(req, timeout=10).read())
    bean_id = bean.get('id') or bean.get('bean', {}).get('id')
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for size in SIZES:
            tag = f'{size[0]}x{size[1]} {theme}'
            ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, is_mobile=True, has_touch=True)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors, kept = [], {'f': [], 'ratio': 2.1}
            pg.on('pageerror', lambda e: errors.append(str(e)))
            js = lambda r, body, status=200: r.fulfill(status=status, content_type='application/json', body=json.dumps(body))
            pg.route('**/api/explain/status', lambda r: js(r, {'enabled': True, 'model': 'Gemini'}))
            pg.route('**/api/profile-suggest/*', lambda r: js(r, record(kept['f'], kept['ratio'])))

            def answer(r):
                q = json.loads(r.request.post_data)['question']
                if q == 'fail please':
                    return js(r, {'error': 'The AI is busy right now.'}, 502)
                if q == 'shorter':
                    kept['ratio'] = 1.8
                kept['f'] = kept['f'] + [{'question': q, 'answer': f'Answer to {q} <b>not bold</b> ' + 'a-very-long-word' * 8, 'changed': q == 'shorter', 'model': 'gemini-test', 'created_at': 'x'}]
                js(r, record(kept['f'], kept['ratio']))
            pg.route('**/api/profile-suggest/followup', answer)
            pg.goto(rig.url('generator') + f'?bean={bean_id}')
            pg.wait_for_selector('#aiAnswer summary', timeout=8000)
            pg.locator('#aiAnswer summary').click()
            field = pg.locator('#aiQuestion')
            field.fill('Why a lever?')
            pg.locator('[data-ai="followup"]').click()
            pg.wait_for_selector('.aiPair')
            check('<b>not bold</b>' in pg.locator('.aiPair').inner_text(), f'{tag}: the answer is not shown as text')
            check(pg.locator('#aiQuestion').input_value() == '', f'{tag}: the field was not emptied')
            field.fill('shorter')
            field.press('Enter')
            pg.wait_for_function("document.querySelectorAll('.aiPair').length === 2")
            check('1:1.80' in pg.locator('.aiChanges').inner_text(), f'{tag}: the new suggestion is not in the table')
            check(pg.locator('#ratio').input_value() != '1:1.80', f'{tag}: applied without Apply')
            pg.locator('[data-ai="apply"]').click()
            check(pg.locator('#ratio').input_value() == '1:1.80', f'{tag}: Apply did not load the new ratio')
            pg.locator('[data-ai="undo"]').click()
            field.fill('fail please')
            field.press('Enter')
            pg.wait_for_selector('#aiAnswer [role="alert"]')
            check(pg.locator('#aiQuestion').input_value() == 'fail please', f'{tag}: the question was lost on a failure')
            pg.locator('[data-ai="followup"]').scroll_into_view_if_needed()
            m = pg.evaluate("""() => { const f = document.getElementById('aiQuestion').getBoundingClientRect(), btn = document.querySelector('[data-ai="followup"]').getBoundingClientRect();
              return { in: f.left >= 0 && btn.right <= innerWidth, field: Math.round(f.width), h: Math.round(Math.min(f.height, btn.height)), sideways: document.documentElement.scrollWidth > innerWidth }; }""")
            check(m['in'] and m['field'] >= 150 and m['h'] >= 44 and not m['sideways'], f'{tag}: layout {m}')
            if OUT:
                pg.screenshot(path=str(OUT / f'followup-{theme}-{size[0]}x{size[1]}.png'))
            check(not errors, f'{tag}: page errors {errors}')
            ctx.close()

    # another coffee chosen while the AI is being asked: nothing of the first coffee goes with, or shows under, the second
    req = urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': {'name': 'Kenya AA', 'bags': [{'weight_g': 250, 'status': 'open'}]}}).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    other = json.loads(urllib.request.urlopen(req, timeout=10).read())
    other_id = other.get('id') or other.get('bean', {}).get('id')
    for act in ('followup', 'ask'):
        for held_at in ('**/api/equipment', '**/api/profile-suggest' + ('/followup' if act == 'followup' else '')):
            tag = f'{act}, switched while waiting on {held_at}'
            ctx = b.new_context()
            pg = ctx.new_page()
            held, sent = [], []
            pg.route('**/api/explain/status', lambda r: js(r, {'enabled': True, 'model': 'Gemini'}))
            pg.route('**/api/profile-suggest/*', lambda r: js(r, record([], 2.1 if r.request.url.endswith(bean_id) else 2.5)))
            pg.on('request', lambda r: sent.append(r.url) if r.method == 'POST' and '/api/profile-suggest' in r.url else None)
            pg.goto(rig.url('generator') + f'?bean={bean_id}')
            pg.wait_for_selector('#aiAnswer summary', timeout=8000)
            pg.locator('#aiAnswer summary').click()

            def hold(r):
                if held:
                    return r.fallback()
                held.append(r)
            pg.route(held_at, hold)
            if act == 'followup':
                pg.locator('#aiQuestion').fill('Why?')
            pg.locator(f'[data-ai="{act}"]').click()
            for _ in range(100):
                if held:
                    break
                pg.wait_for_timeout(50)
            pg.select_option('#genBean', other_id)
            pg.wait_for_function("document.querySelector('.aiChanges')?.textContent.includes('1:2.50')")
            if held_at.endswith('equipment'):
                held[0].fallback()
            elif act == 'followup':
                js(held[0], {'error': 'busy'}, 502)
            else:
                js(held[0], record([]))
            pg.wait_for_timeout(1500)
            if held_at.endswith('equipment'):
                check(not sent, f'{tag}: sent {sent}')
            check(pg.locator('#aiAnswer [role="alert"]').count() == 0 and not pg.locator('#aiMeta').inner_text(), f'{tag}: the first coffee error shows under the second')
            check('1:2.50' in pg.locator('.aiChanges').text_content(), f'{tag}: the first coffee suggestion shows under the second')
            ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'generator follow-up ok')
sys.exit(1 if failures else 0)
