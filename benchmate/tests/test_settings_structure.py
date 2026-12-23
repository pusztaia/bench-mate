"""Settings dialog structure (1.4): the seven tabs sit in four titled groups (Machine, Services, This device, This server), every panel is built the same way
(title, lead, framed sections with a small heading, help last), the AI tab splits the services from their behaviour, and the group titles
are left out on a phone so the tab strip stays one line. The ids the saving code uses do not change."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
shell = (web / 'shell.js').read_text(encoding='utf-8')
css = (web / 'theme.css').read_text(encoding='utf-8')

# the tabs: the order and the group of each
tabs = re.search(r"var TABS=\[(.*?)\];\s*var TAB_KEY", shell, re.S).group(1)
ids = re.findall(r"\['(\w+)','([A-Za-z ]+)','set-", tabs)
assert [i for i, _ in ids] == ['gaggimate', 'coffee', 'ai', 'telegram', 'appearance', 'location', 'data'], ids
groups = re.search(r"var GROUPS=\[(.*?)\];", shell, re.S).group(1)
assert re.findall(r"'([A-Za-z ]+)',(\d+)", groups) == [('Machine', '0'), ('Services', '2'), ('This device', '4'), ('This server', '6')], groups   # title, index of its first tab

# the nav draws a title before the first tab of each group; it is not a tab (arrow keys skip it)
assert 'class="gm-set-grp"' in shell and 'role="presentation"' in shell
assert '.gm-set-grp{' in css
phone = css[css.index('@media (max-width:640px){\n  .gm-settings{'):]
assert '.gm-set-grp{display:none' in phone.split('/* the app')[0], 'no group titles on a phone'

# the panels come in the same order as the tabs, and each is built the same way
order = re.findall(r"\+panel\('(\w+)'", shell)
assert order == [i for i, _ in ids], order
for pid in ('gaggimate', 'location', 'coffee'):   # the form panels use framed sections, no loose label + field
    body = shell[shell.index("panel('%s'" % pid):]
    body = body[:body.index('+panel(') if '+panel(' in body[5:] else len(body)]
    assert 'gm-set-group' in body and 'gm-set-field' not in body, pid
assert 'class="gm-set-sub"' in shell or "'<h4>" in shell

# the AI tab: services, then a behaviour section holding the shots and the OmniRoute wait; the ids are kept
ai = shell[shell.index("panel('ai'"):shell.index("panel('telegram'")]
assert 'Order of asking' in ai and 'Behaviour' in ai and ai.index('Order of asking') < ai.index('gmAiList') < ai.index('Behaviour')
assert 'id="gmAiShots"' in ai and 'id="gmAiTimeout"' in ai and ai.index('Behaviour') < ai.index('gmAiShots') < ai.index('gmAiTimeout')
assert 'gm-ai-timeout' not in shell[shell.index('list.innerHTML=ai.order.map'):shell.index('list.querySelectorAll')], 'the wait is no longer on the OmniRoute card'

# the fields the saving code reads keep their ids
for fid in ('gmHost', 'gmCountry', 'gmCity', 'gmCurrency', 'gmAiShots', 'gmTgOn', 'gmTgQuietFrom', 'gmTgTime'):
    assert 'id="%s"' % fid in shell, fid
# the saved tab is remembered; the first tab is the default
assert "return 'gaggimate'" in shell or "id='gaggimate'" in shell
# the Telegram switches look like Apple's (51 x 31, a pressed knob stretches); since 1.5.70 their track is the app's accent like every other switch
assert "class=\"gm-switch gm-ios\"" in shell
assert css.count('--gm-switch-on:') == 2, 'a light and a dark value'
assert re.findall(r'--gm-switch-on:([^;]+);', css) == ['var(--gm-accent)'] * 2, 'the switch track is the accent (no separate iOS green)'
ios = re.findall(r'\.gm-switch\.gm-ios[^{]*\{[^}]*\}', css)
assert any('width:51px' in r and 'height:31px' in r for r in ios) and any('--gm-switch-on' in r for r in ios) and any(':active' in r for r in ios), ios
# Data: the full backup moved here from Info (the link, what it holds, how to restore); the download is a plain link to the ZIP
data = shell[shell.index("panel('data'"):shell.index("<p class=\"gm-settings-foot\"")]
assert 'href="/api/backup/download" download' in data and 'id="gmBkFiles"' in data and 'id="gmBkSize"' in data and 'How to restore' in data
assert "'/api/backup/status'" in shell and 'bkWire();' in shell and 'bkLoad();' in shell
print('settings structure ok')
