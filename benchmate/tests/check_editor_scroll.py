"""Developer script (not a test: run_all.py skips it): the profile editor dialog (Profiles -> Edit on a saved profile) has ONE scroll bar, the body's, on a laptop, an iPad
and an iPhone (upright and sideways), with a long profile (14 phases), against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and
data/ are never touched). Pictures go to OUT_DIR when given.

    python tests/check_editor_scroll.py [OUT_DIR]        # exit code 1 on a failure"""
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


def phase(i):
    return {'name': f'Phase {i}', 'phase': 'brew', 'valve': 1, 'duration': 10, 'temperature': 90, 'transition': {'type': 'instant', 'duration': 0, 'adaptive': True},
            'pump': {'target': 'flow', 'pressure': 0, 'flow': 2}}


with c.Rig() as rig, sync_playwright() as p:
    prof = {'label': 'Long profile', 'type': 'pro', 'temperature': 90, 'description': 'many phases', 'phases': [phase(i) for i in range(14)]}
    body = json.dumps({'filename': 'long.json', 'profile': prof}).encode()
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/profiles/generated', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    time.sleep(0.2)
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 760)), ('ipad', (820, 1180)), ('upright', (440, 956)), ('sideways', (956, 440))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('generator'))
        pg.wait_for_selector('.savedEdit', state='attached')
        if pg.locator('a[data-anchor="profiles"]').count():   # 1.5: on a wide screen the saved profiles are in a drawer
            pg.locator('a[data-anchor="profiles"]').click(); pg.wait_for_timeout(400)
        pg.locator('.savedEdit').first.click()
        pg.wait_for_selector('dialog.editor[open]')
        pg.wait_for_timeout(400)
        m = pg.evaluate("""() => { const d = document.getElementById('profileEditor'), b = d.querySelector('.editorBody'), f = d.querySelector('.editorFoot');
          const r = d.getBoundingClientRect(), fr = f.getBoundingClientRect();
          return { dlgScrolls: d.scrollHeight > d.clientHeight + 1, bodyScrolls: b.scrollHeight > b.clientHeight + 1, dlgBottom: r.bottom, vh: innerHeight, footBottom: fr.bottom,
                   footVisible: fr.bottom <= r.bottom + 1 && fr.top >= r.top }; }""")
        check(not m['dlgScrolls'], f'{dev}: the dialog itself scrolls {m}')
        t = pg.evaluate("() => { const t = document.querySelector('.editTable'); return { client: t.clientWidth, scroll: t.scrollWidth }; }")
        check(t['scroll'] <= t['client'] + 1, f'{dev}: the phases need a sideways scroll bar {t}')   # owner, 2026-12-01: no slider
        check(m['bodyScrolls'], f'{dev}: the body should be the scroller (a 14-phase profile) {m}')
        check(m['footVisible'] and m['dlgBottom'] <= m['vh'] + 1, f'{dev}: Cancel / Save not inside the screen {m}')
        check(not errors, f'{dev}: page errors {errors}')
        if OUT:
            pg.screenshot(path=str(OUT / f'editor-{dev}.png'))
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'editor scroll ok')
sys.exit(1 if failures else 0)
