"""Fonts: the four woff2 files exist, theme.css declares them with latin and latin-ext ranges, the stacks name them
with the system sans as the fallback, the server serves woff2 with its own type, and no page loads a font from a host."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
CSS = (WEB / 'theme.css').read_text(encoding='utf-8')
for f in ('Newsreader-latin', 'Newsreader-latin-ext', 'Figtree-latin', 'Figtree-latin-ext'):
    p = WEB / 'fonts' / f'{f}.woff2'
    assert p.is_file() and p.read_bytes()[:4] == b'wOF2', p
    assert f'fonts/{f}.woff2' in CSS, f
for lic in ('LICENSE-Newsreader.txt', 'LICENSE-Figtree.txt'):
    assert 'SIL Open Font License' in (WEB / 'fonts' / lic).read_text(encoding='utf-8'), lic
# Hungarian ő/ű (U+0150, U+0151, U+0170, U+0171) are in the latin-ext range of both families
for fam in ('Newsreader', 'Figtree'):
    ext = re.search(r"@font-face\s*\{[^}]*font-family:\s*'%s'[^}]*latin-ext\.woff2[^}]*\}" % fam, CSS, re.S).group(0)
    assert 'U+0100' in ext.upper() and 'font-display:swap' in ext.replace(' ', ''), fam
disp = re.search(r'--gm-font-display:([^;]+);', CSS).group(1)
body = re.search(r'--gm-font:([^;]+);', CSS).group(1)
assert disp.strip().startswith("'Newsreader'") and body.strip().startswith("'Figtree'") and 'system-ui' in body and 'serif' in disp
# the server knows woff2
server = (WEB.parent / 'backend' / 'server.py').read_text(encoding='utf-8')
assert "mimetypes.add_type('font/woff2', '.woff2')" in server
# nothing loads a font (or any stylesheet) from another host
for page in list(WEB.glob('*.html')) + [WEB / 'theme.css', WEB / 'styles.css']:
    text = page.read_text(encoding='utf-8')
    assert not re.search(r'fonts\.(googleapis|gstatic)\.com|use\.typekit|cdn\.jsdelivr|unpkg\.com', text), page.name
print('Fonts test passed.')
