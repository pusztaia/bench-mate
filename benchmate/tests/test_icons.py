"""Every interface icon is a symbol of web/icons/ui.svg (docs/superpowers/specs/2026-12-19-icon-sprite-design.md)."""
import testmode  # noqa: F401  (always first)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / 'web'
SPRITE = (WEB / 'icons' / 'ui.svg').read_text(encoding='utf-8')
ids = re.findall(r'<symbol id="([\w-]+)"', SPRITE)
src = {p.relative_to(WEB).as_posix(): p.read_text(encoding='utf-8') for p in WEB.rglob('*') if p.suffix in ('.js', '.html')}
text = '\n'.join(src.values())

assert len(ids) == len(set(ids)), 'a symbol id twice'
assert not re.search(r'#[0-9a-fA-F]{3,8}\b', SPRITE), 'a colour in the sprite'
missing = set(re.findall(r'icons/ui\.svg#([\w-]+)', text)) - set(ids)
assert not missing, f'no such symbol: {missing}'
# names JavaScript puts together: icon('x'), the Settings tabs, the Viewer's name lists
built = set(re.findall(r"\bicon\('([\w-]+)'", text)) | set(re.findall(r"'(set-[\w-]+)'", src['shell.js']))
built |= set(re.findall(r"'([\w-]+)'", re.search(r'const NAMES = \[(.*?)\]', src['viewer/icons.js']).group(1)))
built |= set(re.findall(r": '([\w-]+)'", re.search(r'const DRINKS = \{(.*?)\}', src['viewer/milk.js']).group(1)))
assert len(built) > 25 and built <= set(ids), f'no such symbol: {built - set(ids)}'
# page CSS cannot reach a shape inside <use>: the shot list's test flask is tinted through --ico-part
assert re.search(r'\.st-test\{[^}]*--ico-part:currentColor', (WEB / 'shots' / 'shots.css').read_text(encoding='utf-8')), 'the test-shot flask is not tinted'

GRID = re.compile(r'viewBox=\\?["\']0 0 24 24')
# nothing is drawn inline any more; shell.js keeps the waiting spinner, which is an animation, not an icon
ALLOWED = {'shell.js': 1}
found = {f: len(GRID.findall(s)) for f, s in src.items() if GRID.search(s)}
assert found == ALLOWED, found
unused = [i for i in ids if not re.search(r'["\'#]' + i + r'\\?["\']', text)]
assert not unused, f'unused symbols: {unused}'
# the action buttons: the names they use are symbols
btn = src['btn-icons.js']
names = re.findall(r"/[a-z]*, '(\w+)'\]", btn) + re.findall(r"\['(\w+)', '[A-Z]", btn)
assert len(names) > 30 and set(names) <= set(ids), set(names) - set(ids)
assert 'viewBox' not in btn and 'icons/ui.svg#' in btn, 'btn-icons.js draws its own icons'
print('icons ok')
