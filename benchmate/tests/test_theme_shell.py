"""Shell: Settings names the themes Light / Dark / Like your device (values unchanged), the theme-color meta default is the dark page
colour on every page (shell.js sets the right one), the app shapes are the 1.4 ones, the shared classes exist, and the
target devices (iPhone 16 Pro Max, iPad 10th gen) are served: viewport-fit=cover on every page, the side safe areas in the
page margins, 44 px touch targets on a coarse pointer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
shell = (WEB / 'shell.js').read_text(encoding='utf-8')
css = (WEB / 'theme.css').read_text(encoding='utf-8')
assert "var BAR={dark:'#17110d',light:'#f3f0ea'}" in shell, 'BAR'
assert "[['light','Light'],['dark','Dark'],['system','Like your device']]" in shell, 'THEMES'
assert "localStorage.getItem('gm-theme')" in shell and "localStorage.removeItem('gm-theme')" in shell  # the stored values are unchanged
for page in WEB.glob('*.html'):
    text = page.read_text(encoding='utf-8')
    for m in re.finditer(r'<meta name="theme-color" content="(#[0-9a-f]{6})"', text):
        assert m.group(1) == '#17110d', (page.name, m.group(1))  # the pre-paint default is the dark colour; shell.js sets the right one
    assert 'viewport-fit=cover' in text, (page.name, 'viewport-fit=cover')
assert re.search(r'--gm-radius-panel:\s*24px', css) and re.search(r'--gm-radius-item:\s*16px', css) and re.search(r'--gm-radius-control:\s*12px', css)
active = re.search(r'\.gm-nav a\[aria-current="page"\]::after\s*\{([^}]*)\}', css).group(1)
assert 'var(--gm-accent)' in active and 'height:2px' in active.replace(' ', ''), active
for cls in ('.gm-surface', '.gm-rule', '.gm-readout'):
    assert cls in css, cls
# the side safe areas (iPhone landscape): the page margins take them
assert 'env(safe-area-inset-left' in css and 'env(safe-area-inset-right' in css
for f in list(WEB.glob('*.html')) + [WEB / 'styles.css']:
    text = f.read_text(encoding='utf-8')
    assert 'padding:0 var(--gm-gutter)' not in text, (f.name, 'a page margin that ignores the side safe areas')
assert 'var(--gm-pad-l)' in css and 'var(--gm-pad-r)' in css
# 44 px touch targets on a coarse pointer
coarse = re.search(r'@media\s*\(pointer:\s*coarse\)\s*\{(.*?)\n\}', css, re.S).group(1)
assert 'min-height:44px' in coarse.replace(' ', ''), coarse[:200]
for sel in ('.gm-page-head.compact .gm-subnav a', '.btn', 'select'):
    assert re.search(re.escape(sel.replace(' ', '')) + r'[^{]*\{[^}]*min-height:44px', coarse.replace(' ', '')), sel  # compare without spaces
# text links: the condition sits inside :where(), so the rule keeps the specificity of a bare `a` and never beats .gm-subnav a, .gm-nav a ...
assert ':where(.shell,.container) a:where(:not([class]))' in css and ':where(.shell,.container) a:not([class])' not in css
# the Start shot confirmation: not-ready (amber) and ready (green) differ, as on the Start shot button
assert '.gm-confirm-btn.primary.wait' in css and "classList.toggle('wait'" in shell
assert 'var(--gm-accent-strong)' in css.split(':where(.shell,.container) a:where(:not([class]))')[1].split('}')[0]  # text links: not the browser's blue
# the Dashboard's mode question is only its title and two buttons (after 1.5.61): no address, no body; only Steam keeps a warning; an empty body takes no room
dash = (WEB / 'dashboard-page.js').read_text(encoding='utf-8')
switch = dash.split('async function switchMode')[1].split('const out =')[0]
assert "title: `Switch to ${label}?`, icon, warning: MODE_CONFIRM[mode]" in switch and 'body:' not in switch
assert re.search(r"const MODE_CONFIRM = \{\s*2: '", dash) and '.gm-confirm-body:empty{display:none}' in css
# every text button is framed (after 1.5.63): no stylesheet takes the border of a ghost button away
for f in WEB.rglob('*.css'):
    text = f.read_text(encoding='utf-8')
    for rule in re.findall(r'[^{}]*\.btn\.ghost[^{]*\{[^}]*\}', text):   # every rule whose selector names a ghost button, also in a list
        assert 'border-color:transparent' not in rule and 'border:0' not in rule and 'border:none' not in rule, (f.name, rule)
    # and a hover keeps the accent frame of every button (a later .btn.ghost rule outranks .btn:hover)
    if re.search(r'\.btn\.ghost\{', text) and re.search(r'\.btn:hover\{[^}]*border-color', text):
        assert re.search(r'\.btn\.ghost:hover\{[^}]*border-color:var\(--gm-accent\)', text), (f.name, 'the ghost hover loses the accent frame')
print('Shell theme test passed.')
