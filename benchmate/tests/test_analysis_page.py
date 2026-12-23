"""Shots -> Analysis page (shot-analysis.html + analysis-page.js): the contract the page's script and the checks rely on, with no
Deep Dive left in it, and 44 px targets on a finger. (The behaviour is checked in a browser by tests/capture_pages.py and the engine
by tests/run-analysis-engine.mjs.)"""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
html = (WEB / 'shot-analysis.html').read_text(encoding='utf-8')
js = (WEB / 'analysis-page.js').read_text(encoding='utf-8')

assert 'viewport-fit=cover' in html and '<script type="module" src="analysis-page.js">' in html
for word in ('deepdive', 'Deep Dive', '/analyzer', 'iframe'):
    assert word.lower() not in html.lower() and word.lower() not in js.lower(), word
ids = ('viewSwitch', 'headActions', 'listView', 'stList', 'stBar', 'libSearch', 'libSort', 'libProfile', 'libCoffee', 'libUnrated', 'libCount', 'shotView', 'chartCard', 'cvMain', 'cvTemp', 'cvLegend', 'cvReadout', 'cvPlay', 'cvZoomIn', 'cvPhase', 'tablePreset', 'phaseTable',
       'compareView', 'cmpPicker', 'cmpChart', 'cmpMetric', 'cmpTable', 'statsView', 'statsProfile', 'statsDays', 'statsTable', 'statsTrend',
       'statsMetric', 'syncBtn', 'status', 'archiveProgress')
nav_js = (Path(__file__).resolve().parents[1] / 'web' / 'shots' / 'navigator.js').read_text(encoding='utf-8')   # the shared bar above the list (shots/navigator.js) carries these ids
assert 'id="navBar"' in html and 'mountNavigator' in js and 'shots/navigator.css' in html
for i in ids:
    assert f'id="{i}"' in html or f'id="{i}"' in nav_js, i
assert all(f'data-view="{v}"' in html for v in ('shot', 'compare', 'stats'))
# the list is the Viewer's: the same filtering (profile, coffee, unrated) from the Viewer's library module, and the rows' words from a pure module
assert "from './viewer/library.js'" in js and 'filterRows' in js and 'groupCounts' in js and "from './analysis-library.js'" in js
shots_css = (WEB / 'shots' / 'shots.css').read_text(encoding='utf-8')
assert 'dim: r => otherProfile(' in js and '.st-row.dim,.st-card.dim{opacity:' in shots_css, 'the shots of other profiles than the first ticked one are dimmed'
# Compare: the curve is chosen with pictogram buttons (the select stays, hidden, as the page's state), and every picked shot's chip carries the curve's pictogram
assert 'id="cmpMetricBtns"' in html and 'id="cmpMetric" hidden' in html and 'an-metric' in html and 'cmpMetricBtns' in js
assert re.search(r'an-pick-ic.*pictogram\(', js), 'the pick chips show the curve pictogram'
# the shot view has the Shot Viewer's chart card (one module, one stylesheet), not a chart of its own
assert 'viewer/chart-card.css' in html and 'createChartView' in js and 'data-series=' not in html
assert not (WEB / 'viewer' / 'chart-card.css').read_text(encoding='utf-8').count('#') or not re.search(r'#[0-9a-fA-F]{3,6}\b', (WEB / 'viewer' / 'chart-card.css').read_text(encoding='utf-8'))
# the script reads these routes only, and never writes to the machine (pins and the sync are this server's)
routes = set(re.findall(r"['`](/api/[a-z/_-]+)", js))
assert routes <= {'/api/status', '/api/shots', '/api/shots/', '/api/shots/pins', '/api/insights', '/api/profiles', '/api/profiles/', '/api/sync/profiles',
                  '/api/archive/progress', '/api/archive/sync/start', '/api/shots/favorites'}, routes
assert 'machine/' not in js and 'WebSocket' not in js
# the page's own coarse-pointer block: every control is 44 px high on a finger
coarse = re.search(r'@media \(pointer:coarse\)\{(.*?)\n  \}', html, re.S).group(1).replace(' ', '')
for sel in ('.an-viewsbutton', '.legend-toggle', '.an-pick'):
    assert sel in coarse, sel
assert 'min-height:44px' in coarse and '.an-pickbutton,.legend-toggle{min-width:44px}' in coarse
# the list view (shots/shot-table.js: a table, cards on a phone) with the Compare ticks and the pins, and the shot view, instead of the side list (2026-11-27)
assert 'href="shots/shots.css"' in html and 'headActionsHtml({ files: false })' in js and "from './shots/shot-table.js'" in js
assert 'ticks: true' in js and 'pins: state.pins' in js and 'tick(state.ticks, box.dataset.key, 4)' in js and 'Compare takes at most 4 shots.' in js
assert not any(s in html + js for s in ('an-layout', 'an-lib', 'libToggle', 'libList', 'lib-item', 'foldListForShot', 'sync-bar'))
# colours only through tokens (tests/test_no_hardcoded_colours.py also covers it)
assert not re.findall(r'#[0-9a-fA-F]{6}\b', re.sub(r'<meta name="theme-color"[^>]*>', '', html) + js)   # (the pre-paint theme-color meta is the one allowed literal)
print('Analysis page test passed.')
# the head row (after 1.5.58): Shot | Compare | Statistics in it (no Compare (n) button under it), the switch's Compare compares the ticked shots,
# and on a phone Viewer | Analysis | Insights fold into one menu
head = html.split('class="gm-page-head compact"', 1)[1].split('</main>', 1)[0].split('id="listView"', 1)[0]
assert 'id="viewSwitch"' in head and 'cmpGo' not in html and 'cmpGo' not in js
assert "if (b.dataset.view === 'compare') { state.cmp = [...state.ticks];" in js
assert 'class="st-pages"' in head and all(f'href="{h}"' in head for h in ('shot-viewer.html', 'shot-analysis.html', 'shot-insights.html'))
assert '.gm-page-head .gm-subnav[aria-label="Shots"]{display:none}.st-pages{display:block}' in shots_css
