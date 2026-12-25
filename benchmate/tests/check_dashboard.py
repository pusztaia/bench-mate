"""Developer script (not a test: run_all.py skips it): the Dashboard's states in a real browser on a phone, an iPad and a laptop, against the local mock machine
(capture_pages.py's Rig: a temporary copy of the app, the mock on 127.0.0.1, test mode; the real GaggiMate, the Pi and the real data/ are never touched).

    python tests/check_dashboard.py [OUT_DIR]        # pictures to OUT_DIR when given; exit code 1 on a failure

It drives the MOCK's status (standby, heating, a running shot, the shot ending) and checks what the page shows: the state banner, the lanes' share, the last-shot card and
its dismiss button, no horizontal overflow, no console errors, and on the phone the control dock at the bottom of the screen (slim, Start / Stop at least 44 px, the
modes at least 44 px, the end of the page not hidden behind it)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
DEVICES = [('phone', 440, 956, True), ('ipad', 820, 1180, True), ('laptop', 1440, 900, False)]
failures = []
check = lambda cond, what: None if cond else failures.append(what)


def settle(pg, ms=2600):
    pg.wait_for_timeout(ms)


with c.Rig() as rig, sync_playwright() as p:
    machine = rig.machine
    browser = p.chromium.launch()
    for dev, w, h, touch in DEVICES:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=touch and w < 700, has_touch=touch)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
        pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' else None)
        word = lambda: pg.locator('#tempStateWord').inner_text()   # the state stands in the temperature gauge
        grid = lambda: pg.evaluate("document.getElementById('liveGrid').dataset.dash")
        shot = lambda name: pg.screenshot(path=str(OUT / f'{dev}-{name}.png'), full_page=False) if OUT else None
        OUT and OUT.mkdir(parents=True, exist_ok=True)

        # standby
        machine.state.update({'m': 0, 'process': None, 'sys': {'s': 'ready'}, 'ct': 41.2, 'tt': 0})
        pg.goto(rig.url('index'))
        settle(pg)
        check(word() == 'Standby' and grid() == 'standby', f'{dev}: standby shows Standby (got {word()!r}, {grid()!r})')
        order = lambda sel: pg.evaluate("(sel) => [...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.top / 20), r.left, e.dataset.ro || e.id]; }).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2])", sel)
        check(order('.instrument[data-ro]') == ['temp', 'pressure', 'flow', 'weight'] and order('.meters .meter') == ['heaterMeter', 'pumpMeter', 'puckMeter', 'waterMeter'], f'{dev}: the readouts are not in the one order in standby: {order(".instrument[data-ro]")} {order(".meters .meter")}')
        check('41.2' in pg.locator('#stateDetail').inner_text(), f'{dev}: the temperature is in the banner')
        if dev != 'laptop':   # 1.6.15: with the Telegram lamp lit the top bar still ends on the screen (the gear was cut off on an iPad)
            pg.evaluate("() => { const l = document.querySelector('.gm-lamp-telegram'); if (l) { l.hidden = false; l.dataset.state = 'on'; } }")
            for vw, vh in ((w, h), (h, w)) if dev == 'ipad' else ((w, h),):
                pg.set_viewport_size({'width': vw, 'height': vh})
                pg.wait_for_timeout(400)
                gear = pg.locator('#settingsBtn').bounding_box()
                check(gear is None or gear['x'] + gear['width'] <= vw + 0.5, f'{dev} {vw}x{vh}: the settings gear is cut off by the screen')
                check(pg.evaluate('document.documentElement.scrollWidth <= innerWidth + 0.5'), f'{dev} {vw}x{vh}: the top bar makes the page scroll sideways')
            pg.set_viewport_size({'width': w, 'height': h})
            pg.evaluate("() => { const l = document.querySelector('.gm-lamp-telegram'); if (l) l.hidden = true; }")
            pg.wait_for_timeout(300)
        check(pg.locator('#tempStateWord').is_visible() and pg.locator('#stateBanner').is_hidden(), f'{dev}: the state is in the gauge, no banner')
        # 1.6.17: the last shot beside (under) the gauges, with its figures and chart; Live graphs and Last shot swap the panel; the others as tiles
        pg.wait_for_selector('#showLast:not([hidden])', timeout=10000)
        check(pg.locator('.history-card').is_visible() and pg.locator('#lastCard').is_hidden(), f'{dev}: the live graphs show first')
        pg.locator('#showLast').click()
        pg.wait_for_selector('#lastChart svg', timeout=10000)
        check(pg.locator('#lastCard').is_visible() and pg.locator('.history-card').is_hidden() and pg.locator('#lastHead .gm-fig').count() == 5, f'{dev}: Last shot shows the last shot')
        check('shot=' in pg.locator('#lastOpen').get_attribute('href') and pg.locator('#recentShots').is_visible() == (pg.locator('#recentShots .recent-tile').count() > 0), f'{dev}: a link to the shot; no empty row of recent shots')
        pg.locator('#showLive').click()
        check(pg.locator('.history-card').is_visible() and pg.locator('#lastCard').is_hidden() and pg.evaluate("document.activeElement.id") == 'showLast', f'{dev}: Live graphs shows the graphs')
        check(pg.locator('#liveDot').is_visible() and pg.locator('#statusLine').is_hidden(), f'{dev}: the live dot is in the gauge, no Live line')
        check(pg.locator('#postShot').is_hidden(), f'{dev}: no last-shot card yet')
        check(pg.locator('#timeInstrument').count() == 0, f'{dev}: no time readout of its own (1.5.157: the time is in the Graphs head and on the Stop button)')
        check(pg.locator('#stateGrid').is_visible(), f'{dev}: the machine facts show while no shot runs')
        shot('1-standby')

        if dev == 'laptop':   # 1.6.5: the wheel over the graphs zooms the time axis; a double click shows it all
            pg.wait_for_function("!document.getElementById('historyRange').textContent.startsWith('Waiting')", timeout=15000)
            box = pg.locator('#plot-pf').bounding_box()
            pg.mouse.move(box['x'] + box['width'] * 0.6, box['y'] + box['height'] / 2)
            scrolled = pg.evaluate('window.scrollY')
            pg.mouse.wheel(0, -300)
            pg.wait_for_timeout(300)
            check(pg.locator('#historyRange').inner_text().startswith('zoomed'), f'{dev}: the wheel over the graphs zooms (got {pg.locator("#historyRange").inner_text()!r})')
            check(pg.evaluate('window.scrollY') == scrolled, f'{dev}: the page does not scroll under the wheel')
            pg.mouse.dblclick(box['x'] + box['width'] * 0.6, box['y'] + box['height'] / 2)
            pg.wait_for_timeout(300)
            check(not pg.locator('#historyRange').inner_text().startswith('zoomed'), f'{dev}: a double click shows the whole window again')
            # 1.6.6: the lamp in the top bar is the way to the machine's own address (the proxy is off here), with its state
            lamp = pg.locator('a.gm-lamp-machine')
            pg.wait_for_function("document.querySelector('a.gm-lamp-machine')?.dataset.state")
            href = lamp.get_attribute('href') or ''
            check(href.startswith('http://127.0.0.1:') and lamp.get_attribute('target') == '_blank' and lamp.get_attribute('data-state') == 'on', f'{dev}: the top lamp links to the machine and is green (got {href!r})')
            pg.goto(rig.url('diagnose'))
            pg.wait_for_function("document.getElementById('gmOwnUi')?.dataset.state")
            own = pg.locator('#gmOwnUi')
            check(own.is_visible() and own.get_attribute('href') == href and pg.locator('#fwOwnUi').get_attribute('href') == href, f'{dev}: the Diagnose head and the Firmware card link to the same address with a lamp')
            pg.goto(rig.url('index'))
            settle(pg)

        if dev == 'laptop':   # the mode buttons top the gauge card, Start shot its foot, the top bar's lamps are icons only
            for width, height in ((w, h), (1100, h), (1180, 820), (1180, 760), (2560, 1440), (3840, 2160)):   # the last two: a 4K monitor at 150 % and at 100 %
                pg.set_viewport_size({'width': width, 'height': height})
                pg.wait_for_timeout(600)
                bar, gauges, btn, chart = (pg.locator(s).bounding_box() for s in ('#modeBar', '.instruments', '#shotBtn', '.history-card'))
                check(0 <= bar['x'] - gauges['x'] <= 24 and abs(gauges['width'] - bar['width'] - 2 * (bar['x'] - gauges['x'])) <= 3 and 0 <= bar['y'] - gauges['y'] <= 24, f'{dev} {width}: the mode bar tops the gauge card (bar {bar}, gauges {gauges})')
                if width >= 2400:   # (1.5.155) the page grows with a 4K window: the content is wider than 1440 px, nothing runs off the screen
                    page_w = pg.evaluate("[document.querySelector('main').getBoundingClientRect().width, document.documentElement.scrollWidth - document.documentElement.clientWidth]")
                    check(page_w[0] >= 2200 and page_w[1] <= 0, f'{dev} {width}: the content is {page_w[0]:.0f} px wide, overflow {page_w[1]}')
                over = pg.evaluate("(e => e.scrollHeight - e.clientHeight)(document.querySelector('.instruments'))")
                check(over <= 0, f'{dev} {width}x{height}: the gauge card shows all of its content ({over}px do not fit)')
                check(abs(btn['x'] - gauges['x']) <= 20 and btn['x'] + btn['width'] <= gauges['x'] + gauges['width'] and btn['y'] > bar['y'] + bar['height'] and btn['y'] + btn['height'] <= gauges['y'] + gauges['height'] + 1, f'{dev} {width}: Start shot is the foot of the gauge card (button {btn}, card {gauges})')
                top = pg.evaluate("document.querySelector('.dash-top').getBoundingClientRect().height")
                check(top <= 1 and pg.locator('.shot-strip #modeResult').count() == 1, f'{dev} {width}: no empty head row ({top:.0f}px), the result line is in the Graphs head')

                clipped = pg.evaluate("[...document.querySelectorAll('#modeBar .mode-btn')].filter(b => b.scrollWidth > b.clientWidth).length")
                check(clipped == 0, f'{dev} {width}: every mode word fits its button ({clipped} do not)')
                for lamp in pg.locator('.gm-lamp:visible').all():
                    check(lamp.bounding_box()['width'] <= 64, f'{dev} {width}: a lamp is compact ({lamp.bounding_box()["width"]:.0f}px)')
            pg.set_viewport_size({'width': 1000, 'height': h})
            pg.wait_for_timeout(600)
            check(pg.locator('.control-row #modeBar').count() == 1 and pg.locator('.control-row #shotBtn').count() == 1 and pg.locator('.live-head #modeResult').count() == 1, f'{dev} 1000: the mode bar and Start shot are back in the control row')
            pg.set_viewport_size({'width': w, 'height': h})
            pg.wait_for_timeout(600)

        # Brew, below the target: heating
        machine.state.update({'m': 1, 'ct': 80.0, 'tt': 93.0})
        settle(pg)
        check(word() == 'Heating' and grid() == 'heating', f'{dev}: heating (got {word()!r})')
        # the pictogram is not redrawn with every status (it blinked: a textContent write per second made btn-icons.js draw it again)
        pg.evaluate("document.querySelector('#shotBtn svg').dataset.mark = '1'")
        settle(pg)
        check(pg.evaluate("document.querySelector('#shotBtn svg')?.dataset.mark === '1'"), f'{dev}: the Start shot pictogram stays while the status updates (no blink)')
        # the machine facts are not drawn again with every status either (the warning triangles blinked on an iPhone)
        pg.evaluate("document.querySelector('#stateGrid').firstElementChild.dataset.mark = '1'")
        settle(pg)
        check(pg.evaluate("document.querySelector('#stateGrid').firstElementChild?.dataset.mark === '1'"), f'{dev}: the machine facts stay while the status updates (no blink)')
        check('80.0' in pg.locator('#stateDetail').inner_text() and '93.0' in pg.locator('#stateDetail').inner_text(), f'{dev}: heating shows both temperatures')
        if dev == 'phone':
            dock = pg.locator('.control-row').bounding_box()
            check(not pg.locator('.gm-nav').is_visible() and abs(dock['y'] + dock['height'] - h) <= 1.5 and dock['height'] <= 62, f'{dev}: a slim dock at the very bottom, no tab bar (bottom {dock["y"] + dock["height"]:.0f}, height {dock["height"]:.0f})')
            pg.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
            pg.wait_for_timeout(300)
            foot = pg.locator('.footer').bounding_box(); dock = pg.locator('.control-row').bounding_box()
            check(foot['y'] + foot['height'] <= dock['y'] + 2, f'{dev}: the end of the page is not hidden behind the dock (footer bottom {foot["y"] + foot["height"]:.0f}, dock top {dock["y"]:.0f})')
            pg.evaluate('window.scrollTo(0, 0)')
        shot('2-heating')
        pg.locator('#showLast').click()   # a shot shows the graphs whatever was chosen
        check(pg.locator('#lastCard').is_visible(), f'{dev}: Last shot brings the panel back')

        # a shot runs
        machine.state.update({'m': 1, 'ct': 93.0, 'tt': 93.0, 'cw': 12.5, 'p': 'Huila lever', 'process': {'a': 1, 's': 'brew', 'l': 'Gentle Ramp', 'e': 14200, 'u': 0}})
        settle(pg)
        check(word() == 'Brewing' and grid() == 'brewing', f'{dev}: brewing (got {word()!r})')
        check('Gentle Ramp' in pg.locator('#stateDetail').inner_text(), f'{dev}: the phase is in the banner')
        check(pg.locator('#shotBtn').inner_text().startswith('Stop'), f'{dev}: the shot button is Stop while a shot runs')
        if dev == 'phone':
            dock = pg.locator('.control-row').bounding_box()
            check(abs(dock['y'] + dock['height'] - h) <= 1.5, f'{dev}: the dock takes the place of the tab bar while a shot runs (dock bottom {dock["y"] + dock["height"]:.0f}, screen {h})')
            check(dock['x'] <= 0.5 and abs(dock['width'] - w) <= 1, f'{dev}: the dock spans the width')
            stop = pg.locator('#shotBtn').bounding_box()
            check(stop['height'] >= 43.5 and stop['width'] >= 47.5, f'{dev}: Stop is at least 44 px ({stop["width"]:.0f}x{stop["height"]:.0f})')
            for b in pg.locator('#modeBar .mode-btn').all():
                bb = b.bounding_box()
                check(bb['height'] >= 43.5 and bb['width'] >= 43.5, f'{dev}: a mode button is at least 44 px ({bb["width"]:.0f}x{bb["height"]:.0f})')
            pg.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
            pg.wait_for_timeout(300)
            foot = pg.locator('.footer').bounding_box(); dock = pg.locator('.control-row').bounding_box()
            check(foot['y'] + foot['height'] <= dock['y'] + 2, f'{dev}: the end of the page is not hidden behind the dock (footer bottom {foot["y"] + foot["height"]:.0f}, dock top {dock["y"]:.0f})')
            pg.evaluate('window.scrollTo(0, 0)')
        # the readouts while a shot runs: pressure, flow, weight lead, the temperature last
        box = lambda ro: pg.locator(f'.instrument[data-ro="{ro}"]').bounding_box()
        pr, fl, we, te = (box(k) for k in ('pressure', 'flow', 'weight', 'temp'))
        check('14.2' in pg.locator('#shotElapsed').inner_text() and '14.2' in pg.locator('#shotBtn').inner_text(), f'{dev}: the shot time is in the Graphs head and on the Stop button')
        check(pg.locator('.lane-pf #shotResistance').count() == 1 and pg.locator('.shot-strip #shotResistance').count() == 0, f'{dev}: the puck resistance is with the pressure and flow header, not in the Graphs head')
        check(pg.locator('.history-card').is_visible() and pg.locator('#lastCard').is_hidden() and pg.locator('#recentShots').is_hidden(), f'{dev}: while a shot runs the live graphs show, not the last shot')
        check(pg.locator('#stateGrid').is_hidden(), f'{dev}: no machine facts while a shot runs and nothing is wrong')
        if dev == 'laptop':
            check(all(abs(b['y'] - pr['y']) < 2 for b in (fl, we)) and pr['x'] < fl['x'] < we['x'] and pr['y'] > te['y'] + 40 and te['width'] > 1.8 * pr['width'], f'{dev}: temperature across the card (1.6.14), pressure | flow | weight in one row under it')
        elif dev == 'ipad':
            check(all(abs(b['y'] - pr['y']) < 2 for b in (fl, we)) and te['x'] < pr['x'] < fl['x'] < we['x'], f'{dev}: the temperature ring at the left, pressure, flow, weight in one row beside it (1.6.17)')
        else:
            check(te['x'] < pr['x'] and pr['y'] < fl['y'] < we['y'] and all(abs(b['x'] - pr['x']) < 2 for b in (fl, we)), f'{dev}: the temperature ring at the left, pressure, flow, weight as rows beside it (1.6.17)')
        reading = lambda sel: pg.evaluate("(sel) => [...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.top / 20), r.left, e.dataset.ro || e.id]; }).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2])", sel)
        check(reading('.instrument[data-ro]') == ['temp', 'pressure', 'flow', 'weight'], f'{dev}: the big readouts read temperature, pressure, flow, weight while a shot runs: {reading(".instrument[data-ro]")}')
        check(reading('.meters .meter') == ['heaterMeter', 'pumpMeter', 'puckMeter', 'waterMeter'], f'{dev}: the small meters read heater, pump, puck flow, water while a shot runs: {reading(".meters .meter")}')
        for name, bb in (('pressure', pr), ('flow', fl), ('weight', we), ('temperature', te)):
            check(bb is None or bb['x'] + bb['width'] <= w + 1, f'{dev}: the {name} readout stays inside the screen')
        if dev == 'laptop':   # during a shot the card holds six rows: still all of them
            over = pg.evaluate("(e => e.scrollHeight - e.clientHeight)(document.querySelector('.instruments'))")
            check(over <= 0, f'{dev} brewing: the gauge card shows all of its content ({over}px do not fit)')
            pg.set_viewport_size({'width': 1180, 'height': 760})   # an iPad sideways in its browser (1.5.156): the card with the facts and Stop still fits
            pg.wait_for_timeout(600)
            over = pg.evaluate("(e => e.scrollHeight - e.clientHeight)(document.querySelector('.instruments'))")
            check(over <= 0, f'{dev} brewing at 1180x760: the gauge card shows all of its content ({over}px do not fit)')
            pg.set_viewport_size({'width': w, 'height': h})
            pg.wait_for_timeout(600)
        shot('3-brewing')

        # the shot ends: the card, with the figures of the shot we watched
        machine.state.update({'process': None})
        settle(pg)
        check(pg.locator('#postShot').is_visible(), f'{dev}: the last-shot card appears when the shot ends')
        figs = pg.locator('#postFigs').inner_text()
        check('14.2' in figs and '12.5' in figs, f'{dev}: the card has the time and the yield of the shot (got {figs!r})')
        check(pg.locator('#postOpen').get_attribute('href').startswith('shot-viewer.html'), f'{dev}: a link to the Viewer')
        check(pg.locator('#postMilk').get_attribute('href') == 'milk.html#log', f'{dev}: a Log a drink link that only opens Milk')
        shot('4-post-shot')
        pg.locator('#showLive').click()
        pg.wait_for_timeout(300)
        chart, card = pg.locator('#historyChart').bounding_box(), pg.locator('.history-card').bounding_box()
        check(chart['y'] + chart['height'] <= card['y'] + card['height'] + 1, f'{dev}: with the finished shot card the graphs stay inside their card ({chart}, {card})')
        pg.locator('#showLast').click()
        pg.wait_for_timeout(300)
        foot, card = pg.locator('.last-foot').bounding_box(), pg.locator('#lastCard').bounding_box()
        check(foot['y'] + foot['height'] <= card['y'] + card['height'], f'{dev}: with the finished shot card the last shot keeps its buttons inside ({foot}, {card})')
        if dev == 'laptop':   # the card must not squeeze the gauge card: Start shot (sticky) covered the heat-up fact
            size = pg.viewport_size
            for w, h in ((1440, 900), (1280, 720), (1100, 700)):
                pg.set_viewport_size({'width': w, 'height': h})
                pg.wait_for_timeout(300)
                m = pg.evaluate("() => ({ foot: Math.max(...[...document.querySelectorAll('#stateBody .state-item')].filter(e => e.offsetHeight).map(e => e.getBoundingClientRect().bottom)), start: document.getElementById('shotBtn').getBoundingClientRect().top, chart: document.getElementById('lastChart').scrollHeight - document.getElementById('lastChart').clientHeight })")
                check(pg.locator('#postShot').is_visible() and m['foot'] <= m['start'] and m['chart'] <= 1, f'{dev} {w}x{h}: with the finished shot card Start shot covers no fact {m}')
            pg.set_viewport_size(size)
            pg.wait_for_timeout(300)
        pg.locator('#postShotClose').click()
        pg.wait_for_timeout(300)
        check(pg.locator('#postShot').is_hidden(), f'{dev}: the card can be dismissed')

        over = pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        check(over <= 1, f'{dev}: no horizontal overflow ({over}px)')
        check(not [e for e in errors if 'Failed to load resource' not in e], f'{dev}: console errors: {errors[:2]}')
        ctx.close()

    # a phone sideways (1.6.17): the readouts and the graphs beside them are inside the screen together
    machine.state.update({'m': 1, 'ct': 93.0, 'tt': 93.0, 'process': None, 'sys': {'s': 'ready'}})
    pg = browser.new_context(viewport={'width': 956, 'height': 440}, is_mobile=True, has_touch=True).new_page()
    pg.goto(rig.url('index'))
    settle(pg)
    boxes = [pg.locator(q).bounding_box() for q in ('.instruments', '.history-card')]
    check(boxes[0]['x'] + boxes[0]['width'] <= boxes[1]['x'] and all(b['y'] + b['height'] <= 441 for b in boxes) and pg.locator('#tempStateWord').is_visible(), f'sideways phone: readouts and graphs side by side in one screen {boxes}')
    browser.close()
print('\n'.join(failures) if failures else 'the Dashboard states work on the phone, the iPad and the laptop')
sys.exit(1 if failures else 0)
