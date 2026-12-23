"""Inventory (Beans, Milk, Gear), Profile Generator and Info in the 1.4 look: the Milk crate panels use the fixed
--gm-machine-* tokens (dark in both themes, like the Machine view), no colour literal is left outside the drawn artwork,
and a finger (iPhone, iPad) gets 44 px targets on the pages' own small controls."""
import testmode  # noqa: F401  (first: no connection off this computer)
import shellbar
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'


def page(name):
    return shellbar.read_source(name)


def without_art(text):
    text = re.sub(r'<svg\b.*?</svg>', '', text, flags=re.S)           # inline artwork (the bottle and carton drawings)
    return re.sub(r'<meta name="theme-color"[^>]*>', '', text)        # the pre-paint colour


def coarse(name):
    text = page(name)
    return re.search(r'@media\s*\(pointer:\s*coarse\)\s*\{(.*?)\n\s*\}', text, re.S).group(1).replace(' ', '')


for name in ('beans.html', 'milk.html', 'gear.html', 'generator.html', 'info.html', 'world-map.css'):
    text = without_art((WEB / name).read_text(encoding='utf-8'))
    assert not re.findall(r'#[0-9a-fA-F]{6}\b', text), (name, sorted(set(re.findall(r'#[0-9a-fA-F]{6}\b', text))))

milk = page('milk.html')
type_rule = re.search(r'\.type\{([^}]*)\}', milk).group(1)   # 1.5 phase 6b: the stock tiles are on the page's own surface, no dark crate scene
assert 'var(--gm-line)' in type_rule and 'var(--gm-sunken)' in type_rule and 'var(--gm-machine' not in type_rule, type_rule
assert 'var(--gm-muted)' in re.search(r'\.type \.sum\{([^}]*)\}', milk).group(1)
assert 'var(--gm-machine' not in re.search(r'\.crate\{([^}]*)\}', milk).group(1)

gen = coarse('generator.html')
assert '.miniRange{min-height:44px}' in gen and '.info-i::after{content:"";position:absolute;inset:-12px}' in gen, gen
assert '.checkFieldinput{width:22px;height:22px}' in gen
beans = coarse('beans.html')
assert '#newBtn{min-width:44px}' in beans and 'importBtn' not in beans, beans   # the Import button is gone: New bean reads a page (after 1.5.65)
# an open milk carton: its amount can be typed by hand (Set amount -> /api/milk/cartons/left), never on a sealed or grouped carton
milk_page = shellbar.read_source('milk.html')
assert "data-act=\"left\"" in milk_page and "'/api/milk/cartons/left'" in milk_page and "c.status === 'open' && c.ids.length === 1" in milk_page
print('Inventory pages test passed.')
