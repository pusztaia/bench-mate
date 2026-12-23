"""The browser's engines run by Node.js for the server (js_engines.py, node/engines.mjs): the same diagnosis and score
as the pages on the fixture shot, the explain summary, the health report, and errors in words. Nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))

import js_engines as je

shot = json.loads((APP / 'tests' / 'fixtures' / 'shot-000257.json').read_text(encoding='utf-8'))
assert je.available(), 'Node.js is needed for this test (node on PATH)'

# diagnose: a compact summary
d = je.diagnose(shot)
assert set(d) == {'score', 'too_short', 'confidence', 'action', 'detail', 'findings'}, d
assert d['score'] is None or 0 <= d['score'] <= 100
assert isinstance(d['action'], str) and d['action']
assert len(d['findings']) <= 12 and all(set(f) == {'severity', 'title'} for f in d['findings'])

# score: exactly the browser's technicalScore (tech-scores.js), the Insights cache's number
script = ("import {technicalScore} from './web/tech-scores.js'; import {readFileSync} from 'node:fs';"
          "const s=JSON.parse(readFileSync('tests/fixtures/shot-000257.json','utf8'));"
          "console.log(JSON.stringify(technicalScore(s,null)));")
ref = subprocess.run([je.node_path(), '--input-type=module', '-e', script], cwd=APP, capture_output=True, text=True, check=True)
assert je.score(shot) == json.loads(ref.stdout)

# explain: the Viewer's summary and key
x = je.explain(shot, bean={'name': 'Test bean', 'roaster': 'R'})
assert x['context']['shot']['id'] == shot['shot']['id']
assert x['context']['coffee'] and isinstance(x['key'], str) and x['key']
assert x['diagnosis']['action'] == d['action']

# health: the Diagnose report shape
h = je.health({'connected': False, 'status_samples': [], 'ota': None}, [shot], [])
assert isinstance(h['items'], list) and 'score' in h

# errors in words
try:
    je.run('nonsense')
except je.EngineError as e:
    assert 'unknown task' in str(e), e
else:
    raise AssertionError('unknown task accepted')
os.environ['BENCHMATE_NODE'] = str(APP / 'no-such-node')
try:
    je.diagnose(shot)
except je.EngineError as e:
    assert 'Node.js could not start' in str(e), e
else:
    raise AssertionError('missing Node not reported')
assert not je.available()
del os.environ['BENCHMATE_NODE']
print('js engines ok')
