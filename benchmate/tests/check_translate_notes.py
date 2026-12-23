"""Developer script (not a test: run_all.py skips it): the Beans editor's Translate to English in a real browser, on an iPhone and an iPad, against a temporary copy
of the app and a local mock AI (see capture_pages.py; the real machine, the Pi, data/ and every real AI are never touched). Pictures go to OUT_DIR when given.

    python tests/check_translate_notes.py [OUT_DIR]        # exit code 1 on a failure"""
import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
failures = []
check = lambda cond, what: None if cond else failures.append(what)
EN = {'Szegfűszeg': 'Clove', 'Fekete tea': 'Black tea', 'Sült alma': 'Baked apple'}
MOCK = {'fail': False, 'seen': []}


class Gemini(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        MOCK['seen'].append(body)
        notes = json.loads(body['contents'][0]['parts'][0]['text'])['notes']
        status, text = (503, '') if MOCK['fail'] else (200, json.dumps({'notes': [EN.get(n, n) for n in notes]}))
        out = json.dumps({'candidates': [{'content': {'parts': [{'text': text}]}}]} if status == 200 else {'error': {'message': 'busy'}}).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


def seed(rig, name, notes):
    body = json.dumps({'bean': {'name': name, 'roaster': 'Test Roasters', 'tasting_notes': notes, 'enabled': True, 'origins': [], 'bags': [], 'brew': {}, 'category': 'normal'}}).encode()
    urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rig.port}/api/beans', data=body, headers={'Content-Type': 'application/json'}, method='POST'), timeout=10).read()


def shot(pg, name):
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(OUT / f'{name}.png'))


gemini = ThreadingHTTPServer(('127.0.0.1', 0), Gemini)
threading.Thread(target=gemini.serve_forever, daemon=True).start()
os.environ['BENCHMATE_GEMINI_URL'] = f'http://127.0.0.1:{gemini.server_address[1]}/v1beta'   # inherited by the Rig's server

with c.Rig() as rig, sync_playwright() as p:
    seed(rig, 'Hungarian', ['Szegfűszeg', 'Fekete tea', 'Sült alma'])
    seed(rig, 'No notes', [])
    b = p.chromium.launch()
    for dev, size in (('upright', (440, 956)), ('ipad', (820, 1180))):
        ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
        ctx.add_init_script(c.theme_script('light'))
        pg = ctx.new_page()
        errors = []
        pg.on('pageerror', lambda e: errors.append(str(e)))
        pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.goto(rig.url('beans'))
        pg.wait_for_selector('article.bean')
        pg.wait_for_timeout(1200)
        # the coffee without notes: no button; the one with notes: the button
        pg.locator('article.bean', has_text='No notes').locator('[data-act="edit"]').click()
        check(pg.locator('#translateNotesRow').is_hidden(), f'{dev}: no button without notes')
        pg.keyboard.press('Escape')
        pg.locator('article.bean', has_text='Hungarian').locator('[data-act="edit"]').click()
        row = pg.locator('#translateNotesRow')
        check(row.is_visible(), f'{dev}: the button shows with notes and an AI set up')
        check(pg.locator('#translateNotesBtn').bounding_box()['height'] >= 43.5, f'{dev}: the button is 44 px')
        # a failing AI: the chips stay, the message says so
        MOCK['fail'] = True
        pg.click('#translateNotesBtn')
        pg.wait_for_function("document.getElementById('translateNotesMsg').textContent.includes('Could not translate')")
        check([t.strip('×').strip() for t in pg.locator('#noteChips .chip').all_inner_texts()] == ['Szegfűszeg', 'Fekete tea', 'Sült alma'], f'{dev}: the notes are unchanged after a failure')
        check('unchanged' in pg.locator('#translateNotesMsg').inner_text(), f'{dev}: the failure message')
        MOCK['fail'] = False
        # the translation: only the notes go, the chips are replaced, a message says Save is still needed
        MOCK['seen'].clear()
        pg.click('#translateNotesBtn')
        pg.wait_for_function("document.getElementById('translateNotesMsg').textContent.includes('Nothing is saved')")
        chips = [t.strip('×').strip() for t in pg.locator('#noteChips .chip').all_inner_texts()]
        check(chips == ['Clove', 'Black tea', 'Baked apple'], f'{dev}: the chips are in English: {chips}')
        sent = json.loads(MOCK['seen'][-1]['contents'][0]['parts'][0]['text'])
        check(sent == {'notes': ['Szegfűszeg', 'Fekete tea', 'Sült alma']}, f'{dev}: only the notes went: {sent}')
        shot(pg, f'{dev}-translated')
        # nothing is saved before Save: the card behind still has the Hungarian notes
        pg.keyboard.press('Escape')
        check('Szegfűszeg' in pg.locator('article.bean', has_text='Hungarian').inner_text(), f'{dev}: nothing was saved without Save')
        check(pg.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth') <= 1, f'{dev}: horizontal overflow')
        check(not errors, f'{dev}: console errors {errors[:2]}')
        ctx.close()
    b.close()
gemini.shutdown()

print('\n'.join(failures) if failures else 'Translate to English behaves on the iPhone and the iPad')
sys.exit(1 if failures else 0)
