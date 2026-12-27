"""Every button that asks an AI carries the sparkle pictogram (the class `ai-btn`, drawn by theme.css), whatever its label says next."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
import shellbar
read = shellbar.read_source

css = read('theme.css')
assert '.ai-btn::before' in css and 'mask' in css and 'data:image/svg+xml' in css, 'the sparkle is drawn by the stylesheet'
assert not re.search(r'\.ai-btn::before\{[^}]*#[0-9a-fA-F]{3,6}', css), 'no colour literal in it: the icon takes the text colour'

# (file, a snippet that identifies the button's tag)
BUTTONS = [
    ('generator.html', 'id="aiAsk"'), ('generator.html', 'data-ai="ask"'),
    ('shot-insights.html', 'id="coachAsk"'),
    ('beans.html', 'id="rereadBtn"'),   # also the New bean's Read with AI, once a page is read (after 1.5.65; aiRead of the Import dialog is gone)
    ('coffee-advice.js', 'id="caAsk"'),
    ('shot-diagnosis.js', 'data-dx="explain"'),
    ('pid-page.js', 'id="pidAsk"'),
    ('grind-start.js', 'data-act="grind"'),
]
for name, marker in BUTTONS:
    text = read(name)
    at = text.index(marker)
    start = text.rfind('<button', 0, at)
    tag = text[start:text.index('>', at)]
    assert re.search(r'class="[^"]*\bai-btn\b', tag), f'{name}: {marker} has no ai-btn class: {tag[:120]}'
print('AI buttons test passed.')
