"""Developer script (not a test: run_all.py skips it): one full-page screenshot of every page of the app, as a picture of how the UI looks now.

    python tests/capture_overview.py OUT_DIR [--theme light|dark] [--width 1400]

Safe like capture_pages.py: a temporary copy of the app with its own data folder, a mock machine on 127.0.0.1, test mode; never the real GaggiMate, the Pi or the real data/.
The pages show INVENTED sample data only (tests/sample_data.py: made-up coffees, shots, milk and gear)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

NAMES = {'index': 'dashboard', 'shot-viewer': 'shots-viewer', 'shot-analysis': 'shots-analysis', 'shot-insights': 'shots-insights', 'shot-usage': 'shots-usage', 'generator': 'profiles',
         'beans': 'inventory-beans', 'milk': 'inventory-milk', 'gear': 'inventory-gear', 'diagnose': 'diagnose', 'info': 'info', 'knowledge': 'knowledge', 'coffee-water': 'coffee-water'}


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main(out):
    theme, width = arg('--theme', 'light'), int(arg('--width', '1400'))
    out.mkdir(parents=True, exist_ok=True)
    with c.Rig() as rig, sync_playwright() as p:
        data = rig.copy / 'data'
        data.mkdir(exist_ok=True)
        sample_data.seed(data, rig.port)
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={'width': width, 'height': 900})
        ctx.add_init_script(c.theme_script(theme))
        for i, page in enumerate(c.PAGES, 1):
            pg = ctx.new_page()
            pg.goto(rig.url(page))
            pg.wait_for_timeout(12000 if page == 'index' else 3000)   # the Dashboard's chart fills while it polls
            path = out / f'{i:02d}-{NAMES.get(page, page)}.png'
            pg.screenshot(path=str(path), full_page=page != 'index')
            print(path.name)
            pg.close()
        browser.close()


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--') and a not in ('light', 'dark') and not a.isdigit()]
    if not args:
        sys.exit(__doc__)
    main(Path(args[0]))
