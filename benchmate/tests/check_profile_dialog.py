"""Developer script (not a test: run_all.py skips it): Your profiles keep one pencil per row; Send, Download, Rename, Delete (Saved here) and Select,
Delete from GaggiMate (On GaggiMate) are in the edit dialog, inside the screen on a laptop, an iPad and an iPhone (upright and sideways). Runs against a
temporary copy of the app and the mock machine (see capture_pages.py); the real machine, the Pi and data/ are never touched. Pictures go to OUT_DIR.

    python tests/check_profile_dialog.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)


def phase(i):
    return {'name': f'Phase {i}', 'phase': 'brew', 'valve': 1, 'duration': 10, 'temperature': 90, 'transition': {'type': 'instant', 'duration': 0, 'adaptive': True},
            'pump': {'target': 'flow', 'pressure': 0, 'flow': 2}}


def inside(pg, selector):
    return pg.evaluate("""(sel) => { const e = document.querySelector(sel); if (!e) return false; const r = e.getBoundingClientRect();
        return r.width > 0 && r.left >= -1 && r.right <= innerWidth + 1 && r.top >= -1 && r.bottom <= innerHeight + 1; }""", selector)


with c.Rig() as rig, sync_playwright() as p:
    prof = {'label': 'Bloom & Decline', 'type': 'pro', 'temperature': 90, 'description': 'sample', 'phases': [phase(i) for i in range(3)]}
    body = json.dumps({'filename': 'honduras-las-calaveras-modern-sweet.json', 'profile': prof}).encode()
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/profiles/generated', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()
    time.sleep(0.2)
    b = p.chromium.launch()
    for dev, size in (('laptop', (1280, 800)), ('ipad', (820, 1180)), ('upright', (440, 956)), ('narrow', (375, 812)), ('sideways', (956, 440))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, is_mobile=size[0] < 1000, has_touch=size[0] < 1000)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.goto(rig.url('generator'))
        pg.wait_for_selector('.savedEdit', state='attached')
        if pg.locator('a[data-anchor="profiles"]').count():   # 1.5: on a wide screen the saved profiles are in a drawer
            pg.locator('a[data-anchor="profiles"]').click(); pg.wait_for_timeout(400)
        # Saved here: the row holds the pencil only
        row = pg.locator('#savedList li', has=pg.locator('.savedEdit')).first
        check(row.locator('button').count() == 1 and row.locator('details').count() == 0, f'{dev}: the saved row has more than the pencil')
        box = row.locator('.savedEdit').bounding_box()
        check(box and box['width'] >= 39.5 and box['height'] >= 39.5, f'{dev}: the pencil is under 40 px {box}')
        row.locator('.savedEdit').click()
        pg.wait_for_selector('dialog.editor[open]')
        cut = pg.evaluate("""() => { const c = document.createElement('canvas').getContext('2d');   // the phase table's selects show their whole value (after 1.5.61: preinfusion, pressure, ease-out were cut)
          return [...document.querySelectorAll('dialog.editor[open] .editTable select')].filter(s => { c.font = getComputedStyle(s).font; return Math.max(...[...s.options].map(o => c.measureText(o.text).width)) + 24 > s.getBoundingClientRect().width; }).map(s => s.dataset.k); }""")
        check(not cut, f'{dev}: the phase table cuts the values {cut}')
        pg.wait_for_timeout(300)
        vis = lambda sel: pg.locator(sel).is_visible()
        check(vis('#editorSend') and vis('#editorSave') and not vis('#editorSelect') and not vis('#editorSaveCopy'), f'{dev}: footer of a saved profile')
        check(pg.locator('#editorSaveSend').count() == 0, f'{dev}: Save & send is gone')
        check(pg.locator('#editorRawToggle').inner_text().strip() == '' and inside(pg, '#editorRawToggle') and inside(pg, '#editorMenu > summary'), f'{dev}: Raw JSON is not an icon inside the screen')
        tops = pg.evaluate("['editorSend', 'editorSave'].map(i => { const r = document.getElementById(i).getBoundingClientRect(); return [Math.round(r.top), Math.round(r.right)]; })")
        check(len({t[0] for t in tops}) == 1, f'{dev}: the foot buttons are not in one row {tops}')
        check(all(inside(pg, '#' + i) for i in ('editorCancel', 'editorSend', 'editorSave')), f'{dev}: a foot button is outside the screen')
        gap = pg.evaluate("(() => { const f = document.querySelector('dialog.editor[open] .editorFoot').getBoundingClientRect(), a = document.querySelector('dialog.editor[open] .editorFoot .actions').getBoundingClientRect(); return [Math.round(a.left - f.left), Math.round(f.right - a.right)]; })()")
        check(gap[1] <= 24 and gap[0] >= gap[1], f'{dev}: the foot buttons are at the right ({gap})')
        pg.locator('#editorMenu > summary').click()
        pg.wait_for_timeout(150)
        check(all(vis(s) for s in ('#editorDownload', '#editorRename', '#editorDelete')) and not vis('#editorMachineDelete'), f'{dev}: saved menu items')
        check(all(inside(pg, s) for s in ('#editorDownload', '#editorDelete')), f'{dev}: the menu is not inside the screen')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'dialog-saved-{dev}.png'))
        # Send of an unchanged saved profile asks first and sends nothing until confirmed
        pg.locator('#editorMenu > summary').click()
        pg.locator('#editorSend').click()
        pg.wait_for_timeout(400)
        check(pg.locator('dialog[open]:has-text("Send")').count() >= 1 or pg.locator('text=Send "Bloom').count() >= 1, f'{dev}: Send did not ask first')
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(200)
        # On GaggiMate: refresh from the mock machine, one pencil per row
        pg.goto(rig.url('generator'))
        pg.wait_for_selector('#refreshMachineProfiles', state='attached')
        if pg.locator('a[data-anchor="profiles"]').count():
            pg.locator('a[data-anchor="profiles"]').click(); pg.wait_for_timeout(400)
        pg.locator('[data-lib="machine"]').click()
        check(not pg.locator('#savedList').is_visible(), f'{dev}: the GaggiMate switch still shows the saved list')
        pg.locator('#refreshMachineProfiles').click()
        pg.wait_for_timeout(1500)
        mrows = pg.locator('#machineList li')
        if mrows.count():
            check(mrows.first.locator('details').count() == 0 and mrows.first.locator('.machineEdit').count() == 1, f'{dev}: machine row is not one pencil')
            edit = pg.locator('#machineList .machineEdit:not([disabled])').first
            if edit.count():
                edit.click()
                pg.wait_for_selector('dialog.editor[open]')
                pg.wait_for_timeout(300)
                check(vis('#editorSaveCopy') and not vis('#editorSend') and not vis('#editorMachineDelete'), f'{dev}: machine footer / menu closed')
                pg.locator('#editorMenu > summary').click()
                pg.wait_for_timeout(150)
                check(vis('#editorMachineDelete') and not vis('#editorDelete') and not vis('#editorRename'), f'{dev}: machine menu items')
                if OUT:
                    pg.screenshot(path=str(OUT / f'dialog-machine-{dev}.png'))
        else:
            failures.append(f'{dev}: no machine profile rows to check')
        check(not errors, f'{dev}: page errors {errors}')
        ctx.close()
    b.close()
print('FAIL: ' + '; '.join(failures) if failures else 'profile dialog ok')
sys.exit(1 if failures else 0)
