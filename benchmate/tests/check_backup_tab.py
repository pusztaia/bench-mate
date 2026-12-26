"""Developer script (not a test: run_all.py skips it): Diagnose -> Update and backup in a real browser on a laptop and a phone against a temporary copy of the app (capture_pages.py's Rig; the real machine,
the Pi and the real data/ are never touched). The routes /api/machine-backup* are answered by the script, so nothing is read from or written to any machine.

    python tests/check_backup_tab.py [OUT_DIR]      # pictures to OUT_DIR when given; exit code 1 on a failure

Checks: Update and backup opens by the old #backup address; the backups are listed with their counts; Back up now posts, with a sync before it when ticked; Restore shows the plan with the new things ticked;
nothing is posted until the confirmation is accepted; the restore is posted with confirm true and exactly the ticked parts; a cancelled confirmation posts nothing; the results show; the touch
targets are 44 px; no horizontal overflow; no console error."""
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

NAME = 'machine-backup-20261118-101500.zip'
LIST = {'backups': [{'name': NAME, 'created_at_utc': '2026-11-18T10:15:00Z', 'size_bytes': 2097152, 'counts': {'profiles': 3, 'settings': 90, 'machine_profiles': 0, 'shots': 40}, 'warnings': []}],
        'groups': [], 'never_saved': ['wifiPassword'], 'archive_shots': 40, 'max_backups': 50}
PLAN = {'name': NAME, 'manifest': {'created_at_utc': '2026-11-18T10:15:00Z'},
        'profiles': [{'id': 'a', 'label': 'Kenya', 'status': 'new'}, {'id': 'b', 'label': 'House', 'status': 'same'}, {'id': 'c', 'label': 'Old', 'status': 'different'}],
        'groups': [{'id': 'tuning', 'label': 'PID and pump', 'description': '', 'in_backup': 4, 'changes': [{'key': 'pid', 'now': '1,1,1,1', 'backup': '30,0.2,340,0.2'}]},
                   {'id': 'display', 'label': 'Display and lights', 'description': '', 'in_backup': 5, 'changes': []}],
        'machine_profiles': [], 'notes': {'in_backup': 40, 'on_machine': 0, 'ids': []},
        'shots': {'archived': 40, 'machine_now': 1, 'machine_next_id': 2, 'backup_next_id': 41}}
MADE = {'ok': True, 'name': 'machine-backup-20261118-120000.zip', 'counts': {'profiles': 3, 'settings': 90, 'machine_profiles': 0, 'shots': 40}, 'warnings': []}
NUMBERING = {'restarted': True, 'offset': 0, 'epochs': [], 'machine_next_id': 2, 'machine_shots': 2, 'archive_max_id': 346, 'clashes': [1], 'clash_count': 2, 'proposed_offset': 400, 'first_new_id': 400}
CONTINUES = {**NUMBERING, 'restarted': False, 'offset': 400, 'epochs': [{'started_at_utc': '2026-11-18T10:00:00Z'}], 'clashes': [], 'clash_count': 0}
RESTORED = {'ok': True, 'results': [{'part': 'profile', 'item': 'Kenya', 'ok': True, 'message': 'written'}, {'part': 'settings', 'item': 'PID and pump', 'ok': True, 'message': '4 of 4 settings now match'}]}

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()
    for dev, w, h, touch in DEVICES:
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=touch, has_touch=touch)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors, posts = [], []
        state = {'restarted': True}
        pg.on('pageerror', lambda e, errors=errors: errors.append(str(e)))
        pg.on('console', lambda m, errors=errors: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)

        def handle(route, request, posts=posts, state=state):
            url, method = request.url, request.method
            body = json.loads(request.post_data) if request.post_data else None
            if method == 'POST':
                posts.append((url.split('/api/', 1)[1], body))
            if url.endswith('/api/shot-numbering') and method == 'GET':
                data = NUMBERING if state['restarted'] else CONTINUES
            elif url.endswith('/api/shot-numbering/start'):
                state['restarted'] = False
                data = {'ok': True, 'offset': 400}
            elif url.endswith('/api/machine-backup') and method == 'GET':
                data = LIST
            elif url.endswith('/api/machine-backup') and method == 'POST':
                data = MADE
            elif url.endswith('/api/machine-backup/plan'):
                data = PLAN
            elif url.endswith('/api/machine-backup/restore'):
                data = RESTORED
            elif url.endswith('/api/sync'):
                data = {'ok': True}
            else:
                return route.continue_()
            route.fulfill(status=200, content_type='application/json', body=json.dumps(data))
        pg.route('**/api/machine-backup**', handle)
        pg.route('**/api/sync', handle)
        pg.route('**/api/shot-numbering**', handle)
        pg.goto(rig.url('diagnose') + '#backup')
        pg.wait_for_selector('#backupList .mb-item', timeout=15000)
        check(pg.locator('#tabBtnUpdate').get_attribute('aria-selected') == 'true' and pg.locator('#backup').is_visible(), f'{dev}: the Backup tab opens by #backup')
        check('3 profiles · 90 settings · 40 shots' in pg.locator('#backupList').inner_text(), f'{dev}: the backup is listed with its counts')
        # the shot numbering: restarted, nothing posted until the confirmation, then the new numbering and a sync
        pg.wait_for_selector('#backupNumbering .mb-restarted', timeout=10000)
        check('Shot numbering restarted' in pg.locator('#backupNumbering').inner_text() and 'first new shot is #400' in pg.locator('#backupNumbering').inner_text(), f'{dev}: the restarted numbering is explained')
        check(posts == [], f'{dev}: opening the tab posts nothing ({posts})')
        if touch:
            bb = pg.locator('#backupNumbering [data-act="start-numbering"]').bounding_box()
            check(bb['height'] >= 43.5, f'{dev}: the numbering button is at least 44 px high ({bb["height"]:.0f})')
        pg.locator('#backupNumbering [data-act="start-numbering"]').click()
        pg.wait_for_selector('dialog[open]', timeout=5000)
        check('#400' in pg.locator('dialog[open]').inner_text(), f'{dev}: the confirmation names the new numbers')
        pg.locator('dialog[open] [data-cancel]').click()
        pg.wait_for_timeout(300)
        check(posts == [], f'{dev}: a cancelled confirmation changes nothing ({posts})')
        pg.locator('#backupNumbering [data-act="start-numbering"]').click()
        pg.wait_for_selector('dialog[open]', timeout=5000)
        pg.locator('dialog[open] [data-ok]').click()
        pg.wait_for_selector('#backupNumbering .mb-numbering:not(.mb-restarted)', timeout=10000)
        check([p[0] for p in posts] == ['shot-numbering/start', 'sync'] and posts[0][1] == {'confirm': True}, f'{dev}: confirm true, then a sync ({posts})')
        check('plus 400' in pg.locator('#backupNumbering').inner_text() or 'number plus 400' in pg.locator('#backupNumbering').inner_text(), f'{dev}: the panel says the numbers are kept with the offset')
        posts.clear()
        # Back up now: a sync first (ticked), then the backup
        pg.locator('#backupMake').click()
        pg.wait_for_function("document.querySelector('#backupStatus').textContent.startsWith('Backup made')", timeout=10000)
        check([p[0] for p in posts] == ['sync', 'machine-backup'], f'{dev}: sync then backup posted ({[p[0] for p in posts]})')
        posts.clear()
        pg.locator('#backupSync').uncheck()
        pg.locator('#backupMake').click()
        pg.wait_for_function("document.querySelector('#backupStatus').textContent.startsWith('Backup made')", timeout=10000)
        check([p[0] for p in posts] == ['machine-backup'], f'{dev}: without the tick no sync ({[p[0] for p in posts]})')
        posts.clear()
        # Restore: the plan, the defaults, nothing posted yet
        pg.locator('#backupList [data-act="restore"]').click()
        pg.wait_for_selector('#backupPlan .mb-plan', timeout=10000)
        check([p[0] for p in posts] == ['machine-backup/plan'] and posts[0][1] == {'name': NAME}, f'{dev}: the plan is read ({posts})')
        check(pg.locator('input[data-part="profile"][data-id="a"]').is_checked() and not pg.locator('input[data-part="profile"][data-id="b"]').is_checked()
              and not pg.locator('input[data-part="profile"][data-id="c"]').is_checked(), f'{dev}: only the new profile is ticked')
        check(pg.locator('input[data-part="group"][data-id="tuning"]').is_checked() and not pg.locator('input[data-part="group"][data-id="display"]').is_checked(), f'{dev}: only the group that differs is ticked')
        check('shot numbering restarted' in pg.locator('#backupPlan').inner_text(), f'{dev}: the plan warns that the shot numbering of the machine went back (next 2, backup 41)')
        if OUT:
            OUT.mkdir(parents=True, exist_ok=True)
            pg.screenshot(path=str(OUT / f'backup-{dev}.png'), full_page=True)
        if touch:
            for sel in ('#backupMake', '#backupList [data-act="restore"]', '#backupPlan [data-act="write"]'):
                bb = pg.locator(sel).bounding_box()
                check(bb['height'] >= 43.5, f'{dev}: {sel} is at least 44 px high ({bb["height"]:.0f})')
        # a cancelled confirmation posts nothing
        posts.clear()
        pg.locator('#backupPlan [data-act="write"]').click()
        pg.wait_for_selector('dialog[open]', timeout=5000)
        check('1 profile' in pg.locator('dialog[open]').inner_text() and '1 group of settings' in pg.locator('dialog[open]').inner_text(), f'{dev}: the confirmation says what is written')
        pg.locator('dialog[open] [data-cancel]').click()
        pg.wait_for_timeout(300)
        check(posts == [], f'{dev}: a cancelled confirmation posts nothing ({posts})')
        # the tick of a profile that differs, with its replace choice, then accept
        pg.locator('input[data-part="profile"][data-id="c"]').check()
        pg.locator('input[data-part="overwrite"][data-id="c"]').check()
        pg.locator('#backupPlan [data-act="write"]').click()
        pg.wait_for_selector('dialog[open]', timeout=5000)
        pg.locator('dialog[open] [data-ok]').click()
        pg.wait_for_selector('#backupPlan .mb-results', timeout=10000)
        check(len(posts) == 1 and posts[0][0] == 'machine-backup/restore', f'{dev}: the restore is posted once ({posts})')
        body = posts[0][1]
        check(body['confirm'] is True and body['name'] == NAME and body['selection'] == {'profiles': ['a', 'c'], 'overwrite': ['c'], 'groups': ['tuning'], 'machine_profiles': [], 'notes': False}, f'{dev}: confirm true and exactly the ticked parts ({body})')
        check('Written to the GaggiMate' in pg.locator('#backupPlan').inner_text() and 'written' in pg.locator('#backupPlan').inner_text(), f'{dev}: the results show')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: no horizontal overflow')
        check(not errors, f'{dev}: console errors: {errors[:2]}')
        ctx.close()
    browser.close()
print('\n'.join(failures) if failures else 'Diagnose -> Update and backup works on the laptop and the phone')
sys.exit(1 if failures else 0)
