"""Developer script (not a test: run_all.py skips it): the Info page in a real browser at the eight phone / iPad sizes, a laptop and a 4K desktop, light and dark, on a temporary copy of
the app (capture_pages.py's Rig with its mock machine; the real machine, the Pi and the real data/ are never touched).

    python tests/check_info_page.py [OUT_DIR] [--light | --dark | --once]   # pictures to OUT_DIR when given; one theme, or the actions only (parts to run side by side); exit code 1 on a failure

Checks: every part with its texts open: nothing wider than the screen, no cut text, 44 px targets, no text under 12 px, no console error; then, once: the places as a filter, the search,
the addresses (old ones too), Back on a phone, the live lines, a server without data and one that does not answer."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
ONCE = '--once' in sys.argv
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items()}, 'laptop': (1440, 900), 'k4': (2560, 1440)}
THEMES = [] if ONCE else [t for t in ('light', 'dark') if f'--{t}' in sys.argv] or ['light', 'dark']
MOUSE = ('laptop', 'k4')
failures = []
check = lambda cond, what: None if cond else failures.append(what)
MEASURE = """() => {
  const out = [], vw = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > vw) out.push('wider than the screen: ' + document.documentElement.scrollWidth);
  for (const e of document.querySelectorAll('#main *')) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || e.closest('svg') || e.matches('.gm-page-title')) continue;
    if (r.right > vw + 1 || r.left < -1) out.push('off the screen: ' + e.className);
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 2 && s.display !== 'inline') out.push('cut: ' + e.className + ' ' + e.textContent.trim().slice(0, 30));
    if (matchMedia('(pointer:coarse)').matches && e.matches('button, summary, input, .in-btn, .in-item') && r.height < 43.5) out.push('small: ' + e.className + ' ' + Math.round(r.height));
    if (!e.childElementCount && e.textContent.trim() && parseFloat(s.fontSize) < 12) out.push('tiny: ' + e.textContent.trim().slice(0, 20));
  }
  if (/NaN|undefined|null|Infinity/.test(document.getElementById('main').innerText)) out.push('a value that is none');
  return [...new Set(out)].slice(0, 6);
}"""

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()

    def page(size, theme='light', at='', before=None):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size not in MOUSE, has_touch=size not in MOUSE)
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        pg.set_default_timeout(8000)
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        if before:
            before(pg)
        pg.goto(rig.url('info') + at)
        pg.wait_for_load_state('networkidle')
        return ctx, pg, errors

    for theme in THEMES:
        for size in SIZES:
            tag = f'{size} {theme}'
            ctx, pg, errors = page(size, theme)
            for x in pg.evaluate(MEASURE):
                check(False, f'{tag}: {x}')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'info-{size}-{theme}.png'))
            for name in pg.evaluate("[...document.querySelectorAll('.in-item')].map(a => a.dataset.to)"):
                pg.evaluate("n => { location.hash = n; }", name)
                pg.wait_for_function("n => document.querySelector('.in-part:not([hidden])').dataset.part === n", arg=name)
                pg.evaluate("document.querySelectorAll('details').forEach(d => { d.open = true; })")
                for x in pg.evaluate(MEASURE):
                    check(False, f'{tag} {name}: {x}')
                if OUT and name in ('diagnose', 'beans'):
                    pg.screenshot(path=str(OUT / f'info-{name}-{size}-{theme}.png'))
            check(not errors, f'{tag}: {errors[:2]}')
            ctx.close()

    if ONCE or not (set(sys.argv) & {'--light', '--dark'}):
        shown = "document.querySelector('.in-part:not([hidden])')?.dataset.part"
        listed = "[...document.querySelectorAll('.in-item:not([hidden])')].map(a => a.dataset.to)"
        ctx, pg, errors = page('laptop')
        check(pg.evaluate(shown) == 'dashboard' and len(pg.evaluate(listed)) == 16, 'the page opens with every part and the Dashboard')
        check('all on this server' in pg.inner_text('#say') or 'kept on this server' in pg.inner_text('#say'), f'the sentence: {pg.inner_text("#say")}')
        check(pg.inner_text('#fMachine').startswith('Connected, in '), f'the machine: {pg.inner_text("#fMachine")}')
        check(pg.inner_text('#fVersion').startswith('Version 1.') and pg.inner_text('#nWrites') == '6 parts write to it' and pg.inner_text('#nSends') == '7 parts send something', 'the version and the counts')
        # a place is a filter, and what was asked for stands first
        pg.click('[data-show="sends"].in-place')
        check(len(pg.evaluate(listed)) == 7 and pg.inner_text('#foundSay') == '7 parts that send something out', f'sends: {pg.evaluate(listed)}')
        pg.click('.in-item[data-to="beans"]')
        first = pg.evaluate("(() => { const s = [...document.querySelectorAll('.in-part:not([hidden]) .in-sec')]; return s.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top)[0].dataset.kind; })()")
        check(first == 'sends' and pg.evaluate('location.hash') == '#beans', f'sends stands first: {first}')
        pg.click('[data-show="writes"].in-place')
        check(len(pg.evaluate(listed)) == 6 and pg.evaluate(shown) == 'dashboard', 'writes: Beans is not among them, the first one opens')
        pg.click('#clear')
        check(len(pg.evaluate(listed)) == 16 and not pg.is_visible('#found'), 'Show all')
        # the search
        pg.fill('#find', 'Backflush')
        rows = pg.evaluate("[...document.querySelectorAll('.in-part:not([hidden]) .in-row:not([hidden])')].map(r => r.textContent.toLowerCase().includes('backflush'))")
        check(rows and all(rows) and pg.evaluate("CSS.highlights.get('info-find').size") > 0, 'the search leaves the rows with the word, marked')
        pg.click('.in-item[data-to="diagnose"]')
        hidden = "document.querySelectorAll('.in-part:not([hidden]) .in-row[hidden]').length"
        check(pg.evaluate(hidden) > 0 and pg.input_value('#find') == 'Backflush', 'the search stays when another part is opened')
        pg.click('#showAll')
        check(pg.evaluate(hidden) == 0 and pg.evaluate(shown) == 'diagnose' and pg.evaluate("document.querySelectorAll('.in-part:not([hidden]) details[open]').length") == 0, 'Show all of Diagnose')
        pg.fill('#find', '<b>x')
        check(pg.inner_text('#none') == 'Nothing here has “<b>x”. Try one word, for example backflush or price.' and pg.evaluate(shown) is None, 'nothing found says so')
        pg.click('#clear')
        check(pg.evaluate(shown) == 'diagnose', 'the part is back')
        # the keyboard, and the browser's Back
        pg.focus('.in-item[data-to="gear"]')
        pg.keyboard.press('Enter')
        pg.wait_for_function(f"{shown} === 'gear'")
        pg.go_back()
        pg.wait_for_function(f"{shown} === 'diagnose'")
        for at, want in (('#privacy', 'data'), ('#installation', 'version'), ('#knowledge', 'wheel'), ('#how', 'how'), ('#pages', 'dashboard'), ('#%3Cimg%3E', 'dashboard')):
            c2, p2, e2 = page('laptop', at=at)
            check(p2.evaluate(shown) == want and not e2, f'{at} opens {p2.evaluate(shown)} {e2[:1]}')
            c2.close()
        check(not errors, f'laptop: {errors[:2]}')
        ctx.close()
        # a phone: the list, a part, Back to its row
        ctx, pg, errors = page('mini-portrait')
        check(pg.is_visible('.in-side') and not pg.is_visible('.in-detail'), 'phone: the list first')
        pg.tap('[data-show="writes"].in-place')
        pg.tap('.in-item[data-to="profiles"]')
        pg.wait_for_selector('.in-detail')
        check(not pg.is_visible('.in-side') and pg.evaluate('scrollY') == 0 and pg.evaluate('document.activeElement.textContent') == 'Profiles', 'phone: the part fills the page')
        pg.tap('#back')
        pg.wait_for_selector('.in-side')
        pg.wait_for_timeout(200)
        check(pg.evaluate("document.activeElement.dataset.to") == 'profiles' and pg.evaluate('location.hash') == '' and len(pg.evaluate(listed)) == 6, 'phone: Back returns to the row, the filter stays')
        pg.goto(rig.url('info') + '#milk')
        pg.reload()
        check(pg.is_visible('.in-detail'), 'phone: an address opens its part')
        pg.tap('#back')
        check(pg.is_visible('.in-side') and pg.evaluate('location.hash') == '', 'phone: Back from an address goes to the list, not off the page')
        check(not errors, f'phone: {errors[:2]}')
        ctx.close()
        # other answers of the server
        def reply(answers):
            def before(pg):
                for path, body in answers.items():
                    pg.route('**' + path, (lambda b: lambda route: route.abort() if b is None else route.fulfill(status=200, content_type='application/json', body=json.dumps(b)))(body))
            return before
        ctx, pg, _ = page('laptop', before=reply({'/api/shots': [], '/api/beans': [], '/api/profiles': [], '/api/machine/state': {'reachable': False}, '/api/telegram': {'configured': True, 'on': True, 'state': 'error'}, '/api/ai': {'providers': []}}))
        check(pg.inner_text('#say') == 'Everything is kept on this server' and pg.inner_text('#fHere') == '0 machine profiles kept, no shots yet', f'empty: {pg.inner_text("#fHere")}')
        check('Does not answer at' in pg.inner_text('#fMachine') and pg.inner_text('#fOut') == 'Telegram bot cannot connect, no AI set up', f'empty: {pg.inner_text("#fMachine")} / {pg.inner_text("#fOut")}')
        ctx.close()
        ctx, pg, _ = page('laptop', before=reply({'/api/status': None}))
        check(pg.inner_text('#fHere') == 'This server does not answer' and pg.is_visible('.in-part'), 'without the server the texts are there')
        ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'Info fits every size and says where things go')
sys.exit(1 if failures else 0)
