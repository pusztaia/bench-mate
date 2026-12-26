"""Coffee water (1.4): the Knowledge tab's Coffee water page (coffee-water.html) explains it (four recipes, making it, fine-tuning, the machine-protection caution, sources) and the Beans page loads
web/water-recipes.js and draws a small water fold-out on every coffee card; colours are tokens only."""
import testmode  # noqa: F401  (first: no connection off this computer)
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
info = (web / 'coffee-water.html').read_text(encoding='utf-8')
assert 'id="water"' in info and 'Coffee water' in info
assert 'id="water"' not in (web / 'info.html').read_text(encoding='utf-8'), 'Info no longer carries it'
page = (web / 'coffee-water-page.js').read_text(encoding='utf-8')
for text in ('Protect the machine', 'no calcium', 'taste experiment', 'La Marzocco', 'coffee-water-page.js', 'knowledge.css'):
    assert text in info, text
assert '<style' not in info and 'baking powder' in page and "from './water-recipes.js'" in page, 'the recipes and the grams come from the one module (run-water-recipes.mjs checks them)'
# both Knowledge pages only read, and what a coffee is called reaches the page escaped
wheel = (web / 'flavour-wheel-page.js').read_text(encoding='utf-8')
for js in (page, wheel):
    assert "api('/api/beans')" in js and 'method:' not in js and 'fetch(' not in js and 'esc(c.name)' in js
import re
css = (web / 'knowledge.css').read_text(encoding='utf-8')
assert not re.search(r'#[0-9a-fA-F]{3,8}\b(?![^{]*\{)|rgba?\(', css), 'colours only as tokens'
import shellbar
beans = shellbar.read_source('beans.html')
assert "from './water-recipes.js'" in beans and 'window.gmWater' in beans
assert 'function waterCard' in beans and '${waterCard(b)}' in beans and 'href="coffee-water.html"' in beans
body = beans[beans.index('function waterCard'):beans.index('function beanCard')]
assert 'suggestWater(b)' in body and 'if (!window.gmWater) return' in body, 'the card is left out until the module is there'
print('water pages ok')
