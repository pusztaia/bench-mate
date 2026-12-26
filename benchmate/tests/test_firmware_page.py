"""Diagnose -> Update and backup's page contract (web/firmware-page.js, diagnose.html): the tab and its section, the two writes only after the page's own
questions (one for the channel, two for the update) and with `confirm: true`, the texts that say what happens, and no machine message in the
page (the server sends them over the shared link)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shellbar import read_source

page = read_source('diagnose.html')
js = read_source('firmware-page.js')
dg = read_source('diagnose-page.js')

assert 'id="tabBtnUpdate"' in page and 'data-tab="update"' in page and 'aria-controls="update"' in page, 'the Update and backup tab'
assert page.index('id="backupMake"') < page.index('id="fwUpdate"'), 'the backup is the step before the update'
assert '<section class="panel" id="firmware"' in page and 'src="firmware-page.js"' in page
assert "'update'" in dg.split('const tabIds')[1].split(';')[0] and "update: $('update')" in dg, 'the tabs know the panel'
assert "gm-diagnose-tab" in dg and "gm-diagnose-tab" in js, 'the module hears when its tab opens'

assert "'/api/machine/firmware'" in js and "'/api/machine/firmware/channel'" in js and "'/api/machine/firmware/update'" in js
assert js.count('confirm: true') == 2, 'both writes carry confirm'
update = js[js.index('async function update'):]
update = update[:update.index('\n}\n')]
assert update.count('await window.gmConfirm(') == 2 and update.index('gmConfirm') < update.index("'/api/machine/firmware/update'"), 'two questions, then the write'
channel = js[js.index('async function switchChannel'):]
channel = channel[:channel.index('\n}\n')]
assert channel.count('await window.gmConfirm(') == 1 and channel.index('gmConfirm') < channel.index("'/api/machine/firmware/channel'")
assert not re.search(r"['\"`]req:", js), 'no machine message in the page'
assert 'https://docs.gaggimate.eu/docs/flashing' in page and 'rel="noopener noreferrer"' in page, 'the way back: the USB flashing guide'
assert "replace(/^v/, '')" in js and 'bare(' in js.split('const done')[1].split(';')[0], 'the versions compared without the v the machine puts before its own'
for text in ('Update to', 'keep it switched on', 'a backup first', 'Reconnecting', 'USB flash'):
    assert text in js, text
assert 'Update to v${bare(v.latest)}' in js, 'the button writes the version as the machine does (v...)'
assert 'displayFacts(s.display_info)' in js and 'Display uptime' in js and 'Last restart' in js, 'the display facts, only when the machine sent them'
assert 'newestUnknown(s, v)' in js and "unknown ? 'unknown' : v.latest" in js and 'unknown ? {} :' in js, 'a nightly channel whose newest is a plain release number: unknown, no update offered'
print('firmware page ok')
