"""Developer script (not a test: run_all.py skips it): Profiles -> the generator with a coffee has a *Show the prompt* button beside *Suggest with AI*; it opens a dialog
with the instruction and the coffee's summary, a Copy button and Close, sends nothing to the AI (no POST to /api/profile-suggest), and fits a laptop, an iPad and an
iPhone (upright), against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_generator_prompt.py [OUT_DIR]        # exit code 1 on a failure"""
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

with c.Rig() as rig, sync_playwright() as p:
    req = urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=json.dumps({'bean': {'name': 'Huila Washed', 'roaster': 'Test Roaster', 'origin': 'Colombia', 'process': 'washed',
                                 'bags': [{'weight_g': 250, 'status': 'open'}]}}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    bean = json.loads(urllib.request.urlopen(req, timeout=10).read())
    bean_id = bean.get('id') or bean.get('bean', {}).get('id')
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 900)), ('ipad', (820, 1180)), ('upright', (440, 956))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        ctx.grant_permissions(['clipboard-read', 'clipboard-write']) if dev == 'laptop' else None
        pg = ctx.new_page()
        errors, posts = [], []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('request', lambda r: posts.append(r.url) if r.method == 'POST' and '/api/profile-suggest' in r.url else None)
        pg.goto(rig.url('generator') + f'?bean={bean_id}')
        pg.wait_for_selector('#aiPrompt:not([hidden])', timeout=8000)
        if dev != 'laptop' and pg.locator('#sec-ratio .gm-fold-btn, .gm-fold-btn').count():
            pass   # the button sits in a card that may be folded on a narrow screen: scroll to it
        pg.locator('#aiPrompt').scroll_into_view_if_needed()
        pg.locator('#aiPrompt').click()
        pg.wait_for_selector('dialog#aiPromptDialog[open]')
        pg.wait_for_timeout(300)
        text = pg.locator('#aiPromptText').input_value()
        check(text.startswith('You are an expert espresso barista') and 'Answer with JSON only' in text, f'{dev}: the instruction is not in the prompt')
        data = text.split('Input (JSON):\n', 1)[1] if 'Input (JSON):\n' in text else ''
        try:
            ctx_json = json.loads(data)
            check(ctx_json.get('coffee', {}).get('name') == 'Huila Washed' and 'current' in ctx_json, f'{dev}: the summary does not hold the coffee {list(ctx_json)}')
        except ValueError:
            failures.append(f'{dev}: the summary is not JSON')
        check(not posts, f'{dev}: showing the prompt called the AI route {posts}')
        m = pg.evaluate("""() => { const d = document.getElementById('aiPromptDialog'), r = d.getBoundingClientRect(), f = d.querySelector('.editorFoot').getBoundingClientRect();
          return { inside: r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight + 1, footIn: f.bottom <= innerHeight + 1, sideways: document.documentElement.scrollWidth > innerWidth }; }""")
        check(m['inside'] and m['footIn'] and not m['sideways'], f'{dev}: the dialog does not fit the screen {m}')
        pg.locator('#aiPromptCopy').click()
        pg.wait_for_timeout(300)
        check(pg.locator('#aiPromptStatus').inner_text() != '', f'{dev}: Copy says nothing')
        if dev == 'laptop':
            got = pg.evaluate('navigator.clipboard.readText()')
            check(got.replace('\r\n', '\n') == text,   # Windows' clipboard turns line breaks into CR LF
                   f"laptop: the clipboard does not hold the prompt (status {pg.locator('#aiPromptStatus').inner_text()!r}, {len(got)} of {len(text)} characters)")
        if OUT:
            pg.screenshot(path=str(OUT / f'generator-prompt-{dev}.png'))
        pg.locator('#aiPromptClose').click()
        check(not pg.evaluate("document.getElementById('aiPromptDialog').open"), f'{dev}: Close did not close it')
        check(not errors, f'{dev}: page errors {errors}')
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'generator prompt ok')
sys.exit(1 if failures else 0)
