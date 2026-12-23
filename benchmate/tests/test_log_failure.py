"""common.log_failure: the one line for an error that is not passed on: tag, type and place, never the error's text; a repeat prints once unless asked to every time."""
import testmode  # noqa: F401  (first: no connection off this computer)
import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import common


def raised(exc):
    try:
        raise exc
    except Exception as e:  # noqa: BLE001
        return e


def lines(fn):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn()
    return out.getvalue().splitlines()


common._LOGGED.clear()
secret = raised(ValueError('http://bot123:TOKEN@host/path'))
got = lines(lambda: common.log_failure('t', secret))
assert len(got) == 1 and got[0].startswith('[t] ValueError at test_log_failure.py:') and 'TOKEN' not in got[0], got
# the same tag, type and place again: nothing; a different tag or type: a line
assert lines(lambda: common.log_failure('t', secret)) == []
assert len(lines(lambda: common.log_failure('u', secret))) == 1
assert len(lines(lambda: common.log_failure('t', raised(KeyError('k'))))) == 1
# once=False: every time
assert len(lines(lambda: common.log_failure('t', secret, once=False))) == 1 and len(lines(lambda: common.log_failure('t', secret, once=False))) == 1
# an exception without a traceback does not break it
assert lines(lambda: common.log_failure('t', RuntimeError('x'), once=False)) == ['[t] RuntimeError at ?']
print('a swallowed error leaves one line with its type and place, and no text')
