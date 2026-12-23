"""theme.css tokens: every text/boundary pair meets WCAG AA in both themes (Porcelain = light, Espresso = dark)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / 'web' / 'theme.css').read_text(encoding='utf-8')


def block_tokens(selector):
    """Merge every `selector { --gm-x:#rrggbb; }` block (only a bare selector followed by `{`)."""
    out = {}
    for m in re.finditer(re.escape(selector) + r'\s*\{([^}]*)\}', CSS):
        for name, value in re.findall(r'(--gm-[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\b', m.group(1)):
            out[name] = value.lower()
    return out


def theme_tokens(theme):
    dark = block_tokens(':root')
    if theme == 'dark':
        return dark
    return {**dark, **block_tokens(':root[data-theme="light"]')}


def lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def ratio(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


TEXT = ['--gm-text', '--gm-muted', '--gm-faint', '--gm-accent', '--gm-accent-strong', '--gm-crit', '--gm-good', '--gm-warn',
        '--gm-pressure', '--gm-flow', '--gm-temp', '--gm-weight']
for theme in ('dark', 'light'):
    t = theme_tokens(theme)
    for bg in ('--gm-surface', '--gm-bg'):
        for fg in TEXT:
            minimum = 7.0 if fg == '--gm-text' else 4.5
            r = ratio(t[fg], t[bg])
            assert r >= minimum, (theme, fg, bg, round(r, 2), '<', minimum)
    r = ratio(t['--gm-on-accent'], t['--gm-accent'])
    assert r >= 4.5, (theme, 'on-accent/accent', round(r, 2))
    r = ratio(t['--gm-line-strong'], t['--gm-surface'])
    assert r >= 3.0, (theme, 'line-strong/surface', round(r, 2))
# the Machine view's frame is dark in both themes (fixed tokens, defined once in the bare :root block)
m = theme_tokens('dark')
assert ratio(m['--gm-machine-text'], m['--gm-machine-bg']) >= 4.5 and ratio(m['--gm-machine-text-strong'], m['--gm-machine-bg']) >= 7.0
assert ratio(m['--gm-machine-accent'], m['--gm-machine-bg']) >= 4.5 and ratio(m['--gm-machine-on-accent'], m['--gm-machine-accent']) >= 4.5
assert theme_tokens('light')['--gm-machine-bg'] == m['--gm-machine-bg']
# the two themes really are the new ones
assert theme_tokens('light')['--gm-bg'] == '#edf0ee' and theme_tokens('light')['--gm-accent'] == '#a84a08'
assert theme_tokens('dark')['--gm-bg'] == '#17110d' and theme_tokens('dark')['--gm-accent'] == '#f59e0b'
# the proposed warm light palette (theme-warm.css, decision 11): the same pairs as Porcelain, and the data colours also on the sunken surface
WARM = (Path(__file__).resolve().parents[1] / 'web' / 'theme-warm.css').read_text(encoding='utf-8')
warm = {}
for name, value in re.findall(r'(--gm-[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\b', WARM.split('}')[0]):
    warm[name] = value.lower()
w = {**theme_tokens('light'), **warm}
assert warm['--gm-bg'] != theme_tokens('light')['--gm-bg']   # the neutrals differ; since 1.5.112 both light palettes share the amber accent
for bg in ('--gm-surface', '--gm-bg', '--gm-surface-2', '--gm-sunken'):
    for fg in TEXT:
        minimum = 7.0 if fg == '--gm-text' else 4.5
        r = ratio(w[fg], w[bg])
        assert r >= minimum, ('warm', fg, bg, round(r, 2), '<', minimum)
assert ratio(w['--gm-on-accent'], w['--gm-accent']) >= 4.5 and ratio(w['--gm-line-strong'], w['--gm-surface']) >= 3.0
assert ratio(w['--gm-line-strong'], w['--gm-bg']) >= 3.0, 'boundaries stay visible on the warm page background'
# the focus ring and the control boundaries (3:1 against every surface) in all three palettes
for name, t in (('dark', theme_tokens('dark')), ('light', theme_tokens('light')), ('warm', w)):
    for bg in ('--gm-surface', '--gm-bg', '--gm-surface-2'):
        assert ratio(t['--gm-accent'], t[bg]) >= 3.0, (name, 'focus ring', bg)
print('Theme contrast test passed.')
