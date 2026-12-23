"""The Beans page's flavour wheel (1.4): the card's small wheel and the dialog are wired, the modules load after the page's first draw (gm-flavor-ready redraws once),
the tokens exist in both themes and the wheel's own CSS has no colour literal. The wheel's behaviour is in run-flavor-wheel.mjs and the browser script."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
read = shellbar.read_source
html, theme, css = read('beans.html'), read('theme.css'), read('flavor-wheel.css')

assert '<link rel="stylesheet" href="flavor-wheel.css">' in html
# the modules: a module script puts them on window.gmFlavor and says so; the page redraws its cards then
assert re.search(r"<script type=\"module\">\s*import \* as match from './flavor-match.js';\s*import \* as wheel from './flavor-wheel.js';\s*import \* as card from './flavor-card.js';\s*window\.gmFlavor = \{ \.\.\.match, \.\.\.wheel, \.\.\.card \};\s*document\.dispatchEvent\(new Event\('gm-flavor-ready'\)\);", html)
assert "document.addEventListener('gm-flavor-ready', () => { if (BEANS.length) render(); });" in html   # the cards are not redrawn before the library has loaded (no false 'library is empty')
# the card: a button beside the tags, only when the bean has notes and the module is there; the small wheel is not interactive
assert 'data-act="wheel"' in html and 'class="wheel-btn"' in html
assert "labels: 'none', interactive: false" in html
# one place on every card: the wheel sits in the card's head, under the bag picture (right-hand column), the tags run on their own row below
assert "<div class=\"bean-side\">${img}${(b.tasting_notes || []).length ? flavourButton(b) : ''}</div>" in html
assert re.search(r'\.bean-side\{[^}]*flex-direction:column', html)
assert re.search(r'\.bean\{[^}]*grid-template-columns:minmax\(0,1fr\)', html)   # a wide row of buttons never widens the card past its column
assert "if (act === 'wheel') return openWheel(bean, btn);" in html
# the dialog
for want in ('<dialog class="modal wheel-dialog" id="wheelDialog"', 'id="wheelChart"', 'id="wheelList"', 'id="wheelRest"', 'id="wheelCrumbs"',
             'None of the notes is on the wheel yet.', 'Not on the wheel', 'function drawWheel(focusSel = null)', "e.target === dlg", "opener?.focus()"):
    assert want in html, want
# the language (EN | HU): the dialog always opens in English and the switch holds for the visit only; the group mark in the list and the detail panel
for want in ('data-lang="en"', 'data-lang="hu"', "wheelLang = 'en';", 'id="wheelDetail"',
             "levelWord(m.level)"):
    assert want in html, want
assert 'LANG_KEY' not in html and 'localStorage' not in html[html.index('// ---- flavour wheel'):html.index('// ---- end flavour wheel')], 'the dialog neither reads nor keeps a language'
assert re.search(r'\.wheel-lang\{[^}]*display:inline-flex', html) and re.search(r'\.wheel-lang button\{[^}]*min-height:44px', html)
assert re.search(r'\.wheel-btn\{[^}]*min-height:(4[4-9]|[5-9]\d)px', html) and re.search(r'\.wheel-row\{[^}]*min-height:44px', html) and re.search(r'\.crumb\{[^}]*min-height:44px', html)
assert re.search(r'dialog\.modal\.wheel-dialog\{[^}]*100dvh', html), 'full screen on a phone (more specific than dialog.modal, which is declared later)'
assert re.search(r'dialog\.modal\.wheel-dialog\{width:min\(1120px,96vw\)', html), 'a wide dialog: the wheel is large'
assert re.search(r'\.wheel-chart\{[^}]*max-width:820px', html) and '@media (max-width:900px){.wheel-main{grid-template-columns:minmax(0,1fr)}}' in html, 'a narrow dialog: the wheel over the list'
assert not re.search(r'(?<!\.modal)dialog\.wheel-dialog\{', html)
assert '(max-width:760px), (max-height:500px) and (pointer:coarse)' in html
# read only: no request from the wheel's code
mine = html[html.index('// ---- flavour wheel'):html.index('// ---- end flavour wheel')]
assert 'fetch(' not in mine and 'XMLHttpRequest' not in mine
# the tokens: nine, in both themes; no literal in the wheel's CSS
assert all(len(re.findall(rf'--gm-flavor-{i}:#', theme)) == 2 for i in range(1, 10)), 'nine tokens, in both themes'
assert not re.search(r'#[0-9a-fA-F]{3,8}\b|rgba?\(', css)
# the dialog's wheel is the Lexicon page's: round, every wedge named inside, the matches and the pick in colour and the rest stepped back
assert "inside: true, dimRest: true" in html and "wheelFocus" not in html
print('Beans flavour wheel test passed.')
