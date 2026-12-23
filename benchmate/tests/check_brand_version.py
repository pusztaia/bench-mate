"""Developer script (not a test: run_all.py skips it): the version under the name in the app bar, in a real browser against a temporary copy of the app
(see capture_pages.py; the real machine, the Pi and data/ are never touched). On the phones and iPads (both ways) and a laptop, on four pages, it checks
- the version ("v1.N.N") is there, inside the bar, under the name when the name shows, and not cut off,
- the bar did not grow a horizontal scroll and the brand does not run into the area tabs or the lamps.

    python tests/check_brand_version.py [OUT_DIR]        # exit code 1 on a failure"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
DEVICES = (('iphone-narrow', 375, 812), ('iphone', 440, 956), ('iphone-land', 956, 440), ('ipad', 820, 1180), ('ipad-land', 1180, 820), ('laptop', 1280, 900))
MEASURE = """() => {
  const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { l: b.left, r: b.right, t: b.top, b: b.bottom, show: b.width > 0 && getComputedStyle(e).display !== 'none' }; };
  return { ver: document.querySelector('.gm-brand-ver')?.textContent, v: r('.gm-brand-ver'), name: r('.gm-brand-name'), bar: r('.gm-bar'), brand: r('.gm-brand'),
           nav: r('.gm-nav'), end: r('.gm-bar-end'), over: document.documentElement.scrollWidth - document.documentElement.clientWidth };
}"""

with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for theme in ('light', 'dark'):
        for dev, w, h in DEVICES:
            ctx = b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=w < 1000, has_touch=w < 1000)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            for page in ('index', 'shot-viewer', 'beans', 'diagnose'):
                tag = f'{dev} {theme} {page}'
                pg.goto(rig.url(page))
                try:
                    pg.wait_for_function("document.querySelector('.gm-brand-ver') && /^v\d+\.\d+\.\d+$/.test(document.querySelector('.gm-brand-ver').textContent)", timeout=10000)
                except Exception:
                    failures.append(f'{tag}: no version text in the bar: {pg.evaluate("document.querySelector(\'.gm-brand-ver\')?.textContent")!r}')
                    continue
                pg.wait_for_timeout(1500)   # the page has finished its first layout
                m = pg.evaluate(MEASURE)
                v = m['v']
                check(v['show'] and v['t'] >= m['bar']['t'] - 0.5 and v['b'] <= m['bar']['b'] + 0.5, f'{tag}: the version is not inside the bar {v} {m["bar"]}')
                if m['name'] and m['name']['show']:
                    check(m['name']['b'] <= v['t'] + 1, f'{tag}: the version is not under the name')
                check(m['over'] <= 1, f'{tag}: horizontal overflow {m["over"]}')
                if m['nav'] and m['nav']['show'] and m['nav']['t'] < m['bar']['b']:   # (on the phones the tabs are the bar at the foot)
                    check(m['brand']['r'] <= m['nav']['l'] + 1, f'{tag}: the brand runs into the tabs ({m["brand"]["r"]:.0f} > {m["nav"]["l"]:.0f})')
                if m['end'] and m['end']['show'] and not (m['nav'] and m['nav']['show'] and m['nav']['t'] < m['bar']['b']):
                    check(m['brand']['r'] <= m['end']['l'] + 1, f'{tag}: the brand runs into the lamps')
                if OUT and page == 'index':
                    OUT.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(OUT / f'brand-{dev}-{theme}.png'), clip={'x': 0, 'y': 0, 'width': w, 'height': 90})
            ctx.close()
    b.close()
print('\n'.join(failures) if failures else 'the version under the name: inside the bar on every device and page')
sys.exit(1 if failures else 0)
