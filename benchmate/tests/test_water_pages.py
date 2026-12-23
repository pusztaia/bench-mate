"""Coffee water (1.4): the Knowledge tab's Coffee water page (coffee-water.html) explains it (four recipes, making it, fine-tuning, the machine-protection caution, sources) and the Beans page loads
web/water-recipes.js and draws a small water fold-out on every coffee card; colours are tokens only."""
import testmode  # noqa: F401  (first: no connection off this computer)
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
info = (web / 'coffee-water.html').read_text(encoding='utf-8')
assert 'id="water"' in info and 'Coffee water' in info
assert 'id="water"' not in (web / 'info.html').read_text(encoding='utf-8'), 'Info no longer carries it'
for text in ('A · Clarity', 'B · Juicy', 'C · Balanced', 'D · Round', '0.86 g', '0.25 g', '0.92 g', '0.29 g', '0.34 g', '0.42 g', 'Protect the machine', 'baking powder', 'La Marzocco'):
    assert text in info, text
import shellbar
beans = shellbar.read_source('beans.html')
assert "from './water-recipes.js'" in beans and 'window.gmWater' in beans
assert 'function waterCard' in beans and '${waterCard(b)}' in beans and 'href="coffee-water.html"' in beans
body = beans[beans.index('function waterCard'):beans.index('function beanCard')]
assert 'suggestWater(b)' in body and 'if (!window.gmWater) return' in body, 'the card is left out until the module is there'
print('water pages ok')
