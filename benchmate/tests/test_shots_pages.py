"""The Shots pages (Viewer, Insights, Diagnose, Analysis) in the 1.4 look: no colour literal in the diagnosis script (it reads
the --gm-* tokens), and a finger (iPhone, iPad) gets 44 px targets on the pages' own small controls."""
import testmode  # noqa: F401  (first: no connection off this computer)
import shellbar
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
assert not re.findall(r'#[0-9a-fA-F]{6}\b', (WEB / 'shot-diagnosis.js').read_text(encoding='utf-8'))


def coarse(name):
    text = shellbar.read_source(name)
    return re.search(r'@media\s*\(pointer:\s*coarse\)\s*\{(.*?)\n\s*\}', text, re.S).group(1).replace(' ', '')


viewer = coarse('shot-viewer.html')
for sel in ('.legend-toggle', '.chip', '.vw-icon', '.vw-seg button', '.star'):
    assert sel.replace(' ', '') in viewer, sel  # the block's spaces are stripped, so are the selectors'
assert 'min-height:44px' in viewer
insights = coarse('shot-insights.html')
assert '.in-rangesbutton{min-height:44px}' in insights and '.in-legendbutton{flex:none;min-height:44px}' in insights
css = (WEB / 'shot-diagnosis.css').read_text(encoding='utf-8').replace(' ', '')
assert '@media(pointer:coarse){.dx-btn{min-height:44px}}' in css
# the Analysis page's score lamp reads the app's tokens (it is no longer inside a frame with another skin)
page_js = (WEB / 'analysis-page.js').read_text(encoding='utf-8')
strip_js = (WEB / 'score-strip.js').read_text(encoding='utf-8')   # the lamp lives in the strip shared with the Viewer's result card
assert all(t in strip_js for t in ('var(--gm-good)', 'var(--gm-warn)', 'var(--gm-crit)')) and '--color-' not in page_js + strip_js and 'scoreStripHtml' in page_js
# the Viewer is a thin page and modules (web/viewer/): nothing in it imports the old single-file viewer
sv = (WEB / 'shot-viewer.html').read_text(encoding='utf-8')
mods = {p.name: p.read_text(encoding='utf-8') for p in (WEB / 'viewer').glob('*.js')}
assert 'src="viewer/main.js"' in sv and 'viewport-fit=cover' in sv and not re.findall(r'#[0-9a-fA-F]{6}\b', re.sub(r'<meta name="theme-color"[^>]*>', '', sv))  # a meta tag cannot use a CSS token
for name in ('phases', 'replay', 'files', 'chart', 'chartview', 'tableview', 'library', 'store', 'sync', 'notes', 'milk', 'pid', 'remove', 'shortcuts', 'main'):
    assert f'{name}.js' in mods, name
assert "from '../shots/shot-table.js'" in mods['library.js'] and 'headActionsHtml' in mods['main.js'] and 'pushState' in mods['main.js']
# the list view (a table, cards on a phone: shots/shot-table.js, shots.css) and the shot view, instead of the side list (2026-11-27)
assert all(f'id="{i}"' in sv for i in ('listView', 'shotView', 'stList', 'stBar', 'headActions')) and 'href="shots/shots.css"' in sv
assert not any(s in sv for s in ('vw-layout', 'libToggle', 'vw-libtoggle', 'libList', 'lib-item', 'sync-row'))
# Edit shot: the milk of the tagged drink can be typed by hand (a field in the editor, saved with the notes, one shot only; none in the batch editor)
# the card shows the rating as one star with its number (given in the editor)
assert 'nt-star' in mods['notes.js'] and 'dlgStars' in mods['notes.js']
assert 'id="fMilk"' in mods['notes.js'] and 'milk.setAmount' in mods['notes.js'] and 'milkField: null' in mods['notes.js']
# a shot that uses up the open milk asks before a sealed carton is opened: every tagging goes through the one helper that asks
assert mods['milk.js'].count("post('/api/milk/shot'") == 2 and 'needs_new_carton' in mods['milk.js'] and 'open_new' in mods['milk.js']
# the PID icon (tuning data): always there for a shot on this server (a note when nothing was kept), hidden for a shot from a file, 44 px on a finger (.vw-icon)
assert 'mountPid' in mods['main.js'] and 'state.shot.raw.pid' in mods['main.js'] and 'icon.hidden = !!local' in mods['pid.js'] and 'No PID value was kept' in mods['pid.js']
# deleting asks twice before the machine's own history is touched
assert 'gmDelMachine' in mods['remove.js'] and mods['remove.js'].count('await confirm(') == 2 and 'machine' in mods['remove.js']
# the routes the Viewer uses (a subset of this server's): no other address is called
routes = set(re.findall(r"['\"`](/api/[a-z/_-]+)", ''.join(mods.values())))
allowed = {'/api/shots', '/api/shots/', '/api/shots/favorites', '/api/shots/tests', '/api/shots/notes', '/api/shots/notes/batch', '/api/shots/delete', '/api/milk/shot', '/api/milk/shots', '/api/milk', '/api/beans', '/api/notes/', '/api/equipment',   # (/api/equipment: the baskets and puck screens of the rating editor, a read)
           '/api/sync/profiles', '/api/archive/progress', '/api/archive/sync/start'}
assert routes <= allowed, routes - allowed
print('Shots pages test passed.')
