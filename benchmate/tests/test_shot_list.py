"""/api/shots rows: small summaries with the rating (the app's saved one wins), cached until a file changes."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import shot_list
import server
import shot_notes


def shot(sid, ts, rating=0, profile='Lever'):
    return {'shot': {'id': sid, 'timestamp_iso_utc': ts, 'profile_id': 'p1', 'profile_name': profile, 'duration_s': 30.5, 'final_weight_g': 36.1},
            'index_entry': {'id': sid, 'rating': rating}, 'notes': {'rating': rating} if rating else None,
            'samples': [{'t': i} for i in range(500)]}


# the small curve: even steps from the first to the last sample; the scale's weight when it read anything, else the estimate; odd values are 0, too few samples no curve
c = shot_list._curve([{'pressure_bar': i / 10, 'scale_weight_g': 0, 'estimated_weight_g': i} for i in range(100)])
assert len(c['p']) == len(c['w']) == 32 and c['p'][0] == 0 and c['p'][-1] == 9.9 and c['w'][-1] == 99.0, c
assert shot_list._curve([{'pressure_bar': 9, 'scale_weight_g': 1.04, 'estimated_weight_g': 5}, {'pressure_bar': None, 'scale_weight_g': 'x'}]) == {'p': [9.0, 0.0], 'w': [1.0, 0.0]}
assert shot_list._curve([{}]) is None and shot_list._curve(None) is None

with tempfile.TemporaryDirectory() as tmp:
    shots_dir, notes_dir = Path(tmp) / 'shots', Path(tmp) / 'notes'
    shots_dir.mkdir()
    (shots_dir / 'shot-000258.json').write_text(json.dumps(shot(258, '2026-10-07T07:00:00Z', 3)), encoding='utf-8')
    (shots_dir / 'shot-000259.json').write_text(json.dumps(shot(259, '2026-10-08T07:00:00Z')), encoding='utf-8')
    (shots_dir / 'shot-000260.json').write_text('{broken', encoding='utf-8')
    (shots_dir / 'index.json').write_text('{}', encoding='utf-8')

    rows = shot_list.shot_list_rows(shots_dir, notes_dir)
    assert [r['id'] for r in rows] == [258, 259]  # broken and non-shot files are skipped
    assert rows[0] == {'file': 'shot-000258.json', 'id': 258, 'profile_id': 'p1', 'profile_name': 'Lever',
                       'timestamp_iso_utc': '2026-10-07T07:00:00Z', 'duration_s': 30.5, 'final_weight_g': 36.1, 'rating': 3,
                       'deleted': False, 'coffee': None, 'dose_g': None, 'grind': None, 'balance': None, 'taste': None,
                       'curve': {'p': [0.0] * 32, 'w': [0.0] * 32}, 'by_weight': False}
    assert rows[1]['rating'] == 0 and 'samples' not in rows[1]

    # a rating saved in the app shows in the list; one saved for an older shot with the same id does not
    shot_notes.save_local(notes_dir, 259, shot_notes.sanitise({'rating': 5}), '2026-10-08T07:00:00Z')
    shot_notes.save_local(notes_dir, 258, shot_notes.sanitise({'rating': 1}), '2025-01-01T07:00:00Z')
    rows = shot_list.shot_list_rows(shots_dir, notes_dir)
    assert [r['rating'] for r in rows] == [3, 5]

    # the coffee: the machine note's beanType, the app's saved one over it; not one saved for an older shot
    assert [r['coffee'] for r in rows] == [None, None]
    shot_notes.save_local(notes_dir, 259, shot_notes.sanitise({'rating': 5, 'beanType': 'Halo Beriti'}), '2026-10-08T07:00:00Z')
    shot_notes.save_local(notes_dir, 258, shot_notes.sanitise({'rating': 1, 'beanType': 'Old bag'}), '2025-01-01T07:00:00Z')
    assert [r['coffee'] for r in shot_list.shot_list_rows(shots_dir, notes_dir)] == [None, 'Halo Beriti']
    machine_coffee = shot(258, '2026-10-07T07:00:00Z', 3)
    machine_coffee['notes'] = {'rating': 3, 'beanType': 'Kirinyaga'}
    p258 = shots_dir / 'shot-000258.json'
    p258.write_text(json.dumps(machine_coffee), encoding='utf-8')
    st = p258.stat()
    os.utime(p258, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    assert [r['coffee'] for r in shot_list.shot_list_rows(shots_dir, notes_dir)] == ['Kirinyaga', 'Halo Beriti']
    p258.write_text(json.dumps(shot(258, '2026-10-07T07:00:00Z', 3)), encoding='utf-8')
    st = p258.stat()
    os.utime(p258, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000))
    shot_list.shot_list_rows(shots_dir, notes_dir)  # cached again as it was

    # dose, grind, balance and taste: the same rule as the coffee (the app's saved value over the machine's note)
    shot_notes.save_local(notes_dir, 259, shot_notes.sanitise({'rating': 5, 'beanType': 'Halo Beriti', 'doseIn': '18.5', 'grindSetting': '8.5',
                                                               'balanceTaste': 'sour', 'notes': 'jam, lemon'}), '2026-10-08T07:00:00Z')
    machine_note = shot(258, '2026-10-07T07:00:00Z', 3)
    machine_note['notes'] = {'rating': 3, 'doseIn': '19', 'grindSetting': '9'}
    p258.write_text(json.dumps(machine_note), encoding='utf-8')
    st = p258.stat()
    os.utime(p258, ns=(st.st_atime_ns, st.st_mtime_ns + 3_000_000))
    r258, r259 = shot_list.shot_list_rows(shots_dir, notes_dir)
    assert (r259['dose_g'], r259['grind'], r259['balance'], r259['taste']) == (18.5, '8.5', 'sour', 'jam, lemon'), r259
    assert (r258['dose_g'], r258['grind'], r258['balance'], r258['taste']) == (19.0, '9', None, None), r258
    machine_note['notes'] = {'rating': 3, 'doseIn': 'nan'}  # not a number: null, never NaN in the JSON
    p258.write_text(json.dumps(machine_note), encoding='utf-8')
    st = p258.stat()
    os.utime(p258, ns=(st.st_atime_ns, st.st_mtime_ns + 4_000_000))
    assert shot_list.shot_list_rows(shots_dir, notes_dir)[0]['dose_g'] is None
    # an old cache entry (no machine fields kept) still gives the four keys
    shot_list._SHOT_ROWS[str(p258)] = (shot_list._SHOT_ROWS[str(p258)][0], shot_list._SHOT_ROWS[str(p258)][1])
    assert {'dose_g', 'grind', 'balance', 'taste'} <= set(shot_list.shot_list_rows(shots_dir, notes_dir)[0])
    p258.write_text(json.dumps(shot(258, '2026-10-07T07:00:00Z', 3)), encoding='utf-8')
    st = p258.stat()
    os.utime(p258, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000))
    shot_list.shot_list_rows(shots_dir, notes_dir)

    # cached: an unchanged file is not parsed again; a changed one is
    path = shots_dir / 'shot-000258.json'
    cached = shot_list._SHOT_ROWS[str(path)]
    assert shot_list.shot_list_rows(shots_dir, notes_dir)[0]['profile_name'] == 'Lever'
    assert shot_list._SHOT_ROWS[str(path)] is cached
    path.write_text(json.dumps(shot(258, '2026-10-07T07:00:00Z', 3, profile='Renamed profile')), encoding='utf-8')
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 6_000_000))
    assert shot_list.shot_list_rows(shots_dir, notes_dir)[0]['profile_name'] == 'Renamed profile'

    # a restarted server reads the rows from data/shots/.shot-list-cache.json instead of every shot
    assert (shots_dir / '.shot-list-cache.json').exists()
    before = shot_list.shot_list_rows(shots_dir, notes_dir)
    shot_list._SHOT_ROWS.clear()
    parsed = []
    real_loads = server.json.loads
    server.json.loads = lambda s, *a, **k: (parsed.append(len(s)), real_loads(s, *a, **k))[1]
    try:
        after = shot_list.shot_list_rows(shots_dir, notes_dir)
    finally:
        server.json.loads = real_loads
    assert after == before
    shot_sizes = {(shots_dir / n).stat().st_size for n in ('shot-000258.json', 'shot-000259.json')}
    assert parsed and not shot_sizes & set(parsed)  # the cache file and notes were read; no shot file parsed again

print('Shot list test passed.')
