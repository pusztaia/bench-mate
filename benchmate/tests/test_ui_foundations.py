"""The 1.5 design foundations (docs/ux-redesign): ui.css follows its own rules (tokens only, three layout breakpoints, hover only under (hover:hover),
no 100vh, safe areas only through --gm-safe-*), the foundation tokens exist in both themes, and the specimen page shows every component.
No page loads ui.css yet (phase 2a); the specimen is a developer page that is not linked from the app."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
read = lambda n: (WEB / n).read_text(encoding='utf-8')
ui, theme, warm, spec, spec_js = read('ui.css'), read('theme.css'), read('theme-warm.css'), read('ui-specimen.html'), read('ui-specimen.js')

# ---- ui.css rules
CODE = re.sub(r'/\*.*?\*/', '', ui, flags=re.S)   # comments may talk about 100vh
assert not re.search(r'#[0-9a-fA-F]{3,8}\b', re.sub(r'/\*.*?\*/', '', ui, flags=re.S)), 'no colour literal in ui.css'
assert not re.search(r'rgba?\(|hsla?\(', ui), 'no rgb()/hsl() literal in ui.css'
assert '100vh' not in CODE and 'env(' not in CODE, 'dvh/svh only; safe areas come from --gm-safe-* (theme.css)'
assert '@layer gm-base, gm-layout, gm-components, gm-utilities;' in ui
widths = {int(w) for w in re.findall(r'@media[^{]*?\((?:min|max)-width:\s*(\d+)px\)', ui)}
assert widths <= {599, 600, 959, 960, 1279, 1280}, f'layout breakpoints are 600 / 960 / 1280 only: {sorted(widths)}'
assert {600, 960} <= widths | {w + 1 for w in widths}, 'the ladder is in use'

# every :hover sits inside an @media (hover:hover) block (a tapped control must not keep a hover look on iPad / iPhone)
stack, buf, bad = [], '', []
for ch in re.sub(r'/\*.*?\*/', '', ui, flags=re.S):
    if ch == '{':
        stack.append(buf.strip())
        if ':hover' in buf and not buf.strip().startswith('@') and not any('(hover:hover)' in p for p in stack[:-1]):
            bad.append(buf.strip()[:70])
        buf = ''
    elif ch == '}':
        stack.pop()
        buf = ''
    elif ch == ';':
        buf = ''
    else:
        buf += ch
assert not bad, f':hover outside (hover:hover): {bad}'

# ---- tokens
for token in ('--gm-neutral', '--gm-neutral-soft', '--gm-good-soft', '--gm-warn-soft', '--gm-crit-soft', '--gm-info-soft', '--gm-popover', '--gm-line-focus', '--gm-scrim',
              '--gm-space-1', '--gm-space-7', '--gm-fs-display', '--gm-fs-title', '--gm-fs-heading', '--gm-fs-body', '--gm-fs-small', '--gm-fs-micro', '--gm-radius-dialog',
              '--gm-dur-fast', '--gm-dur-base', '--gm-safe-t', '--gm-safe-b', '--gm-tabbar-h', '--gm-series-target-dash', '--gm-series-model-dash', '--gm-ctl-h', '--gm-row-h', '--gm-card-pad'):
    assert f'{token}:' in theme, token
assert ':root[data-density="compact"]' in theme and ':root:not([data-density])' in theme
for token in ('--gm-neutral-soft', '--gm-popover', '--gm-line-focus'):
    assert f'{token}:' in warm, f'{token}: derived tokens are re-declared in the scoped warm palette'
# the warm palette (approved by the owner 2026-11-13) is the light theme of every page: its stylesheet after theme.css and data-palette="warm" set before the first paint; ui.css only on the pages that use it
for p in sorted(WEB.glob('*.html')):
    t = p.read_text(encoding='utf-8')
    if p.name not in ('ui-specimen.html', 'dashboard.html', 'flavour-wheel.html'):   # (dashboard.html and flavour-wheel.html only redirect)
        assert 'href="theme-warm.css"' in t and t.index('href="theme.css"') < t.index('href="theme-warm.css"'), f'{p.name}: theme-warm.css follows theme.css'
        assert "dataset.palette='warm'" in t, f'{p.name}: the palette is set before the first paint'
    if p.name not in ('ui-specimen.html', 'index.html', 'shot-viewer.html', 'generator.html', 'diagnose.html'):   # these use ui.css (phases 3, 4, 5, 7)
        assert 'ui.css' not in t and 'ui-specimen' not in t, f'{p.name}: ui.css is not wired into this page yet'

# ---- specimen: every component, in the page
for cls in ('gm-btn--primary', 'gm-btn--quiet', 'gm-btn--danger', 'gm-btn--write', 'gm-btn--machine', 'gm-btn--sm', 'gm-field__control', 'gm-field__unit', 'gm-field__error',
            'gm-card', 'gm-card__foot', 'gm-sunken', 'gm-chip', 'gm-chip--status', 'gm-dot', 'gm-tag', 'gm-stat', 'gm-stat--display', 'gm-tabs', 'gm-tab', 'gm-table--stack',
            'gm-list__item', 'gm-scale', 'gm-rating', 'gm-notice', 'gm-empty', 'gm-popover', 'gm-dialog', 'gm-dialog--sheet', 'gm-drawer', 'gm-scrim', 'gm-dock', 'gm-series',
            'gm-chart-grid', 'gm-chart-band', 'gm-chart-text', 'gm-split', 'gm-grid', 'gm-stack', 'gm-cluster'):
    assert cls in spec, f'the specimen shows .{cls}'
    assert re.search(r'\.' + re.escape(cls) + r'\b', ui), f'ui.css defines .{cls}'
for kind in ('calculated', 'model', 'reference', 'recommended', 'observed'):
    assert f'data-kind="{kind}"' in spec and f'data-kind="{kind}"' in ui, kind
assert 'theme.css' in spec and 'theme-warm.css' in spec and 'ui.css' in spec and 'ui-specimen.js' in spec
assert 'data-palette-scope="warm"' in spec and 'type="module"' in spec
# nothing in the specimen talks to a server
assert 'fetch(' not in spec_js and 'XMLHttpRequest' not in spec_js and 'sendBeacon' not in spec_js and 'WebSocket' not in spec_js
print('UI foundations test passed.')
