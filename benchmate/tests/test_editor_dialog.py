"""The profile editor dialog (Profiles -> Edit) has one scroll bar: the dialog is a flex column that does not scroll itself, the body between the head and the
foot does (so Cancel / Save are always on the screen). Checked in a browser by tests/check_editor_scroll.py."""
import testmode  # noqa: F401  (first: no connection off this computer)

import shellbar
page = shellbar.read_page('generator.html')
assert 'dialog.editor[open]{display:flex;flex-direction:column;overflow:hidden}' in page
body = page[page.index('  .editorBody{'):]
body = body[:body.index('}') + 1]
assert 'overflow:auto' in body and 'flex:1 1 auto' in body and 'min-height:0' in body and 'max-height' not in body, body
print('editor dialog ok')
