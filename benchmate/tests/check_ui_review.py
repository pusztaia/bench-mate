"""Developer script (not a test: run_all.py skips it): the faults a review of the whole interface found on 2026-12-27, so they do not come back: a failed save is seen, on a
phone too; nothing is cut or wrapped on the phones; the wheel's names
read on their wedges, a fold and a choice show an arrow, a thumb hits every button of a rating; the Shots
pages share one switch, a link to a tab opens the page at its top, an offline Dashboard says all of it. Against a temporary copy of the app with the sample data (see capture_pages.py; the real machine, the Pi and data/ are never touched).

    python tests/check_ui_review.py [OUT_DIR [PART]]   # PART: failed_saves, layout, ... ; pictures to OUT_DIR when given; exit code 1 on a failure"""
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
        rig.machine.state['process'] = None   # as the firmware does: the server merges, a left-out key would keep the shot running
    pg.close()


def controls(rig, ctx, size):
    """What opens shows it: a chevron on every fold of an open coffee and on every choice; the ratings are thumb targets; the wheel's names read."""
    pg = ctx.new_page()
    pg.goto(rig.url('beans'))
    pg.wait_for_timeout(1200)
    c.open_bean(pg)
    pg.wait_for_timeout(500)
    bare = pg.evaluate("""[...document.querySelectorAll('main summary')].filter(e => e.offsetHeight && getComputedStyle(e, '::before').content === 'none').map(e => e.textContent.trim())""")
    check(not bare, f'{size}: fold lines without an arrow: {bare}')
    small = pg.evaluate("[...document.querySelectorAll('.rate-dot')].map(e => e.getBoundingClientRect()).filter(r => r.width < 43.5 || r.height < 43.5).length")
    check(small == 0, f'{size}: {small} of the ten rating buttons are too small for a thumb')
    pg.goto(rig.url('shot-viewer') + '?shot=257')
    pg.wait_for_timeout(1500)
    pg.click('#ntEdit')
    pg.wait_for_selector('#dialog[open]')
    plain = pg.evaluate("[...document.querySelectorAll('.cp-open')].filter(e => e.offsetHeight && !e.matches('.drink-open') && getComputedStyle(e).backgroundImage === 'none').map(e => e.id || e.textContent.trim())")
    check(not plain, f'{size}: choices without an arrow: {plain}')
    stars = pg.evaluate("[...document.querySelectorAll('#dlgStars .star')].map(e => e.getBoundingClientRect()).filter(r => r.width < 43.5 || r.height < 43.5).length")
    check(stars == 0, f'{size}: {stars} stars too small for a thumb')
    pg.goto(rig.url('knowledge'))
    pg.wait_for_timeout(1000)
    worst = pg.evaluate("""() => { const P = s => (s.match(/[\\d.]+/g) || []).slice(0, 3).map(Number), L = c => { const v = c.map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
      return [...document.querySelectorAll('.fw-label[data-for]')].map(t => { const w = document.querySelector(`path[data-id="${CSS.escape(t.dataset.for)}"]`), a = L(P(getComputedStyle(t).fill)), b = L(P(getComputedStyle(w).fill));
        return [(Math.max(a, b) + .05) / (Math.min(a, b) + .05), t.textContent]; }).sort((x, y) => x[0] - y[0])[0]; }""")
    check(worst and worst[0] >= 4, f'{size}: a name on the wheel reads at {worst}')
    pg.close()


def navigation(rig, ctx, size):
    """The Shots switch stands at the same place on its four pages; a link to a tab does not scroll the page; the offline sentence is whole."""
    pg = ctx.new_page()
    places = {}
    for page in ('shot-viewer', 'shot-analysis', 'shot-insights', 'shot-usage'):
        pg.goto(rig.url(page))
        pg.wait_for_timeout(1200)
        places[page] = pg.evaluate("""() => { const e = [...document.querySelectorAll('.gm-page-head .gm-subnav, .st-pages > summary')].find(e => e.offsetHeight), r = e.getBoundingClientRect(); return [e.tagName, Math.round(r.left), Math.round(r.top)]; }""")
        shot(pg, f'{size}-{page}')
    check(len({tuple(v) for v in places.values()}) == 1, f'{size}: the Shots switch moves: {places}')
    for link in ('diagnose.html#update', 'diagnose.html#cleaning', 'generator.html#new'):
        pg.goto('about:blank')
        pg.goto(rig.url('index').rsplit('/', 1)[0] + '/' + link)
        pg.wait_for_timeout(1200)
        check(pg.evaluate('scrollY') == 0, f'{size}: {link} opens {pg.evaluate("scrollY")} px down the page')
    pg.route('**/api/live/**', lambda r: r.fulfill(status=200, content_type='text/event-stream', body='data: {"error": "not reachable", "error_kind": "offline"}\\n\\n'))
    pg.goto(rig.url('index'))
    pg.wait_for_timeout(1500)
    cut = pg.evaluate("(() => { const e = document.getElementById('stateDetail'); return e.offsetHeight ? e.scrollWidth - e.clientWidth : -1; })()")
    check(cut == 0, f'{size}: the offline sentence is cut by {cut} px (-1: not shown)')
    shot(pg, f'{size}-offline')
    pg.close()


def reload_top(rig, ctx, size):
    """A reload of the Dashboard starts at the top, in every window: the header bar must not lie over the cards."""
    pg = ctx.new_page()
    for w, h in (SIZES[size], (2560, 1300), (1180, 820)):
        pg.set_viewport_size({'width': w, 'height': h})
        pg.goto(rig.url('index'))
        pg.wait_for_timeout(900)
        for y in (0, 150):
            pg.evaluate(f'scrollTo(0, {y})')
            pg.wait_for_timeout(150)
            pg.reload()
            pg.wait_for_timeout(1000)
            check(pg.evaluate('scrollY') == 0, f'{size}: {w}x{h}: a reload at {y} px stands {pg.evaluate("scrollY")} px down')
    pg.close()


def machine_words(rig, ctx, size):
    """The machine's warnings say what is wrong (the key `scaleConnected` means NOT connected), the scale's cell too; in standby a cooling machine is no warning."""
    before = dict(rig.machine.state)
    pg = ctx.new_page()
    facts = lambda: pg.evaluate("[...document.querySelectorAll('.state-item')].map(e => e.innerText.replace(/\\s+/g, ' ')).join(' | ')")
    for mode, temp in ((0, False), (1, True)):
        rig.machine.state.update({'m': mode, 'scaleSource': 'bluetooth', 'bc': False, 'warn': [{'k': k, 'a': 1, 'l': 1} for k in ('flush', 'scaleConnected', 'temperature')]})
        pg.goto(rig.url('index'))
        pg.wait_for_timeout(1800)
        text = facts()
        check('Flush recommended Scale not connected' in text and 'scale connected' not in text, f'{size}: the warnings read: {text}')
        check(('Temperature not stable' in text) == temp, f'{size}: mode {mode}: {text}')
        check('Bluetooth scale Not connected' in text, f'{size}: the scale reads: {text}')
        pg.locator('.state-item').last.scroll_into_view_if_needed()
        shot(pg, f'{size}-warnings-{mode}')
    rig.machine.state.clear()
    rig.machine.state.update(before)
    pg.close()


PARTS = [failed_saves, layout, running_shot, controls, navigation, reload_top, machine_words]
if len(sys.argv) > 2:   # only one part: its name
    PARTS = [globals()[sys.argv[2]]]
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
