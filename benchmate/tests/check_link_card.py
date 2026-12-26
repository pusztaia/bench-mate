"""Developer script (not a test: run_all.py skips it): Diagnose -> Health, the connection log card, in a real browser on a laptop and a phone against a temporary copy of the app (capture_pages.py's
Rig; the real machine, the Pi and the real data/ are never touched). The route /api/link/events is answered by the script with sample events, so the card has something to show.

    python tests/check_link_card.py [OUT_DIR]      # pictures to OUT_DIR when given; exit code 1 on a failure

Also the crash dump card under it (routes answered by the script): it lists the kept dumps, Fetch posts and shows the machine's answer (a dump kept, or none on the machine).

Checks: the folded card with its summary line sits under the health check; opening it lists the events newest first with the cause and the requests; the empty log says so; a failing route says
it could not be read; no horizontal overflow; Refresh is 44 px on touch; no console error."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

DEVICES = [('laptop', 1440, 900, False), ('phone', 440, 956, True)]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)

EVENTS = {
    'events': [
        {'at': '2026-11-18T10:42:11Z', 'kind': 'gap', 'seconds': 5.6, 'cause': 'machine', 'requests': ['3× in /api/shots/*', '2× out /api/settings', '1× proxy /api/status'],
         'link': {'link': 'ble', 'rssi_dbm': -81, 'latency_ms': 480, 'latency_before_ms': 150, 'resent': 9}},
        {'at': '2026-11-18T10:30:02Z', 'kind': 'lag', 'seconds': 1.8, 'requests': ['9× in /api/live/status']},
        {'at': '2026-11-18T10:30:02Z', 'kind': 'gap', 'seconds': 4.2, 'cause': 'app', 'requests': ['9× in /api/live/status']},
        {'at': '2026-11-17T21:05:40Z', 'kind': 'stale', 'seconds': 10},
        {'at': '2026-11-17T21:05:41Z', 'kind': 'drop', 'detail': 'ConnectionResetError at machine_ws.py:319'},
    ],
    'summary': {'gap': 2, 'machine': 1, 'app': 1, 'stale': 1, 'drop': 1, 'lag': 1, 'longest_s': 5.6}, 'gap_s': 3.0, 'lag_s': 1.0,
}
EMPTY = {'events': [], 'summary': {'gap': 0, 'machine': 0, 'app': 0, 'stale': 0, 'drop': 0, 'lag': 0, 'longest_s': 0}, 'gap_s': 3.0, 'lag_s': 1.0}

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()
    for dev, w, h, touch in DEVICES:
        for mode in ('events', 'empty', 'error'):
            ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=touch, has_touch=touch)
            ctx.add_init_script(c.theme_script('light'))
            pg = ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
            pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
            status, body = (500, '{"error": "boom"}') if mode == 'error' else (200, json.dumps(EVENTS if mode == 'events' else EMPTY))
            pg.route('**/api/link/events*', lambda route, request, status=status, body=body: route.fulfill(status=status, content_type='application/json', body=body))
            posted = []

            def dump_route(route, request, posted=posted):
                if request.method == 'POST':
                    posted.append(request.url)
                    route.fulfill(status=200, content_type='application/json', body=json.dumps({'available': False, 'message': 'The machine has no crash dump: it has not crashed since the last one was cleared.'}))
                else:
                    route.fulfill(status=200, content_type='application/json', body=json.dumps({'dumps': [{'name': 'core-dump-20261118-101500.bin', 'size_bytes': 1500000, 'saved_at_utc': '2026-11-18T10:15:00Z'}]}))
            pg.route('**/api/machine/core-dump*', dump_route)
            pg.goto(rig.url('diagnose'))
            pg.wait_for_selector('#linkLog .le-sum', timeout=15000)
            card = pg.locator('#linkLog details')
            tag = f'{dev} {mode}'
            check(mode == 'error' or not card.evaluate('e => e.open'), f'{tag}: the events start folded')
            summary = pg.locator('#linkLog .le-sum').inner_text()
            if mode == 'events':
                check('2 silences' in summary and 'longest 5.6 s' in summary, f'{tag}: the summary line ({summary[:80]})')
                pg.locator('#linkLog summary').click()
                items = pg.locator('#linkLog .le-item')
                check(items.count() == 5, f'{tag}: five events ({items.count()})')
                first = items.first.inner_text()
                check('The machine was silent for 5.6 s' in first and '3× in /api/shots/*' in first, f'{tag}: the newest first, with its requests ({first[:80]})')
                check('BenchMate itself was held up' in pg.locator('#linkLog').inner_text(), f'{tag}: the BenchMate-side gap is explained')
                check('Controller link: Bluetooth, -81 dBm, 480 ms (150 ms before), 9 frames resent while it was quiet' in first, f'{tag}: the controller link is shown with the silence ({first[:200]})')
                # the crash dump card under it: folded, one kept dump; Fetch asks the machine (here: none) and says so
                pg.wait_for_selector('#supportDump details', timeout=10000)
                check('1 kept here' in pg.locator('#supportDump summary').inner_text(), f'{tag}: the crash dump card lists the kept dump')
                pg.locator('#supportDump summary').click()
                check(pg.locator('#supportDump .sd-item').count() == 1 and 'download' in (pg.locator('#supportDump .sd-item a').get_attribute('href') or ''), f'{tag}: the kept dump has a Download link')
                pg.locator('#supportDump [data-act="fetch"]').click()
                pg.wait_for_function("document.querySelector('#supportDump .sd-status').textContent.includes('no crash dump')", timeout=10000)
                check(len(posted) == 1 and posted[0].endswith('/api/machine/core-dump'), f'{tag}: Fetch posted once ({posted})')
                if touch:
                    bb = pg.locator('#supportDump [data-act="fetch"]').bounding_box()
                    check(bb['height'] >= 43.5, f'{tag}: Fetch is at least 44 px high ({bb["height"]:.0f})')
                if touch:
                    bb = pg.locator('#linkLog .le-refresh').bounding_box()
                    check(bb['height'] >= 43.5, f'{tag}: Refresh is at least 44 px high ({bb["height"]:.0f})')
            elif mode == 'empty':
                pg.locator('#linkLog summary').click()
                check('No silence' in summary and 'Nothing to show' in pg.locator('#linkLog').inner_text(), f'{tag}: the empty log says so')
            else:
                check('could not be read' in summary and 'boom' in summary, f'{tag}: a failing route says so ({summary[:80]})')
            check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{tag}: no horizontal overflow')
            check(not errors, f'{tag}: console errors: {errors[:2]}')
            if OUT and mode == 'events':
                OUT.mkdir(parents=True, exist_ok=True)
                pg.locator('#linkLog').scroll_into_view_if_needed()
                pg.screenshot(path=str(OUT / f'link-card-{dev}.png'), full_page=True)
            ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'the connection log card works on the laptop and the phone')
sys.exit(1 if failures else 0)
