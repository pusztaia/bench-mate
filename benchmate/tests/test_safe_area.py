"""The iPhone's status bar must not cover the app bar or the full-screen Settings (viewport-fit=cover draws the page under it)."""
import testmode  # noqa: F401  (always first)
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / 'web' / 'theme.css').read_text(encoding='utf-8')

assert re.search(r'\.gm-bar\{[^}]*padding-top:env\(safe-area-inset-top', CSS), 'the app bar lies under the status bar'
assert re.search(r'\.gm-settings-head\{padding:calc\(12px \+ env\(safe-area-inset-top', CSS), 'the Settings head lies under the status bar'
print('safe area ok')
