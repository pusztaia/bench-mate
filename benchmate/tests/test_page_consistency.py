"""Page consistency (1.4): an empty page says one thing instead of several empty cards, the four parts of Gear never leave one alone in a row, and a page has
one filled primary action (a group of equal choices, like the drink buttons, counts as one)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
read = shellbar.read_page   # the page as the browser builds it (ui/shell-bar.js fills the bar and the area switches)

# an empty library / no milk yet / no coffee in the library: the empty cards are not drawn
beans = read('beans.html')
assert "const none = BEANS.length === 0;" in beans and "$('advicePanel').hidden = none;" in beans and "$('worldMap').hidden = none;" in beans
assert "$('twoPane').hidden = none;" in beans and "$('emptyLibrary').hidden = !none;" in beans
milk = read('milk.html')
for want in ("fresh = !cartons.length", "$('shelfPanel').hidden = fresh;", "$('usePanel').hidden = fresh;", "$('drinksPanel').hidden = fresh;",
             "$('newCartonBtn').classList.toggle('primary', !cartons.length)"):
    assert want in milk, want
assert "$('worldMap').hidden = !state.beans.length;" in read('shot-insights.html')

# Gear: the four parts in use in one row, two by two on a phone: never one alone; Use this is the one filled button outside the form
gear = read('gear.html')
assert '.ge-way{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))' in gear and '.ge-way{grid-template-columns:repeat(2,minmax(0,1fr))' in gear
assert gear.count('btn primary') == 2, 'Use this and the form\'s Save'

# one filled button: Run backflush is outlined (its badge says Due), the in-page Save gives way to the phone's save bar
diag = read('diagnose.html')
assert '<button class="btn primary" id="backflushBtn"' in diag and '<button class="btn" id="backflushDone"' in diag, 'Run backflush is the one filled button of its view'
assert read('generator.html').count('class="btn primary" id="saveGenerated"') == 1 and 'class="btn" id="saveSend"' in read('generator.html'), 'Save is the one filled button of the new profile'

# the Inventory pages share one head: the title, then the Beans / Milk / Gear switch
for name, title in (('beans', 'Beans'), ('milk', 'Milk'), ('gear', 'Gear')):
    html = read(f'{name}.html')
    head = re.search(r'<div class="gm-page-head compact">\s*<h1 class="gm-page-title">(\w+)</h1>\s*<nav class="gm-subnav" aria-label="Inventory">', html)
    assert head and head.group(1) == title, name
print('Page consistency test passed.')
