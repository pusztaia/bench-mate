"""The waiting picture (1.5.4): every page with the app bar loads shell.js, which marks a disabled button or a short status line whose words end with an
ellipsis with the Apple-style activity indicator (twelve spokes), and gives gmSpinner.html() for markup a page writes itself; theme.css draws it in the colour
of the words and calms it when the system asks for reduced motion."""
import testmode  # noqa: F401  (first: no connection off this computer)
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
read = lambda name: (WEB / name).read_text(encoding='utf-8')

shell, css = read('shell.js'), read('theme.css')
for needle in ('window.gmSpinner={html:html}', 'var SPOKES=12', 'new MutationObserver', "button:disabled", '.gm-spin[data-auto]', 't.length<=90'):
    assert needle in shell, needle
for needle in ('.gm-spin line{stroke:currentColor', '@keyframes gm-spoke', 'prefers-reduced-motion:reduce){.gm-spin line{animation:none'):
    assert needle in css, needle
assert '#' not in css[css.index('/* ===== 1.5.4'):].split('}')[0], 'the indicator takes the colour of its words'
# the Health check's countdown uses the same indicator, not a picture of its own
machine = read('machine.js')
assert 'gmSpinner.html()' in machine and 'hc-ring' not in machine and 'hc-ring' not in read('diagnose.html')
print('the waiting picture is one shared indicator')
