"""The Favourite toggle of the Shot Viewer: the button is in the rating row, notes.js loads and posts the favourites, main.js passes the element."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shellbar import read_source

page = read_source('shot-viewer.html')
assert 'id="ntFav"' in page and 'aria-pressed="false"' in page.split('id="ntFav"')[1][:300], 'the heart button in the rating row'
assert page.index('id="ntStars"') < page.index('id="ntFav"') < page.index('class="nt-tools"'), 'between the stars and the tools'
assert '.nt-fav' in page and 'var(--gm-warn)' in page.split('.nt-fav[aria-pressed="true"]')[1][:80], 'filled in the warm token when it is a favourite'
assert '.nt-fav' in page.split('@media (pointer:coarse)')[1], 'a thumb target on a touch screen'
notes = read_source('viewer/notes.js')
assert '/api/shots/favorites' in notes and 'favorite:' in notes and 'els.fav' in notes and 'loadFavorites' in notes
main = read_source('viewer/main.js')
assert "fav: $('ntFav')" in main and 'notes.loadFavorites()' in main
# the Test mark (1.5.71): beside ♥ in one span (they move together on a phone), posted to /api/shots/tests; the list's Tests chip
assert page.index('id="ntFav"') < page.index('id="ntTest"') < page.index('class="nt-tools"'), 'the Test button right after the heart'
assert '<span class="nt-marks">' in page and '.vw-rate .nt-marks{order:2}' in page, 'the heart and the Test mark stay together on a phone'
assert 'aria-pressed="false"' in page.split('id="ntTest"')[1][:120] and '.nt-test[aria-pressed="true"]' in page
assert '/api/shots/tests' in notes and 'els.test' in notes and 'A test shot' in notes
assert "test: $('ntTest')" in main and "tests: $('libTests')" in main
assert 'data-tests' in page.split('id="navBar"')[1][:60], 'the Viewer asks the navigator for the Tests chip'
assert '🧪' not in page.split('id="ntTest"')[1][:600] and '<svg' in page.split('id="ntTest"')[1][:600], 'the flask is a drawing in the line style of the heart, not an emoji'
assert '.nt-test[aria-pressed="true"] svg{fill:none}' in page, 'pressed, only the lower part of the flask is filled (not the whole fill of the heart)'
assert 'noteFacts(entry.row.test ? {} : notes' in notes and "onNote?.(entry.row.test ? noteForm(null) : form)" in notes, 'the card of a test shot hides the details of the note and the coffee'
print('the Viewer has a Favourite toggle and a Test mark in the rating row, and a Tests chip')
