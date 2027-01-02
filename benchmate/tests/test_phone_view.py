"""The phone view (1.4): only what is used at the counter. On a phone (the tab bar's width, 760 px) Shots has no Analysis,
Inventory has no Gear, Diagnose has no PID section, and the Info tab leaves the bar for a button beside the gear. The pages stay reachable by address."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
read = shellbar.read_page   # the page as the browser builds it (ui/shell-bar.js fills the bar and the area switches)
PAGES = ['index', 'shot-viewer', 'shot-analysis', 'shot-insights', 'shot-usage', 'generator', 'beans', 'milk', 'gear', 'diagnose', 'info']

css = read('theme.css')
rule = css.index('.gm-wide-only{display:none!important}')
assert css[:rule].rindex('@media') == css[:rule].rindex('@media (max-width:760px)'), 'gm-wide-only hides on a phone, inside the 760 px query'
assert re.search(r'\.gm-menu-btn[^{]*\{display:none\}', css) and '@media (max-width:760px), (orientation:landscape) and (max-height:520px)' in css, 'the menu button only on a phone, either way up'

for name in PAGES:
    html = read(f'{name}.html')
    # the bar: every area in the one list (the phone's menu), Settings under it, the menu button at the end
    assert re.search(r'<nav class="gm-nav".*?<a href="info\.html"(?: aria-current="page")?>.*?class="gm-menu-settings".*?</nav>', html, re.S), f'{name}: Info and Settings in the list'
    assert 'gm-menu-btn' in html, f'{name}: the menu button'
    assert len(re.findall(r'<a href="(?:beans|shot-viewer|index|generator|diagnose)\.html"[^>]*gm-wide-only', html)) == 0, f'{name}: a main tab must stay'

# Shots: Analysis; Inventory: Gear
for name in ('shot-viewer', 'shot-analysis', 'shot-insights', 'shot-usage'):
    sub = re.search(r'aria-label="Shots">(.*?)</nav>', read(f'{name}.html'), re.S).group(1)
    assert re.search(r'<a href="shot-analysis\.html" class="gm-wide-only"', sub) and 'gm-wide-only' not in sub.replace('shot-analysis.html" class="gm-wide-only"', ''), name
for name in ('beans', 'milk', 'gear'):
    sub = re.search(r'aria-label="Inventory">(.*?)</nav>', read(f'{name}.html'), re.S).group(1)
    assert re.search(r'<a href="gear\.html" class="gm-wide-only"', sub) and sub.count('gm-wide-only') == 1, name


# Diagnose: the PID section and its anchor wait for the iPad; Health, Cleaning and Backflush stay
diag = read('diagnose.html')
assert 'class="dg-view pid-card gm-wide-only" id="pidSection"' in diag
assert 'class="gm-tab gm-wide-only" role="tab" type="button" id="tabBtnPid"' in diag, 'the PID tab waits for the iPad and the computer (1.5: tabs instead of the anchor bar)'
for keep in ('id="health"', 'id="cleaning"', 'id="backflush"'):
    assert keep in diag and f'{keep[:-1]} gm-wide-only' not in diag
print('Phone view test passed.')
