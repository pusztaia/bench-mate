"""The logo (1.5.0-rc31, BenchMate): an espresso machine (group head, portafilter, cup) standing on its shot profile, with the live cursor on the hold. The app icons exist in every size the pages and the manifest ask for,
and the top bar of every page shows the app icon, not the old cup."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import re
import shellbar
import struct
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
ICONS = WEB / 'icons'
NEW_ART = 'M70 452 C130 452 142 410 206 410'          # the shot profile under the machine in the icon drawing (1.4's portafilter drawing began 'M118 186 L138 262')
OLD_CUP = 'M4.5 10h12v3.5'

for name in ('icon.svg', 'icon-square.svg', 'icon-maskable.svg'):
    svg = (ICONS / name).read_text(encoding='utf-8')
    assert NEW_ART in svg and OLD_CUP not in svg, name
    assert 'viewBox="0 0 512 512"' in svg and 'url(#bg)' in svg, name
assert '<rect width="512" height="512" rx="112"' in (ICONS / 'icon.svg').read_text(encoding='utf-8') and '<rect width="512" height="512" rx=' not in (ICONS / 'icon-square.svg').read_text(encoding='utf-8')   # the tile is rounded in the icon, square in the touch icon
assert 'scale(0.7)' in (ICONS / 'icon-maskable.svg').read_text(encoding='utf-8'), 'the maskable icon keeps its drawing inside the safe zone'

def size_of(png):
    head = png.read_bytes()[:24]
    assert head[:8] == b'\x89PNG\r\n\x1a\n', png.name
    return struct.unpack('>II', head[16:24])

for name, side in (('icon-192.png', 192), ('icon-512.png', 512), ('icon-maskable-192.png', 192), ('icon-maskable-512.png', 512), ('apple-touch-icon.png', 180), ('favicon-32.png', 32)):
    assert size_of(ICONS / name) == (side, side), name
    assert (ICONS / name).stat().st_size > 400, name

manifest = json.loads((WEB / 'manifest.webmanifest').read_text(encoding='utf-8'))
for icon in manifest['icons']:
    assert (WEB / icon['src'].lstrip('/')).is_file(), icon['src']

pages = sorted(WEB.glob('*.html'))
checked = 0
for page in pages:
    html = shellbar.expand(page.read_text(encoding='utf-8'))
    brand = re.search(r'<a class="gm-brand".*?</a>', html, re.S)
    if not brand:
        continue
    checked += 1
    assert '<img class="gm-brand-logo" src="icons/icon.svg"' in brand.group(0) and OLD_CUP not in brand.group(0) and '<svg' not in brand.group(0), page.name
    assert 'Bench<span>Mate</span>' in brand.group(0), page.name
assert checked >= 10, checked
print('Logo test passed.')
