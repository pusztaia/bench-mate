"""The cheap check after a change: only the tests and browser checks that belong to the files you changed, one short report.

    python tests/changed.py             # files changed since the last commit (git status), their tests, their browser checks
    python tests/changed.py --list      # only say what would run
    python tests/changed.py a.css b.js  # these files instead of git's

A file's tests are the tests/test_*.py that name it (its file name, e.g. `shots.css`) and, for a file under web/, the pages
(web/*.html) that load it name their tests too: a test or check that names the page (`'shot-viewer'`) belongs to it. A
page that changes is also looked at in the browser at the eight phone / iPad sizes and the desktops (capture_pages.py --pages).
Shared files (theme.css, the shell: more than 6 pages load them) look at the quick four pages instead of all of them.
This narrows the work, it does not replace the full run: run `python tests/run_all.py` before a release.
Exit code 0 only when everything that ran passed."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
APP = TESTS.parent
WEB = APP / 'web'
QUICK = ['index', 'shot-viewer', 'beans', 'diagnose']


def git_changed():
    out = subprocess.run(['git', 'status', '--porcelain', '--', '.'], cwd=APP, capture_output=True, text=True, encoding='utf-8').stdout
    names = []
    for line in out.splitlines():
        name = line[3:].split(' -> ')[-1].strip().strip('"')
        p = (APP.parent / name) if (APP.parent / name).exists() else APP / name
        if p.is_file() and APP in p.resolve().parents:
            names.append(p.resolve().relative_to(APP).as_posix())
    return names


def read(p):
    return p.read_text(encoding='utf-8', errors='replace')


GENERIC = {'shot', 'shots', 'page', 'pages', 'test', 'check', 'index', 'main', 'phone', 'card', 'look', 'mode', 'data', 'state'}


def tokens(stem):
    return {w for w in re.split(r'[-_.]', stem) if len(w) > 3 and w not in GENERIC}


def plan(files):
    tests, checks, pages = set(), set(), set()
    htmls = {p: read(p) for p in WEB.glob('*.html')}
    unit = {p: read(p) for p in TESTS.glob('test_*.py')}
    check = {p: read(p) for p in TESTS.glob('check_*.py')}
    for f in files:
        base = Path(f).name
        if f.startswith('tests/'):
            if base.startswith('test_'):
                tests.add(Path(f).stem)
            elif base.startswith('check_'):
                checks.add(Path(f).stem)
            continue
        hit = [p for p in htmls if base in htmls[p]] if f.startswith('web/') else []
        if f.startswith('web/') and f.endswith('.html'):
            hit = [WEB / base]
        stems = [p.stem for p in hit]
        if len(stems) > 6:
            stems = QUICK
        pages.update(stems)
        words = tokens(Path(f).stem) | {w for s in stems for w in tokens(s)}
        tests.update(p.stem for p, t in unit.items() if base in t or tokens(p.stem[5:]) & words)
        checks.update(p.stem for p, t in check.items() if base in t or tokens(p.stem[6:]) & words)
    return sorted(tests), sorted(checks), sorted(pages)


def main(argv):
    given = [a for a in argv if not a.startswith('--')]
    files = given or git_changed()
    files = [f for f in files if not f.startswith(('docs/', 'project-map/', '.code-graph/')) and not f.endswith(('.md', '.png'))]
    if not files:
        print('nothing changed that has a test')
        return 0
    tests, checks, pages = plan(files)
    print(f'changed {len(files)}: {len(tests)} tests, {len(checks)} browser checks, pages {", ".join(pages) or "-"}')
    if '--list' in argv:
        print('tests:', ' '.join(tests) or '-')
        print('checks:', ' '.join(checks) or '-')
        return 0
    bad = 0
    for label, cmd in (('tests', [sys.executable, 'tests/run_all.py', '--no-node', *tests] if tests else None),
                       ('checks', [sys.executable, 'tests/run_browser.py', *checks] if checks else None),
                       ('pages', [sys.executable, 'tests/capture_pages.py', tempfile.mkdtemp(prefix='bm-changed-'), '--pages', ','.join(pages)] if pages else None)):
        if not cmd:
            continue
        r = subprocess.run(cmd, cwd=APP, capture_output=True, text=True, encoding='utf-8', errors='replace')
        lines = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()]
        shown = [l for l in lines if l.startswith(('FAIL', '     ')) or re.match(r'\d+ passed', l) or 'all fine' in l or 'problem' in l.lower()]
        print(f'{label}: {"ok" if r.returncode == 0 else "FAIL"}', *(['| ' + shown[-1]] if shown else []))
        if r.returncode:
            bad += 1
            print('\n'.join(shown[-12:] or lines[-12:]))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
