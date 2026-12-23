"""Developer script (not a test: run_all.py skips it): pictures of web/ui-specimen.html (the 1.5 design system) and a check of the page.

    python tests/capture_specimen.py OUT_DIR            # Porcelain current, Porcelain warm and Espresso, on a phone, iPad and laptop width, comfortable and compact
                                                         # exit code 1 on a console error or horizontal overflow

Safe like capture_pages.py: a temporary copy of the app and a mock machine on 127.0.0.1, test mode; the specimen talks to no server anyway."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

CASES = [  # (theme, palette, density, width, height, name)
    ('light', 'current', 'comfortable', 440, 956, 'porcelain-current-440'),
    ('light', 'warm', 'comfortable', 440, 956, 'porcelain-warm-440'),
    ('dark', 'current', 'comfortable', 440, 956, 'espresso-440'),
    ('light', 'current', 'comfortable', 820, 1180, 'porcelain-current-820'),
    ('light', 'warm', 'comfortable', 820, 1180, 'porcelain-warm-820'),
    ('light', 'current', 'compact', 1440, 900, 'porcelain-current-1440-compact'),
    ('light', 'warm', 'compact', 1440, 900, 'porcelain-warm-1440-compact'),
    ('dark', 'current', 'compact', 1440, 900, 'espresso-1440-compact'),
]


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    problems = []
    with c.Rig() as rig, sync_playwright() as p:
        browser = p.chromium.launch()
        for theme, palette, density, w, h, name in CASES:
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=w < 700, has_touch=w < 1000)
            ctx.add_init_script(f"localStorage.setItem('gm-theme','{theme}');localStorage.setItem('gm-specimen',{json.dumps(json.dumps({'palette': palette, 'density': density}))})")
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
            pg.goto(rig.url('ui-specimen'))
            pg.wait_for_timeout(800)
            over = pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
            if over > 1:
                problems.append(f'{name}: horizontal overflow {over}px')
            problems += [f'{name}: console error: {e[:120]}' for e in errors if 'Failed to load resource' not in e]
            fails = pg.evaluate("[...document.querySelectorAll('.sp-aa[data-fail]')].map(e => e.closest('.sp-sw').querySelector('code').textContent)")
            if palette == 'warm' or theme == 'dark' or palette == 'current':
                problems += [f'{name}: text token under 4.5:1 on the surface: {t}' for t in fails]
            pg.screenshot(path=str(out / f'{name}.png'), full_page=True)
            ctx.close()
        browser.close()
    return problems


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    problems = main(Path(sys.argv[1]))
    print('\n'.join(problems) if problems else 'the specimen is fine in every case')
    sys.exit(1 if problems else 0)
