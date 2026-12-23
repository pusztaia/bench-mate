"""Every JavaScript file the browser loads (web/**/*.js) must parse. A syntax error (a `//` comment that swallowed the end of a line once did) makes the
browser drop the whole module, and the page's buttons then do nothing, which no text-matching test notices. Runs `node --check` on each file as an ES module,
and as a classic script when it is not one (a few files are loaded with a plain <script>). Offline; needs Node.js, like the other front-end tests."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
import shutil
import subprocess
import sys
from pathlib import Path

web = Path(__file__).resolve().parents[1] / 'web'
node = shutil.which('node')
if not node:
    print('Node.js is not installed: the JavaScript syntax check is skipped')
    sys.exit(0)


def parses(text, as_module):
    args = [node, '--check'] + (['--input-type=module'] if as_module else []) + ['-']
    r = subprocess.run(args, input=text.encode('utf-8'), capture_output=True, timeout=30)
    return r.returncode == 0, r.stderr.decode('utf-8', 'replace')


bad = []
files = sorted(p for p in web.rglob('*.js') if 'node_modules' not in p.parts)
assert files, 'no JavaScript files found'
for f in files:
    text = f.read_text(encoding='utf-8')
    ok, err = parses(text, True)
    if not ok:
        ok, _ = parses(text, False)   # a classic script
    if not ok:
        bad.append(f'{f.relative_to(web)}: {err.strip().splitlines()[0:6]}')
pages = 0
for page in sorted(web.glob('*.html')):   # the inline <script type="module"> blocks of the pages
    for i, m in enumerate(re.finditer(r'<script type="module">([\s\S]*?)</script>', page.read_text(encoding='utf-8'))):
        pages += 1
        ok, err = parses(m.group(1), True)
        if not ok:
            bad.append(f'{page.name} (inline module {i + 1}): {err.strip().splitlines()[0:6]}')
assert not bad, 'JavaScript that does not parse:\n' + '\n'.join(bad)
print(f'{len(files)} JavaScript files and {pages} inline modules parse')
