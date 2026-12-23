"""The 1.4 folder can be published: no firmware-derived part (the Deep Dive bundle, its build, a path into a firmware checkout), a licence
and a NOTICE, and none of the author's private details (home addresses, the Pi's paths, an e-mail address). A tree walk over the text
files of this folder; data/ and data_real/ (the owner's own data, never committed), build workspaces, node_modules and caches are not part of the source."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'data', 'data_real', '.build', 'node_modules', '__pycache__', '.git', 'fonts', 'icons', 'graphify-out', '.code-graph', 'scripts'}   # scripts/: the owner's install scripts, gitignored, never uploaded
TEXT = {'.py', '.js', '.mjs', '.jsx', '.html', '.css', '.md', '.json', '.yml', '.yaml', '.txt', '.webmanifest', '.svg', ''}
SKIP_FILES = {'test_publishable.py', 'test_analysis_page.py', 'LICENSE', 'package-lock.json', 'places.json', 'world-110m.json'}

# built from pieces so that this file does not match itself
FORBIDDEN = {
    'a path into a firmware checkout': re.compile(r'gaggimate-' + r'1\.9\.0'),
    "the firmware's parser by name": re.compile(r'parseBinary' + r'Shot'),
    "the author's home network": re.compile(r'192\.168\.' + r'50\.'),
    "the author's Pi storage": re.compile(r'ssd-' + r'500'),
    "the author's private deploy tooling": re.compile(r'Stack ' + r'UI'),
    "the firmware web UI's analyzer by name": re.compile(r'Deep ' + r'Dive'),
    "another author's shot-viewer tool by name": re.compile(r'gaggimate-' + r'shot-logs'),
    'an e-mail address of the author': re.compile(r'[\w.]+@gmail' + r'\.com'),
}

problems = []
files = [p for p in APP.rglob('*') if p.is_file() and not (set(p.relative_to(APP).parts[:-1]) & SKIP_DIRS)]
for p in files:
    rel = p.relative_to(APP).as_posix()
    if 'deepdive' in rel.lower():
        problems.append(f'{rel}: a Deep Dive (firmware web UI) file')
    if p.name in SKIP_FILES or p.suffix not in TEXT:
        continue
    try:
        text = p.read_text(encoding='utf-8')
    except UnicodeDecodeError:
        continue
    for what, pattern in FORBIDDEN.items():
        if pattern.search(text):
            problems.append(f'{rel}: {what}')
assert not problems, '\n'.join(problems)

# the licence, the notice, and where they are mentioned
lic = (APP / 'LICENSE').read_text(encoding='utf-8')
assert 'Attribution-NonCommercial-ShareAlike 4.0 International' in lic and 'Copyright (c) 2026 pusztaia' in lic and len(lic) > 15000
notice = (APP / 'NOTICE').read_text(encoding='utf-8')
for word in ('pusztaia', 'CC BY-NC-SA 4.0', 'Newsreader', 'Figtree', 'Natural Earth', 'none of the GaggiMate'):
    assert word in notice, word
assert '## Licence' in (APP / 'README.md').read_text(encoding='utf-8')
info = (APP / 'web' / 'info.html').read_text(encoding='utf-8')
assert 'CC BY-NC-SA 4.0' in info and 'LICENSE' in info
for font in ('LICENSE-Newsreader.txt', 'LICENSE-Figtree.txt'):
    assert (APP / 'web' / 'fonts' / font).is_file(), font
assert (APP / 'web' / 'map-data.LICENSE.txt').is_file()
# the Viewer is made of modules written for this app
for name in ('phases', 'replay', 'files', 'chart', 'library', 'notes'):
    assert (APP / 'web' / 'viewer' / f'{name}.js').is_file(), name
print('Publishable test passed.')
