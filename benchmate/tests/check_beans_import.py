"""Developer script (not a test: run_all.py skips it): Inventory -> Beans, + New bean reads a roaster's page (after 1.5.65; the Import dialog before),
in a real browser on a laptop and a phone, against a temporary copy of the app (capture_pages.py's Rig; the real machine, the Pi and the real data/ are
never touched). The page text is pasted (the server reads a pasted text the same way; nothing is fetched from the internet).

    python tests/check_beans_import.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: no Import button in the toolbar; the New bean editor shows the page box, an existing coffee's does not; Read page fills only the empty fields
(the name typed first stays, the region, origin and notes come from the page) and says which; Save keeps the read coffee; no console error."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('laptop', 1440, 900, False), ('phone', 440, 956, True)]
PAGE = """Ethiopia Guji Hambela
Roaster: Test Roasters
Origin: Ethiopia
Region: Guji
Process: Natural
Variety: Heirloom
Altitude: 1900-2100 masl
Tasting notes: Blueberry, Jasmine, Dark chocolate
"""
failures = []
check = lambda cond, what: None if cond else failures.append(what)

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()
    for dev, w, h, touch in DEVICES:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=touch and w < 700, has_touch=touch)
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
        pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.goto(rig.url('beans'))
        pg.wait_for_selector('#newBtn')
        pg.wait_for_timeout(800)
        check(pg.locator('#importBtn').count() == 0 and pg.locator('#importDialog').count() == 0, f'{dev}: the Import button or dialog is still there')
        pg.click('#newBtn')
        pg.wait_for_selector('#editor[open]')
        check(pg.locator('#importBox').is_visible() and pg.locator('#importUrl').is_visible(), f'{dev}: New bean has no page box')
        name = f'My Guji {dev}'
        pg.fill('#fName', name)
        pg.locator('#pasteBox > summary').click()
        pg.fill('#importText', PAGE)
        pg.click('#importRun')
        pg.wait_for_selector('#importPreview:not([hidden])', timeout=15000)
        note = pg.locator('#importPreview').inner_text()
        check(pg.input_value('#fName') == name, f'{dev}: the typed name was overwritten ({pg.input_value("#fName")!r})')
        check(pg.input_value('#fRegion') == 'Guji', f'{dev}: the region was not filled ({pg.input_value("#fRegion")!r})')
        check('Filled from the page' in note and 'Region' in note and 'Kept yours' in note and 'Name' in note, f'{dev}: the note does not say what was filled and kept ({note!r})')
        check(pg.locator('#editorError').inner_text().strip() == '', f'{dev}: an error after reading ({pg.locator("#editorError").inner_text()!r})')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'beans-import-{dev}.png'))
        pg.click('#editorSave')
        pg.wait_for_selector('#editor[open]', state='detached', timeout=10000)
        saved = pg.evaluate(f"fetch('/api/beans').then(r => r.json()).then(d => (d.beans || d).find(b => b.name === {name!r}))")
        check(saved and saved.get('region') == 'Guji' and saved.get('tasting_notes') and any(o.get('country') == 'Ethiopia' for o in saved.get('origins', [])), f'{dev}: the saved coffee lacks what was read ({saved})')
        # an existing coffee's editor has no page box (it has Re-read with AI instead, with an AI set up)
        pg.locator('.bean-card [data-act="edit"], [data-act="edit"]').first.click()
        pg.wait_for_selector('#editor[open]')
        check(not pg.locator('#importBox').is_visible(), f'{dev}: an existing coffee shows the page box')
        pg.keyboard.press('Escape')
        check(not errors, f'{dev}: console errors {errors[:2]}')
        ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'New bean reads a roaster\'s page on the laptop and the phone')
sys.exit(1 if failures else 0)
