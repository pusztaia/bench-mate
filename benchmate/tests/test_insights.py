"""Shots -> Insights: GET /api/insights rows (the note with the app's rating over it, no backflush or deleted shots)
and the technical scores the page posts back (kept under a key of the shot, its profile and the engine files).
Offline: temporary data directories only."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))

import profile_cache
import server  # noqa: E402
import shot_notes  # noqa: E402
import shot_list  # noqa: E402

assert 'execution-score.js' in shot_list.INSIGHTS_ENGINE_FILES, 'the Insights cache key covers the execution score'

tmp = Path(tempfile.mkdtemp(prefix='gm-insights-'))
shots, notes, profiles = tmp / 'shots', tmp / 'notes', tmp / 'profiles'
for d in (shots, notes, profiles):
    d.mkdir()


def write_shot(sid, ts, profile_id, profile_name, note=None, deleted=False):
    data = {'shot': {'id': sid, 'timestamp_iso_utc': ts, 'profile_id': profile_id, 'profile_name': profile_name,
                     'duration_s': 28.0, 'final_weight_g': 36.2},
            'notes': note or {}, 'index_entry': {'deleted': True} if deleted else {}, 'samples': []}
    (shots / f'shot-{sid:06d}.json').write_text(json.dumps(data), encoding='utf-8')


def write_profile(pid, label, extra=''):
    (profiles / f'machine-{pid}.json').write_text(json.dumps({'id': pid, 'label': label, 'phases': [], 'x': extra}), encoding='utf-8')


write_profile('p1', 'Classic 9 bar')
write_profile('flush', '[Utility] Backflush')
write_shot(1, '2026-10-14T07:00:00Z', 'p1', 'Classic 9 bar', {'rating': 3, 'beanType': 'Huila', 'doseIn': 18, 'doseOut': 36, 'grindSetting': '12'})
write_shot(2, '2026-10-15T07:00:00Z', 'gone', 'classic  9 BAR', {'rating': 0})   # matched by its label
write_shot(3, '2026-10-15T08:00:00Z', 'flush', '[Utility] Backflush')            # a backflush: no coffee
write_shot(4, '2026-10-16T07:00:00Z', 'p1', 'Classic 9 bar', {'rating': 5}, deleted=True)
write_shot(5, '2026-10-13T07:00:00Z', 'x', 'Old backflush run')                 # backflush by name
# the app's own rating of shot 1 wins over the machine's note (no machine base: nothing changed there)
shot_notes.save_local(notes, 1, {'rating': 5, 'beanType': 'Huila', 'bean_id': 'huila-abc123', 'doseIn': 18, 'doseOut': 40,
                                  'grindSetting': '12'}, shot_ts='2026-10-14T07:00:00Z')

# 1. the rows: oldest first, no backflush, no deleted shot; the note with the app's values; the matched profile
result = server.insights_rows(shots, notes, profiles)
rows = result['shots']
assert [r['id'] for r in rows] == [1, 2], rows
one, two = rows
assert one['rating'] == 5, one
assert one['notes'] == {'beanType': 'Huila', 'bean_id': 'huila-abc123', 'doseIn': 18, 'doseOut': 40, 'grindSetting': '12'}, one['notes']
assert one['profile_file'] == 'machine-p1.json' and two['profile_file'] == 'machine-p1.json', rows
assert two['notes'] == {} and two['rating'] == 0, two
# the balance and tasting notes come too (the AI coach sends them)
write_shot(6, '2026-10-16T09:00:00Z', 'p1', 'Classic 9 bar', {'rating': 4, 'balanceTaste': 'sour', 'notes': 'lemony, thin'})
six = [r for r in server.insights_rows(shots, notes, profiles)['shots'] if r['id'] == 6][0]
assert six['notes'] == {'balanceTaste': 'sour', 'notes': 'lemony, thin'}, six['notes']
(shots / 'shot-000006.json').unlink()
# the gear a shot names, and the weight its profile asked for: only when the shot stopped by weight (Inventory -> Gear)
assert one['target_g'] is None and one['by_weight'] is False, one
write_shot(7, '2026-10-16T10:00:00Z', 'pw', 'By weight', {'rating': 4, 'basket': 'IMS B682', 'puckScreen': 'DS58.5', 'grindRpm': '900'})
data = json.loads((shots / 'shot-000007.json').read_text(encoding='utf-8'))
data['shot']['final_exit_reason_name'] = 'target_volumetric'
(shots / 'shot-000007.json').write_text(json.dumps(data), encoding='utf-8')
(profiles / 'machine-pw.json').write_text(json.dumps({'id': 'pw', 'label': 'By weight', 'dose': 18, 'phases': [{'targets': [{'type': 'volumetric', 'value': 4}]}, {'targets': [{'type': 'ratio', 'value': 2.1}, {'type': 'flow', 'value': 90}]}]}), encoding='utf-8')
seven = [r for r in server.insights_rows(shots, notes, profiles)['shots'] if r['id'] == 7][0]
assert seven['by_weight'] is True and seven['target_g'] == 37.8, seven
assert seven['notes']['basket'] == 'IMS B682' and seven['notes']['puckScreen'] == 'DS58.5' and str(seven['notes']['grindRpm']) == '900', seven['notes']
for odd in (None, {}, {'phases': [None, {'targets': [None, {'type': 'volumetric', 'value': 'x'}, {'type': 'ratio', 'value': 2}]}]}):
    assert shot_list._target_weight(odd) is None, odd
(shots / 'shot-000007.json').unlink()
(profiles / 'machine-pw.json').unlink()
assert one['tech_score'] is None and one['scored'] is False and one['score_key'].endswith(result['engine']), one

# 2. a posted score is kept under the current key; a stale key or an unknown file is not
saved = server.save_insights_scores(shots, notes, profiles, [
    {'file': one['file'], 'key': one['score_key'], 'score': 86.4},
    {'file': two['file'], 'key': two['score_key'], 'score': None},         # too short to evaluate
    {'file': two['file'], 'key': 'old', 'score': 50},
    {'file': 'shot-000099.json', 'key': 'x', 'score': 50}])
assert saved == {'saved': 2, 'stale': 2}, saved
rows = server.insights_rows(shots, notes, profiles)['shots']
assert (rows[0]['tech_score'], rows[0]['scored']) == (86, True), rows[0]
assert (rows[1]['tech_score'], rows[1]['scored']) == (None, True), rows[1]

# 3. the profile changed (a new sync): that shot's score is due again; a new rating does not touch it
time.sleep(0.01)
write_profile('p1', 'Classic 9 bar', extra='edited')
shot_notes.save_local(notes, 1, {'rating': 4}, shot_ts='2026-10-14T07:00:00Z')
rows = server.insights_rows(shots, notes, profiles)['shots']
assert rows[0]['scored'] is False and rows[0]['rating'] == 4, rows[0]
assert server.save_insights_scores(shots, notes, profiles, [{'file': one['file'], 'key': one['score_key'], 'score': 10}])['stale'] == 1

# 4. bad input
for bad in ('x', [{'file': one['file'], 'key': rows[0]['score_key'], 'score': 101}], [{'file': 'a', 'key': 'b', 'score': True}], [1]):
    try:
        server.save_insights_scores(shots, notes, profiles, bad)
    except ValueError:
        pass
    else:
        raise AssertionError(f'accepted {bad!r}')

# 5. profile matching follows the pages: exact id, else one profile with that label
plist = [{'file': 'a', 'id': 'p1', 'label': 'A'}, {'file': 'b', 'id': 'p2', 'label': 'Same'}, {'file': 'c', 'id': 'p3', 'label': 'same'}]
assert profile_cache.match_cached_profile(plist, 'p1', 'whatever')['file'] == 'a'
assert profile_cache.match_cached_profile(plist, 'zz', ' a ')['file'] == 'a'
assert profile_cache.match_cached_profile(plist, 'zz', 'Same') is None  # two of that label: no guess

# 6. the Viewer's list (GET /api/shots): every shot, deleted and backflush ones too, with its score fields
vrows = {r['id']: r for r in server.shot_score_rows(shots, notes, profiles)}
assert sorted(vrows) == [1, 2, 3, 4, 5], sorted(vrows)
assert vrows[4]['deleted'] and vrows[4]['scored'] is False and vrows[4]['profile_file'] == 'machine-p1.json', vrows[4]
assert vrows[3]['profile_file'] == 'machine-flush.json' and vrows[3]['_backflush'], vrows[3]
assert server.save_insights_scores(shots, notes, profiles, [{'file': vrows[4]['file'], 'key': vrows[4]['score_key'], 'score': 77}])['saved'] == 1
assert {r['id']: r['tech_score'] for r in server.shot_score_rows(shots, notes, profiles)}[4] == 77

# 6. the routes
assert server.Handler._route(server.Handler.GET_ROUTES, '/api/insights')[0] is server.Handler.get_insights
assert server.Handler._route(server.Handler.POST_ROUTES, '/api/insights/scores')[0] is server.Handler.post_insights_scores
print('insights OK')
