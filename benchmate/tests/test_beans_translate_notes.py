"""The Beans editor's Translate to English (1.4): a button under the tasting notes, shown only with an AI set up and at least one note; it sends only the notes' text,
replaces the chips with the answer and says nothing is saved until Save; a failure leaves the chips as they were and says so. The server side is in test_bean_notes_english.py."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re

import shellbar
html = shellbar.read_source('beans.html')

# the button, under the note chips, hidden until there is something to translate
assert re.search(r'id="noteChips">.*?</div>\s*</div>\s*<div class="ai-row" id="translateNotesRow" hidden>\s*<button class="btn ai-btn" id="translateNotesBtn" type="button">Translate to English</button>', html, re.S)
assert 'id="translateNotesMsg"' in html and re.search(r'id="translateNotesMsg"[^>]*role="status"', html)
assert "Sends only the tasting notes" in html and "Settings → AI" in html.split('id="translateNotesRow"')[1][:900]
# shown with an AI set up and notes; kept in step when the chips change
assert "$('translateNotesRow').hidden = !(GEMINI.enabled && editing.tasting_notes.length > 0);" in html
assert re.search(r'function renderNotes\(\) \{[^}]*updateTranslateNotes\(\)|updateTranslateNotes\(\);\s*\n\}', html.split('function renderNotes()')[1].split('\nfunction ')[0]), 'renderNotes keeps the button in step'
# only the notes' text goes; the answer replaces the chips; a failure keeps them
code = html[html.index("$('translateNotesBtn').addEventListener"):]
code = code[:code.index('\n});') + 4]
assert "'/api/beans/notes-english'" in code and "JSON.stringify({ notes: editing.tasting_notes })" in code
assert 'editing.tasting_notes = res.notes; renderNotes();' in code
assert 'Nothing is saved until you press Save.' in code and 'The notes are unchanged.' in code
assert 'readEditor' not in code and 'editing.name' not in code, 'nothing but the notes is sent'
print('Beans translate notes test passed.')
