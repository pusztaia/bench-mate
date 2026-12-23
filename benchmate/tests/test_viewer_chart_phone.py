"""The Viewer's Shot chart on an iPhone (1.4): the curves and the phases sit behind two buttons that open a list, and a row of tiny icons above the chart shows the
curves that are on. Only the Viewer asks for it (els.compact); Shots -> Analysis keeps its legend. The behaviour in a browser is checked by check_viewer_chart_phone.py."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
read = lambda p: (WEB / p).read_text(encoding='utf-8')
css, js, main = read('viewer/chart-card.css'), read('viewer/chartview.js'), read('viewer/main.js')

# the phone's size is the Dashboard's: upright <= 760 px, or a short touch screen (sideways); the wide layout is not touched
assert '@media (max-width:760px), (max-height:500px) and (pointer:coarse){' in css
assert '.vw-cbar{display:none}' in css
phone = css[css.index('@media (max-width:760px), (max-height:500px) and (pointer:coarse){'):]
assert '.has-cbar .vw-legend,.has-cbar .vw-phasebar{display:none}' in phone   # only a card the Viewer marked loses its legend
assert re.search(r'\.vw-cbtn\{[^}]*min-height:44px', phone) and re.search(r'\.vw-prow\{[^}]*min-height:44px', phone)
assert not re.search(r'#[0-9a-fA-F]{3,8}\b|rgba?\(', phone), 'tokens only'

# the Viewer asks for it, Analysis does not
assert 'compact: true' in main
assert 'compact' not in read('analysis-page.js') and 'compact: true' not in read('shot-analysis.html')
# the component: two buttons, two lists (curves as switches, phases as a choice), the icon row; Escape and a tap outside close; a switch keeps the list open
for want in ("data-pop=\"curves\"", "data-pop=\"phase\"", 'class="vw-strip"', "role=\"switch\"", "e.key !== 'Escape'", "document.addEventListener('pointerdown'",
             "if (key) return toggle(key.dataset.key);", "setDomain(at < 0 ? null : phaseDomain(view.shot, at), at); return openPop('')"):
    assert want in js, want
print('Viewer chart phone test passed.')
