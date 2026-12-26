"""The long pages fold (fold.js): the Viewer, Diagnose and Profiles pages wire it, their cards have the ids the anchor bar jumps to, and the
safety note of the backflush guide comes before the button that writes to the machine. The behaviour in a browser: tests/check_folds.py."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
import shellbar
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
read = shellbar.read_source

css = read('theme.css')
for sel in ('.gm-fold.gm-folded > :not(.gm-fold-head)', '.gm-fold-btn', '.gm-fold-sum', '.gm-anchors{position:sticky'):
    assert sel in css, sel
assert not re.search(r'\.gm-(fold|anchors)[^{]*\{[^}]*#[0-9a-fA-F]{3,6}\b', css), 'the fold styles take tokens, no colour literal'

# Viewer (1.5): the chart comes before the details card; the phase table, the diagnosis and the PID are tabs, one at a time (no folds, no anchor bar)
viewer = read('shot-viewer.html')
# 1.6.17: the shot is one panel: the head (name and figures), the chart, the result, the rating row with the recipe, the tabs
assert viewer.index('id="headCard"') < viewer.index('id="chartCard"') < viewer.index('id="resultCard"') < viewer.index('id="notesCard"') < viewer.index('id="detailCard"') < viewer.index('id="tabPhases"') < viewer.index('id="tabDiagnosis"') < viewer.index('id="tabPid"')
head = viewer[viewer.index('id="headCard"'):viewer.index('id="chartCard"')]
for inside in ('shotTitle', 'shotMeta', 'shotFacts', 'shotSaved'):
    assert f'id="{inside}"' in head, inside
rate = viewer[viewer.index('id="notesCard"'):viewer.index('id="detailCard"')]
for inside in ('ntStars', 'milkRow', 'pidIcon', 'ntEdit', 'ntHint', 'ntBody', 'shotStop'):
    assert f'id="{inside}"' in rate, inside
assert 'shotRef' not in viewer and 'Rating &amp; notes</h2>' not in viewer
main = read('viewer/main.js')
assert "from './tabs.js'" in main and "createTabs({ list: $('vwTabs')" in main and 'fold.js' not in main and 'anchorBar' not in main, 'the Viewer has tabs, no folds and no anchor bar'
for want in ('role="tablist"', 'data-tab="phases"', 'data-tab="diagnosis"', 'data-tab="pid"', 'id="dxHost"', 'id="tbTable"', 'id="pidBody"'):
    assert want in viewer, want
assert 'id="tableCard"' not in viewer and 'id="diagCard"' not in viewer
assert "foldSection($('notesCard')" not in main and "label: 'Notes'" not in main, 'the rating row is part of the shot card: no fold, no Notes tab'
assert "'dx:rendered'" in main and "'dx:rendered'" in read('shot-diagnosis.js')

# Diagnose: four views as tabs (Health, Cleaning, PID, Update and backup); a run in progress opens Cleaning
diag = read('diagnose.html')
assert "foldSection" not in diag and "anchorBar" not in diag and "from './viewer/tabs.js'" in diag and 'role="tablist"' in diag
assert all(f'data-tab="{i}"' in diag for i in ('health', 'cleaning', 'pid', 'update')) and 'class="gm-tab gm-wide-only" role="tab" type="button" id="tabBtnPid"' in diag, 'PID waits for the iPad and the computer'
assert re.search(r'function showLive\(st\) \{\s*cleaningFold\.open\(\)', diag), 'a backflush run is never hidden behind another view'
assert "{ backflush: 'cleaning', backup: 'update', firmware: 'update' }" in diag, 'the addresses of the tabs before 1.6.20 still open their view'
for i in ('health', 'cleaning', 'backflush', 'update', 'backup', 'firmware'):
    assert f'id="{i}"' in diag, i
assert diag.index('class="bfg-warn"') < diag.index('id="bfgWrite"'), 'read the safety note before the button that writes to the machine'
assert 'gmPidFold = viewApi' in diag and 'gmPidFold?.setSummary' in read('pid-page.js')
assert 'start-up address' not in read('machine.js') and "address is not saved yet" in read('machine.js')

# Profiles: the four steps are an accordion on a narrow screen, the cards have ids that cannot clash with the page's own (radar, curve ...)
gen = shellbar.read_page('generator.html')
for i in ('coffee', 'flavour', 'name', 'radar', 'curve', 'profiles'):
    assert f'id="sec-{i}"' in gen, i
assert len(re.findall(r'\sid="radar"', gen)) == 1, 'the radar svg keeps the only id="radar"'
assert 'window.gmFoldSummaries?.()' in gen and "from './fold.js'" in gen
assert 'id="sec-save"' not in gen, 'Name, description and Save are one card (step 3)'
assert "'saveGenerated'" in gen and 'id="saveGenerated"' in gen     # the save bar clicks the real button
# the generator only saves: no Send to GaggiMate, no JSON buttons (a saved profile is sent from Your profiles, which asks first)
for gone in ('sendToMachine', 'downloadJson', 'copyJson', 'genSend', 'genJson', 'jsonOut', 'renderJson', 'Raw JSON profile'):
    assert gone not in gen, gone
assert 'savedSend' not in gen and 'class="btn iconBtn savedEdit"' in gen and 'id="editorSend"' in gen and 'Name, description &amp; save' in gen
print('Fold pages test passed.')
