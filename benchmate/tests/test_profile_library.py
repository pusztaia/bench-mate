"""GET /api/profiles/library (profile_library.py): the machine's, the saved and the gone profiles with their phases, and the keys that tell which kept version is
the same plan as a saved file. Offline: temporary directories only."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import profile_library as lib  # noqa: E402
import profile_versions as pv  # noqa: E402
from server import Handler  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix='gm-library-'))
gen = tmp / 'generated'
gen.mkdir()


def P(label, seconds, **kw):
    return {'label': label, 'type': 'pro', 'temperature': 92, 'phases': [{'name': 'Hold', 'phase': 'brew', 'duration': seconds, 'pump': {'target': 'pressure', 'pressure': 9, 'flow': 0}}], **kw}


assert lib.library(tmp / 'none', tmp / 'none-generated') == {'profiles': [], 'keys': {}}, 'an empty app'
assert lib.phase_key(P('a', 10)) == lib.phase_key(P('b', 10.0, id='x')) != lib.phase_key(P('a', 11)), 'the phases count, not the name; 10 is 10.0'

pv.record(tmp, [P('Kept', 20, id='here'), P('Old', 30, id='away')], '2026-10-20T08:00:00Z')
pv.record(tmp, [P('Kept', 25, id='here', selected=True)], '2026-10-21T08:00:00Z')
(tmp / 'machine-kept.json').write_text(json.dumps(P('Kept', 25, id='here', selected=True)), encoding='utf-8')
(gen / 'copy.json').write_text(json.dumps(P('Old', 30.0)), encoding='utf-8')
(gen / 'broken.json').write_text('{', encoding='utf-8')
out = lib.library(tmp, gen)
rows = {r['where']: r for r in out['profiles']}
assert [r['where'] for r in out['profiles']] == ['machine', 'saved', 'gone'], out['profiles']
assert rows['machine']['id'] == 'here' and rows['machine']['selected'] and rows['machine']['versions'] == 2 and rows['machine']['phases'][0]['duration'] == 25
assert rows['saved']['id'] == 'copy.json' and rows['saved']['modified_utc']
assert rows['gone']['id'] == 'away' and rows['gone']['label'] == 'Old' and not rows['gone']['selected']
same = [f for f, k in out['keys'].items() if k == rows['saved']['key']]
assert len(same) == 1 and same[0].startswith('versions/away/'), 'the saved copy is the plan of the version its shots were pulled with'
assert same[0] == pv.version_for_shot(tmp, 'away', None)['file'], 'the same path as a shot row has'
(tmp / 'versions' / 'away' / Path(same[0]).name).write_text('{', encoding='utf-8')
lib._version_key.cache_clear()
assert 'gone' not in [r['where'] for r in lib.library(tmp, gen)['profiles']], 'an unreadable version is left out, the rest stays'
assert Handler._route(Handler.GET_ROUTES, '/api/profiles/library')[1] == '' and Handler._route(Handler.GET_ROUTES, '/api/profiles/library')[0] != Handler._route(Handler.GET_ROUTES, '/api/profiles/x.json')[0]
print('Profile library test passed.')
