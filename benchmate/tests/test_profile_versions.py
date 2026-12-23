"""Profile versions: what the machine's profiles have been (record), which version a shot belongs to (version_for_shot).
Offline: temporary directories only."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import profile_versions as pv  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix='gm-versions-'))
T1, T2, T3, T4 = '2026-10-20T08:00:00Z', '2026-10-21T08:00:00Z', '2026-10-22T08:00:00Z', '2026-10-23T08:00:00Z'


def P(pid, label='X', **kw):
    return {'id': pid, 'label': label, 'phases': [{'name': 'a', 'duration': 10}], **kw}


EDITED = {'phases': [{'name': 'a', 'duration': 12}]}

# the hash covers the content, not the machine's flags
assert pv.content_hash(P('a')) == pv.content_hash(P('a', selected=True, favorite=True))
assert pv.content_hash(P('a')) != pv.content_hash(P('a', label='Y'))
assert len(pv.content_hash(P('a'))) == 64
# slugs: plain ids stay, odd ids get a short hash so two ids never share a folder
assert pv.id_slug('abc-1_x') == 'abc-1_x'
s1, s2 = pv.id_slug('a/b'), pv.id_slug('a_b')
assert s1 != s2 and all(c.isalnum() or c in '_-' for c in s1 + s2), (s1, s2)

# the first sync: one timeline entry per profile; a profile without an id or a non-dict is skipped
pv.record(tmp, [P('a'), P('b', 'B'), {'label': 'no id'}, 'junk'], T1)
assert sorted(p.name for p in (tmp / 'versions').iterdir()) == ['a', 'b']
h1 = pv.content_hash(P('a'))
idx = pv.load_index(tmp, 'a')
assert idx['id'] == 'a' and idx['deleted_at'] is None and idx['timeline'] == [{'hash': h1, 'at': T1, 'via': 'sync'}], idx
assert (tmp / 'versions' / 'a' / f'{h1[:12]}.json').read_text(encoding='utf-8') == json.dumps(P('a'), ensure_ascii=False, indent=2) + '\n'
assert idx['versions'][h1] == {'file': f'{h1[:12]}.json', 'label': 'X'}

# unchanged, and a `selected` flip: no new entry
pv.record(tmp, [P('a', selected=True), P('b', 'B')], T2)
assert len(pv.load_index(tmp, 'a')['timeline']) == 1

# edited: a second version; changed back: the first is current again (a third entry)
pv.record(tmp, [P('a', **EDITED), P('b', 'B')], T2, via='shots')   # seen by the sync that runs when a shot ends
h2 = pv.content_hash(P('a', **EDITED))
assert [e['hash'] for e in pv.load_index(tmp, 'a')['timeline']] == [h1, h2]
pv.record(tmp, [P('a'), P('b', 'B')], T3)
idx = pv.load_index(tmp, 'a')
assert [(e['hash'], e['at']) for e in idx['timeline']] == [(h1, T1), (h2, T2), (h1, T3)] and set(idx['versions']) == {h1, h2}, idx

# choosing the version of a shot: by its end (+120 s slack), the first entry before the first sync, the last without a time
ref = lambda end: pv.version_for_shot(tmp, 'a', end)  # noqa: E731
assert ref('2026-10-19T08:00:00Z')['hash'] == h1                      # older than the first sync: the first entry
assert ref('2026-10-20T20:00:00Z')['hash'] == h1 and ref('2026-10-20T20:00:00Z')['current'] is False
assert ref('2026-10-21T07:58:30Z')['hash'] == h2                      # 90 s before the sync that saw the edit: inside the slack
assert ref('2026-10-21T07:50:00Z')['hash'] == h1                      # 10 min before it: not
assert ref('2026-10-22T09:00:00Z')['hash'] == h1 and ref('2026-10-22T09:00:00Z')['current'] is True   # changed back
assert ref(None)['hash'] == h1 and ref(None)['current'] is True        # no time: the newest
assert ref('2026-10-21T12:00:00Z')['file'] == f'versions/a/{h2[:12]}.json' and ref('2026-10-21T12:00:00Z')['label'] == 'X'
assert pv.version_for_shot(tmp, 'zzz', T1) is None and pv.version_for_shot(tmp, '', T1) is None

# a deletion only marks (the files stay); a return unmarks
pv.record(tmp, [P('a')], T4)
assert pv.load_index(tmp, 'b')['deleted_at'] == T4 and (tmp / 'versions' / 'b').is_dir()
b = pv.version_for_shot(tmp, 'b', T4)
assert b['deleted'] is True and b['current'] is False, b
assert pv.deleted_indexes(tmp) == [{'id': 'b', 'label': 'B'}], pv.deleted_indexes(tmp)
assert pv.latest_profile(tmp, 'b') == P('b', 'B') and pv.latest_profile(tmp, 'zzz') is None
pv.record(tmp, [], '2026-10-24T08:00:00Z')                             # an empty list marks every profile, removes nothing
assert pv.load_index(tmp, 'a')['deleted_at'] == '2026-10-24T08:00:00Z' and pv.load_index(tmp, 'b')['deleted_at'] == T4
pv.record(tmp, [P('a'), P('b', 'B')], '2026-10-25T08:00:00Z')
assert pv.load_index(tmp, 'a')['deleted_at'] is None and pv.load_index(tmp, 'b')['deleted_at'] is None
assert pv.deleted_indexes(tmp) == []

# the end of a shot
assert pv.shot_end_iso('2026-10-20T08:00:00Z', 38.2) == '2026-10-20T08:00:38.200000Z'
assert pv.shot_end_iso('2026-10-20T08:00:00Z', None) == '2026-10-20T08:00:00Z'
assert pv.shot_end_iso('', 30) is None and pv.shot_end_iso(None, 30) is None and pv.shot_end_iso('garbage', 30) is None

# the store cannot be written: record raises OSError (the sync turns that into versions_error)
blocked = Path(tempfile.mkdtemp(prefix='gm-versions-blocked-'))
(blocked / 'versions').write_text('a file where the folder should be', encoding='utf-8')
try:
    pv.record(blocked, [P('a')], T1)
    raise AssertionError('a store that cannot be written must raise')
except OSError:
    pass

# --- sync_profiles records into the store; a failed fetch changes nothing; a store that cannot be written is only reported
import history_sync  # noqa: E402
import machine_control  # noqa: E402

sync_dir = Path(tempfile.mkdtemp(prefix='gm-sync-profiles-'))
fetched = {'list': [P('a'), P('b', 'B')]}
real_fetch = machine_control.fetch_machine_profiles
machine_control.fetch_machine_profiles = lambda host, timeout=8: list(fetched['list'])
try:
    r = machine_control.sync_profiles('127.0.0.1', sync_dir)
    assert r['count'] == 2 and 'versions_error' not in r, r
    assert (sync_dir / 'machine-a.json').exists() and pv.load_index(sync_dir, 'b')['deleted_at'] is None
    fetched['list'] = [P('a', selected=True)]                       # b is gone, a is selected: no new version of a
    machine_control.sync_profiles('127.0.0.1', sync_dir)
    assert not (sync_dir / 'machine-b.json').exists(), 'the cache follows the machine'
    assert pv.load_index(sync_dir, 'b')['deleted_at'] and (sync_dir / 'versions' / 'b').is_dir(), 'the version of b is kept'
    assert len(pv.load_index(sync_dir, 'a')['timeline']) == 1

    def away(host, timeout=8):
        raise OSError('the machine is away')
    machine_control.fetch_machine_profiles = away
    before = sorted(p.name for p in sync_dir.rglob('*') if p.is_file())
    try:
        machine_control.sync_profiles('127.0.0.1', sync_dir)
        raise AssertionError('an unreachable machine must raise')
    except OSError:
        pass
    assert sorted(p.name for p in sync_dir.rglob('*') if p.is_file()) == before, 'a failed fetch changes nothing'

    machine_control.fetch_machine_profiles = lambda host, timeout=8: [P('a')]
    blocked_dir = Path(tempfile.mkdtemp(prefix='gm-sync-blocked-'))
    (blocked_dir / 'versions').write_text('a file where the folder should be', encoding='utf-8')
    r = machine_control.sync_profiles('127.0.0.1', blocked_dir)
    assert r['count'] == 1 and r['versions_error'] and (blocked_dir / 'machine-a.json').exists(), r  # the cache is still written
finally:
    machine_control.fetch_machine_profiles = real_fetch

# --- the shot sync runs the profile sync first when it is given the profiles folder; a failure there does not stop it
calls = []
real_inner, real_sync_profiles = history_sync._sync_history, history_sync.sync_profiles
history_sync._sync_history = lambda *a, **k: calls.append('shots') or {'created': 0}
seen_kw = {}
history_sync.sync_profiles = lambda host, d, **k: calls.append('profiles') or seen_kw.update(k)
try:
    r = history_sync.sync_history('127.0.0.1', tmp / 'arch', delay_ms=0, shots_dir=tmp / 's', profiles_dir=tmp / 'p')
    assert calls == ['profiles', 'shots'] and 'profiles_error' not in r, (calls, r)
    assert seen_kw == {'via': 'shots'}, 'the shot sync marks its profile sync, so the slack applies to it only'
    calls.clear()
    history_sync.sync_history('127.0.0.1', tmp / 'arch', delay_ms=0, shots_dir=tmp / 's')
    assert calls == ['shots'], 'without a profiles folder (the older callers, the tests) no profile sync'

    def bad(host, d, **k):
        raise OSError('away')
    history_sync.sync_profiles = bad
    calls.clear()
    r = history_sync.sync_history('127.0.0.1', tmp / 'arch', delay_ms=0, shots_dir=tmp / 's', profiles_dir=tmp / 'p')
    assert calls == ['shots'] and r['profiles_error'] == 'away', (calls, r)
finally:
    history_sync._sync_history, history_sync.sync_profiles = real_inner, real_sync_profiles

# --- matching, the shot rows and their score keys, the profile_ref of a shot, the route's file name rule
import profile_cache  # noqa: E402
import server  # noqa: E402
import shot_list  # noqa: E402

root = Path(tempfile.mkdtemp(prefix='gm-match-'))
shots, notes, profiles = root / 'shots', root / 'notes', root / 'profiles'
for d in (shots, notes, profiles):
    d.mkdir()


def write_cache(profile):   # what sync_profiles leaves on disk
    (profiles / f"machine-{profile['id']}.json").write_text(json.dumps(profile), encoding='utf-8')


def write_shot(sid, ts, profile_id, profile_name, duration=30.0):
    data = {'shot': {'id': sid, 'timestamp_iso_utc': ts, 'profile_id': profile_id, 'profile_name': profile_name,
                     'duration_s': duration, 'final_weight_g': 36.0}, 'notes': {}, 'index_entry': {}, 'samples': []}
    (shots / f'shot-{sid:06d}.json').write_text(json.dumps(data), encoding='utf-8')


V1, V2 = P('p1', 'Burundi V4', phases=[{'name': 'a', 'duration': 10}]), P('p1', 'Burundi V4', phases=[{'name': 'a', 'duration': 14}])
pv.record(profiles, [V1, P('p2', 'Other')], '2026-10-01T08:00:00Z')
write_cache(V1); write_cache(P('p2', 'Other'))
pv.record(profiles, [V2, P('p2', 'Other')], '2026-10-10T08:00:00Z')            # p1 edited on the 10th
(profiles / 'machine-p1.json').write_text(json.dumps(V2), encoding='utf-8')
pv.record(profiles, [V2], '2026-10-20T08:00:00Z')                               # p2 deleted on the 20th
(profiles / 'machine-p2.json').unlink()
write_cache(P('p3', 'Burundi V4 NEW'))                                          # a new profile, another id
h_v1, h_v2 = pv.content_hash(V1), pv.content_hash(V2)

write_shot(1, '2026-10-05T07:00:00Z', 'p1', 'Burundi V4')       # before the edit: V1
write_shot(2, '2026-10-12T07:00:00Z', 'p1', 'Burundi V4')       # after: V2
write_shot(3, '2026-10-06T07:00:00Z', 'p2', 'Other')            # a deleted profile: still found
write_shot(4, '2026-10-06T08:00:00Z', 'gone', 'other')          # unknown id, the label of a deleted profile: found by it
write_shot(5, '2026-10-06T09:00:00Z', 'zzz', 'Nothing like it')  # no match at all
write_shot(6, '2026-10-06T10:00:00Z', 'x9', 'Burundi V4 NEW')   # unknown id, the label of a profile on the machine
machine_rows = profile_cache.list_machine_profiles(profiles)
m = lambda pid, name, end=None: profile_cache.match_shot_profile(profiles, machine_rows, pid, name, end)  # noqa: E731
assert m('p1', 'x', '2026-10-05T07:00:30Z')['version'] == h_v1 and m('p1', 'x', '2026-10-05T07:00:30Z')['current'] is False
assert m('p1', 'x', '2026-10-12T07:00:30Z')['version'] == h_v2 and m('p1', 'x', '2026-10-12T07:00:30Z')['current'] is True
gone = m('p2', 'Other', '2026-10-06T07:00:30Z')
assert gone['deleted'] is True and gone['file'].startswith('versions/p2/') and gone['label'] == 'Other', gone
assert m('gone', 'OTHER')['id'] == 'p2' and m('gone', 'OTHER')['deleted'] is True        # a unique label among the deleted
assert m('zzz', 'Nothing like it') is None and m('', '') is None
assert m('x9', 'burundi  v4 new')['id'] == 'p3'                                         # a label on the machine
# a NEW profile with the label of a deleted one must not take the old shots: the id decides
pv.record(profiles, [V2, P('p9', 'Other')], '2026-10-21T08:00:00Z')
write_cache(P('p9', 'Other'))
rows9 = profile_cache.list_machine_profiles(profiles)
old = profile_cache.match_shot_profile(profiles, rows9, 'p2', 'Other', '2026-10-06T07:00:30Z')
assert old['id'] == 'p2' and old['deleted'] is True, old
# no version index yet (before the first sync of this release): the exact id on the machine, as before
write_cache(P('legacy', 'Legacy'))
legacy = profile_cache.match_shot_profile(profiles, profile_cache.list_machine_profiles(profiles), 'legacy', 'x', None)
assert legacy['file'] == 'machine-legacy.json' and legacy['version'] is None and legacy['current'] is True, legacy

# the shot rows: the resolved file, profile_ref, a score key that follows the content only
rows = {r['id']: r for r in shot_list.shot_score_rows(shots, notes, profiles)}
assert rows[1]['profile_file'] == f'versions/p1/{h_v1[:12]}.json' and rows[2]['profile_file'] == f'versions/p1/{h_v2[:12]}.json', rows
assert rows[1]['profile_ref'] == {'file': rows[1]['profile_file'], 'version': h_v1, 'current': False, 'deleted': False}, rows[1]['profile_ref']
assert rows[3]['profile_ref']['deleted'] is True and rows[5]['profile_file'] is None and rows[5]['profile_ref'] is None
assert h_v1[:12] in rows[1]['score_key'] and h_v2[:12] in rows[2]['score_key'] and rows[1]['score_key'] != rows[2]['score_key']
before = rows[2]['score_key']
write_cache({**V2, 'selected': True}); pv.record(profiles, [{**V2, 'selected': True}, P('p9', 'Other')], '2026-10-22T08:00:00Z')
shot_list._DIGESTS.clear()
assert {r['id']: r for r in shot_list.shot_score_rows(shots, notes, profiles)}[2]['score_key'] == before, 'a selected flip is no change'
V99 = P('p1', 'Burundi V4', phases=[{'name': 'a', 'duration': 99}])
pv.record(profiles, [V99, P('p9', 'Other')], '2026-10-23T08:00:00Z')   # a content edit
assert {r['id']: r for r in shot_list.shot_score_rows(shots, notes, profiles)}[2]['score_key'] == before   # shot 2 ended before the edit: still V2's key
write_shot(8, '2026-10-24T07:00:00Z', 'p1', 'Burundi V4')                       # a shot after the edit: the new content's key
assert pv.content_hash(V99)[:12] in {r['id']: r for r in shot_list.shot_score_rows(shots, notes, profiles)}[8]['score_key']
# a legacy shot keeps the digest of the cache file
write_shot(7, '2026-10-06T11:00:00Z', 'legacy', 'Legacy')
assert 'none' not in {r['id']: r for r in shot_list.shot_score_rows(shots, notes, profiles)}[7]['score_key']

# the profile_ref of one shot's JSON (GET /api/shots/<file>)
ref = shot_list.shot_profile_ref(profiles, json.loads((shots / 'shot-000001.json').read_text(encoding='utf-8')))
assert ref == {'file': f'versions/p1/{h_v1[:12]}.json', 'version': h_v1, 'current': False, 'deleted': False}, ref
assert shot_list.shot_profile_ref(profiles, {'shot': {}}) is None

# the route: only versions/<slug>/<12 hex>.json is served besides machine-*.json
class _Srv:
    profiles_dir = profiles


class _H:
    server = _Srv()


good = f'versions%2Fp1%2F{h_v1[:12]}.json'
assert server.Handler.get_machine_profile(_H(), good)['id'] == 'p1'
for bad in ('versions%2Fp1%2F..%2F..%2Fx.json', 'versions%2F..%2Fp1%2Findex.json', 'versions%2Fp1%2Findex.json', 'versions%2Fp1%2FABCDEF123456.json',
            '..%2Fshots%2Fshot-000001.json', 'other.json', 'versions%2Fp1%2F%2E%2E%2Fp2%2F' + h_v1[:12] + '.json'):
    try:
        server.Handler.get_machine_profile(_H(), bad)
        raise AssertionError(f'{bad} must be refused')
    except Exception as e:  # NotFound / FileNotFoundError, never the file
        assert type(e).__name__ in ('NotFound', 'FileNotFoundError'), (bad, e)

# --- final review: the slack is for the sync at the end of a shot only; a broken or half-written index is kept aside, never trusted
import threading  # noqa: E402

via = Path(tempfile.mkdtemp(prefix='gm-via-'))
pv.record(via, [P('v')], T1, via='shots')
pv.record(via, [P('v', **EDITED)], '2026-10-20T10:01:00Z', via='tools')       # an edit sent from BenchMate a minute after a shot ended at 10:00
h0, he = pv.content_hash(P('v')), pv.content_hash(P('v', **EDITED))
assert pv.version_for_shot(via, 'v', '2026-10-20T10:00:00Z')['hash'] == h0, 'an edit made after the shot is not the shot\'s'
assert pv.version_for_shot(via, 'v', '2026-10-20T10:01:00Z')['hash'] == he
PX = P('v', phases=[{'name': 'a', 'duration': 20}])
pv.record(via, [PX], '2026-10-20T11:01:00Z', via='shots')                      # seen by the sync that ran when a shot ended at 11:00
assert pv.version_for_shot(via, 'v', '2026-10-20T11:00:00Z')['hash'] == pv.content_hash(PX), 'the sync at a shot\'s end: the slack applies'
assert [e.get('via') for e in pv.load_index(via, 'v')['timeline']] == ['shots', 'tools', 'shots']

bad = Path(tempfile.mkdtemp(prefix='gm-bad-'))
pv.record(bad, [P('k')], T1)
index_path = bad / 'versions' / 'k' / 'index.json'
index_path.write_text('{"id": "k", "timeline": [', encoding='utf-8')            # half written
assert pv.load_index(bad, 'k') is None and pv.version_for_shot(bad, 'k', T2) is None
pv.record(bad, [P('k')], T2)
assert (bad / 'versions' / 'k' / 'index.json.bad').read_text(encoding='utf-8') == '{"id": "k", "timeline": ['   # kept aside, not overwritten silently
assert len(pv.load_index(bad, 'k')['timeline']) == 1
for broken in ({'id': 'k', 'deleted_at': None, 'versions': {}, 'timeline': [{'at': T1}]},                       # an entry without a hash
               {'id': 'k', 'deleted_at': None, 'versions': {'x': {'file': 'x.json'}}, 'timeline': [{'hash': 'x'}]},   # one without a time
               {'id': 'k', 'deleted_at': None, 'versions': {'x': 'str'}, 'timeline': [{'hash': 'x', 'at': T1}]}):     # a version that is no object
    index_path.write_text(json.dumps(broken), encoding='utf-8')
    assert pv.load_index(bad, 'k') is None and pv.version_for_shot(bad, 'k', T2) is None, broken        # no exception, no match
    pv.record(bad, [P('k')], T3)                                                                          # and the next sync recovers it
    assert len(pv.load_index(bad, 'k')['timeline']) == 1

race = Path(tempfile.mkdtemp(prefix='gm-race-'))
errors = []


def hammer(n):
    try:
        for i in range(25):
            pv.record(race, [P('r', phases=[{'name': 'a', 'duration': n * 100 + i}]), P('r2')], f'2026-10-20T08:{i:02d}:00Z')
    except Exception as e:  # noqa: BLE001
        errors.append(repr(e))


threads = [threading.Thread(target=hammer, args=(n,)) for n in range(6)]
[th.start() for th in threads]
[th.join() for th in threads]
assert not errors, errors
idx = pv.load_index(race, 'r')
assert idx is not None and len(idx['timeline']) >= 25 and not (race / 'versions' / 'r' / 'index.json.bad').exists(), 'parallel syncs keep one valid index'

# the Shots list (1.5.94): the profiles the machine no longer lists are read once for the whole list, not again for every shot
import shot_list  # noqa: E402
lst = Path(tempfile.mkdtemp(prefix='gm-list-'))
for d in ('shots', 'notes', 'profiles'):
    (lst / d).mkdir()
for n in range(1, 6):
    (lst / 'shots' / f'shot-{n:06d}.json').write_text(json.dumps({'shot': {'id': n, 'profile_id': 'x', 'profile_name': 'Ghost', 'duration_s': 30,
                                                                    'timestamp_iso_utc': f'2026-10-2{n}T08:00:00Z'}, 'index_entry': {}}), encoding='utf-8')
pv.record(lst / 'profiles', [P('g', 'Ghost')], T1)
pv.record(lst / 'profiles', [], T2)   # Ghost is deleted on the machine: the shots reach it by their label
calls = []
real = pv.deleted_indexes
pv.deleted_indexes = lambda d: calls.append(d) or real(d)
try:
    rows = shot_list.shot_score_rows(lst / 'shots', lst / 'notes', lst / 'profiles')
finally:
    pv.deleted_indexes = real
assert len(rows) == 5 and all(r['profile_ref'] and r['profile_ref']['deleted'] for r in rows), rows[0]
assert len(calls) <= 1, f'deleted_indexes was read {len(calls)} times for 5 shots'

print('Profile versions test passed.')
