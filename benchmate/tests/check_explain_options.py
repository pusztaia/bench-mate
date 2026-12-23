"""Developer script (not a test: run_all.py skips it): the Diagnosis tab's AI explanation shows the advice by goal (A) If you want more body ... B) If you want more flavour ...)
in a real browser, on a laptop and an iPhone, both themes. The AI status and the kept answer are answered by the script (no AI is asked, nothing leaves the computer), against a
temporary copy of the app (see capture_pages.py). An answer written before the options (a plain try_next list) still shows as before. Pictures go to OUT_DIR when given.

    python tests/check_explain_options.py [OUT_DIR]        # exit code 1 on a failure"""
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
BASE = {'headline': 'A fast, slightly thin shot.', 'what_happened': 'The pressure peaked at 9 bar.', 'taste_link': 'The quick main phase fits the sour note.',
        'profile_changes': [], 'confidence': 'medium', 'caveat': ''}
WITH_OPTIONS = {**BASE, 'options': [{'goal': 'more body', 'advice': 'Raise the dose by 1 g and grind one step finer.'},
                                    {'goal': 'more flavour (blueberry, jasmine)', 'advice': 'Grind one step coarser and lower the temperature to 92 °C.'},
                                    {'goal': 'less bitterness', 'advice': 'Stop the shot 3 g earlier.'}], 'try_next': []}
OLD = {**BASE, 'try_next': ['Grind 1 step finer', 'Keep 93 °C']}


def record(explanation):
    return {'shot_id': 257, 'shot_ts': SHOT['shot'].get('timestamp_iso_utc', ''), 'context_key': 'x', 'model': 'Gemini', 'created_at': '2026-11-10T08:00:00Z', 'explanation': explanation}


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, size in (('laptop', (1280, 900)), ('upright', (440, 956))):
            for name, answer in (('options', WITH_OPTIONS), ('old', OLD)):
                tag = f'{dev} {theme} {name}'
                ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
                ctx.add_init_script(c.theme_script(theme))
                pg = ctx.new_page()
                log = c.watch(pg)
                errors = []
                pg.on('pageerror', lambda e: errors.append(str(e)))
                pg.route('**/api/explain/status', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'enabled': True, 'model': 'Gemini'})))
                body = json.dumps(record(answer))
                pg.route('**/api/shots/explain/257*', lambda r: r.fulfill(status=200, content_type='application/json', body=body))
                pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
                pg.wait_for_selector('#headCard:not([hidden])')
                pg.get_by_role('tab', name='Diagnosis').or_(pg.get_by_text('Diagnosis', exact=True)).first.click()
                c.wait_logged(pg, '.dx-ai-headline', log)
                box = pg.locator('.dx-ai')
                text = box.inner_text()
                if name == 'options':
                    items = pg.locator('.dx-ai-opts li')
                    check(items.count() == 3, f'{tag}: three options ({items.count()})')
                    check('If you want more body:' in text and 'If you want more flavour (blueberry, jasmine):' in text, f'{tag}: each option starts with its goal')
                    check('Try next' not in text and 'What to try, by what you want' in text, f'{tag}: the heading')
                    marker = pg.evaluate("getComputedStyle(document.querySelector('.dx-ai-opts li'), '::marker').content")
                    check('upper-alpha' in marker and '")' in marker, f'{tag}: the marker is A) B) C) ({marker!r})')
                else:
                    check(pg.locator('.dx-ai-opts').count() == 0 and 'Try next' in text and 'Grind 1 step finer' in text, f'{tag}: an older answer shows its plain list')
                check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: horizontal overflow')
                check(not errors, f'{tag}: page errors {errors[:2]}')
                if OUT:
                    OUT.mkdir(parents=True, exist_ok=True)
                    box.screenshot(path=str(OUT / f'explain-{name}-{dev}-{theme}.png'))
                ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the AI explanation shows the advice by goal (and an older answer as before)')
sys.exit(1 if failures else 0)
