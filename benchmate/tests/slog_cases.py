"""Synthetic .slog buffers (v5-v8, an incomplete header, counter-reset water totals) and the real fixture: the inputs of the parser
tests. CASES maps a name to a callable returning the (bytes, shot_id) that parse_slog takes. Helper, not a test."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from shot_log import SHOT_HEADER_BASE, PHASE_TRANSITION, SHOT_SAMPLE_V5, SHOT_SAMPLE_V6, SHOT_SAMPLE_V7, SHOT_LOG_MAGIC  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / '000257.slog'


def cbuf(text, n):
    raw = text.encode('utf-8')[:n - 1] + b'\x00'
    return raw.ljust(n, b'\x00')


def build_header(version, sample_size, interval=250, mask=8191, count=2):
    header = bytearray(512)
    SHOT_HEADER_BASE.pack_into(header, 0, SHOT_LOG_MAGIC, version, sample_size, 512, interval, 0, mask, count, 500, 1786596120, cbuf('pid', 32), cbuf('Profile X', 48), 123)
    PHASE_TRANSITION.pack_into(header, SHOT_HEADER_BASE.size, 0, 0, 0, cbuf('Brew', 25))
    phase_count_offset = SHOT_HEADER_BASE.size + 12 * PHASE_TRANSITION.size
    header[phase_count_offset] = 1
    header[phase_count_offset + 1] = 1
    struct.pack_into('<H', header, phase_count_offset + 2, 0)
    return header


def v5():
    h = build_header(5, 26)
    return bytes(h) + SHOT_SAMPLE_V5.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 15) + SHOT_SAMPLE_V5.pack(1, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 15), 123


def v6():
    h = build_header(6, 28)
    return bytes(h) + SHOT_SAMPLE_V6.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 15) + SHOT_SAMPLE_V6.pack(260, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 15), 124


def v7():
    h = build_header(7, 30)
    return bytes(h) + SHOT_SAMPLE_V7.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 15, 0) + SHOT_SAMPLE_V7.pack(260, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 15, 342), 125


def v7_no_scale():
    h = build_header(7, 30)
    return bytes(h) + SHOT_SAMPLE_V7.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 15, 0) + SHOT_SAMPLE_V7.pack(520, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 0x0100 | 0x0008, 350), 125


def v7_process_bits():
    h = build_header(7, 30)
    return bytes(h) + SHOT_SAMPLE_V7.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 0x0020 | 0x000D, 0), 129


def v8():
    h = build_header(8, 30, mask=0x3FFF)
    h[SHOT_HEADER_BASE.size + 12 * PHASE_TRANSITION.size + 1] = 9
    s1 = SHOT_SAMPLE_V7.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 0x0100 | 0x0020 | 0x0040 | 0x0080 | 0x0008, 0)
    s2 = SHOT_SAMPLE_V7.pack(255, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 0x0004, 120)
    return bytes(h) + s1 + s2, 126


def legacy_scale_v6():
    h = build_header(6, 26, interval=250, mask=0x1FFF)
    return bytes(h) + SHOT_SAMPLE_V5.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 0x0100) + SHOT_SAMPLE_V5.pack(2, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 0x0004), 127


def incomplete_header():
    h = build_header(7, 30, count=0)
    return bytes(h) + SHOT_SAMPLE_V7.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 15, 0) + b'\x01\x02\x03', 131   # count 0 and trailing bytes


def counter_reset():
    h = build_header(7, 30, count=5)
    rows = [(0, 0), (250, 400), (500, 803), (750, 2), (1000, 5)]
    return bytes(h) + b''.join(SHOT_SAMPLE_V7.pack(t, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 0x0010 if wp < 100 and t > 500 else 0, wp) for t, wp in rows), 130


def real_shot():
    return FIXTURE.read_bytes(), 257


CASES = {'v5': v5, 'v6': v6, 'v7': v7, 'v7_no_scale': v7_no_scale, 'v7_process_bits': v7_process_bits, 'v8': v8,
         'legacy_scale_v6': legacy_scale_v6, 'incomplete_header': incomplete_header, 'counter_reset': counter_reset, 'real_shot': real_shot}
