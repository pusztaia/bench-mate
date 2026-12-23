"""Puts the GaggiMate firmware's newest nightly release into ../../gaggimate-nightly/ (a read-only reference beside the app, gitignored).

Clones github.com/jniebuhr/gaggimate there the first time, then only fetches and checks out the tag `nightly`, which the firmware
project moves to each new nightly build (hence --force). Prints the version in it, e.g. v1.10.0-11-g459b16fc. Never edits the clone.

    python benchmate/devtools/update_nightly.py
"""
import subprocess
import sys
from pathlib import Path

REPO = 'https://github.com/jniebuhr/gaggimate.git'
DIR = Path(__file__).resolve().parents[2] / 'gaggimate-nightly'


def git(*args, cwd=DIR):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def main():
    before = None
    if (DIR / '.git').is_dir():
        before = git('rev-parse', 'HEAD')
    else:
        print(f'Cloning into {DIR} …')
        git('clone', '-q', REPO, str(DIR), cwd=DIR.parent)
    git('fetch', '-q', '--tags', '--force', 'origin')
    git('checkout', '-q', 'nightly')
    head = git('rev-parse', 'HEAD')
    version = git('describe', '--tags', '--exclude', 'nightly')
    date = git('log', '-1', '--format=%cs')
    state = 'unchanged' if head == before else 'updated'
    print(f'gaggimate-nightly: {version} ({date}), {state}')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as err:
        sys.exit(f'git {" ".join(err.cmd[1:])} failed: {err.stderr.strip()}')
