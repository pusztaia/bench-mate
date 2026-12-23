"""No colour literal outside theme.css, except the allowlisted artwork (the country flags, the
bottle and carton drawings inside inline <svg>, the pre-paint theme-color meta) and the files that are data or generated."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
import shellbar
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
ALLOW_FILES = {'theme.css', 'theme-warm.css', 'flags.js', 'places.json'}   # tokens (theme-warm.css: the proposed warm light palette, tokens only), and artwork or data
ALLOW_DIRS = {'icons', 'fonts'}                                             # app icons, font files
HEX = re.compile(r'#[0-9a-fA-F]{6}\b')
SHORT = re.compile(r'(?<![&\w])#[0-9a-fA-F]{3}\b|rgba?\(')                  # #fff, rgb(), rgba()
# Audited literals that are not themeable colours: dialog scrims, the white toggle knob and logo tiles (a logo must sit on white),
# the canvas fill under a picture, stripe highlights, shadows. A new one must be audited and added here, not slipped in.
SHORT_OK = {'beans.css': 1, 'gear.css': 1, 'generator.css': 2, 'dashboard.css': 3, 'milk.css': 3, 'milk-page.js': 1, 'shot-viewer.html': 1, 'sheet.css': 1}   # varieties.html: the modal backdrop, like beans.html
short = {}
bad = {}
for p in sorted(WEB.rglob('*')):
    if not p.is_file() or p.suffix not in {'.js', '.css', '.html'} or p.name in ALLOW_FILES:
        continue
    if set(p.relative_to(WEB).parts[:-1]) & ALLOW_DIRS:
        continue
    text = p.read_text(encoding='utf-8')
    text = re.sub(r'<svg\b.*?</svg>', '', text, flags=re.S)           # inline artwork
    text = re.sub(r'<meta name="theme-color"[^>]*>', '', text)          # the pre-paint colour (shell.js sets the right one)
    text = re.sub(r"var BAR=\{[^}]*\};", '', text)                       # shell.js: the two theme-color meta values
    hits = HEX.findall(text)
    if hits:
        bad[str(p.relative_to(WEB))] = sorted(set(hits))
    n = len(SHORT.findall(text))
    if n:
        short[p.name] = n
assert not bad, bad
assert short == SHORT_OK, f'short colour literals changed (audit them, then update SHORT_OK): {short}'
# the colour-reading charts re-draw when the theme changes (no stale colours of the old theme)
for name in ('generator.html', 'shot-diagnosis.js', 'diagnose.html'):
    assert 'gm-theme-changed' in shellbar.read_page(name) if name.endswith('.html') else 'gm-theme-changed' in (WEB / name).read_text(encoding='utf-8'), name
assert "var BAR={dark:'#17110d',light:'#f3f0ea'}" in (WEB / 'shell.js').read_text(encoding='utf-8')  # the one literal pair in shell.js (the meta colours)
print('No stray colours test passed.')
