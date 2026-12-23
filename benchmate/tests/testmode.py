"""Imported first by every test (`import testmode`): switches the app into test mode, so it connects to nothing but
this computer (net_guard.py), and fails the run if anything tried to reach another host - even when the app
swallowed the error. tests/run_all.py refuses a test file that does not import it."""
import atexit
import os
import sys

os.environ['BENCHMATE_TEST_MODE'] = '1'


@atexit.register
def _fail_on_blocked():
    guard = sys.modules.get('net_guard')
    if guard and guard.blocked:
        sys.stdout.flush()  # os._exit skips the flush: keep what the test printed
        print(f'FAILED: test mode refused connections off this computer: {sorted(set(guard.blocked))}', file=sys.stderr, flush=True)
        os._exit(1)
