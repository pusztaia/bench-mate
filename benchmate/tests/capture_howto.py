"""Developer script (not a test: run_all.py skips it): the pictures of docs/manual/how-to.md, made with INVENTED data against a temporary copy of the app and the mock machine
(capture_pages.py's Rig; the real machine, the Pi and the real data/ are never touched).

    python tests/capture_howto.py OUT_DIR    # howto-rate-shot.png, howto-start-shot.png, howto-add-coffee.png, howto-pid.png, howto-backup.png (light theme)"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

PID = '58.397,1.027,249.055,0.23'


def seed_pid(rig):
    data = rig.copy / 'data'
    rows = [{'started_at_utc': f'2026-12-{i + 10:02d}T07:00:00Z', 'finished_at_utc': f'2026-12-{i + 10:02d}T07:02:00Z', 'mode': 'brew', 'target_c': 93.0, 'start_c': 24.0 + i, 'peak_c': 93.6 + i / 10,
             'overshoot_c': 0.6 + i / 10, 'settle_s': 38 + 2 * i, 'total_s': 130, 'from_start': True, 'hp_avg': 40.0, 'hp_max': 100.0, 'hp_saturated_s': 85,
             'rest': {'sd': 0.3, 'p2p': 1.2, 'mean_error': 0.1, 'hp_avg': 5.0, 'n': 60}, 'pid': PID} for i in range(6)]
    (data / 'heatups.json').write_text(json.dumps(rows), encoding='utf-8')
    flushes = [{'started_at_utc': f'2026-12-24T09:{i * 10:02d}:00Z', 'duration_s': 8.0 + i, 'target_c': 93.0, 'pre_c': 93.0, 'min_c': 88.5, 'drop_c': 4.5, 'recover_s': 28 + 3 * i,
                'settle_s': 40 + 4 * i, 'overshoot_c': 0.4 + i / 5, 'hp_avg': 70.0, 'hp_saturated_s': 20 + i, 'pid': PID} for i in range(4)]
    (data / 'flushes.json').write_text(json.dumps(flushes), encoding='utf-8')
    (data / 'pid-history.json').write_text(json.dumps([{'pid': PID, 'seen_at_utc': '2026-12-01T06:00:00Z', 'source': 'settings'}]), encoding='utf-8')


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    with c.Rig() as rig, sync_playwright() as p:
        seed_pid(rig)
        urllib.request.urlopen(urllib.request.Request(rig.url('index').rsplit('/', 1)[0] + '/api/settings', method='POST', data=json.dumps({'gaggimate_host': rig.machine.host}).encode(),
                               headers={'Content-Type': 'application/json'}), timeout=10).read()
        browser = p.chromium.launch()

        def page(w, h):
            ctx = browser.new_context(viewport={'width': w, 'height': h})
            ctx.add_init_script(c.theme_script('light'))
            return ctx.new_page()

        pg = page(1100, 1250)   # Rate a shot: the Viewer with the rating row, the result and the chart
        pg.goto(rig.url('shot-viewer') + '?shot=shot-000257.json')
        pg.wait_for_timeout(3500)
        box = pg.locator('#notesCard').bounding_box()   # the rating row (1.6.17: under the chart)
        pg.screenshot(path=str(out / 'howto-rate-shot.png'), clip={'x': box['x'] - 16, 'y': box['y'] - 12, 'width': box['width'] + 32, 'height': box['height'] + 24}, full_page=True)
        pg.close()

        pg = page(1000, 640)   # Start a shot: the question before the shot (else the mode question)
        pg.goto(rig.url('index'))
        pg.wait_for_timeout(5000)
        pg.click('#shotBtn')
        pg.wait_for_timeout(700)
        if not pg.locator('dialog.gm-confirm[open]').count():
            pg.evaluate("[...document.querySelectorAll('#modeBar .mode-btn')].find(b => /steam/i.test(b.textContent)).click()")
            pg.wait_for_timeout(500)
        pg.screenshot(path=str(out / 'howto-start-shot.png'))
        pg.close()

        pg = page(1100, 900)   # Add a coffee: the New bean window
        pg.goto(rig.url('beans'))
        pg.wait_for_timeout(2500)
        pg.click('#newBtn')
        pg.wait_for_timeout(800)
        pg.screenshot(path=str(out / 'howto-add-coffee.png'))
        pg.close()

        pg = page(1300, 1000)   # Look at the PID: the heat-ups and the flushes
        pg.goto(rig.url('diagnose'))
        pg.wait_for_timeout(2500)
        pg.click('#tabBtnPid')
        pg.wait_for_timeout(2500)
        for sel in ('#pidHeatups > summary', '#pidFlushes > summary'):
            if pg.locator(sel).count():
                pg.click(sel)
        pg.wait_for_timeout(600)
        pg.screenshot(path=str(out / 'howto-pid.png'), clip={'x': 0, 'y': 0, 'width': 1300, 'height': 1400})   # up to the advice; the simulator below is not the point
        pg.close()

        pg = page(1100, 700)   # Back up and restore
        pg.goto(rig.url('diagnose'))
        pg.wait_for_timeout(2500)
        pg.click('#tabBtnBackup')
        pg.wait_for_timeout(1500)
        box = pg.locator('#backup').bounding_box()   # the top of the card: the mock machine cannot answer the numbering check below it
        pg.screenshot(path=str(out / 'howto-backup.png'), clip={'x': box['x'], 'y': box['y'], 'width': box['width'], 'height': 232})
        browser.close()


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
