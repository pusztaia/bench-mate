"""Developer script (not a test: run_all.py skips it): looks at every page of the app in a real browser, against a local mock.

    python tests/capture_pages.py --quick           # the cheap check after a UI change (about a minute, one short report): the eight phone / iPad sizes
                                                    #   and three desktop sizes (1440, 2560, 3840 px), the light theme, four pages, no pictures
    python tests/capture_pages.py --quick --pages index,milk --sizes mini-portrait,k4-150   # only those pages / sizes (a part of a name is enough)
    python tests/capture_pages.py OUT_DIR           # the full run (about 6 minutes): every size x both themes x every page: PNGs, and a check:
                                                    #   no horizontal overflow, no console errors, 44 px targets on the top bar
                                                    #   and the Dashboard (exit code 1 on a failure). --shots with --quick also writes the pictures
    python tests/capture_pages.py OUT_DIR --docs    # the README pictures (1400 px wide, the Dashboard in both themes, Diagnose,
                                                    #   Profiles, Shots with the sample shot, Insights, Settings) instead

Target sizes: the global CLAUDE.md's four devices upright and sideways, and the owner's desktop and 4K monitor.
Safe: it runs a temporary copy of the app (its own empty data folder, the sample shot of tests/fixtures) against a mock machine on
127.0.0.1, in test mode; it never touches the real GaggiMate, the Pi or the real data/. Needs Playwright for Python + Chromium."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
os.environ['BENCHMATE_TEST_MODE'] = '1'
sys.path.insert(0, str(APP / 'tests'))
sys.path.insert(0, str(APP / 'backend'))
import testmode  # noqa: E402,F401  (no connection off this computer)
from mock_machine import ModeMachine  # noqa: E402

PAGES = ['index', 'shot-viewer', 'shot-analysis', 'shot-insights', 'shot-usage', 'generator', 'beans', 'milk', 'gear', 'diagnose', 'info', 'knowledge', 'coffee-water']
# the target devices of the global CLAUDE.md, upright and sideways: iPhone 13 mini, iPhone 15 Pro, iPhone 16 Pro Max, iPad 10th generation
DEVICES = {'mini-portrait': (375, 812, 3), 'mini-landscape': (812, 375, 3), 'pro-portrait': (393, 852, 3), 'pro-landscape': (852, 393, 3),
           'iphone-portrait': (440, 956, 3), 'iphone-landscape': (956, 440, 3), 'ipad-portrait': (820, 1180, 2), 'ipad-landscape': (1180, 820, 2)}
DESKTOPS = {'laptop': (1440, 900, 1), 'k4-150': (2560, 1440, 1), 'k4-100': (3840, 2160, 1)}   # a laptop, a 4K monitor at 150 % and at 100 % scaling (no touch: no 44 px check)
QUICK_PAGES = ['index', 'shot-viewer', 'beans', 'diagnose']
def open_bean(pg, name=None):
    """Inventory -> Beans: choose a coffee in the list (the first one without a name); on a phone the open coffee is left first."""
    if pg.locator('.bean-back').is_visible():
        pg.click('.bean-back')
    (pg.locator('.bean-row', has_text=name) if name else pg.locator('.bean-row')).first.click()
    pg.wait_for_selector('article.bean', state='visible')


SMALL_JS = """() => {
  const area = e => e.closest('.gm-bar, .gm-nav') ? 'bar' : (document.body.dataset.page === 'index' || location.pathname.endsWith('index.html') || location.pathname === '/') ? 'dashboard' : 'page';
  return [...document.querySelectorAll('a,button,input,select')].filter(e => {
    if (e.matches('.toggle, .info-i, input[type=checkbox], input[type=radio], input[type=range]')) return false;  // a hit area drawn larger than the control
    if (e.tagName === 'A' && !e.closest('.gm-bar, .gm-nav, .gm-subnav')) return false;                           // a link inside running text
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && (r.height < 43.5 || r.width < 43.5);
  }).map(e => ({area: area(e), what: e.tagName + '.' + String(e.className).slice(0, 24) + ' ' + (e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 16), size: Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height)}));
}"""


def wait_for_server(port, proc, limit_s=20):
    """Until the server answers /api/status (not a fixed sleep: a slow start would otherwise leave the first page without a server)."""
    end = time.monotonic() + limit_s
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise RuntimeError(f'the server stopped at start (exit {proc.returncode})')
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/status', timeout=2):
                return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f'the server did not answer /api/status within {limit_s} s')


def watch(pg):
    """Collects the page's console errors and failed requests (for a wait that times out: see wait_logged)."""
    log = []
    pg.on('console', lambda m: log.append(f'console {m.type}: {m.text}') if m.type == 'error' else None)
    pg.on('requestfailed', lambda r: log.append(f'request failed: {r.method} {r.url} ({r.failure})'))
    pg.on('response', lambda r: log.append(f'response {r.status}: {r.url}') if r.status >= 400 else None)
    return log


def wait_logged(pg, selector, log, timeout=30000):
    """wait_for_selector; on a timeout, prints the page's console errors and failed requests before raising."""
    t = time.monotonic()
    try:
        return pg.wait_for_selector(selector, timeout=timeout)
    except Exception:
        print(f'TIMEOUT after {time.monotonic() - t:.1f} s waiting for {selector} on {pg.url}', flush=True)
        print('\n'.join('    ' + line for line in log[-30:]) or '    (no console error, no failed request)', flush=True)
        raise


class Rig:
    """The temporary copy of the app, the mock machine and the server, all local."""

    def __enter__(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.copy = self.tmp / 'app'
        shutil.copytree(APP, self.copy, ignore=shutil.ignore_patterns('data', '.build', '__pycache__', 'node_modules'))
        shots = self.copy / 'data' / 'shots'
        shots.mkdir(parents=True)
        shutil.copy(APP / 'tests' / 'fixtures' / 'shot-000257.json', shots / 'shot-000257.json')
        self.machine = ModeMachine()
        self.machine.state.update({'m': 1, 'tt': 93.0, 'hp': 35, 'pw': 0, 'pr': 0.2, 'fl': 0.0, 'cw': 0.0})
        assert self.machine.host.startswith('127.0.0.1:'), self.machine.host
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        self.port = s.getsockname()[1]
        s.close()
        # placeholder files so Settings -> AI reads "key file found" (not real keys: test mode lets nothing leave this computer)
        keys = {}
        for env, name in (('GEMINI', 'gemini'), ('GROQ', 'groq'), ('OMNIROUTE', 'omniroute')):
            f = self.tmp / f'{name}-placeholder'
            f.write_text('placeholder-not-a-key', encoding='utf-8')
            keys[f'BENCHMATE_{env}_KEY_FILE'] = str(f)
        self.server = subprocess.Popen([sys.executable, 'backend/server.py', '--port', str(self.port), '--gaggimate', self.machine.host],
                                       cwd=self.copy, env={**os.environ, **keys, 'BENCHMATE_TEST_MODE': '1'}, stdout=subprocess.DEVNULL)   # the server's start-up lines and request log are noise here; its errors (stderr) stay
        try:
            wait_for_server(self.port, self.server)
        except Exception:
            self.__exit__()  # __exit__ does not run when __enter__ raises: no server left behind
            raise
        return self

    def __exit__(self, *exc):
        self.server.terminate()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def url(self, page):
        return f'http://127.0.0.1:{self.port}/{page}.html'


def theme_script(theme):
    return f"localStorage.setItem('gm-theme','{theme}')"


def pick(table, wanted):
    """The sizes whose name contains one of the wanted words (all of them when none is given)."""
    return {k: v for k, v in table.items() if not wanted or any(w in k for w in wanted)}


def verify(out, quick=False, pages=None, sizes=None, shots=True):
    """Every size x theme x page. Quick: the light theme only, a short wait and no pictures unless asked; a page that fails always gets its picture."""
    from playwright.sync_api import sync_playwright
    failures = []
    pages = pages or (QUICK_PAGES if quick else PAGES)
    devices = {**pick(DEVICES, sizes), **pick(DESKTOPS, sizes)}
    themes = (('light', 'porcelain'),) if quick else (('light', 'porcelain'), ('dark', 'espresso'))
    wait = 900 if quick else 1500
    with Rig() as rig, sync_playwright() as p:
        browser = p.chromium.launch()
        for dev, (w, h, dpr) in devices.items():
            touch = dev not in DESKTOPS
            for theme, name in themes:
                ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=dpr if shots else 1, is_mobile=touch, has_touch=touch)
                ctx.add_init_script(theme_script(theme))
                for page in pages:
                    pg = ctx.new_page()
                    errors = []
                    pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
                    pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
                    pg.goto(rig.url(page))
                    pg.wait_for_timeout(wait)
                    over = pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
                    small = [s for s in pg.evaluate(SMALL_JS) if s['area'] in ('bar', 'dashboard')] if touch else []
                    found = []
                    if over > 1:
                        found.append(f'{dev} {name} {page}: horizontal overflow {over}px')
                    # a failed fetch of an optional file is the mock's doing; a script error is ours
                    found += [f'{dev} {name} {page}: console error: {e[:120]}' for e in errors if 'Failed to load resource' not in e]
                    found += [f'{dev} {name} {page}: target under 44 px: {s["what"]} {s["size"]}' for s in small]
                    failures += found
                    if (shots and (not quick or page in ('index', 'shot-viewer', 'beans'))) or found:
                        out.mkdir(parents=True, exist_ok=True)
                        pg.screenshot(path=str(out / f'{dev}-{name}-{page}{"-FAIL" if found else ""}.png'), full_page=(page != 'index'))
                    pg.close()
                ctx.close()
        browser.close()
    return failures


def sample_profiles(pg):
    """Invented profiles for the picture of Profiles, and the sample shots given to them (the mock machine's list has no phases)."""
    names = ['Kirinyaga PB B68', 'Huila lever 9 bar', 'Blooming house blend']   # sample_data.PROFILES
    step = lambda name, s, bar, flow, targets=(), ease=0, target='pressure': {'name': name, 'phase': 'brew', 'valve': 1, 'duration': s, 'temperature': 93, 'targets': list(targets),
                                                                             'transition': {'type': 'ease-in-out' if ease else 'instant', 'duration': ease, 'adaptive': True}, 'pump': {'target': target, 'pressure': bar, 'flow': flow}}
    stop = [{'type': 'volumetric', 'operator': 'gte', 'value': 40}]
    plans = [[step('Soak', 8, 3, 4, ease=2), step('Ramp', 5, 9, 3, ease=4), step('Decline', 25, 6.5, 2.5, stop, ease=20)],
             [step('Soak', 10, 2, 4), step('Lever', 30, 9, 0, stop, ease=4)],
             [step('Fill', 6, 4, 5, target='flow'), step('Bloom', 12, 1.5, 0), step('Hold', 24, 8, 2.4, stop, ease=5)]]
    row = lambda i, where, label, phases, **kw: {'where': where, 'id': f'sample-{i}', 'label': label, 'description': 'Invented sample profile', 'temperature': 93, 'dose': 18, 'phases': phases,
                                                 'file': None, 'selected': False, 'utility': False, 'versions': 0, **kw}
    rows = [row(i, 'machine', n, plans[i], selected=i == 0) for i, n in enumerate(names)]
    rows += [row(9, 'machine', '[Utility] Backflush', [], utility=True), row('new.json', 'saved', 'Gesha Village · Turbo', plans[2][:1] + plans[0][1:], file='new.json', key='k', modified_utc='2026-01-01T08:00:00Z')]

    def shots(route):
        d = route.fetch().json()
        for r in d['shots']:
            r['profile_id'] = f"sample-{names.index(r['profile_name'])}" if r['profile_name'] in names else None
        route.fulfill(json=d)
    pg.route('**/api/insights', shots)
    pg.route('**/api/profiles/library', lambda r: r.fulfill(json={'profiles': rows, 'keys': {}}))


def docs(out):
    from playwright.sync_api import sync_playwright
    with Rig() as rig, sync_playwright() as p:
        # the mock's address saved, as a set-up app has it: Diagnose then runs its check on opening
        urllib.request.urlopen(urllib.request.Request(rig.url('index').rsplit('/', 1)[0] + '/api/settings', method='POST',
                               data=json.dumps({'gaggimate_host': rig.machine.host}).encode(),
                               headers={'Content-Type': 'application/json'}), timeout=10).read()
        import sample_data
        sample_data.seed(rig.copy / 'data', rig.port)   # invented shots and coffees: the list and the recent shots are not empty
        browser = p.chromium.launch()
        for theme, file, page, h, full in (('light', 'dashboard', 'index', 900, False), ('dark', 'dashboard-dark', 'index', 900, False),
                                           ('light', 'diagnose', 'diagnose', 830, False), ('light', 'profiles', 'generator', 900, False),
                                           ('light', 'shots', 'shot-viewer', 1150, False), ('light', 'insights', 'shot-insights', 1000, False), ('light', 'analysis', 'shot-analysis', 1150, False),
                                           ('light', 'knowledge', 'knowledge', 1000, False), ('light', 'coffee-water', 'coffee-water', 1000, False)):
            ctx = browser.new_context(viewport={'width': 1400, 'height': h})
            ctx.add_init_script(theme_script(theme))
            pg = ctx.new_page()
            if page in ('shot-insights', 'shot-analysis'):   # invented scores: the copies of the one sample shot would all score 100
                scores = [82, 88, 71, 90, 93, 86, 95, 64, 91, 96, 89, 97, 94, 98]
                def scored(route):
                    d = route.fetch().json()
                    for r in d['shots']:
                        r.update(scored=True, tech_score=scores[r['id'] % len(scores)])
                    route.fulfill(json=d)
                pg.route('**/api/insights', scored)
            if page == 'shot-analysis':   # and invented curves: each copy a little different
                def varied(route):
                    d = route.fetch().json()
                    k = d['shot']['id'] * 5 % 7
                    for s in d['samples']:
                        s['pressure_bar'] = round(s['pressure_bar'] * (0.86 + k * 0.04), 2)
                        s['temperature_c'] = round(s['temperature_c'] + (k - 3) * 0.15, 2)
                    route.fulfill(json=d)
                pg.route('**/api/shots/shot-*', varied)
            if page == 'generator':
                sample_profiles(pg)
            pg.goto(rig.url(page))   # Shots: the list with the newest shot beside it
            if page == 'diagnose':   # the read-only health check against the mock (8 s of samples), so the picture shows a result
                pg.wait_for_timeout(1500)
                pg.click('#healthBtn')
            pg.wait_for_timeout(12000 if page in ('index', 'diagnose') else 3000)  # the Dashboard's chart fills; the check ends
            pg.screenshot(path=str(out / f'{file}.png'), full_page=full)
            ctx.close()
        ctx = browser.new_context(viewport={'width': 1400, 'height': 1000})
        ctx.add_init_script(theme_script('light'))
        pg = ctx.new_page()
        pg.goto(rig.url('index'))
        pg.wait_for_timeout(1500)
        pg.evaluate("document.getElementById('settingsBtn').click()")
        pg.wait_for_timeout(500)
        pg.click('#gmSetTab-ai')
        pg.click('[data-p="omniroute"] [data-ai-on]')   # the copy has no OmniRoute: off, not "Skipped"
        pg.wait_for_timeout(500)
        pg.locator('dialog.gm-settings').screenshot(path=str(out / 'settings.png'))
        ctx.close()
        browser.close()


if __name__ == '__main__':
    argv = sys.argv[1:]
    opt = lambda name: next((a.split('=', 1)[1] if '=' in a else argv[i + 1] for i, a in enumerate(argv) if a == name or a.startswith(name + '=')), None)
    words = lambda name: [x for x in (opt(name) or '').split(',') if x]
    quick = '--quick' in argv
    skip = {opt('--pages'), opt('--sizes')}   # the values of the options are not the output folder
    args = [a for a in argv if not a.startswith('--') and a not in skip]
    if not args and not quick:
        sys.exit(__doc__)
    # a quick run writes no pictures (unless --shots) and a failing page leaves its picture in the output folder (default: a temporary one)
    outdir = Path(args[0]) if args else Path(tempfile.gettempdir()) / 'benchmate-capture'
    if '--docs' in argv:
        outdir.mkdir(parents=True, exist_ok=True)
        docs(outdir)
        print(f'README pictures in {outdir}')
    else:
        t0 = time.monotonic()
        problems = verify(outdir, quick=quick, pages=words('--pages'), sizes=words('--sizes'), shots=not quick or '--shots' in argv)
        print('\n'.join(problems) if problems else f'all fine ({"quick" if quick else "full"} run, {time.monotonic() - t0:.0f} s)')
        if problems:
            print(f'{len(problems)} problem(s); the failing pages are in {outdir}')
        sys.exit(1 if problems else 0)
