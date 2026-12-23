"""Your profiles -> Saved here by coffee (1.4): the page loads profile-groups.js, draws a heading per coffee and one row per name with its older versions folded
under a toggle, keeps the one pencil on every version, and falls back to the flat list until the module is there."""
import testmode  # noqa: F401  (first: no connection off this computer)
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
import shellbar
page = shellbar.read_page('generator.html')
assert (web / 'profile-groups.js').is_file()
assert "from './profile-groups.js'" in page and 'window.gmProfileGroups' in page
assert 'groupProfiles(rows)' in page and 'class="coffeeHead"' in page and 'class="verToggle"' in page and 'aria-expanded=' in page
body = page[page.index('function savedRowHtml'):page.index('async function refreshSavedList')]
assert body.count('savedEdit') >= 2          # built once for every row, and wired once for all
for cls in ('savedSend', 'savedDownload', 'savedRename', 'savedDelete'):
    assert cls not in body, cls              # these live in the edit dialog now (editorSend, editorDownload, editorRename, editorDelete)
for el in ('editorSend', 'editorDownload', 'editorRename', 'editorDelete', 'editorMachineDelete', 'editorSelect'):
    assert f'id="{el}"' in page, el
assert 'versions' in body and 'older' in body and 'hidden' in body
assert 'rows.map(r=>({coffee:null' in body, 'the flat list stays the fallback'
print('profile groups page ok')
