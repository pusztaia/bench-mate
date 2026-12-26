"""Developer script (not a test: run_all.py skips it): Settings -> AI -> OmniRoute -> "Wait for its answer" in a real browser (an iPhone and an iPad), against a
temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched). The value is saved, shown again after a reload, and the default
is not stored.

    python tests/check_ai_timeout_setting.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)


def ai_settings(rig):
    f = rig.copy / 'data' / 'settings.json'
    return (json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}).get('ai', {})


def open_fields(pg):  # Settings -> AI, OmniRoute on, its fields open
    pg.click('#gmSetTab-ai')
    if not pg.locator('[data-p="omniroute"] [data-ai-on]').is_checked():
        pg.click('[data-p="omniroute"] [data-ai-on]')
    if not pg.locator('#gmAiTimeout').is_visible():
        pg.click('[data-p="omniroute"] [data-ai-edit]')


with c.Rig() as rig, sync_playwright() as p:
    b = p.chromium.launch()
    for dev, size in (('upright', (440, 956)), ('ipad', (820, 1180))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.goto(rig.url('beans'))
        pg.wait_for_timeout(1000)
        pg.click('#settingsBtn') if pg.locator('#settingsBtn').is_visible() else (pg.click('.gm-menu-btn'), pg.click('.gm-menu-settings'))
        open_fields(pg)
        field = pg.locator('#gmAiTimeout')
        field.wait_for(state='attached', timeout=10000)
        field.scroll_into_view_if_needed()
        check(field.input_value() == '300', f'{dev}: the default is shown ({field.input_value()})')
        check(field.bounding_box()['height'] >= 43.5, f'{dev}: the field is 44 px high')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'{dev}-ai-timeout.png'))
        # a value: saved, and still there after a reload
        field.fill('420')
        field.press('Enter')
        pg.wait_for_timeout(1200)
        check(ai_settings(rig).get('omniroute_timeout_s') == 420, f'{dev}: 420 is saved ({ai_settings(rig)})')
        pg.reload()
        pg.wait_for_timeout(800)
        pg.click('#settingsBtn') if pg.locator('#settingsBtn').is_visible() else (pg.click('.gm-menu-btn'), pg.click('.gm-menu-settings'))
        open_fields(pg)
        field = pg.locator('#gmAiTimeout')
        field.wait_for(state='attached', timeout=10000)
        check(field.input_value() == '420', f'{dev}: 420 is shown after a reload ({field.input_value()})')
        # out of range: back to the default, which is not stored
        field.fill('5')
        field.press('Enter')
        pg.wait_for_timeout(1200)
        check('omniroute_timeout_s' not in ai_settings(rig), f'{dev}: a value out of range is no setting ({ai_settings(rig)})')
        check(field.input_value() in ('5', '300'), f'{dev}: the field after a bad value ({field.input_value()})')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: horizontal overflow')
        check(not errors, f'{dev}: console errors {errors[:2]}')
        ctx.close()
    b.close()

print('\n'.join(failures) if failures else 'the OmniRoute wait is a setting on the iPhone and the iPad')
sys.exit(1 if failures else 0)
