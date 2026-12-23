"""parse_slog against a golden record of its output (v5-v8, an incomplete header, counter-reset water totals, a real shot), and
parse_index on a built index: the contract the parser's rewrite had to keep."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot_log  # noqa: E402
from slog_cases import CASES, cbuf  # noqa: E402

golden = json.loads((Path(__file__).resolve().parent / 'fixtures' / 'slog-golden.json').read_text(encoding='utf-8'))
assert set(golden) == set(CASES), set(golden) ^ set(CASES)
for name, build in CASES.items():
    got = json.loads(json.dumps(shot_log.parse_slog(*build()), sort_keys=True))
    assert got == golden[name], name

# a damaged file is an error with a clear message, never a silent misread
for bad, needle in ((b'short', 'too short'), (b'\x00' * 600, 'magic')):
    try:
        shot_log.parse_slog(bad, 1)
        raise AssertionError('expected RuntimeError')
    except RuntimeError as e:
        assert needle in str(e), e

# the history index: header, two entries (one deleted)
head = struct.pack('<IHHII16s', shot_log.SHOT_INDEX_MAGIC, 1, 128, 2, 9, b'')
entry = lambda sid, flags, name: struct.pack('<IIIHBB32s48sHHH26s', sid, 1786596120 + sid, 31500, 427, 4, flags, cbuf('pid' + str(sid), 32), cbuf(name, 48), 935, 91, 250, b'')
meta, entries = shot_log.parse_index(head + entry(7, 0x01, 'Profile A') + entry(8, 0x01 | 0x02, 'Profile B'))
assert meta['entry_count'] == 2 and meta['next_id'] == 9 and [e.id for e in entries] == [7, 8]
assert entries[0].final_weight_g == 42.7 and entries[0].avg_temp_c == 93.5 and entries[0].max_pressure_bar == 9.1 and entries[0].avg_flow_ml_s == 2.5
assert entries[0].deleted is False and entries[1].deleted is True and entries[1].profile_name == 'Profile B'
assert entries[0].as_json()['completed'] is True and entries[0].as_json()['duration_s'] == 31.5
try:
    shot_log.parse_index(b'\x00' * 40)
    raise AssertionError('expected RuntimeError')
except RuntimeError as e:
    assert 'Unsupported' in str(e), e
print('Slog golden test passed.')
