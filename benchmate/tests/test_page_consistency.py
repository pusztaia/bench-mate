"""Page consistency (1.4): an empty page says one thing instead of several empty cards, the Gear cards never leave one alone in a row, and a page has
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

# Gear: 1 column, 2 from 700 px, 4 from 1500 px: four cards never leave one alone
gear = read('gear.html')
assert not re.search(r"\.kinds\{[^}]*auto-fit", gear)
assert "@media (min-width:700px){.kinds{grid-template-columns:repeat(2,minmax(0,1fr))}}" in gear and "@media (min-width:1500px){.kinds{grid-template-columns:repeat(4" in gear

# one filled button: Run backflush is outlined (its badge says Due), the in-page Save gives way to the phone's save bar
diag = read('diagnose.html')
assert '<button class="btn primary" id="backflushBtn"' in diag and '<button class="btn" id="backflushDone"' in diag, 'Run backflush is the one filled button of its view'
assert "$('saveGenerated').classList.toggle('primary', !shown)" in read('generator.html')

# the Inventory pages share one head: the title, then the Beans / Milk / Gear switch
for name, title in (('beans', 'Beans'), ('milk', 'Milk'), ('gear', 'Gear')):
    html = read(f'{name}.html')
    head = re.search(r'<div class="gm-page-head compact">\s*<h1 class="gm-page-title">(\w+)</h1>\s*<nav class="gm-subnav" aria-label="Inventory">', html)
    assert head and head.group(1) == title, name
print('Page consistency test passed.')
