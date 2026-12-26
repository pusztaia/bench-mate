"""Developer script (not a test: run_all.py skips it): the Shots pages' list view (a sortable table, cards on a phone) and shot view (‹ List, previous / next)
in a real browser on an iPhone 16 Pro Max (portrait, landscape), an iPad 10th gen and a laptop, both themes, against a temporary copy of the app with the
invented sample shots (capture_pages.Rig + sample_data.seed; the real machine, the Pi and the real data/ are never touched): Shots -> Viewer.

    python tests/check_shot_table.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: the Viewer's list (1.6.17: one kind of row on every width; from 761 px beside the shot, the first shot open) comes first; a row opens the shot (?shot=); ‹ › follow the list; ‹ List and Back
return to the list at the same scroll place with the row marked, the search kept; the menu sorts;
?shot= opens the shot directly; Select ticks; 44 px targets on a finger; no horizontal overflow; no page error; the Sync icon is busy while a sync runs.
The laptop, light: the keyboard focus stays on the tick or row after the list is redrawn; a file opened from the list view is listed (file tag, – in its missing cells) and opens again.
SHOT_TABLE_PARTS=analysis (or viewer) runs one part only (Analysis has only its Sync here: check_analysis_page.py is the page's)."""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
import sample_data  # noqa: E402
import shot_notes  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
PARTS = os.environ.get('SHOT_TABLE_PARTS', 'viewer analysis').split()   # e.g. SHOT_TABLE_PARTS=analysis: only that part
DEVICES = [('phone', 440, 956, True), ('phone-land', 956, 440, True), ('ipad', 820, 1180, True), ('ipad-land', 1180, 820, True), ('laptop', 1440, 900, False)]
FULL_PROFILE = 'Kenya Kainamui AA · Bloom & Decline'
LONG_PROFILE = 'Extra long lever profile with a slow bloom and a gentle pressure decline v2'   # over 60 characters: the profile cell must give way
LONG = ('Very sweet and syrupy at first, then a bright red-fruit acidity with blackcurrant and grapefruit, a brown-sugar middle, a long '
        'cocoa finish, a little dry at the end; better with a finer grind next time')
failures = []
check = lambda cond, what: None if cond else failures.append(what)
sid = lambda key: int(re.search(r'(\d+)', key).group(1))


def long_note(data, port):
    """Shot #256 gets a 200-character tasting note (the taste cell cuts it with …)."""
    path = next((data / 'notes').glob('*256*'))
    rec = json.loads(path.read_text(encoding='utf-8'))
    notes = shot_notes.sanitise({**rec, 'notes': LONG[:200]})
    shot_notes.save_local(data / 'notes', 256, notes, rec.get('shot_ts', ''))
    shot = data / 'shots' / 'shot-000250.json'   # and #250 a profile name of over 60 characters
    raw = json.loads(shot.read_text(encoding='utf-8'))
    raw['shot']['profile_name'] = LONG_PROFILE
    shot.write_text(json.dumps(raw), encoding='utf-8')
    # #255: a note with every fact the shot card shows and a profile name as long as a real one (the shot view must still fit a phone)
    shot = data / 'shots' / 'shot-000255.json'
    raw = json.loads(shot.read_text(encoding='utf-8'))
    raw['shot']['profile_name'] = FULL_PROFILE
    shot.write_text(json.dumps(raw), encoding='utf-8')
    path = next((data / 'notes').glob('*255*'))
    rec = json.loads(path.read_text(encoding='utf-8'))
    notes = shot_notes.sanitise({**rec, 'doseIn': '18.5', 'doseOut': '38.9', 'ratio': '2.1', 'grindSetting': '8.5', 'grindRpm': 1200, 'basket': 'IMS B682TH24.5M',
                                 'puckScreen': 'IMS DS58.5', 'balanceTaste': 'balanced', 'notes': LONG[:120]})
    shot_notes.save_local(data / 'notes', 255, notes, rec.get('shot_ts', ''))
    sample_data.call(port, '/api/milk/shot', {'shot_id': '255', 'shot_ts': raw['shot']['timestamp_iso_utc'], 'drink': 'cappuccino', 'milk': 'Barista oat drink'})   # a milk drink: the drinks row and the milk brand show


FITS_JS = """() => { const vw = document.documentElement.clientWidth, t = document.querySelector('#shotTitle, .st-title'), milk = document.querySelector('#milkBrand + .cp-open');
    const wide = [...document.querySelectorAll('#shotView *')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > vw + 1 && !e.closest('.tbl-scroll'); });
    return [document.documentElement.scrollWidth - vw, Math.round(document.getElementById('shotView').getBoundingClientRect().right - vw), Math.round(t.getBoundingClientRect().right - vw),
            t.scrollWidth > t.clientWidth ? getComputedStyle(t).textOverflow : 'fits', wide.slice(0, 3).map(e => e.tagName + (e.id ? '#' + e.id : '') + '.' + String(e.className).split(' ')[0]),
            milk ? [!document.getElementById('milkRow').hidden && milk.getBoundingClientRect().width > 0, Math.round(milk.getBoundingClientRect().right - vw)] : null]; }"""


def fits_phone(pg, tag, url):   # the Viewer's own title is the head's (#shotTitle, #shotMeta)
    """The shot view of #255 (every fact, a long profile name): no sideways scroll, #shotView inside the screen, the bar's title cut with … inside it."""
    pg.goto(url)
    pg.wait_for_selector('#shotView:not([hidden])', timeout=15000)
    pg.wait_for_function("(document.getElementById('shotMeta')?.textContent || '').includes('#255')", timeout=10000)
    # the note's facts are on screen (the basket is the longest of them), and the milk row
    try:
        pg.locator('.vw-recipe > summary').click()   # Recipe and tools
        pg.wait_for_function("document.getElementById('shotView').innerText.includes('IMS B682TH24.5M')", timeout=10000)
    except Exception:
        check(False, f'{tag}: the seeded note facts (basket IMS B682TH24.5M) are not shown')
    try:
        pg.wait_for_selector('#milkRow:not([hidden])', timeout=10000)
    except Exception:
        check(False, f'{tag}: the milk drinks row is not shown')
    over = pg.evaluate(FITS_JS)
    check(over[5] and over[5][0] and over[5][1] <= 0, f'{tag}: the milk brand shows inside the screen ({over[5]})')
    check(over[0] <= 1, f'{tag}: the shot view of a full note scrolls sideways by {over[0]} px ({over[4]})')
    check(over[1] <= 1 and over[2] <= 1, f'{tag}: #shotView and the bar title end inside the screen ({over[1]}, {over[2]} px over)')
    check(over[3] in ('fits', 'ellipsis'), f'{tag}: a long bar title is cut with … ({over[3]})')


def local_file(folder):
    """A shot file from 'this computer' (#999), for Open files."""
    raw = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))
    raw['shot']['id'] = 999
    raw['shot']['timestamp_iso_utc'] = '2020-01-01T08:00:00Z'
    f = folder / 'shot-000999.json'
    f.write_text(json.dumps(raw), encoding='utf-8')
    return f


def shot_keys(pg, tag, keys, title_has, title='.st-title', beside=False):
    """In the shot view of keys[0]: ↓ ↑ do not step (the browser scrolls), → and j open the next shot, ← and k the previous, Esc goes back to the list."""
    pg.locator(title).click()   # the focus on the page, not on a button
    for key in ('ArrowDown', 'ArrowUp'):
        pg.keyboard.press(key)
        pg.wait_for_timeout(200)
        check(f'#{sid(keys[0])}' in pg.locator(title).inner_text(), f'{tag}: {key} does not step to another shot')
    for key, want in (('ArrowRight', keys[1]), ('ArrowLeft', keys[0]), ('j', keys[1]), ('k', keys[0])):
        pg.keyboard.press(key)
        try:
            title_has(want)
        except Exception:
            check(False, f'{tag}: {key} does not open #{sid(want)}')
    pg.keyboard.press('Escape')
    if beside:   # the list is beside the shot: Esc changes nothing
        check(pg.locator('#shotView').is_visible(), f'{tag}: Esc closed the shot beside the list')
        return
    try:
        pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
    except Exception:
        check(False, f'{tag}: Esc does not go back to the list')


def sort_note(pg, tag, cls):
    """A sort with no heading at this width (grind in the 7-column table) is said after the count; one with a heading (time, or grind in the wide table) is not."""
    count = lambda: pg.locator('#libCount').inner_text()
    check(' · by' not in count(), f'{tag}: a sort with a heading adds nothing to the count ({count()!r})')
    pg.evaluate("() => { const s = document.getElementById('libSort'); s.value = 'grind'; s.dispatchEvent(new Event('change')); }")
    pg.wait_for_timeout(200)
    want = '' if cls == 'wide' else ' · by grind ▲'
    check(count().endswith(' shots' + want), f'{tag}: the count says the order of a sort without a heading ({count()!r})')


def beside_tick(pg, tag, item, key, still_list, undo):
    """A tap beside the tick box (inside its 44 px area, or elsewhere in the table's tick cell) toggles the box and never opens the shot."""
    box = lambda: pg.locator(f'{item}[data-key="{key}"] .st-tick')
    pg.locator(f'{item}[data-key="{key}"]').evaluate("e => e.scrollIntoView({block: 'center'})")
    pg.wait_for_timeout(100)
    spots = pg.evaluate(f"""() => {{ const row = document.querySelector('{item}[data-key="{key}"]'), hit = row.querySelector('.st-tickhit').getBoundingClientRect(),
                                 b = row.querySelector('.st-tick').getBoundingClientRect(), cell = row.querySelector('.st-tickcell')?.getBoundingClientRect();
                                 const out = (x, y) => x < b.left || x > b.right || y < b.top || y > b.bottom;
                                 return [[hit.left + 2, hit.top + 2], cell ? [cell.left + 1, cell.bottom - 1] : null].filter(p => p && out(p[0], p[1])); }}""")
    check(len(spots) >= 1, f'{tag}: no spot beside the tick box to tap')
    for x, y in spots[:2]:
        was = box().is_checked()
        pg.mouse.click(x, y)
        pg.wait_for_timeout(200)
        opened = not still_list()
        check(not opened, f'{tag}: a tap beside the tick box at ({x:.0f}, {y:.0f}) opened the shot')
        if opened:
            undo()
            pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
        check(box().is_checked() != was, f'{tag}: a tap beside the tick box at ({x:.0f}, {y:.0f}) toggles it')
    if len(spots) == 1:   # an odd number of taps: back to unticked
        box().click()
        pg.wait_for_timeout(100)


with c.Rig() as rig, sync_playwright() as p:
    sample_data.seed(rig.copy / 'data', rig.port)
    long_note(rig.copy / 'data', rig.port)
    LOCAL = local_file(rig.tmp)
    browser = p.chromium.launch()
    for theme in (('light', 'dark') if 'viewer' in PARTS else ()):
        for dev, w, h, touch in DEVICES:
            tag = f'{dev} {theme}'
            split = w >= 761   # the list and the shot side by side
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            item = '#stList .st-shot'
            keys = lambda: pg.eval_on_selector_all(item, 'els => els.map(e => e.dataset.key)')
            visible = lambda sel: pg.locator(sel).is_visible()
            overflow = lambda: pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
            def open_row(key):
                """Brings the row to the middle of the screen (not under the sticky bar and heading, where Playwright's own scroll would put it), clicks it,
                and returns the scroll place it had."""
                row = pg.locator(f'{item}[data-key="{key}"]')
                row.evaluate("e => e.scrollIntoView({block: 'center'})")
                pg.wait_for_timeout(100)
                y = pg.evaluate('scrollY')
                row.click()
                return y
            title_has = lambda key: pg.wait_for_function(f"(document.getElementById('shotMeta')?.textContent || '').includes('#{sid(key)}')", timeout=10000)
            list_on = lambda: visible('#listView') and (split or not visible('#shotView'))
            shot_on = lambda: visible('#shotView') and (split or not visible('#listView'))
            def to_list():
                if split:
                    return
                pg.locator('.st-back').click()
                pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
            focused = lambda: pg.evaluate("() => { const a = document.activeElement; return [a.tagName, a.dataset.key || a.dataset.sort || ''] }")
            focus = lambda sel: pg.evaluate("sel => { const e = document.querySelector(sel); e.focus(); return [e.tagName, e.dataset.key || e.dataset.sort || ''] }", sel)

            # 1. the list view first, with the columns of this width
            pg.goto(rig.url('shot-viewer'))
            try:
                pg.wait_for_selector(item, timeout=15000)
            except Exception:
                check(False, f'{tag}: no list view rows ({item})')
                ctx.close()
                continue
            pg.wait_for_load_state('networkidle')
            check(list_on(), f'{tag}: the list shows first')
            if split:   # the newest shot is open beside it, the address stays the page's
                title_has(keys()[0])
                boxes = [pg.locator(q).bounding_box() for q in ('#listView', '#shotView')]
                check(boxes[0]['x'] + boxes[0]['width'] <= boxes[1]['x'] and boxes[1]['width'] > boxes[0]['width'] and not visible('.st-back'), f'{tag}: the list stands beside the shot {boxes}')
                check('?shot=' not in pg.url, f'{tag}: the first shot opens without changing the address ({pg.url})')
            check(pg.locator('#stList .st-head').count() >= 1 and pg.locator('#stList .st-shot .sig-p').count() == len(keys()), f'{tag}: the rows have a heading and a shape each')
            all_keys = keys()
            total = len(all_keys)
            check(total >= 14, f'{tag}: the sample shots are listed ({total})')
            check(overflow() <= 1, f'{tag}: list view: no horizontal overflow')
            if touch:
                small = pg.evaluate("""sel => [...document.querySelectorAll(sel)].map(e => e.getBoundingClientRect().height).filter(h => h > 0 && h < 43.5).length""",
                                    '.st-shot, #syncBtn')
                check(small == 0, f'{tag}: {small} list targets under 44 px')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'viewer-list-{dev}-{theme}.png'))

            # 2. a row opens the shot
            open_row(all_keys[0])
            title_has(all_keys[0])
            check('?shot=' in pg.url, f'{tag}: the address names the shot ({pg.url})')
            check(shot_on(), f'{tag}: the shot shows, on a phone alone')
            pg.wait_for_selector('#headCard:not([hidden])')
            check(overflow() <= 1, f'{tag}: shot view: no horizontal overflow')
            if touch:
                for sel in ('#syncBtn',) if split else ('.st-back', '.st-prev', '.st-next', '#syncBtn'):
                    bb = pg.locator(sel).bounding_box()
                    check(bb and bb['height'] >= 43.5, f'{tag}: {sel} is at least 44 px high')
            if OUT:
                pg.screenshot(path=str(OUT / f'viewer-shot-{dev}-{theme}.png'))
            # 3. next and previous follow the list
            pg.locator('.st-next').click() if not split else pg.keyboard.press('j')
            title_has(all_keys[1])
            check('?shot=' in pg.url and str(sid(all_keys[1])) in pg.url, f'{tag}: next names the second shot')
            pg.locator('.st-prev').click() if not split else pg.keyboard.press('k')
            title_has(all_keys[0])
            if dev in ('laptop', 'ipad'):   # 3b. the keys: ← → and k j step, ↑ ↓ are left to the browser, Esc goes back to the list
                shot_keys(pg, tag, all_keys, title_has, '#shotMeta', split)
                open_row(all_keys[0])
                title_has(all_keys[0])
            # 4. ‹ List: the list is back, the row marked
            to_list()
            check(list_on(), f'{tag}: ‹ List hides the shot view')
            check(pg.locator(f'{item}[data-key="{all_keys[0]}"]').get_attribute('aria-current') == 'true', f'{tag}: the opened row is marked')
            check(split or '?shot=' not in pg.url, f'{tag}: the list address has no shot ({pg.url})')
            # 4b. scrolled down: a row in the middle of the screen, then ‹ List, at the same place
            pg.evaluate('window.scrollTo(0, 400)')
            pg.wait_for_timeout(200)
            mid_key = pg.evaluate(f"""() => {{ const y = innerHeight / 2, e = [...document.querySelectorAll('{item}')]   // the row nearest the middle (a gap between cards is no row)
                                                .sort((a, b) => Math.abs((a.getBoundingClientRect().top + a.getBoundingClientRect().bottom) / 2 - y) - Math.abs((b.getBoundingClientRect().top + b.getBoundingClientRect().bottom) / 2 - y))[0];
                                              return e ? e.dataset.key : null; }}""")
            if mid_key and not split:
                before = open_row(mid_key)
                title_has(mid_key)
                to_list()
                pg.wait_for_timeout(200)
                after = pg.evaluate('scrollY')
                check(abs(after - before) <= 40, f'{tag}: ‹ List keeps the scroll ({before:.0f} -> {after:.0f})')
                check(pg.locator(f'{item}[data-key="{mid_key}"]').get_attribute('aria-current') == 'true', f'{tag}: the row opened from the middle is marked')
            elif touch and not split:
                check(False, f'{tag}: no row in the middle of the screen after scrolling')

            # 5. filter, open, Back: the search, the filter and the scroll stay
            pg.evaluate('window.scrollTo(0, 0)')
            pg.fill('#libSearch', 'Huila')
            pg.wait_for_timeout(200)
            huila = keys()
            check(0 < len(huila) < total, f'{tag}: the search narrows the list ({len(huila)} of {total})')
            if not split:   # (beside the shot the list never leaves)
                pg.evaluate('window.scrollTo(0, 200)')
                pg.wait_for_timeout(200)
                target = pg.evaluate(f"""() => {{ const e = [...document.querySelectorAll('{item}')].find(x => {{ const r = x.getBoundingClientRect(); return r.top > 60 && r.bottom < innerHeight; }});
                                                 return e ? e.dataset.key : null; }}""") or huila[0]
                before = open_row(target)
                title_has(target)
                pg.go_back()
                pg.wait_for_selector('#listView:not([hidden])')
                pg.wait_for_timeout(200)
                check(pg.locator('#libSearch').input_value() == 'Huila', f'{tag}: Back keeps the search')
                check(keys() == huila, f'{tag}: Back keeps the filtered list')
                check(abs(pg.evaluate('scrollY') - before) <= 40, f'{tag}: Back keeps the scroll ({before:.0f} -> {pg.evaluate("scrollY"):.0f})')
            pg.fill('#libSearch', '')
            pg.wait_for_timeout(200)

            # 6. sort: the menu, on every width; in any order but the newest the rows have no headings, each names its coffee
            check(visible('#libSort'), f'{tag}: the sort menu shows')
            pg.select_option('#libSort', 'time')
            pg.wait_for_timeout(200)
            t = pg.eval_on_selector_all('#stList .st-what b', "els => els.map(e => parseFloat(e.textContent))")
            check(t and t[0] == max(t), f'{tag}: the menu sorts by time, longest first {t[:3]}')
            check(pg.locator('#stList .st-head').count() == 0, f'{tag}: no coffee headings in another order')
            pg.select_option('#libSort', 'newest')
            pg.wait_for_timeout(200)
            check(keys() == all_keys, f'{tag}: back to newest first')

            # 8. Select: ticks, two of them
            pg.locator('#selectBtn').click()
            pg.wait_for_timeout(200)
            ticks = pg.locator('#stList .st-tick')
            check(ticks.count() == total, f'{tag}: Select shows a tick per shot ({ticks.count()})')
            if ticks.count() >= 2:
                ticks.nth(0).click()
                ticks.nth(1).click()
                check(pg.locator('#batchCount').inner_text() == '2 selected', f'{tag}: two ticked ({pg.locator("#batchCount").inner_text()!r})')
                beside_tick(pg, tag, item, all_keys[5], list_on, pg.go_back)
                check(pg.locator('#batchCount').inner_text() == '2 selected', f'{tag}: the taps beside the box ticked and unticked it ({pg.locator("#batchCount").inner_text()!r})')
            if touch:
                small = pg.evaluate("() => [...document.querySelectorAll('#stList .st-tickhit')].map(e => e.getBoundingClientRect()).filter(r => r.width < 43.5 || r.height < 43.5).length")
                check(small == 0, f'{tag}: {small} Select tick areas under 44 px')
            fit = pg.evaluate("() => { const l = document.getElementById('stList'), t = l.firstElementChild; return [Math.max(t.scrollWidth, t.getBoundingClientRect().width), l.clientWidth]; }")
            check(fit[0] <= fit[1] + 1, f'{tag}: with the ticks the list fits #stList ({fit[0]:.0f} of {fit[1]})')
            check(overflow() <= 1, f'{tag}: Select: no horizontal overflow')
            pg.locator('#selectBtn').click()

            # 8b. (the laptop and the iPad) the keyboard focus stays after the list is redrawn: a row ticked with Enter (Space unticks) in Select;
            # Space opens a focused row
            if dev in ('laptop', 'ipad'):
                pg.locator('#selectBtn').click()
                pg.wait_for_timeout(200)
                want = focus(f'{item}[data-key="{all_keys[0]}"]')
                pg.keyboard.press('Enter')
                pg.wait_for_timeout(200)
                check(focused() == want, f'{tag}: the row ticked with Enter keeps the focus ({focused()} not {want})')
                check(pg.locator(f'{item}[data-key="{all_keys[0]}"] .st-tick').is_checked(), f'{tag}: Enter on a row in Select ticks it')
                pg.evaluate('window.scrollTo(0, 100)')
                y = pg.evaluate('scrollY')
                pg.keyboard.press('Space')
                pg.wait_for_timeout(200)
                check(not pg.locator(f'{item}[data-key="{all_keys[0]}"] .st-tick').is_checked() and focused() == want, f'{tag}: Space on a row in Select unticks it, the focus stays')
                check(pg.evaluate('scrollY') == y, f'{tag}: Space on a row does not scroll the page ({y} -> {pg.evaluate("scrollY")})')
                pg.locator('#selectBtn').click()
                pg.wait_for_timeout(200)
                focus(f'{item}[data-key="{all_keys[1]}"]')
                pg.keyboard.press('Space')
                try:
                    title_has(all_keys[1])
                except Exception:
                    check(False, f'{tag}: Space does not open a focused row')
                if visible('#shotView'):
                    to_list()

            # 7b. a shot file opened from the list view: it opens; ‹ List shows it listed with its file tag and – in the missing cells; a click opens it, ‹ List returns
            pg.goto(rig.url('shot-viewer'))
            pg.wait_for_selector(item, timeout=15000)
            pg.locator('#filePick').set_input_files(str(LOCAL))
            title_has('999')
            to_list()
            local_row = f'{item}[data-key^="local:"]'
            check(pg.locator(f'{local_row} .st-file').count() == 1, f'{tag}: a file opened from the list is listed with its file tag')
            check(pg.locator(f'{local_row} .sig-p').count() == 1 and pg.locator(f'{local_row} [data-score]').inner_text() != '', f'{tag}: the file row has its shape and a score or a dash')
            local_key = pg.locator(local_row).first.get_attribute('data-key') or ''
            if local_key:
                open_row(local_key)
                title_has('999')
                check(shot_on(), f'{tag}: a click on the file row opens it')
                to_list()
                check(list_on(), f'{tag}: ‹ List after the file row returns to the list')

            # 7. a link to a shot opens the shot view; ‹ List shows the full list
            pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
            pg.wait_for_selector('#shotView:not([hidden])', timeout=15000)
            title_has('257')
            check(shot_on(), f'{tag}: ?shot= opens the shot view directly')
            to_list()
            check(len(keys()) == total and rig.url('shot-viewer') in pg.url, f'{tag}: ‹ List after a link shows the full list on this page ({pg.url})')
            pg.goto(rig.url('shot-viewer') + '?shot=255')   # the Telegram bot's, the Dashboard's and Analysis' links name the id
            pg.wait_for_selector('#shotView:not([hidden])', timeout=15000)
            title_has('255')
            fits_phone(pg, tag, rig.url('shot-viewer') + '?shot=shot-000255.json')
            # one shot file opened from the shot view: it opens, and ‹ List still goes to the list (not to the shot before it)
            pg.goto(rig.url('shot-viewer'))
            pg.wait_for_selector(item, timeout=15000)
            open_row(all_keys[0])
            title_has(all_keys[0])
            pg.locator('#filePick').set_input_files(str(LOCAL))
            title_has('999')
            to_list()
            check(list_on(), f'{tag}: ‹ List after a file opened from a shot shows the list')
            check(pg.locator(f'{item}[data-key^="local:"] .st-file').count() == 1, f'{tag}: the local file row is listed with its file tag')
            if w >= 1000:
                order = pg.evaluate("() => [document.querySelector('.gm-subnav').getBoundingClientRect().right, document.getElementById('syncBtn').getBoundingClientRect().left]")
                check(order[1] > order[0], f'{tag}: Sync and ⋯ come after the switch ({order})')
            # one head row (after 1.5.59): the title only for screen readers; the Shots switch (on a phone the Viewer ▾ menu), Sync and More at the right, all as tall
            head = pg.evaluate("""() => { const r = s => { const e = document.querySelector(s); const b = e.getBoundingClientRect(); return b.height ? [Math.round(b.top), Math.round(b.height), Math.round(b.left), Math.round(b.right)] : null; };
              return { subnav: r('.gm-page-head .gm-subnav'), pages: r('.st-pages > summary'), sync: r('#syncBtn'), more: r('.st-more > summary'), title: r('.gm-page-title') }; }""")
            switch = head['pages'] if not split else head['subnav']
            check((head['subnav'] is None) == (not split) and (head['pages'] is None) == (split), f'{tag}: the switch on a laptop or iPad, the Viewer menu on a phone ({head})')
            same = [switch, head['sync'], head['more']]
            check(all(x and abs(x[0] - same[0][0]) <= 1 and abs(x[1] - same[0][1]) <= 1 for x in same), f'{tag}: in the head row the switch, Sync and More are as tall as each other and level ({same})')
            check(switch and switch[3] < head['sync'][2] < head['more'][2] and head['more'][3] >= w - 60, f'{tag}: the switch, Sync and More in that order at the right ({same})')
            check(not head['title'] or head['title'][1] <= 1, f'{tag}: the title only for screen readers ({head["title"]})')
            if not split:
                pg.locator('.st-pages > summary').click()
                links = pg.eval_on_selector_all('.st-pages .st-menu a', 'els => els.map(a => [a.textContent, a.getBoundingClientRect().height, a.getBoundingClientRect().right, a.getAttribute("aria-current")])')
                check([x[0] for x in links] == ['Viewer', 'Analysis', 'Insights'] and all(x[1] >= 43.5 and x[2] <= w for x in links) and links[0][3] == 'page', f'{tag}: the Viewer menu lists the three pages, 44 px, on screen, Viewer current ({links})')
                pg.locator('.st-pages > summary').click()

            check(not errors, f'{tag}: page errors {errors[:2]}')
            ctx.close()

    # the Sync icon spins (busy) while a sync runs, on the laptop and the iPad, both themes, both pages; the requests are answered here, nothing reaches the machine
    for (dev, w, h, touch), theme, page in ((d, t, p) for d in (DEVICES[4], DEVICES[2]) for t in ('light', 'dark') for p in [x for x in ('viewer', 'analysis') if x in PARTS]):
        tag = f'sync {page} {dev} {theme}'
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch, has_touch=touch)
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        held = []
        pg.route('**/api/archive/sync/start', lambda r: r.fulfill(status=202, content_type='application/json', body='{}'))
        pg.route('**/api/archive/progress', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'state': 'done', 'result': {'created': 0}})))
        pg.goto(rig.url(f'shot-{page}'))
        try:
            pg.wait_for_selector('#stList [data-key], #rows [data-pick]', state='attached', timeout=15000)
            pg.wait_for_load_state('networkidle')   # Analysis reads the profiles once at start (from the mock machine): that one goes through
            pg.route('**/api/sync/profiles', lambda r: held.append(r))   # the Sync's is held: the button is busy meanwhile
            pg.locator('#syncBtn.st-sync').click(timeout=5000)
            pg.wait_for_function("document.getElementById('syncBtn').classList.contains('busy')", timeout=5000)
            check(pg.locator('#syncBtn').get_attribute('aria-busy') == 'true', f'{tag}: aria-busy while it runs')
            check(pg.locator('#syncBtn svg').count() == 1, f'{tag}: the icon stays while it runs')
        except Exception:
            check(False, f'{tag}: the button is not busy while the sync runs')
        for _ in range(50):
            if held:
                break
            pg.wait_for_timeout(100)
        for r in held:
            r.fulfill(status=200, content_type='application/json', body='{}')
        try:
            pg.wait_for_function("!document.getElementById('syncBtn').classList.contains('busy') && !document.getElementById('syncBtn').hasAttribute('aria-busy')", timeout=10000)
        except Exception:
            check(False, f'{tag}: still busy after the sync ended')
        ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the Shots list view and shot view work on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
