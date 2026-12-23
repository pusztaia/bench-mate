"""The Diagnose page's PID section (static contract): where it is mounted, which routes it may call, no colour literals, finger-sized buttons,
and a button text that says what leaves the computer. The behaviour is checked in the browser pass (tests/capture_pages.py)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
page = shellbar.read_source('diagnose.html')
js = (WEB / 'pid-page.js').read_text(encoding='utf-8')

# mounted on the Diagnose page, as a module
assert 'id="pidSection"' in page, 'the section container'
assert re.search(r'<script type="module" src="pid-page\.js"></script>', page), 'pid-page.js is loaded as a module'
# read only: the routes it calls are these, and every shot file is read as stored (?raw=1: the plain route refreshes the note from the machine)
calls = set(re.findall(r"api\(\s*[`'\"]([^`'\"?$]*)", js))
assert calls <= {'/api/pid', '/api/pid/shots', '/api/pid/advice', '/api/pid/settings', '/api/shots/', '/api/pid/curves', '/api/pid/curves/', '/api/machine/pump-model', '/api/pump/history'}, calls   # (the last: the machine's pump flow model, a read)
# the model card: lazy (only when the PID section is opened), the newest 20 heat-ups, four at a time, read only
assert '/api/pid/curves' in calls and 'kind=heatup&limit=20' in js
assert "from './pid-model.js'" in js and "from './pid-model-card.js'" in js
assert "e.detail?.id === 'pid' && e.detail.open" in js and 'gmPidFold?.isOpen()' in js, 'the curves are read when the section is opened, not at page load'
assert 'list.slice(i, i + 4)' in js, 'four files at a time'
assert 'Medians per PID value' in js and re.search(r'median\(up\.map\(h => h\.overshoot_c\)', js), 'the table shows medians, as the advice reads them (two odd heat-ups must not move a mean)'
assert js.count('if (state.overview) render();') >= 2, 'loadModel never draws over the "could not be read" message of a PID section that failed to load'
assert js.index('${cur ? adviceCard()') < js.index('${cur ? modelBlock()') < js.index('${cur ? aiBlock()'), 'the card sits between the advice and the AI block'
assert '/api/pid/settings' in calls and 'heater_w' in js, 'the heater watts are read and saved here (BenchMate\'s own file)'
assert '/api/pid' in calls and '/api/pid/shots' in calls and '/api/pid/advice' in calls
for use in re.findall(r"/api/shots/[^`'\"]*", js):
    assert '?raw=1' in use, use
assert js.count("method: 'POST'") + js.count('post(') >= 1 and js.count("'/api/pid/advice'") >= 2        # GET the kept answer, POST the question
assert not re.search(r"method:\s*'(PUT|DELETE|PATCH)'", js)
# the AI button says what is sent
assert 'Ask AI' in js and re.search(r'no names, notes, coffee or dates', js), 'the button explains what leaves the computer'
assert 'check before you change anything' in js
# no colour literals (tokens only), the section's buttons are 44 px on a finger
assert not re.search(r'#[0-9a-fA-F]{3,6}\b|rgba?\(', js), 'colour literal in pid-page.js'
block = re.search(r'pointer:\s*coarse\)\s*\{[^}]*\.pid[^}]*min-height:\s*44px', page)
assert block or re.search(r'pointer:\s*coarse[^@]*\.pid-card[^}]*min-height:\s*44px', page), 'a coarse-pointer rule gives the PID buttons 44 px'
# the last 20 heat-ups card: below the PID table, folded, its curves are the ones the model already reads (no extra route), a row opens one curve
assert "from './pid-heatups-card.js'" in js and js.index('${heatupsBlock()}') > js.index('class="pid-table"') and js.index('${heatupsBlock()}') < js.index('${cur ? heaterRow()')
assert 'state.heat.curves = new Map(' in js and 'data-heat' in (WEB / 'pid-heatups-card.js').read_text(encoding='utf-8')
# the pure modules it builds on
for name in ('pid-figures.js', 'pid-advice.js', 'pid-context.js'):
    assert name in js, name
# the AI opinion says when it was given: the day and the time (the browser's own time zone), not only the day; "seen since" stays a day
assert "const when = iso =>" in js and "hour: '2-digit', minute: '2-digit'" in js and 'hour12: false' in js
assert "${esc(when(state.kept.created_at))}</p>" in js and "${esc(day(state.kept.created_at))}" not in js
assert "seen since ${esc(day(cur.seen_at_utc))}" in js
print('PID page contract test passed.')
