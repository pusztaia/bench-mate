"""Shots -> Analysis page (shot-analysis.html + analysis-page.js + shot-analysis.css): the contract the page's script and the checks rely on. (The behaviour is checked in a browser by
tests/check_analysis_page.py, the figures and drawings by tests/run-analysis-engine.mjs.)"""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
html, js, css, engine, chart = ((WEB / f).read_text(encoding='utf-8') for f in ('shot-analysis.html', 'analysis-page.js', 'shot-analysis.css', 'analysis-engine.js', 'analysis-chart.js'))

assert 'viewport-fit=cover' in html and '<script type="module" src="analysis-page.js">' in html and 'href="shot-analysis.css"' in html and '<style' not in html
for word in ('deepdive', 'Deep Dive', '/analyzer', 'iframe'):
    assert word.lower() not in html.lower() and word.lower() not in js.lower(), word
# every element the script asks for is on the page (the Sync button comes from shots/navigator.js), each id once
ids = re.findall(r' id="(\w+)"', html)
assert len(ids) == len(set(ids)), 'an id twice'
missing = set(re.findall(r"\$\('(\w+)'\)", js)) - set(ids) - {'syncBtn'}
assert not missing, missing
assert re.findall(r'data-view="(\w+)"', html) == ['compare', 'shots', 'profiles'] and all(f'id="{v}View"' in html for v in ('compare', 'shots', 'profiles'))
# the addresses of before 1.6.24 open the view that took their place
assert "{ list: 'shots', stats: 'profiles', shot: 'compare' }" in js
# the choices are choice sheets, the filtering and the order are the Viewer's
assert "sheetSelect($(id), 'Profile or coffee'" in js and "from './viewer/library.js'" in js and "from './shots/shot-table.js'" in js
# the script reads these routes only, and never writes to the machine (pins and the sync are this server's); the rows leave out backflush runs and tests (/api/insights)
routes = set(re.findall(r"['`](/api/[a-z/_-]+)", js))
assert routes == {'/api/status', '/api/shots/', '/api/shots/pins', '/api/insights', '/api/profiles', '/api/archive/progress', '/api/archive/sync/start'}, routes
# opening the page asks the machine for nothing: reading its whole profile list keeps it silent for seconds and can cost the connection (check_analysis_page.py counts the requests)
assert js.count("'/api/archive/sync/start'") == 1 and js.index("$('syncBtn').addEventListener('click'") < js.index("'/api/archive/sync/start'") < js.index('async function init()')
assert 'machine/' not in js and 'WebSocket' not in js
# the head row: the views in it, and on a phone Viewer | Analysis | Insights fold into one menu
head = html.split('class="gm-page-head compact"', 1)[1].split('id="compareView"', 1)[0]
assert 'id="viewSwitch"' in head and 'headActionsHtml({ files: false })' in js and 'href="shots/shots.css"' in html
assert 'class="st-pages"' in head and all(f'href="{h}"' in head for h in ('shot-viewer.html', 'shot-analysis.html', 'shot-insights.html', 'shot-usage.html'))
assert '.gm-page-head .gm-subnav[aria-label="Shots"]{display:none}.st-pages{display:block}' in (WEB / 'shots' / 'shots.css').read_text(encoding='utf-8')
# colours only through tokens (the pre-paint theme-color meta is the one allowed literal); a picked shot's colour is a data colour, never the accent
assert not re.findall(r'#[0-9a-fA-F]{6}\b', re.sub(r'<meta name="theme-color"[^>]*>', '', html) + js + css + engine + chart)
assert re.findall(r'--c:var\((--gm-[\w-]+)\)', css) == ['--gm-cat-1', '--gm-cat-2', '--gm-cat-3', '--gm-cat-7']
print('Analysis page test passed.')
