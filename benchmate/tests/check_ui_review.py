"""Developer script (not a test: run_all.py skips it): the faults a review of the whole interface found on 2026-12-27, so they do not come back: a failed save is seen, on a
phone too. Against a temporary copy of the app with the sample data (see capture_pages.py; the real machine, the Pi and data/ are never touched).

    python tests/check_ui_review.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
SIZES = {name: size[:2] for name, size in c.DEVICES.items()}


def check(cond, what):
    if not cond:
        failures.append(what)
        print('FAIL', what, flush=True)


def shot(pg, name):
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(OUT / f'{name}.png'))


def failed_saves(rig, ctx, size):
    """With the server gone, the message is on the screen: over the page, or inside the open dialog."""
    def seen(pg, what):
        pg.wait_for_timeout(500)
        box = pg.evaluate("""() => { const e = document.querySelector('.gm-toast') || document.querySelector('#logNote.error, #status'); if (!e) return null; const r = e.getBoundingClientRect(), d = document.querySelector('dialog[open]');
          const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
          return { text: e.textContent, inside: r.top >= 0 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, top: at === e, dialog: !d || d.contains(e) }; }""")
        check(box and box['inside'] and box['top'] and box['dialog'] and box['text'].strip(), f'{size}: {what}: the failed save is not seen: {box}')
        shot(pg, f'{size}-failed-{what}')
    for what, page, before, tap in (
            ('bean', 'beans', c.open_bean, '.rate-dot >> nth=6'),
            ('favourite', 'shot-viewer', None, '#ntFav'),
            ('edit-shot', 'shot-viewer', lambda pg: (pg.click('#ntEdit'), pg.wait_for_selector('#dialog[open]')), '[data-save=local]'),
            ('milk', 'milk', None, '.drink-tile >> nth=0')):
        pg = ctx.new_page()
        pg.goto(rig.url(page) + ('?shot=257' if page == 'shot-viewer' else ''))
        pg.wait_for_timeout(1500)
        if before:
            before(pg)
        pg.route('**/api/**', lambda r: r.abort())
        pg.locator(tap).scroll_into_view_if_needed()
        pg.locator(tap).click()   # where the page's own message line is on the screen it says it alone
        seen(pg, what)
        pg.close()


PARTS = [failed_saves]
with c.Rig() as rig, sync_playwright() as p:
    base = f'http://127.0.0.1:{rig.port}'
    urllib.request.urlopen(urllib.request.Request(base + '/api/settings', method='POST', data=json.dumps({'gaggimate_host': rig.machine.host}).encode(), headers={'Content-Type': 'application/json'}), timeout=10).read()
    sample_data.seed(rig.copy / 'data', rig.port)
    b = p.chromium.launch()
    for name in ('mini-portrait', 'mini-landscape', 'ipad-portrait'):
        w, h = SIZES[name]
        ctx = b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=True, has_touch=True)
        ctx.set_default_timeout(8000)
        ctx.add_init_script(c.theme_script('light'))
        for part in PARTS:
            part(rig, ctx, name)
        ctx.close()
    b.close()
print('check_ui_review:', f'{len(failures)} failures' if failures else 'OK')
sys.exit(1 if failures else 0)
