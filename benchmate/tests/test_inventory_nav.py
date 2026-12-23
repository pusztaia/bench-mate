"""The top bar's fourth tab is Inventory (it opens beans.html and stays highlighted on milk.html), on every page."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
import shellbar
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
PAGES = ['index', 'shot-viewer', 'shot-analysis', 'shot-insights', 'generator', 'beans', 'diagnose', 'info', 'milk', 'gear']

for name in PAGES:
    html = shellbar.read_page(f'{name}.html')
    nav = re.search(r'<nav class="gm-nav".*?</nav>', html, re.S).group(0)
    tab = re.search(r'<a href="beans\.html"[^>]*>.*?</a>', nav, re.S).group(0)
    assert '<span>Inventory</span>' in tab and '<span>Beans</span>' not in tab, (name, tab[-80:])
beans = shellbar.read_page('beans.html')
assert '<nav class="gm-subnav" aria-label="Inventory">' in beans and re.search(r'<a href="milk\.html"[^>]*>(<svg.*?</svg>)Milk</a>', beans, re.S)  # a pictogram, then the word
assert 'aria-current="page"' in re.search(r'<a href="beans\.html"[^>]*>', re.search(r'<nav class="gm-nav".*?</nav>', beans, re.S).group(0)).group(0)
for name in ('beans', 'milk', 'gear'):
    page = shellbar.read_page(f'{name}.html')
    switch = re.search(r'<nav class="gm-subnav" aria-label="Inventory">.*?</nav>', page, re.S).group(0)
    labels = re.findall(r'<a href="(\w+)\.html"[^>]*>(?:<svg.*?</svg>)(\w+)</a>', switch, re.S)
    assert labels == [('beans', 'Beans'), ('milk', 'Milk'), ('gear', 'Gear')], (name, labels)   # Knowledge (the flavour wheel and Coffee water): its own top-bar tab is current (not Inventory, not Info); no Inventory switch
for name in ('knowledge', 'coffee-water'):
  page = shellbar.read_page(f'{name}.html')
  bar = re.search(r'<nav class="gm-nav".*?</nav>', page, re.S).group(0)
  assert re.search(r'<a href="knowledge\.html" aria-current="page">', bar) and bar.count('aria-current') == 1, 'Knowledge is the current tab'
  assert 'aria-label="Inventory"' not in page, 'no Inventory switch'
  sw = re.search(r'<nav class="gm-subnav" aria-label="Knowledge">.*?</nav>', page, re.S).group(0)
  assert re.findall(r'<a href="([\w-]+)\.html"[^>]*>([\w ]+)</a>', sw) == [('knowledge', 'Flavour wheel'), ('coffee-water', 'Coffee water')], sw
# the shell renders from one list: every page names its area and loads the script, and no page carries its own copy of the bar
for p in sorted(WEB.glob('*.html')):
    t = p.read_text(encoding='utf-8')
    if p.name in ('dashboard.html', 'ui-specimen.html', 'flavour-wheel.html'):   # (flavour-wheel.html only sends an old bookmark to knowledge.html)
        continue
    assert re.search(r'<header class="gm-bar" data-area="(dashboard|shots|profiles|inventory|knowledge|diagnose|info)"></header>\s*<script src="ui/shell-bar\.js"></script>', t), (p.name, 'shell header')
    assert 'class="gm-nav"' not in t and 'id="main"' in t, (p.name, 'no hand-written bar; the skip link target')
# the Inventory tab is a stock box (not the bean: that is Beans, one level down); the Milk card of the Info page is a carton, not a bean
BOX = 'M12 3 4 7.2v9.6L12 21l8-4.2V7.2z'
assert BOX in re.search(r'<symbol id="area-inventory".*?</symbol>', (WEB / 'icons' / 'ui.svg').read_text(encoding='utf-8')).group(0), 'the box'
for name in PAGES + ['knowledge', 'coffee-water']:
    html = shellbar.read_page(f'{name}.html')
    tab = re.search(r'<a href="beans\.html"[^>]*>.*?</a>', re.search(r'<nav class="gm-nav".*?</nav>', html, re.S).group(0), re.S).group(0)
    assert 'ui.svg#area-inventory' in tab, (name, 'the Inventory tab icon')
info = (WEB / 'info.html').read_text(encoding='utf-8')
milk_card = re.search(r'<div class="head">(<svg(?:(?!</svg>).)*</svg>)<h3><a href="milk\.html">Inventory → Milk</a></h3>', info, re.S).group(1)   # (the one svg right before the title)
assert "ui.svg#milk" in milk_card and 'ellipse' not in milk_card, 'the Milk card has the carton'
# one name everywhere: the top bar's tab is the area, the page's title is the view inside it (and the browser tab says both)
TITLES = {'shot-viewer': ('Viewer', 'Shots'), 'shot-analysis': ('Analysis', 'Shots'), 'shot-insights': ('Insights', 'Shots'),
          'beans': ('Beans', 'Inventory'), 'milk': ('Milk', 'Inventory'), 'gear': ('Gear', 'Inventory'), 'generator': ('Profiles', None)}
for name, (view, area) in TITLES.items():
    html = (WEB / f'{name}.html').read_text(encoding='utf-8')
    assert f'<h1 class="gm-page-title">{view}</h1>' in html, (name, 'the page title')
    want = f'<title>{view} · {area} · BenchMate</title>' if area else f'<title>{view} · BenchMate</title>'
    assert want in html, (name, 'the browser tab')
for old in ('Shot viewer', 'Shot analysis', 'Shot insights', 'Coffee library', 'Profile generator'):
    for name in PAGES:
        html = (WEB / f'{name}.html').read_text(encoding='utf-8')
        shown = re.sub(r'<script.*?</script>', '', html, flags=re.S)   # the visible markup, not code comments
        assert f'>{old}<' not in shown and f'<title>{old}' not in shown, (name, old)
print('Inventory navigation test passed.')
