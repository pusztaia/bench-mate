"""Developer script (not a test: run_all.py skips it): the Shots pages' list view (a sortable table, cards on a phone) and shot view (‹ List, previous / next)
in a real browser on an iPhone 16 Pro Max (portrait, landscape), an iPad 10th gen and a laptop, both themes, against a temporary copy of the app with the
invented sample shots (capture_pages.Rig + sample_data.seed; the real machine, the Pi and the real data/ are never touched): Shots -> Viewer, then Shots ->
Analysis (its list view has the Compare ticks and the pins).

    python tests/check_shot_table.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: the list view comes first with the columns of its width (12 / 7) or the cards; a row opens the shot (?shot=); ‹ › follow the list; ‹ List and Back
return to the list at the same scroll place with the row marked, the search kept; a heading sorts and a second click reverses (the phone's menu there);
?shot= opens the shot directly; Select ticks; 44 px targets on a finger; no horizontal overflow; no page error; the Sync icon is busy while a sync runs.
Analysis: #view=list first, a row opens #view=shot&shot=, ‹ › and ‹ List; two ticks and Compare (2) open #view=compare, Back keeps the ticks; a fifth tick is
refused; a pin goes to the top under Pinned; #view=shot&shot= opens directly; Statistics has no list; the table with ticks and pins fits #stList.
Both (the laptop, light): the keyboard focus stays on the tick, pin, row or heading after the list is redrawn; Analysis' Sync keeps the open shot's place and
drops the tick of a shot it removed; the Viewer: a file opened from the list view is listed (file tag, – in its missing cells) and opens again.
SHOT_TABLE_PARTS=analysis (or viewer) runs one part only."""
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


FITS_JS = """() => { const vw = document.documentElement.clientWidth, t = document.querySelector('.st-title'), milk = document.querySelector('#milkBrand + .cp-open');
    const wide = [...document.querySelectorAll('#shotView *')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > vw + 1 && !e.closest('.tbl-scroll'); });
    return [document.documentElement.scrollWidth - vw, Math.round(document.getElementById('shotView').getBoundingClientRect().right - vw), Math.round(t.getBoundingClientRect().right - vw),
            t.scrollWidth > t.clientWidth ? getComputedStyle(t).textOverflow : 'fits', wide.slice(0, 3).map(e => e.tagName + (e.id ? '#' + e.id : '') + '.' + String(e.className).split(' ')[0]),
            milk ? [!document.getElementById('milkRow').hidden && milk.getBoundingClientRect().width > 0, Math.round(milk.getBoundingClientRect().right - vw)] : null]; }"""


def fits_phone(pg, tag, url):
    """The shot view of #255 (every fact, a long profile name): no sideways scroll, #shotView inside the screen, the bar's title cut with … inside it."""
    pg.goto(url)
    pg.reload()   # on Analysis only the hash would change
    pg.wait_for_selector('#shotView:not([hidden])', timeout=15000)
    pg.wait_for_function(f"(document.querySelector('.st-title')?.textContent || '').includes('#255 · {FULL_PROFILE}')", timeout=10000)
    viewer = 'shot-viewer' in url
    if viewer:   # the note's facts are on screen (the basket is the longest of them; Analysis' shot card has no facts row), and the milk row
        try:
            pg.wait_for_function("document.getElementById('shotView').innerText.includes('IMS B682TH24.5M')", timeout=10000)
        except Exception:
            check(False, f'{tag}: the seeded note facts (basket IMS B682TH24.5M) are not shown')
        try:
            pg.wait_for_selector('#milkRow:not([hidden])', timeout=10000)
        except Exception:
            check(False, f'{tag}: the milk drinks row is not shown')
    else:   # Analysis: its shot card and score are in
        pg.wait_for_selector('#shotScore:not([hidden])', timeout=10000)
    over = pg.evaluate(FITS_JS)
    if viewer:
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


def shot_keys(pg, tag, keys, title_has):
    """In the shot view of keys[0]: ↓ ↑ do not step (the browser scrolls), → and j open the next shot, ← and k the previous, Esc goes back to the list."""
    pg.locator('.st-title').click()   # the focus on the page, not on a button
    for key in ('ArrowDown', 'ArrowUp'):
        pg.keyboard.press(key)
        pg.wait_for_timeout(200)
        check(f'#{sid(keys[0])}' in pg.locator('.st-title').inner_text(), f'{tag}: {key} does not step to another shot')
    for key, want in (('ArrowRight', keys[1]), ('ArrowLeft', keys[0]), ('j', keys[1]), ('k', keys[0])):
        pg.keyboard.press(key)
        try:
            title_has(want)
        except Exception:
            check(False, f'{tag}: {key} does not open #{sid(want)}')
    pg.keyboard.press('Escape')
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
            cls = 'wide' if w >= 1180 else 'mid' if w >= 761 else 'phone'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            item = '#stList .st-card' if cls == 'phone' else '#stList .st-row'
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
            title_has = lambda key: pg.wait_for_function(f"(document.querySelector('.st-title')?.textContent || '').includes('#{sid(key)}')", timeout=10000)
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
            check(visible('#listView') and not visible('#shotView'), f'{tag}: the list view shows first, the shot view hidden')
            if cls == 'phone':
                check(pg.locator('ul.st-cards').count() == 1, f'{tag}: cards on a phone')
            else:
                n = pg.locator(f'table.st-{cls} thead th').count()
                check(n == (12 if cls == 'wide' else 7), f'{tag}: table.st-{cls} has {n} headings')
            if cls == 'wide':
                cell = pg.locator('#stList .st-row[data-key*="256"] td.wide-cut span')
                title = cell.get_attribute('title') or ''
                check(title.endswith(LONG[:200].strip()), f'{tag}: the long tasting note is the cell title ({title[:40]!r}…)')
                check(cell.evaluate('e => e.parentElement.scrollWidth > e.parentElement.clientWidth'), f'{tag}: the long tasting note is cut in its cell')
            all_keys = keys()
            total = len(all_keys)
            check(total >= 14, f'{tag}: the sample shots are listed ({total})')
            check(overflow() <= 1, f'{tag}: list view: no horizontal overflow')
            if touch:
                small = pg.evaluate("""sel => [...document.querySelectorAll(sel)].map(e => e.getBoundingClientRect().height).filter(h => h > 0 && h < 43.5).length""",
                                    '.st-row, .st-card, .st-sort, #syncBtn')
                check(small == 0, f'{tag}: {small} list targets under 44 px')
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'viewer-list-{dev}-{theme}.png'))

            # 2. a row opens the shot
            open_row(all_keys[0])
            title_has(all_keys[0])
            check('?shot=' in pg.url, f'{tag}: the address names the shot ({pg.url})')
            check(visible('#shotView') and not visible('#listView'), f'{tag}: the shot view shows, the list hidden')
            pg.wait_for_selector('#headCard:not([hidden])')
            check(overflow() <= 1, f'{tag}: shot view: no horizontal overflow')
            if touch:
                for sel in ('.st-back', '.st-prev', '.st-next', '#syncBtn'):
                    bb = pg.locator(sel).bounding_box()
                    check(bb and bb['height'] >= 43.5, f'{tag}: {sel} is at least 44 px high')
            if OUT:
                pg.screenshot(path=str(OUT / f'viewer-shot-{dev}-{theme}.png'))
            # 3. next and previous follow the list
            pg.locator('.st-next').click()
            title_has(all_keys[1])
            check('?shot=' in pg.url and str(sid(all_keys[1])) in pg.url, f'{tag}: next names the second shot')
            pg.locator('.st-prev').click()
            title_has(all_keys[0])
            if dev in ('laptop', 'ipad'):   # 3b. the keys: ← → and k j step, ↑ ↓ are left to the browser, Esc goes back to the list
                shot_keys(pg, tag, all_keys, title_has)
                open_row(all_keys[0])
                title_has(all_keys[0])
            # 4. ‹ List: the list is back, the row marked
            pg.locator('.st-back').click()
            pg.wait_for_selector('#listView:not([hidden])')
            check(not visible('#shotView'), f'{tag}: ‹ List hides the shot view')
            check(pg.locator(f'{item}[data-key="{all_keys[0]}"]').get_attribute('aria-current') == 'true', f'{tag}: the opened row is marked')
            check('?shot=' not in pg.url, f'{tag}: the list address has no shot ({pg.url})')
            # 4b. scrolled down: a row in the middle of the screen, then ‹ List, at the same place
            pg.evaluate('window.scrollTo(0, 400)')
            pg.wait_for_timeout(200)
            mid_key = pg.evaluate(f"""() => {{ const y = innerHeight / 2, e = [...document.querySelectorAll('{item}')]   // the row nearest the middle (a gap between cards is no row)
                                                .sort((a, b) => Math.abs((a.getBoundingClientRect().top + a.getBoundingClientRect().bottom) / 2 - y) - Math.abs((b.getBoundingClientRect().top + b.getBoundingClientRect().bottom) / 2 - y))[0];
                                              return e ? e.dataset.key : null; }}""")
            if mid_key:
                before = open_row(mid_key)
                title_has(mid_key)
                pg.locator('.st-back').click()
                pg.wait_for_selector('#listView:not([hidden])')
                pg.wait_for_timeout(200)
                after = pg.evaluate('scrollY')
                check(abs(after - before) <= 40, f'{tag}: ‹ List keeps the scroll ({before:.0f} -> {after:.0f})')
                check(pg.locator(f'{item}[data-key="{mid_key}"]').get_attribute('aria-current') == 'true', f'{tag}: the row opened from the middle is marked')
            elif touch:
                check(False, f'{tag}: no row in the middle of the screen after scrolling')

            # 5. filter, open, Back: the search, the filter and the scroll stay
            pg.evaluate('window.scrollTo(0, 0)')
            pg.fill('#libSearch', 'Huila')
            pg.wait_for_timeout(200)
            huila = keys()
            check(0 < len(huila) < total, f'{tag}: the search narrows the list ({len(huila)} of {total})')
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

            # 6. sort: a heading, twice (the phone: its menu)
            def times():
                if cls == 'phone':
                    return pg.eval_on_selector_all('#stList .st-c3', "els => els.map(e => parseFloat(e.textContent))")
                return pg.evaluate("""() => { const ths = [...document.querySelectorAll('#stList thead th')];
                    const at = ths.findIndex(th => th.querySelector('[data-sort="time"]'));
                    return [...document.querySelectorAll('#stList tbody tr')].map(tr => parseFloat(tr.children[at].textContent)); }""")
            if cls == 'phone':
                check(visible('#libSort'), f'{tag}: the sort menu shows on a phone')
                pg.select_option('#libSort', 'time')
                pg.wait_for_timeout(200)
                t = times()
                check(t and t[0] == max(t), f'{tag}: the menu sorts by time, longest first {t[:3]}')
                pg.select_option('#libSort', 'newest')
            else:
                check(not visible('#libSort'), f'{tag}: the sort menu is hidden beside the table')
                pg.locator('button.st-sort[data-sort="time"]').click()
                pg.wait_for_timeout(200)
                t = times()
                check(t and t[0] == max(t), f'{tag}: Time sorts longest first {t[:3]}')
                check(pg.eval_on_selector('#libSort', 'e => e.value') == 'time', f'{tag}: the phone menu follows the heading sort')
                pg.locator('button.st-sort[data-sort="time"]').click()
                pg.wait_for_timeout(200)
                t = times()
                check(t and t[0] == min(t), f'{tag}: a second click reverses {t[:3]}')
                sort_note(pg, tag, cls)
                pg.locator('button.st-sort[data-sort="newest"]').first.click()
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
                beside_tick(pg, tag, item, all_keys[5], lambda: visible('#listView') and '?shot=' not in pg.url, pg.go_back)
                check(pg.locator('#batchCount').inner_text() == '2 selected', f'{tag}: the taps beside the box ticked and unticked it ({pg.locator("#batchCount").inner_text()!r})')
            if touch:
                small = pg.evaluate("() => [...document.querySelectorAll('#stList .st-tickhit')].map(e => e.getBoundingClientRect()).filter(r => r.width < 43.5 || r.height < 43.5).length")
                check(small == 0, f'{tag}: {small} Select tick areas under 44 px')
            fit = pg.evaluate("() => { const l = document.getElementById('stList'), t = l.firstElementChild; return [Math.max(t.scrollWidth, t.getBoundingClientRect().width), l.clientWidth]; }")
            check(fit[0] <= fit[1] + 1, f'{tag}: with the ticks the list fits #stList ({fit[0]:.0f} of {fit[1]})')
            check(overflow() <= 1, f'{tag}: Select: no horizontal overflow')
            pg.locator('#selectBtn').click()

            # 8b. (the laptop and the iPad) the keyboard focus stays after the list is redrawn: a heading sorted with Enter, a row ticked with Enter (Space unticks) in Select;
            # Space opens a focused row
            if dev in ('laptop', 'ipad'):
                want = focus('button.st-sort[data-sort="time"]')
                pg.keyboard.press('Enter')
                pg.wait_for_timeout(200)
                check(focused() == want, f'{tag}: the Time heading keeps the focus after a sort ({focused()} not {want})')
                pg.locator('button.st-sort[data-sort="newest"]').first.click()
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
                    pg.locator('.st-back').click()
                    pg.wait_for_selector('#listView:not([hidden])')

            # 7b. a shot file opened from the list view: it opens; ‹ List shows it listed with its file tag and – in the missing cells; a click opens it, ‹ List returns
            pg.goto(rig.url('shot-viewer'))
            pg.wait_for_selector(item, timeout=15000)
            pg.locator('#filePick').set_input_files(str(LOCAL))
            title_has('999')
            pg.locator('.st-back').click()
            pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
            local_row = f'{item}[data-key^="local:"]'
            check(pg.locator(f'{local_row} .st-file').count() == 1, f'{tag}: a file opened from the list is listed with its file tag')
            if cls != 'phone':
                dashes = pg.eval_on_selector_all(f'{local_row} td', "els => els.filter(e => e.textContent.trim() === '–').length")
                check(dashes >= 1, f'{tag}: the file row shows – in its missing cells ({dashes})')
            local_key = pg.locator(local_row).first.get_attribute('data-key') or ''
            if local_key:
                open_row(local_key)
                title_has('999')
                check(visible('#shotView') and not visible('#listView'), f'{tag}: a click on the file row opens it')
                pg.locator('.st-back').click()
                pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
                check(not visible('#shotView'), f'{tag}: ‹ List after the file row returns to the list')

            # 7. a link to a shot opens the shot view; ‹ List shows the full list
            pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
            pg.wait_for_selector('#shotView:not([hidden])', timeout=15000)
            title_has('257')
            check(not visible('#listView'), f'{tag}: ?shot= opens the shot view directly')
            pg.locator('.st-back').click()
            pg.wait_for_selector('#listView:not([hidden])')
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
            pg.locator('.st-back').click()
            pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
            check(visible('#listView') and not visible('#shotView'), f'{tag}: ‹ List after a file opened from a shot shows the list')
            check(pg.locator(f'{item}[data-key^="local:"] .st-file').count() == 1, f'{tag}: the local file row is listed with its file tag')
            if w >= 1000:
                order = pg.evaluate("() => [document.querySelector('.gm-subnav').getBoundingClientRect().right, document.getElementById('syncBtn').getBoundingClientRect().left]")
                check(order[1] > order[0], f'{tag}: Sync and ⋯ come after the switch ({order})')
            # one head row (after 1.5.59): the title only for screen readers; the Shots switch (on a phone the Viewer ▾ menu), Sync and More at the right, all as tall
            head = pg.evaluate("""() => { const r = s => { const e = document.querySelector(s); const b = e.getBoundingClientRect(); return b.height ? [Math.round(b.top), Math.round(b.height), Math.round(b.left), Math.round(b.right)] : null; };
              return { subnav: r('.gm-page-head .gm-subnav'), pages: r('.st-pages > summary'), sync: r('#syncBtn'), more: r('.st-more > summary'), title: r('.gm-page-title') }; }""")
            switch = head['pages'] if cls == 'phone' else head['subnav']
            check((head['subnav'] is None) == (cls == 'phone') and (head['pages'] is None) == (cls != 'phone'), f'{tag}: the switch on a laptop or iPad, the Viewer menu on a phone ({head})')
            same = [switch, head['sync'], head['more']]
            check(all(x and abs(x[0] - same[0][0]) <= 1 and abs(x[1] - same[0][1]) <= 1 for x in same), f'{tag}: in the head row the switch, Sync and More are as tall as each other and level ({same})')
            check(switch and switch[3] < head['sync'][2] < head['more'][2] and head['more'][3] >= w - 60, f'{tag}: the switch, Sync and More in that order at the right ({same})')
            check(not head['title'] or head['title'][1] <= 1, f'{tag}: the title only for screen readers ({head["title"]})')
            if cls == 'phone':
                pg.locator('.st-pages > summary').click()
                links = pg.eval_on_selector_all('.st-pages .st-menu a', 'els => els.map(a => [a.textContent, a.getBoundingClientRect().height, a.getBoundingClientRect().right, a.getAttribute("aria-current")])')
                check([x[0] for x in links] == ['Viewer', 'Analysis', 'Insights'] and all(x[1] >= 43.5 and x[2] <= w for x in links) and links[0][3] == 'page', f'{tag}: the Viewer menu lists the three pages, 44 px, on screen, Viewer current ({links})')
                pg.locator('.st-pages > summary').click()

            check(not errors, f'{tag}: page errors {errors[:2]}')
            ctx.close()

    # Shots -> Analysis: the same list view, with the Compare ticks (at most 4) and the pins, and the shot view with ‹ List and ‹ › (#view=list | shot | compare | stats)
    for theme in (('light', 'dark') if 'analysis' in PARTS else ()):
        for dev, w, h, touch in DEVICES:
            tag = f'analysis {dev} {theme}'
            cls = 'wide' if w >= 1180 else 'mid' if w >= 761 else 'phone'
            ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch, has_touch=touch)
            ctx.add_init_script(c.theme_script(theme))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            item = '#stList .st-card' if cls == 'phone' else '#stList .st-row'
            keys = lambda: pg.eval_on_selector_all(item, 'els => els.map(e => e.dataset.key)')
            visible = lambda sel: pg.locator(sel).is_visible()
            overflow = lambda: pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
            fits = lambda: pg.evaluate("() => { const l = document.getElementById('stList'); return [Math.max(...[...l.children].map(t => Math.max(t.scrollWidth, t.getBoundingClientRect().width))), l.clientWidth]; }")
            def open_row(key):
                row = pg.locator(f'{item}[data-key="{key}"]')
                row.evaluate("e => e.scrollIntoView({block: 'center'})")
                pg.wait_for_timeout(100)
                y = pg.evaluate('scrollY')
                row.locator('td:not(.st-tickcell):not(.st-pincell), .st-c2').first.click()   # not on the tick or the pin
                return y
            title_has = lambda key: pg.wait_for_function(f"(document.querySelector('.st-title')?.textContent || '').includes('#{sid(key)}')", timeout=10000)
            focused = lambda: pg.evaluate("() => { const a = document.activeElement; return [a.tagName, a.dataset.key || a.dataset.sort || ''] }")
            focus = lambda sel: pg.evaluate("sel => { const e = document.querySelector(sel); e.focus(); return [e.tagName, e.dataset.key || e.dataset.sort || ''] }", sel)
            tick_box = lambda key: pg.locator(f'{item}[data-key="{key}"] .st-tick')
            ticked = lambda: pg.locator('#stList .st-tick:checked').count()

            # 1. the list view first, #view=list
            pg.goto(rig.url('shot-analysis'))
            try:
                pg.wait_for_selector(item, timeout=15000)
            except Exception:
                check(False, f'{tag}: no list view rows ({item}; #listView {"is" if pg.locator("#listView").count() else "is missing"})')
                ctx.close()
                continue
            pg.wait_for_load_state('networkidle')
            check(visible('#listView') and not visible('#shotView') and not visible('#statsView') and not visible('#compareView'), f'{tag}: the list view shows first, alone')
            check(pg.evaluate('location.hash') == '#view=list', f'{tag}: the address is #view=list ({pg.evaluate("location.hash")})')
            if cls == 'phone':
                check(pg.locator('ul.st-cards').count() == 1, f'{tag}: cards on a phone')
            else:
                n = pg.locator(f'table.st-{cls} thead th').count()
                check(n == (12 if cls == 'wide' else 7) + 2, f'{tag}: table.st-{cls} has {n} headings (with the tick and the pin)')
            all_keys = keys()
            total = len(all_keys)
            check(total >= 14, f'{tag}: the sample shots are listed ({total})')
            fit = fits()
            check(fit[0] <= fit[1] + 1, f'{tag}: the list with ticks and pins fits #stList ({fit[0]:.0f} of {fit[1]})')
            check(overflow() <= 1, f'{tag}: list view: no horizontal overflow')
            if touch:
                small = pg.evaluate("""sel => [...document.querySelectorAll(sel)].map(e => e.getBoundingClientRect()).filter(r => r.height > 0 && (r.height < 43.5)).length""",
                                    '.st-row, .st-card, .st-sort, .st-pin, #syncBtn, #viewSwitch button')
                check(small == 0, f'{tag}: {small} list targets under 44 px')
                small = pg.evaluate("() => [...document.querySelectorAll('#stList .st-tickhit')].map(e => e.getBoundingClientRect()).filter(r => r.width < 43.5 || r.height < 43.5).length")
                check(small == 0, f'{tag}: {small} Compare tick areas under 44 px')
            if w >= 1000:
                order = pg.evaluate("() => [document.querySelector('.gm-subnav').getBoundingClientRect().right, document.getElementById('syncBtn').getBoundingClientRect().left]")
                check(order[1] > order[0], f'{tag}: Sync comes after the switch ({order})')
            # one head row (after 1.5.58): Shot | Compare | Statistics at the left; Viewer | Analysis | Insights (on a phone the Analysis ▾ menu) and Sync at the right; all as tall
            head = pg.evaluate("""() => { const r = s => { const e = document.querySelector(s); const b = e.getBoundingClientRect(); return b.height ? [Math.round(b.top), Math.round(b.height), Math.round(b.left), Math.round(b.right)] : null; };
              return { views: r('#viewSwitch'), subnav: r('.gm-page-head .gm-subnav'), pages: r('.st-pages > summary'), sync: r('#syncBtn'), pad: parseFloat(getComputedStyle(document.querySelector('.shell')).paddingLeft) || 0 }; }""")
            pages = head['pages'] if cls == 'phone' else head['subnav']
            check((head['subnav'] is None) == (cls == 'phone') and (head['pages'] is None) == (cls != 'phone'), f'{tag}: the switch on a laptop or iPad, the Analysis menu on a phone ({head})')
            same = [head['views'], pages, head['sync']]
            check(all(x and abs(x[0] - same[0][0]) <= 1 and abs(x[1] - same[0][1]) <= 1 for x in same), f'{tag}: Shot | Compare | Statistics, the Shots switch and Sync in one row, as tall as each other ({same})')
            wide = pg.viewport_size['width'] >= 1000   # 1.5.160: from 1000 px the Shots switch is first, the view switch follows it
            check(pages and ((pages[3] <= head['views'][2] and head['views'][3] < head['sync'][2]) if wide else (head['views'][3] < pages[2] < head['sync'][2])), f'{tag}: the order of the view switch, the Shots switch and Sync ({same})')
            check(pg.evaluate("document.querySelector('#headActions .st-actions').getBoundingClientRect().right") >= w - 60, f'{tag}: Sync at the right edge')
            if cls == 'phone':
                pg.locator('.st-pages > summary').click()
                links = pg.eval_on_selector_all('.st-pages .st-menu a', 'els => els.map(a => [a.textContent, a.getBoundingClientRect().height, a.getBoundingClientRect().right])')
                check([x[0] for x in links] == ['Viewer', 'Analysis', 'Insights'] and all(x[1] >= 43.5 and x[2] <= w for x in links), f'{tag}: the Analysis menu lists the three pages, 44 px, on screen ({links})')
                pg.locator('.st-pages > summary').click()
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                pg.screenshot(path=str(OUT / f'analysis-list-{dev}-{theme}.png'))

            # 2. a row opens the shot; ‹ › step; ‹ List returns with the row marked and the scroll kept
            open_row(all_keys[0])
            title_has(all_keys[0])
            check(pg.evaluate('location.hash').startswith('#view=shot&shot='), f'{tag}: the address names the shot ({pg.evaluate("location.hash")})')
            check(visible('#shotView') and not visible('#listView'), f'{tag}: the shot view shows, the list hidden')
            check(overflow() <= 1, f'{tag}: shot view: no horizontal overflow')
            if touch:
                for sel in ('.st-back', '.st-prev', '.st-next'):
                    bb = pg.locator(sel).bounding_box()
                    check(bb and bb['height'] >= 43.5, f'{tag}: {sel} is at least 44 px high')
            if OUT:
                pg.screenshot(path=str(OUT / f'analysis-shot-{dev}-{theme}.png'))
            pg.locator('.st-next').click()
            title_has(all_keys[1])
            check(str(sid(all_keys[1])) in pg.evaluate('location.hash'), f'{tag}: next names the second shot')
            pg.locator('.st-prev').click()
            title_has(all_keys[0])
            if dev in ('laptop', 'ipad'):   # the keys: ← → and k j step, ↑ ↓ are left to the browser, Esc goes back to the list
                shot_keys(pg, tag, all_keys, title_has)
            else:
                pg.locator('.st-back').click()
            pg.wait_for_selector('#listView:not([hidden])')
            check(not visible('#shotView') and pg.evaluate('location.hash') == '#view=list', f'{tag}: ‹ List shows the list (#view=list)')
            if cls != 'phone':
                pg.locator('button.st-sort[data-sort="time"]').click()
                pg.wait_for_timeout(200)
                check(pg.eval_on_selector('#libSort', 'e => e.value') == 'time', f'{tag}: the phone menu follows the heading sort')
                sort_note(pg, tag, cls)
                pg.locator('button.st-sort[data-sort="newest"]').first.click()
                pg.wait_for_timeout(200)
            check(pg.locator(f'{item}[data-key="{all_keys[0]}"]').get_attribute('aria-current') == 'true', f'{tag}: the opened row is marked')
            pg.evaluate('window.scrollTo(0, 400)')
            pg.wait_for_timeout(200)
            mid_key = pg.evaluate(f"""() => {{ const y = innerHeight / 2, e = [...document.querySelectorAll('{item}')]
                                                .sort((a, b) => Math.abs((a.getBoundingClientRect().top + a.getBoundingClientRect().bottom) / 2 - y) - Math.abs((b.getBoundingClientRect().top + b.getBoundingClientRect().bottom) / 2 - y))[0];
                                              return e ? e.dataset.key : null; }}""")
            if mid_key:
                before = open_row(mid_key)
                title_has(mid_key)
                pg.locator('.st-back').click()
                pg.wait_for_selector('#listView:not([hidden])')
                pg.wait_for_timeout(200)
                after = pg.evaluate('scrollY')
                check(abs(after - before) <= 40, f'{tag}: ‹ List keeps the scroll ({before:.0f} -> {after:.0f})')
                check(pg.locator(f'{item}[data-key="{mid_key}"]').get_attribute('aria-current') == 'true', f'{tag}: the row opened from the middle is marked')
            pg.evaluate('window.scrollTo(0, 0)')

            # 2b. a tap beside the box (inside its 44 px area, or elsewhere in the table's tick cell) ticks the row and never opens the shot
            beside_tick(pg, tag, item, all_keys[5], lambda: visible('#listView') and pg.evaluate('location.hash') == '#view=list', pg.go_back)
            if tick_box(all_keys[5]).is_checked():
                tick_box(all_keys[5]).click()
                pg.wait_for_timeout(100)
            pg.evaluate('window.scrollTo(0, 0)')

            # 3. two ticks: the switch's Compare compares them; Back gives the list with both still ticked
            a, b = all_keys[0], all_keys[1]
            tick_box(a).click()
            pg.wait_for_timeout(100)
            tick_box(b).click()
            pg.wait_for_timeout(100)
            check(ticked() == 2, f'{tag}: two ticks')
            if True:
                pg.locator('#viewSwitch button[data-view="compare"]').click()
                pg.wait_for_selector('#compareView:not([hidden])', timeout=5000)
                check(pg.evaluate('location.hash') == f'#view=compare&cmp={a}%2C{b}' or pg.evaluate('location.hash') == f'#view=compare&cmp={a},{b}', f'{tag}: the address names the two ({pg.evaluate("location.hash")})')
                check(not visible('#listView'), f'{tag}: the compare view shows, the list hidden')
                pg.go_back()
                pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
                check(tick_box(a).is_checked() and tick_box(b).is_checked(), f'{tag}: Back gives the list with both still ticked')
            # 4. a fifth tick is refused
            for k in all_keys[2:4]:
                tick_box(k).click()
                pg.wait_for_timeout(100)
            fifth = all_keys[4]
            tick_box(fifth).click()
            pg.wait_for_timeout(200)
            check(not tick_box(fifth).is_checked(), f'{tag}: the fifth tick is undone')
            check(pg.locator('#status').inner_text().strip() == 'Compare takes at most 4 shots.', f'{tag}: the status says why ({pg.locator("#status").inner_text()!r})')
            check(ticked() == 4, f'{tag}: still 4 ticked')
            for k in all_keys[:4]:   # untick, so the dimming does not hide anything below
                tick_box(k).click()
                pg.wait_for_timeout(50)

            # 5. a pin: the third row goes to the top under "Pinned"
            third = all_keys[2]
            pg.locator(f'{item}[data-key="{third}"] .st-pin').click()
            pg.wait_for_timeout(400)
            check(keys()[0] == third, f'{tag}: the pinned row is first ({keys()[:2]})')
            caps = pg.eval_on_selector_all('#stList .st-group', 'els => els.map(e => e.textContent.trim())')
            check(caps == ['Pinned', 'All shots'], f'{tag}: the Pinned and All shots captions ({caps})')
            n = pg.locator('#stList ul.st-cards' if cls == 'phone' else '#stList table').count()
            check(n == 1 and pg.locator('#stList thead').count() == (0 if cls == 'phone' else 1), f'{tag}: one table (or card list) with the pins ({n})')
            check(pg.locator(f'{item}[data-key="{third}"] .st-pin').first.get_attribute('aria-pressed') == 'true', f'{tag}: the pin is pressed')
            fit = fits()
            check(fit[0] <= fit[1] + 1, f'{tag}: with a pin the list fits #stList ({fit[0]:.0f} of {fit[1]})')
            pg.locator(f'{item}[data-key="{third}"] .st-pin').first.click()   # unpin: the next device starts clean (the pins are kept on this temporary server)
            pg.wait_for_timeout(400)
            check(not pg.locator('#stList .st-group').count(), f'{tag}: unpinned, no caption')

            # 6. a link to a shot opens it directly; ‹ List shows the list on this page
            pg.goto(rig.url('shot-analysis') + '#view=shot&shot=shot-000257.json')   # on this page only the hash changes: the reload opens the link afresh
            try:
                pg.reload()
            except Exception:   # Windows: a rare net::ERR_NO_BUFFER_SPACE after many loads; once more
                pg.wait_for_timeout(1000)
                pg.reload()
            pg.wait_for_selector('#shotView:not([hidden])', timeout=15000)
            title_has('257')
            check(not visible('#listView'), f'{tag}: #view=shot&shot= opens the shot directly')
            pg.locator('.st-back').click()
            pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
            check(rig.url('shot-analysis') in pg.url, f'{tag}: ‹ List after a link stays on this page ({pg.url})')
            fits_phone(pg, tag, rig.url('shot-analysis') + '#view=shot&shot=shot-000255.json')
            pg.locator('.st-back').click()
            pg.wait_for_selector(item, timeout=15000)

            # 7. Statistics: no list
            pg.locator('#viewSwitch button[data-view="stats"]').click()
            pg.wait_for_selector('#statsView:not([hidden])', timeout=5000)
            check(not visible('#listView') and not visible('#shotView'), f'{tag}: Statistics shows no list')
            check(overflow() <= 1, f'{tag}: statistics: no horizontal overflow')
            pg.locator('#viewSwitch button[data-view="shot"]').click()
            pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
            check(pg.locator('#viewSwitch button[data-view="shot"]').get_attribute('aria-pressed') == 'true', f'{tag}: Shot in the switch goes to the list, pressed')

            # 8. (the laptop and the iPad) the keyboard focus stays on the tick, the pin and the heading after the list is redrawn; Space opens a focused row
            if dev in ('laptop', 'ipad'):
                pg.evaluate('window.scrollTo(0, 0)')
                first = all_keys[0]
                for sel, key in ((f'{item}[data-key="{first}"] .st-tick', 'Space'), (f'{item}[data-key="{first}"] .st-pin', 'Enter'), ('button.st-sort[data-sort="time"]', 'Enter')):
                    want = focus(sel)
                    for _ in range(2):   # on and off again (the tick, the pin), both ways (the sort)
                        pg.keyboard.press(key)
                        pg.wait_for_timeout(400)
                        check(focused() == want, f'{tag}: {sel} keeps the focus after {key} ({focused()} not {want})')
                pg.locator('button.st-sort[data-sort="newest"]').first.click()
                pg.wait_for_timeout(200)
                for sel in ('#stList .st-tick:checked', '#stList .st-pin[aria-pressed="true"]'):   # a tick or a pin left on when the focus was lost
                    while pg.locator(sel).count():
                        pg.locator(sel).first.click()
                        pg.wait_for_timeout(400)
                focus(f'{item}[data-key="{all_keys[1]}"]')
                pg.keyboard.press('Space')
                try:
                    title_has(all_keys[1])
                except Exception:
                    check(False, f'{tag}: Space does not open a focused row')
                if visible('#shotView'):
                    pg.locator('.st-back').click()
                    pg.wait_for_selector('#listView:not([hidden])')
            if dev == 'laptop' and theme == 'light':
                # 9. a Sync with a shot open (scrolled down): the place stays; a ticked shot the sync removed is no longer counted in Compare (n)
                a, b, gone, d = all_keys[0], all_keys[1], all_keys[2], all_keys[6]
                for k in (a, b, gone):
                    tick_box(k).click()
                    pg.wait_for_timeout(100)
                open_row(d)
                title_has(d)
                pg.wait_for_selector('#shotScore:not([hidden])', timeout=10000)   # the score strip above the chart has come: the page is settled
                pg.evaluate('window.scrollTo(0, 300)')
                pg.wait_for_timeout(200)
                y = pg.evaluate('scrollY')
                check(y > 100, f'{tag}: the shot view scrolls ({y})')
                place = lambda: pg.evaluate("document.getElementById('phaseTable').getBoundingClientRect().top")   # where the shot's table is on screen (the sync's progress line above may change scrollY)
                top = place()
                def shots_without_gone(route):
                    res = route.fetch()
                    route.fulfill(response=res, json=[r for r in res.json() if r.get('file') != gone])
                pg.route('**/api/sync/profiles', lambda r: r.fulfill(status=200, content_type='application/json', body='{}'))
                pg.route('**/api/archive/sync/start', lambda r: r.fulfill(status=202, content_type='application/json', body='{}'))
                pg.route('**/api/archive/progress', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'state': 'done', 'result': {'created': 0}})))
                pg.route('**/api/shots', shots_without_gone)
                pg.evaluate("document.getElementById('syncBtn').click()")   # not Playwright's click: it would scroll the button into view
                try:
                    pg.wait_for_function("document.getElementById('status').textContent.includes('Sync complete')", timeout=10000)
                except Exception:
                    check(False, f'{tag}: the Sync did not complete ({pg.locator("#status").inner_text()!r})')
                pg.wait_for_selector('#shotScore:not([hidden])', timeout=10000)
                pg.wait_for_timeout(400)
                after = place()
                check(abs(after - top) <= 5, f'{tag}: a Sync with a shot open keeps the place (the table at {top:.0f} -> {after:.0f}, scrollY {y:.0f} -> {pg.evaluate("scrollY"):.0f})')
                pg.locator('.st-back').click()
                pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
                check(ticked() == 2, f'{tag}: the tick of a shot the sync removed is dropped ({ticked()} ticked)')
                pg.unroute_all()

            if dev in ('laptop', 'ipad'):
                # 10. a Compare opened from a link ticks its shots; the switch's Shot after a pushed Compare or shot goes back (one Back then leaves the page)
                a, b = all_keys[0], all_keys[1]
                pg.goto('about:blank')
                pg.goto(rig.url('shot-analysis') + f'#view=compare&cmp={a},{b}')
                pg.wait_for_selector('#compareView:not([hidden])', timeout=15000)
                pg.locator('#viewSwitch button[data-view="shot"]').click()
                pg.wait_for_selector(item, timeout=5000)
                check(tick_box(a).is_checked() and tick_box(b).is_checked() and ticked() == 2, f'{tag}: a Compare opened from a link ticks its shots')
                for via in ('compare', 'stats'):
                    pg.goto('about:blank')
                    pg.goto(rig.url('shot-analysis'))
                    pg.wait_for_selector(item, timeout=15000)
                    if via == 'compare':
                        tick_box(a).click()
                        tick_box(b).click()
                        pg.locator('#viewSwitch button[data-view="compare"]').click()
                        pg.wait_for_selector('#compareView:not([hidden])', timeout=5000)
                    else:
                        open_row(a)
                        title_has(a)
                        pg.locator('#viewSwitch button[data-view="stats"]').click()
                        pg.wait_for_selector('#statsView:not([hidden])', timeout=5000)
                    n = pg.evaluate('history.length')
                    pg.locator('#viewSwitch button[data-view="shot"]').click()
                    pg.wait_for_selector('#listView:not([hidden])', timeout=5000)
                    pg.wait_for_timeout(200)
                    check(pg.evaluate('history.length') == n and pg.evaluate('location.hash') == '#view=list', f'{tag}: {via} -> Shot: no second list entry ({pg.evaluate("history.length")} after {n})')
                    pg.go_back()
                    pg.wait_for_timeout(300)
                    check(pg.url.startswith('about:blank'), f'{tag}: {via} -> Shot, then one Back leaves the page ({pg.url})')
                errors[:] = [e for e in errors if 'Access is denied for this document' not in e]   # the theme's init script on about:blank, not the page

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
            pg.wait_for_selector('#stList .st-row', timeout=15000)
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
