"""Settings dialog structure: five parts (GaggiMate, AI, Telegram, BenchMate, Google Drive), each with its state in the list; every part starts with a sentence and a line, help last; a phone shows
the list first, then one part with Back. The ids the saving code uses do not change. In a real browser: check_settings_structure.py."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
shell = (web / 'shell.js').read_text(encoding='utf-8')
css = (web / 'theme.css').read_text(encoding='utf-8')
icons = (web / 'icons' / 'ui.svg').read_text(encoding='utf-8')

# the parts: their order, their icons exist, and the panels come in the same order
tabs = re.search(r"var TABS=\[(.*?)\];\s*var TAB_KEY", shell, re.S).group(1)
ids = re.findall(r"\['(\w+)','([A-Za-z ]+)','([\w-]+)'\]", tabs)
assert [(i, n) for i, n, _ in ids] == [('gaggimate', 'GaggiMate'), ('ai', 'AI'), ('telegram', 'Telegram'), ('app', 'BenchMate'), ('gdrive', 'Google Drive')], ids
assert all(f'id="{icon}"' in icons for _, _, icon in ids)
order = re.findall(r"\+panel\('(\w+)'", shell)
assert order == [i for i, _, _ in ids], order
assert 'class="gm-set-st"' in shell and all(f"setState('{i}'" in shell for i, _, _ in ids), 'every part says its state in the list'

# a phone: the list or one part, and Back
phone = css[css.index('@media (max-width:640px){\n  .gm-settings{'):].split('/* the app')[0]
assert '[data-view="list"] .gm-set-panels' in phone and '[data-view="part"] .gm-set-back' in phone and 'data-back>Back<' in shell

# AI: those that are off are not in the list that is asked; the wait is one of OmniRoute's fields
ai = shell[shell.index("panel('ai'"):shell.index("panel('telegram'")]
assert ai.index('gmAiList') < ai.index('gmAiOff') < ai.index('gmAiShots')
assert "id==='omniroute'?fld('','Wait for its answer'" in shell

# the fields the saving code reads keep their ids
for fid in ('gmHost', 'gmCountry', 'gmCity', 'gmCurrency', 'gmAiShots', 'gmAiTimeout', 'gmTgOn', 'gmTgQuietFrom', 'gmTgTime'):
    assert 'id="%s"' % fid in shell, fid
# the saved part is remembered; the first is the default, also for a part that is gone (coffee, location, appearance, data)
assert "id='gaggimate'" in shell and "location:'app'" in shell
# every notification of the bot has its switch
bot = (web.parent / 'backend' / 'telegram_bot.py').read_text(encoding='utf-8')
kinds = re.search(r"'notify': \{([^}]*)\}", bot).group(1)
for kind in re.findall(r"'(\w+)':", kinds):
    assert re.search(r"\['%s','" % kind, shell), kind
# the Telegram switches look like Apple's (51 x 31, a pressed knob stretches); since 1.5.70 their track is the app's accent like every other switch
assert "class=\"gm-switch gm-ios\"" in shell
assert css.count('--gm-switch-on:') == 2, 'a light and a dark value'
assert re.findall(r'--gm-switch-on:([^;]+);', css) == ['var(--gm-accent)'] * 2, 'the switch track is the accent (no separate iOS green)'
ios = re.findall(r'\.gm-switch\.gm-ios[^{]*\{[^}]*\}', css)
assert any('width:51px' in r and 'height:31px' in r for r in ios) and any('--gm-switch-on' in r for r in ios) and any(':active' in r for r in ios), ios
# BenchMate: the full backup (the link, what it holds, how to restore); the download is a plain link to the ZIP
data = shell[shell.index("panel('app'"):shell.index("panel('gdrive'")]
assert 'href="/api/backup/download" download' in data and 'id="gmBkFiles"' in data and 'id="gmBkSize"' in data and 'How to restore' in data
assert "'/api/backup/status'" in shell and 'bkWire();' in shell and 'bkLoad();' in shell
# Google Drive: a part of its own
assert 'gmGdConnect' not in data and 'gmGdConnect' in shell[shell.index("panel('gdrive'"):]
print('settings structure ok')
