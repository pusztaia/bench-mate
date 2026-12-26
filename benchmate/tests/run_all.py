"""Every test in one command: the server tests (tests/test_*.py, each in its own process, in test mode), the
front-end engines (tests/run-tests.mjs) and the profile engine (tests/run-profile-engine.mjs), both with Node.js.
A test file that does not `import testmode` is refused, so none can reach a real machine. Exit code 0 only when
everything passed.

    python tests/run_all.py              # everything
    python tests/run_all.py notes link  # only the test files whose name contains one of the words
    python tests/run_all.py --no-node    # without the two Node.js suites
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
APP = TESTS.parent
TIMEOUT_S = 300


def find_node():
    node = shutil.which('node')
    if node:
        return node
    try:  # Playwright for Python ships its own Node.js
        import playwright
        bundled = Path(playwright.__file__).parent / 'driver' / ('node.exe' if os.name == 'nt' else 'node')
        return str(bundled) if bundled.exists() else None
    except ImportError:
        return None


def run(name, cmd, env):
    started = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=APP, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=TIMEOUT_S)
        ok, out = p.returncode == 0, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired as e:
        ok, out = False, f'timed out after {TIMEOUT_S} s\n{e.stdout or ""}{e.stderr or ""}'
    return name, ok, time.monotonic() - started, out


def main(argv):
    words = [a for a in argv if not a.startswith('--')]
    env = {**os.environ, 'BENCHMATE_TEST_MODE': '1', 'PYTHONIOENCODING': 'utf-8'}
    results = []
    for path in sorted(TESTS.glob('test_*.py')):
        if words and not any(w in path.stem for w in words):
            continue
        if 'import testmode' not in path.read_text(encoding='utf-8'):
            results.append((path.name, False, 0.0, 'refused: the file does not `import testmode` first (see tests/testmode.py)'))
            continue
        results.append(run(path.name, [sys.executable, str(path)], env))
        print(f"{'ok  ' if results[-1][1] else 'FAIL'} {path.name:34} {results[-1][2]:5.1f} s", flush=True)
    if '--no-node' not in argv and not words:
        node = find_node()
        # the front-end engines, and the profile engine's own suite (profile-gen/tests, Vitest-style, run by Node)
        for script in ('run-tests.mjs', 'run-profile-engine.mjs', 'run-analysis-engine.mjs', 'run-viewer.mjs', 'run-pid-figures.mjs', 'run-pid-advice.mjs', 'run-pid-context.mjs', 'run-analysis-library.mjs', 'run-fold.mjs', 'run-pid-model.mjs', 'run-pid-model-card.mjs', 'run-pid-heatups-card.mjs', 'run-pid-overview.mjs', 'run-health-view.mjs', 'run-pid-flushes.mjs', 'run-flavor-data.mjs', 'run-flavor-match.mjs', 'run-flavor-wheel.mjs', 'run-profile-groups.mjs', 'run-dash-lanes.mjs', 'run-water-recipes.mjs', 'run-viewer-suggest.mjs', 'run-trend-filter.mjs', 'run-shell-bar.mjs', 'run-charts-core.mjs', 'run-dash-state.mjs', 'run-dash-last.mjs', 'run-score-strip.mjs', 'run-navigator.mjs', 'run-shot-table.mjs', 'run-viewer-tabs.mjs', 'run-gear-strip.mjs', 'run-timeseries.mjs', 'run-insights-range.mjs', 'run-pid-sim.mjs', 'run-pump-model.mjs', 'run-link-events.mjs', 'run-machine-backup.mjs', 'run-support-dump.mjs', 'run-bean-working.mjs', 'run-bean-working-card.mjs', 'run-viewer-store.mjs', 'run-coffee-picker.mjs'):
            if node:
                results.append(run(script, [node, str(TESTS / script)], env))
            else:
                results.append((script, False, 0.0, 'Node.js not found (install it, or Playwright for Python, which ships one)'))
            print(f"{'ok  ' if results[-1][1] else 'FAIL'} {script:34} {results[-1][2]:5.1f} s", flush=True)

    failed = [r for r in results if not r[1]]
    for name, _, _, out in failed:
        print(f'\n---- {name} ----\n{out.strip()[-4000:]}')
    print(f'\n{len(results) - len(failed)} passed, {len(failed)} failed, {sum(r[2] for r in results):.0f} s')
    return 1 if failed or not results else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
