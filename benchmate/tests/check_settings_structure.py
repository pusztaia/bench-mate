"""Developer script (not a test: run_all.py skips it): the Settings dialog (five parts, each with its state in the list) in a real browser at the eight phone / iPad sizes, a laptop and a
4K desktop, light and dark, against a temporary copy of the app (see capture_pages.py; the real machine, the Pi and data/ are never touched).

    python tests/check_settings_structure.py [OUT_DIR] [--light | --dark | --once]   # pictures to OUT_DIR when given; one theme, or the actions only; exit code 1 on a failure

Checks: nothing wider than the dialog, no cut text, 44 px targets, no text under 12 px, no console error; then, once: the keyboard, the phone's list and Back, the order of the AIs,
their fields, a service without a key, the shots of a suggestion, the quiet hours, the digest, every state of the bot, a machine that is away, no server, the look, the home, the address."""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_pages as c  # noqa: E402  (sets test mode first)
from playwright.sync_api import sync_playwright  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = Path(args[0]) if args else None
SIZES = {**{k: v[:2] for k, v in c.DEVICES.items()}, 'laptop': (1440, 900), 'k4': (2560, 1440)}
THEMES = [] if '--once' in sys.argv else [t for t in ('light', 'dark') if f'--{t}' in sys.argv] or ['light', 'dark']
ACTIONS = '--once' in sys.argv or len(THEMES) == 2   # one theme alone: only the round of sizes
MOUSE = ('laptop', 'k4')
PARTS = ['gaggimate', 'ai', 'telegram', 'app', 'gdrive']
failures = []
check = lambda cond, what: None if cond else failures.append(what)
MEASURE = """() => {
  const out = [], dlg = document.querySelector('.gm-settings'), box = dlg.getBoundingClientRect();
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth) out.push('the page is wider than the screen');
  if (box.left < 0 || box.top < 0 || box.right > innerWidth + 1 || box.bottom > innerHeight + 1) out.push('the dialog is off the screen');
  for (const e of dlg.querySelectorAll('*')) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (!r.width || e.closest('svg')) continue;
    if (r.right > box.right + 1 || r.left < box.left - 1) out.push('off the dialog: ' + e.className);
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 2 && s.display !== 'inline' && (s.overflowX !== 'visible' || !e.childElementCount) && !e.matches('.gm-switch')) out.push('cut: ' + e.className + ' ' + e.textContent.slice(0, 20));
    if (matchMedia('(pointer:coarse)').matches && e.matches('button, a, summary, select, input:not(.gm-switch)') && r.height < 43.5) out.push('small: ' + e.className + ' ' + Math.round(r.height));
    if (!e.childElementCount && e.textContent.trim() && parseFloat(s.fontSize) < 12) out.push('tiny: ' + e.textContent.trim().slice(0, 20));
  }
  if (/NaN|undefined|null|Infinity/.test(dlg.innerText)) out.push('a value that is none');
  return [...new Set(out)].slice(0, 6);
}"""

with c.Rig() as rig, sync_playwright() as p:
    browser = p.chromium.launch()

    def reply(answer):
        return lambda route: route.abort() if answer is None else route.fulfill(json=answer)

    def page(name, size, theme='light', routes=None, where='beans'):
        w, h = SIZES[size]
        ctx = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=size not in MOUSE, has_touch=size not in MOUSE)
        ctx.add_init_script(c.theme_script(theme))
        pg = ctx.new_page()
        pg.set_default_timeout(6000)
        pg.on('pageerror', lambda e: failures.append(f'{name}: {e}'))
        pg.on('console', lambda m: failures.append(f'{name}: {m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        for path, answer in (routes or {}).items():
            pg.route(f'**{path}', reply(answer))
        pg.goto(rig.url(where))
        pg.wait_for_timeout(700)
        pg.click('#settingsBtn') if pg.locator('#settingsBtn').is_visible() else (pg.click('.gm-menu-btn'), pg.click('.gm-menu-settings'))
        pg.wait_for_timeout(700)
        return pg

    def part(pg, name):
        if pg.locator('[data-back]').is_visible():
            pg.click('[data-back]')
        pg.click(f'#gmSetTab-{name}')

    text = lambda pg, sel: pg.locator(sel).first.inner_text()
    api = lambda path: json.loads(urllib.request.urlopen(rig.url('beans').rsplit('/', 1)[0] + path, timeout=8).read())

    for theme in THEMES:
        for size in SIZES:
            name = f'{size} {theme}'
            pg = page(name, size, theme)

            def look(what):
                for m in pg.evaluate(MEASURE):
                    failures.append(f'{name} {what}: {m}')
                if OUT:
                    OUT.mkdir(parents=True, exist_ok=True)
                    pg.screenshot(path=str(OUT / f'{size}-{theme}-{what}.png'))
            look('first')
            for t in PARTS:
                part(pg, t)
                pg.wait_for_timeout(200)
                look(t)
                pg.evaluate("t => { document.querySelectorAll('.gm-settings details').forEach(d => d.open = true); document.querySelector('.gm-set-panels').scrollTop = 1e5 }", t)
                look(t + '-end')
            part(pg, 'ai')
            pg.locator('[data-p="omniroute"] [data-ai-edit], [data-p="omniroute"] [data-ai-on]').first.click()
            pg.wait_for_timeout(300)
            look('ai-edit')
            pg.context.close()

    # the actions, on a laptop and on the smallest phone
    for size in ('laptop', 'mini-portrait') if ACTIONS else ():
        phone = size != 'laptop'
        pg = page(size, size)
        check(pg.eval_on_selector_all('.gm-set-tab', 'els => els.map(e => e.dataset.tab)') == PARTS, f'{size}: the parts')
        check(pg.locator('.gm-set-panels').is_visible() != phone, f'{size}: a phone starts with the list, the rest with a part')
        check(any(w in text(pg, '#gmSetTab-gaggimate') for w in ('In Brew mode', 'Connected')), f'{size}: the machine in the list: {text(pg, "#gmSetTab-gaggimate")}')
        if phone:
            pg.click('#gmSetTab-ai')
            check(not pg.locator('.gm-set-nav').is_visible() and text(pg, '#gmSettingsTitle') == 'AI', f'{size}: one part fills the screen under its name')
            check(pg.evaluate("document.activeElement.matches('[data-back]')"), f'{size}: the focus is on Back')
            pg.click('[data-back]')
            check(pg.locator('.gm-set-nav').is_visible() and pg.evaluate('document.activeElement.id') == 'gmSetTab-ai', f'{size}: Back returns to the part in the list')
        else:
            pg.focus('#gmSetTab-gaggimate')
            pg.keyboard.press('ArrowDown')
            check(pg.locator('#gmSetPanel-ai').is_visible(), f'{size}: ArrowDown opens the next part')
            pg.keyboard.press('End')
            check(pg.locator('#gmSetPanel-gdrive').is_visible(), f'{size}: End opens the last part')
        # AI: every service on, their order, a model, the shots
        part(pg, 'ai')
        for s in ('gemini', 'groq', 'omniroute'):
            if not pg.locator(f'[data-p="{s}"] [data-ai-on]').is_checked():
                pg.click(f'[data-p="{s}"] [data-ai-on]')
        pg.wait_for_timeout(500)
        order = lambda: pg.eval_on_selector_all('#gmAiList .gm-ai-row', 'els => els.map(e => e.dataset.p)')
        before = order()
        check(len(before) == 3 and pg.locator('#gmAiOff').inner_text() == '', f'{size}: three services on {before}')
        pg.click(f'[data-p="{before[1]}"] [data-ai-up]')
        pg.wait_for_timeout(600)
        check(order() == [before[1], before[0], before[2]] == api('/api/ai')['order'], f'{size}: the order is changed and saved {order()}')
        if not pg.locator('[data-p="omniroute"] .gm-ai-url').is_visible():
            pg.click('[data-p="omniroute"] [data-ai-edit]')
        pg.fill('[data-p="omniroute"] .gm-ai-url', '')
        pg.fill('[data-p="omniroute"] .gm-ai-model', 'try-model')
        pg.press('[data-p="omniroute"] .gm-ai-model', 'Tab')
        pg.wait_for_timeout(600)
        check('it needs an address' in text(pg, '[data-p="omniroute"] .gm-set-sub').lower() and 'OmniRoute' not in text(pg, '#gmSetPanel-ai h3'), f'{size}: OmniRoute without an address is skipped')
        pg.fill('[data-p="omniroute"] .gm-ai-url', 'http://127.0.0.1:9/v1')
        pg.press('[data-p="omniroute"] .gm-ai-url', 'Enter')
        pg.wait_for_timeout(600)
        check('try-model, 127.0.0.1:9/v1' in text(pg, '[data-p="omniroute"] .gm-set-sub') and 'OmniRoute' in text(pg, '#gmSetPanel-ai h3'), f'{size}: OmniRoute with its address: {text(pg, "#gmSetPanel-ai h3")}')
        pg.click('[data-ai-shots="4"]')
        pg.wait_for_timeout(500)
        check(api('/api/ai')['suggest_shots'] == 4, f'{size}: the shots of a suggestion')
        pg.click('[data-p="groq"] [data-ai-on]')
        pg.wait_for_timeout(500)
        check('Groq' in text(pg, '#gmAiOff') and 'Groq' not in text(pg, '#gmSetPanel-ai h3'), f'{size}: a service that is off moves under Not asked')
        # Telegram: the quiet hours in the drawing, the digest's day
        part(pg, 'telegram')
        pg.fill('#gmTgQuietFrom', '23:30')
        pg.press('#gmTgQuietFrom', 'Tab')
        check('Quiet from 23:30' in pg.locator('#gmTgDayline svg').get_attribute('aria-label'), f'{size}: the day follows the quiet hours')
        if not pg.locator('[data-tg-notify="digest"]').is_checked():
            check(not pg.locator('#gmTgDay').is_visible(), f'{size}: no digest day while it is off')
            pg.click('[data-tg-notify="digest"]')
        check(pg.locator('#gmTgDay').is_visible() and 'Digest' in text(pg, '#gmTgDayline'), f'{size}: the digest day')
        pg.wait_for_timeout(1200)
        check(api('/api/telegram')['quiet']['from'] == '23:30' and api('/api/telegram')['notify']['digest'], f'{size}: Telegram is saved')
        # BenchMate: the look, the currency, the home
        part(pg, 'app')
        pg.click('[data-theme-choice="dark"]')
        check(pg.evaluate('document.documentElement.dataset.theme') == 'dark' and 'Dark' in pg.locator('#gmSetTab-app').text_content(), f'{size}: the look')
        pg.fill('#gmCurrency', 'EUR')
        pg.press('#gmCurrency', 'Enter')
        pg.fill('#gmCountry', 'Italy')
        pg.press('#gmCountry', 'Tab')
        pg.wait_for_timeout(1300)
        st = api('/api/settings')
        check(st['currency'] == 'EUR' and st['home_location']['country'] == 'Italy' and 'EUR, Rome' in pg.locator('#gmSetTab-app').text_content(), f'{size}: currency and home {st["home_location"]}')
        # the address: refused, then saved
        part(pg, 'gaggimate')
        pg.fill('#gmHost', 'http://not a host')
        pg.press('#gmHost', 'Enter')
        pg.wait_for_timeout(600)
        check('Not saved' in text(pg, '#gmHostNote'), f'{size}: a bad address says why: {text(pg, "#gmHostNote")}')
        pg.fill('#gmHost', '127.0.0.1:9')
        pg.press('#gmHost', 'Enter')
        pg.wait_for_timeout(3500)
        check(api('/api/settings')['gaggimate_host'] == '127.0.0.1:9' and 'does not answer' in text(pg, '#gmSetPanel-gaggimate h3'), f'{size}: a new address: {text(pg, "#gmSetPanel-gaggimate h3")}')
        pg.fill('#gmHost', rig.machine.host)
        pg.press('#gmHost', 'Enter')
        pg.wait_for_timeout(1500)
        pg.click('[data-close]')
        check(not pg.locator('.gm-settings').is_visible(), f'{size}: closed')
        pg.evaluate("gmOpenSettings('location')")
        check(pg.evaluate('document.activeElement.id') == 'gmCountry', f'{size}: the maps open the home field')
        pg.context.close()

    if not ACTIONS:
        browser.close()
        print('\n'.join(failures) if failures else 'Settings fits every size')
        sys.exit(1 if failures else 0)
    # states the rig does not have
    NOTIFY = {'shot': True, 'ready': True, 'offline': True, 'warn': True, 'backflush': True, 'firmware': True, 'digest': False}
    BOT = {'configured': True, 'missing': [], 'disabled_by_env': False, 'on': True, 'state': 'ok', 'error': None, 'node': True, 'notify': NOTIFY,
           'quiet': {'from': '22:00', 'to': '07:00'}, 'digest_day': {'weekday': 6, 'time': '20:00'}}
    for what, extra, said in (('ok', {}, 'Connected. 6 of 7 messages are on.'), ('off', {'on': False, 'state': 'off'}, 'The bot is off.'),
                              ('no-token', {'configured': False, 'missing': ['benchmate-telegram-bot-token', 'benchmate-telegram-chat-id']}, 'The bot is not set up.'),
                              ('env', {'disabled_by_env': True}, 'The bot is switched off on the server.'), ('error', {'state': 'error', 'error': 'The token was refused.'}, 'The bot cannot connect.'),
                              ('connecting', {'state': 'connecting'}, 'The bot is connecting.')):
        pg = page(what, 'laptop', routes={'/api/telegram': {**BOT, **extra}})
        part(pg, 'telegram')
        check(text(pg, '#gmSetPanel-telegram h3') == said, f'bot {what}: {text(pg, "#gmSetPanel-telegram h3")}')
        if OUT:
            pg.screenshot(path=str(OUT / f'state-bot-{what}.png'))
        pg.context.close()
    ai = api('/api/ai')
    for q in ai['providers']:
        q.update(on=True, key=False, ready=False, missing=['key'] if q['id'] != 'omniroute' else ['address', 'model'])
    pg = page('no key', 'laptop', routes={'/api/ai': ai})
    part(pg, 'ai')
    check(text(pg, '#gmSetPanel-ai h3') == 'No AI is set up yet.' and pg.locator('#gmAiList .warn').count() == 3, 'no key: every service says why it is skipped')
    if OUT:
        pg.screenshot(path=str(OUT / 'state-no-key.png'))
    pg.context.close()
    down = {k: None for k in ('/api/settings', '/api/ai', '/api/telegram', '/api/proxy', '/api/backup/status', '/api/machine/state')}
    pg = page('no server', 'laptop', routes=down)
    for t in PARTS[:3]:
        part(pg, t)
        check(text(pg, f'#gmSetPanel-{t} h3') == 'The local server is not running.', f'no server, {t}: {text(pg, f"#gmSetPanel-{t} h3")}')
    pg.context.close()
    # the pages' own styles must not leak into the dialog
    if OUT:
        for where in ('index', 'generator', 'milk', 'diagnose', 'shot-viewer', 'shot-insights'):
            pg = page(where, 'laptop', where=where)
            part(pg, 'telegram')
            pg.screenshot(path=str(OUT / f'page-{where}.png'))
            pg.context.close()
    browser.close()

print('\n'.join(failures) if failures else 'Settings behaves at every size')
sys.exit(1 if failures else 0)
