"""Profiles generator -> the prompt button next to *Suggest with AI* (generator.html, generator-page.js): it shows the text the AI would get (the
instruction from /api/profile-suggest/prompt and the same summary the Suggest button sends) in a dialog with a Copy button. It asks no AI, writes
nothing, and the summary is built by the one function both buttons use."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shellbar import read_source

page = read_source('generator.html')
js = read_source('generator-page.js')

assert 'id="aiPrompt"' in page and 'id="aiAsk"' in page and page.index('id="aiAsk"') < page.index('id="aiPrompt"'), 'the prompt button beside Suggest'
button = page[page.index('id="aiPrompt"') - 30:page.index('id="aiPrompt"') + 120]
assert 'ai-btn' not in button, 'it asks no AI: no sparkle'
assert '<dialog class="editor promptDlg" id="aiPromptDialog"' in page and 'id="aiPromptText"' in page and 'readonly' in page.split('id="aiPromptText"')[1].split('>')[0]
assert 'id="aiPromptCopy"' in page and 'id="aiPromptClose"' in page, 'Copy and Close'

fn = js[js.index('async function showPrompt'):]
fn = fn[:fn.index('\n}\n')]
assert "'/api/profile-suggest/prompt'" in fn and 'gatherContext(' in fn, 'the instruction from the server, the summary from the shared builder'
assert "'/api/profile-suggest', {" not in fn and "method: 'POST'" not in fn, 'showing the prompt sends nothing'
ask = js[js.index('async function suggest'):]
ask = ask[:ask.index('\n}\n')]
assert 'gatherContext(' in ask, 'Suggest builds its summary with the same function'
assert 'navigator.clipboard' in js and 'execCommand' in js, 'Copy works without the clipboard API too (http)'
print('generator prompt page ok')
