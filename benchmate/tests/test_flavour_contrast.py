"""The nine flavour colours are the wheel's official ones, in both themes, and the label on each (white or near-black, whichever reads better) has a contrast
of at least 4.5 : 1. Every group and note has its own colour (a --gm-fn-N token of theme.css, generated from the CoffeeWheel wheel file); its label is the better of
white and near-black and reads at 4 : 1 or more (a few of the wheel's own colours are just under 4.5)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
theme = (WEB / 'theme.css').read_text(encoding='utf-8')
OFFICIAL = ['#DA0D68', '#DA1D23', '#EBB40D', '#197A2F', '#0AA3B5', '#C94930', '#AD213E', '#A87B64', '#E65832']


def lum(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


for n, official in enumerate(OFFICIAL, 1):
    colours = re.findall(rf'--gm-flavor-{n}:(#[0-9a-fA-F]{{6}})', theme)
    inks = re.findall(rf'--gm-flavor-ink-{n}:(#[0-9a-fA-F]{{6}})', theme)
    assert len(colours) == 2 and len(inks) == 2, f'family {n}: one colour and one ink in each of the two themes'
    assert all(c.upper() == official for c in colours), f'family {n} is the official {official}'
    for c, ink in zip(colours, inks):
        assert contrast(c, ink) >= 4.5, f'family {n}: {ink} on {c} is {contrast(c, ink):.2f}'
assert not re.search(r'--gm-flavor-10\b', theme), 'the tenth token is gone'
# the wheel's own CSS keeps every rule the renderer's classes need (a regex edit once glued two rules together)
css = (WEB / 'flavor-wheel.css').read_text(encoding='utf-8')
assert css.count('{') == css.count('}')
for n in range(1, 10):
    for sel in (f'.fw-f{n}{{', f'.fw-part.fw-f{n}{{', f'.fw-lead.fw-f{n}{{', f'.fw-label.fw-i{n}{{'):
        assert sel in css, sel
for sel in ('.fw path.fw-idle{', '.fw path.fw-pick{', '.fw-count{', '.fw-count-l{', '.fw-label.idle{', '.fw-label.out{'):
    assert sel in css, sel
# the group and note colours: every number the data uses has its token, the label is the better ink, and it reads
data = (WEB / 'flavor-data.js').read_text(encoding='utf-8')
tokens = {int(n): c for n, c in re.findall(r'--gm-fn-(\d+):(#[0-9A-Fa-f]{6});', theme)}
ink = dict(zip(('l', 'd'), re.search(r'--gm-flavor-ink-light:(#[0-9a-fA-F]{6});--gm-flavor-ink-dark:(#[0-9a-fA-F]{6});', theme).groups()))
used = re.findall(r', (\d+), "([ld])"\]', data)
assert len(used) == 113, 'every one of the 28 groups and 85 notes carries a colour number and a label'
assert theme.count('--gm-fn-') == len(tokens) == len({c for c, _ in used}), 'the tokens are exactly the colours in use, each once'
worst = 9
for c, k in used:
    assert int(c) in tokens, f'--gm-fn-{c} is missing from theme.css'
    best = max(ink, key=lambda i: contrast(tokens[int(c)], ink[i]))
    assert contrast(tokens[int(c)], ink[k]) >= contrast(tokens[int(c)], ink[best]) - 1e-9, f'{tokens[int(c)]}: the other ink reads better'
    worst = min(worst, contrast(tokens[int(c)], ink[k]))
assert worst >= 4.0, f'a label reads at only {worst:.2f} : 1'
for sel in ('.fw path.fw-c{', '.fw path.fw-c.fw-part{', '.fw path.fw-c.fw-idle{', '.fw-label.fw-il{', '.fw-label.fw-id{', '.fw path:focus{outline:none}', '.fw path:focus-visible{outline:none;stroke:var(--gm-text)'):
    assert sel in css, sel
assert '.fw-label.on{' not in css, 'no rule paints every name white: 82 of the 110 could not be read'
print('Flavour contrast test passed.')
