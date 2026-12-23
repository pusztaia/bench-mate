"""The Dashboard chart in three lanes (index.html + dash-lanes.js): a header and a plot per lane, the old legend and single plot are gone, the header buttons are 44 px for a finger,
a sideways phone gets the chart over the whole width with the gauges under it, and the weight target is recorded with the live samples."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
import shellbar
html = shellbar.read_source('index.html')
assert (web / 'dash-lanes.js').is_file() and "from './dash-lanes.js'" in html
for lane in ('pf', 'temp', 'w'):
    assert f'id="head-{lane}"' in html and f'id="plot-{lane}"' in html, lane
assert 'class="history-chart lanes"' in html
assert 'historyLegend' not in html and 'history-legend' not in html and 'HISTORY_SERIES' not in html, 'the legend is replaced by the lane headers'
# 1.5: the chart's state and events are the chart kit's lane chart (charts/timeseries.js), which the page uses; tests/run-timeseries.mjs runs it
kit = (web / 'charts' / 'timeseries.js').read_text(encoding='utf-8')
assert "from './charts/timeseries.js'" in html and "createTimeSeries({ host: $('historyChart')" in html and 'renderHistoryChart() { historyChart?.render(); }' in html
assert "closest?.('[data-series]')" in kit and "'gm-history-hidden'" in kit, 'a header button hides a curve, remembered in this browser'
for ev in ('pointermove', 'pointerdown', 'pointerleave'):
    assert f"'{ev}'" in kit, ev
assert 'touch-action:pan-y' in html, 'a finger on a lane still scrolls the page'
assert '.lane-chip{min-height:44px}' in html, 'a finger: the header buttons are 44 px'
# a sideways phone: the headers stand left of their lane, no height to spare
side = re.search(r'@media\(orientation:landscape\) and \(max-height:520px\) and \(max-width:999px\)\{(.*?)\n  \}', html, re.S).group(1)
assert '.lane{flex-direction:row}' in side and '.lane-head{flex:none;flex-direction:column' in side
print('dash lanes page ok')
