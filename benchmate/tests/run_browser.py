"""The browser checks (tests/check_*.py): each opens a temporary copy of the app and its mock machine in a real browser (Playwright) and looks at a page on
a phone, an iPad and a laptop. They are slower than the suite (about 10 s each) and need Playwright with its Chromium, so run_all.py leaves them out (CI runs them in a job of their own);
this runs them, each in its own process. The real machine, the Pi and the real data/ are never touched (the scripts use capture_pages.py's Rig).

    python tests/run_browser.py                 # every check_*.py
    python tests/run_browser.py diagnose viewer # only the scripts whose name contains one of the words
    python tests/run_browser.py --list          # what would run

Exit code 0 only when every script passed. A script that was written for a page that has changed fails here: fix or delete it, so this list stays true."""
import os
import subprocess
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
APP = TESTS.parent
TIMEOUT_S = 480   # check_shot_table.py takes about 200 s alone


def main(argv):
    words = [a for a in argv if not a.startswith('--')]
    files = sorted(p for p in TESTS.glob('check_*.py') if not words or any(w in p.name for w in words))
    if '--list' in argv:
        print('\n'.join(p.name for p in files))
        return 0
    try:
        import playwright  # noqa: F401
    except ImportError:
        print('Playwright is not installed (pip install playwright; playwright install chromium): the browser checks are skipped')
        return 0
    env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
    failed = []
    for p in files:
        started = time.monotonic()
        try:
            r = subprocess.run([sys.executable, str(p)], cwd=APP, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=TIMEOUT_S)
            ok, out = r.returncode == 0, r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            ok, out = False, f'timed out after {TIMEOUT_S} s'
        print(f"{'ok  ' if ok else 'FAIL'} {p.name:<36} {time.monotonic() - started:5.1f} s", flush=True)
        if not ok:
            failed.append(p.name)
            print('\n'.join('     ' + line for line in [l for l in out.splitlines() if not l.startswith('[http]')][-8:]), flush=True)
    print(f'\n{len(files) - len(failed)} passed, {len(failed)} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
