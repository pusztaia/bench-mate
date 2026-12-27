"""Developer script (not a test: run_all.py skips it): the faults a review of the whole interface found on 2026-12-27, so they do not come back: a failed save is seen, on a
phone too; nothing is cut or wrapped on the phones. Against a temporary copy of the app with the sample data (see capture_pages.py; the real machine, the Pi and data/ are never touched).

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


def layout(rig, ctx, size):
    """The Edit shot buttons stand whole inside the dialog; sideways the Viewer's list begins high enough to be used; short rows of buttons stay one row."""
    pg = ctx.new_page()
    pg.goto(rig.url('shot-viewer') + '?shot=257')
    pg.wait_for_timeout(1500)
    if size.endswith('landscape'):
        first = pg.evaluate("document.querySelector('.st-shot').getBoundingClientRect().top / innerHeight")
        check(first < .75, f'{size}: the first shot of the list begins at {first:.2f} of the screen')
    shot(pg, f'{size}-viewer')
    tops = pg.evaluate("['tbView','tbCompact','tbComfort'].map(i => document.getElementById(i).getBoundingClientRect()).map(r => r.top + r.height / 2)")
    check(max(tops) - min(tops) < 3, f'{size}: the phase table\'s - and + are not beside its view: {tops}')
    pg.click('#ntEdit')
    pg.wait_for_selector('#dialog[open]')
    gap = pg.evaluate("document.querySelector('#dialog').getBoundingClientRect().bottom - document.querySelector('[data-save=local]').getBoundingClientRect().bottom")
    check(gap >= 8, f'{size}: Save is {gap:.0f} px from the edge of its dialog')
    shot(pg, f'{size}-edit-shot')
    pg.goto(rig.url('shot-analysis'))
    pg.wait_for_selector('#phaseFigure button', state='attached')
    pg.wait_for_timeout(800)
    rows = pg.evaluate("new Set([...document.querySelectorAll('#phaseFigure button')].map(b => Math.round(b.getBoundingClientRect().top))).size")
    check(rows == 1, f'{size}: the phase figures take {rows} rows')
    pg.close()


def running_shot(rig, ctx, size):
    """While a shot runs: the target stands beside its number, inside its lane; Stop is not in Start's green."""
    if size == 'ipad-portrait':
        return
    pg = ctx.new_page()
    pg.goto(rig.url('index'))
    pg.wait_for_timeout(1200)
    pg.evaluate("document.getElementById('shotBtn').classList.add('ready')")   # as it is when a shot is started from a warm machine
    try:
        for i in range(6):
            rig.machine.state.update({'pr': 6, 'fl': 2.2, 'cw': i * 1.6, 'pt': 9, 'process': {'a': 1, 's': 'brew', 'l': 'Extraction', 'e': 500 * (i + 1), 'tt': 'volumetric', 'pp': i * 1.6, 'pt': 40}})
            pg.wait_for_timeout(500)
        seen = pg.evaluate("""() => { const box = e => e.getBoundingClientRect(), out = [];
          for (const n of document.querySelectorAll('.lane-note')) { const r = box(n), lane = box(n.closest('.lane'));
            if (r.bottom > lane.bottom + 1 || r.top < lane.top - 1) out.push('outside its lane: ' + n.textContent);
            for (const c of document.querySelectorAll('.lane-chip')) { const q = box(c); if (r.left < q.right - 1 && q.left < r.right - 1 && r.top < q.bottom - 1 && q.top < r.bottom - 1) out.push(n.textContent + ' over ' + c.textContent); } }
          return { out, notes: document.querySelectorAll('.lane-note').length, stop: document.getElementById('shotBtn').className }; }""")
        check(seen['notes'] == 2 and not seen['out'], f'{size}: the targets: {seen}')
        check('stop' in seen['stop'] and 'ready' not in seen['stop'], f'{size}: Stop looks like Start: {seen["stop"]}')
        shot(pg, f'{size}-running')
    finally:
        rig.machine.state.pop('process', None)
    pg.close()


PARTS = [failed_saves, layout, running_shot]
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
