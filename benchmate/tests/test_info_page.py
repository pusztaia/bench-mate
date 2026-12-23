"""The Info page (1.4): the parts a bar can jump to, every page described (Gear too) with its details folded, and what goes to an AI listed button by button."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

html = (Path(__file__).resolve().parents[1] / 'web' / 'info.html').read_text(encoding='utf-8')

for i in ('installation', 'writes', 'water', 'pages', 'how', 'privacy'):
    assert f'id="{i}"' in html, i
assert "anchorBar(" in html and "from './fold.js'" in html
# the installation, then what writes to the machine
assert html.index('id="installation"') < html.index('id="writes"') < html.index('id="water"') < html.index('id="pages"') < html.index('id="how"') < html.index('id="privacy"')
assert 'id="backup"' not in html and 'bkBtn' not in html, 'the full backup moved to Settings -> Data'

# every page has a card: the navigation's order, Gear included, details folded (no `open`)
titles = re.findall(r'<h3><a href="[^"]+">([^<]+)</a></h3>', html)
assert titles == ['Dashboard', 'Shots → Viewer', 'Shots → Analysis', 'Shots → Insights', 'Profiles', 'Inventory → Beans', 'Inventory → Milk', 'Inventory → Gear', 'Diagnose'], titles
assert 'Telegram' in html
assert '<details class="more" open' not in html and html.count('<details class="more">') == 10
assert not re.search(r'd\.open\s*=', html), 'no script opens the details by screen width any more'

# what goes to an AI: one line per button, in the privacy part
priv = html[html.index('id="privacy"'):]
for button in ('Explain this shot', 'Ask AI', 'Suggest with AI', 'Read with AI', 'Suggest'):
    assert f'<i>{button}</i>' in priv, button
assert 'never prices, bags, usage or shots' in priv and 'benchmate-gemini-api-key' in priv
# the four long text parts fold, closed at first; a #hash link opens its part
assert "folds[id] = foldSection($(id), { id, open: false }); folds[id].setSummary(SENTENCE[id])" in html
sentences = html[html.index('const SENTENCE = {'):html.index('for (const id of Object.keys(SENTENCE))')]
for i in ('writes', 'water', 'how', 'privacy'):
    assert re.search(r'<h2 id="%sTitle"><svg[^>]*aria-hidden="true">.*?</svg><span>' % i, html), i      # a pictogram in front of the title
    assert re.search(r"%s: '[^']{30,}\.'," % i, sentences), i                                           # and one sentence under it
assert 'hashchange' in html and 'fold: folds.privacy' in html and 'fold: folds.writes' in html
# the bar lists the parts in the order they are on the page
bar = re.findall(r"\{ id: '(\w+)', label: '[^']+', section", html[html.index('anchorBar({'):])
assert bar == ['installation', 'writes', 'water', 'pages', 'how', 'privacy'], bar
# the jump bar is the chip row under the title on every width (after 1.5.66): no rail on the left of a wide screen
assert 'main.shell>.gm-anchors{grid-column:1' not in html and 'grid-template-columns:180px' not in html
print('Info page test passed.')
