"""A rated shot's dose taken on the server (shot_notes.record_usage) follows the same stock rules as the Beans page's
'Use 18 g' (inventory.js takeDose): both run tests/fixtures/inventory-cases.json (the page's side in run-tests.mjs)."""
import testmode  # noqa: F401  (first: no connection off this computer)

import json
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / 'backend'))

import bean_import  # noqa: E402
import shot_notes  # noqa: E402

CASES = json.loads((TESTS / 'fixtures' / 'inventory-cases.json').read_text(encoding='utf-8'))['cases']


def used(bag):
    return max(0.0, sum(float(u.get('g') or 0) for u in bag.get('usage') or []))


with tempfile.TemporaryDirectory() as tmp:
    beans_dir = Path(tmp)
    for n, case in enumerate(CASES, start=1):
        bags = [{'weight_g': b['weight_g'], 'status': b['status'], 'opened_at': '',
                 'usage': [{'at': '2026-10-01T08:00:00Z', 'g': b['used']}] if b['used'] else []} for b in case['bags']]
        bean = bean_import.save_bean(beans_dir, {'name': f'Case {n}', 'bags': bags})
        result = shot_notes.record_usage(beans_dir, 1000 + n, bean['id'], case['dose'])
        after = bean_import.load_bean(beans_dir, bean['id'])
        for i, want in enumerate(case['expect']['bags']):
            bag = after['bags'][i]
            taken = round(used(bag) - case['bags'][i]['used'], 1)
            assert bag['status'] == want['status'], (case['name'], i + 1, bag['status'], want['status'])
            assert taken == want['taken'], (case['name'], i + 1, taken, want['taken'])
            assert bool(bag.get('opened_at')) == bool(want.get('opened')), (case['name'], i + 1, bag.get('opened_at'))
            assert all(float(u['g']) != 0 for u in bag['usage']), (case['name'], i + 1, bag['usage'])
        assert round(result['left_g'], 1) == case['expect']['left'], (case['name'], result)
        # the dose of this shot is taken once: rating it again gives the earlier dose back first
        again = shot_notes.record_usage(beans_dir, 1000 + n, bean['id'], case['dose'])
        assert round(again['left_g'], 1) == case['expect']['left'], (case['name'], 'second save', again)

print(f'Coffee stock cases (server side, {len(CASES)} cases) test passed.')
