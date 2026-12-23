"""Dashboard (index.html) in the 1.4 look: the live figures are set in the display face with tabular numerals, the instruments
appear with one gentle reveal (not under reduced motion), no colour literal is left in the page,
and a finger gets 44 px targets on a coarse pointer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
html = shellbar.read_source('index.html')
css = (WEB / 'theme.css').read_text(encoding='utf-8')

value = re.search(r'\.gauge-value\{([^}]*)\}', html).group(1)
assert 'var(--gm-font-display)' in value and 'tabular-nums' in value, value
reveal = re.search(r'@media\s*\(prefers-reduced-motion:\s*no-preference\)\s*\{[^@]*?\.live-grid\{[^}]*animation:\s*gm-reveal', html)  # on the grid, which stays displayed: it plays once, not at every switch back from the Machine view
assert reveal and '@keyframes gm-reveal' in html, 'reveal'

# Start shot: amber until the temperature is stable, green when it is (the accent is green too, so the base state is not the accent)
assert re.search(r'\.shot-btn:not\(:disabled\):not\(\.ready\):not\(\.stop\)\{[^}]*background:var\(--gm-warn-fill\)', html)
# no colour literal in the page: tokens only (the pre-paint theme-color meta and inline artwork excepted)
text = re.sub(r'<svg\b.*?</svg>', '', html, flags=re.S)
text = re.sub(r'<meta name="theme-color"[^>]*>', '', text)
assert not re.findall(r'#[0-9a-fA-F]{6}\b', text), sorted(set(re.findall(r'#[0-9a-fA-F]{6}\b', text)))

# a long banner line (Offline) must not widen the page on a phone: the state column may shrink (a 632 px banner made the page 648 px wide)
assert re.search(r'\.dash-state\{[^}]*grid-template-columns:minmax\(0,1fr\)', html), 'dash-state column'
# a finger: 44 px
coarse = re.search(r'@media\s*\(pointer:\s*coarse\)\s*\{(.*?)\n  \}', html, re.S).group(1).replace(' ', '')
for sel in ('.mode-btn', '.shot-btn', '.lane-chip', '.btn.small'):
    assert re.search(re.escape(sel.replace(' ', '')) + r'[^{]*\{[^}]*min-height:4[4-9]px', coarse), sel
# a sideways phone, Instruments view: the chart over the whole width (three lanes), inside the screen height; the gauges under it, one scroll away
side = re.search(r'@media\(orientation:landscape\) and \(max-height:520px\) and \(max-width:999px\)\{(.*?)\n  \}', html, re.S).group(1).replace(' ', '')
assert '.history-card{order:-1;height:var(--live-h,300px)' in side and 'grid-template-columns:minmax(0,1fr)' in side
assert '.instruments{grid-template-columns:repeat(4,minmax(0,1fr))' in side and '.history-chart{flex:1;height:auto' in side
assert "window.innerHeight < 520 ? 220 : 380" in html  # the fitted height may be short enough for a 440 px screen
print('Dashboard look test passed.')
