"""The machine's binary shot log (.slog) and its history index (index.bin): the byte layouts and the readers that turn them into
plain dicts. The layouts are the file formats as the machine writes them; the readers are this app's own."""
from __future__ import annotations

import struct
from dataclasses import dataclass

from common import cstr, iso

# ---- the .slog file: a 512-byte header, then fixed-size samples ---------------------------------------------------------------
SHOT_LOG_MAGIC = 0x544F4853            # 'SHOT'
SHOT_LOG_MIN_VERSION = 5
SHOT_LOG_MAX_VERSION = 8
SHOT_LOG_HEADER_SIZE = 512
PHASE_SLOTS = 12                        # the header has room for this many phase transitions
SHOT_HEADER_BASE = struct.Struct('<IBBHHHIIII32s48sH')
PHASE_TRANSITION = struct.Struct('<HBB25s')
# one sample record per version. v5 starts with a u16 tick (a count of sample intervals); from v6 the first field is the elapsed
# time in ms (u32); v7 adds the cumulative water pumped (0.1 ml); v8 keeps the v7 record and uses more bits of the system-info word.
# A hardware-scale variant of v6 wrote the 26-byte v5 record (header sample size 26, fields mask 0x1FFF).
SHOT_SAMPLE_V5 = struct.Struct('<HHHHHhhhhHHHH')
SHOT_SAMPLE_V6 = struct.Struct('<IHHHHhhhhHHHH')
SHOT_SAMPLE_V7 = struct.Struct('<IHHHHhhhhHHHHH')
SHOT_SAMPLE_STRUCTS = {5: SHOT_SAMPLE_V5, 6: SHOT_SAMPLE_V6, 7: SHOT_SAMPLE_V7, 8: SHOT_SAMPLE_V7}
LEGACY_SCALE_V6_MASK = 0x1FFF

# bits of a sample's system-info word
S_VOL_START = 0x0001
S_VOL_CURRENT = 0x0002
S_SCALE = 0x0004            # a Bluetooth scale is connected
S_VOL_AVAILABLE = 0x0008
S_EXTENDED = 0x0010
S_PROCESS_IS_BREW = 0x0020   # v8 and later
S_TARGET_IS_VOLUMETRIC = 0x0040
S_PHASE_HAS_VOLUMETRIC = 0x0080
S_ACTIVE_SCALE = 0x0100      # v8 (and the hardware-scale v6): a scale of either kind is healthy

EXIT_NAMES = {0: 'none', 1: 'target_volumetric', 2: 'target_pressure', 3: 'target_flow', 4: 'target_pumped', 5: 'duration',
              6: 'safety', 7: 'aborted', 8: 'hold_released', 9: 'target_ratio'}

# ---- the history index: a 32-byte header, then fixed-size entries ---------------------------------------------------------------
SHOT_INDEX_MAGIC = 0x58444953          # 'SIDX'
SHOT_INDEX_VERSION = 1
SHOT_INDEX_HEADER_SIZE = 32
SHOT_INDEX_ENTRY_SIZE = 128
SHOT_FLAG_COMPLETED = 0x01
SHOT_FLAG_DELETED = 0x02
SHOT_FLAG_HAS_NOTES = 0x04
INDEX_HEADER = struct.Struct('<IHHII16s')
INDEX_ENTRY = struct.Struct('<IIIHBB32s48sHHH26s')

# Bump when parse_slog's output changes: the next sync then re-parses every data/shots file from the raw archive once.
PARSER_REVISION = 2


@dataclass
class Entry:
    """One shot of the history index."""
    id: int
    timestamp: int
    duration_ms: int
    final_weight_g: float
    rating: int
    flags: int
    profile_id: str
    profile_name: str
    avg_temp_c: float | None = None
    max_pressure_bar: float | None = None
    avg_flow_ml_s: float | None = None

    @property
    def deleted(self):
        return bool(self.flags & SHOT_FLAG_DELETED)

    def as_json(self):
        return {
            'id': self.id,
            'timestamp': self.timestamp,
            'timestamp_iso_utc': iso(self.timestamp),
            'duration_ms': self.duration_ms,
            'duration_s': round(self.duration_ms / 1000, 3),
            'final_weight_g': round(self.final_weight_g, 1),
            'rating': self.rating,
            'flags': self.flags,
            'completed': bool(self.flags & SHOT_FLAG_COMPLETED),
            'deleted': self.deleted,
            'has_notes': bool(self.flags & SHOT_FLAG_HAS_NOTES),
            'profile_id': self.profile_id,
            'profile_name': self.profile_name,
            'avg_temp_c': self.avg_temp_c,
            'max_pressure_bar': self.max_pressure_bar,
            'avg_flow_ml_s': self.avg_flow_ml_s,
        }


def _scaled(value, divisor, digits):
    """A fixed-point field as a number; 0 means 'not recorded' in the index summary fields."""
    return round(value / divisor, digits) if value else None


def parse_index(data):
    """The history index -> (header facts, [Entry]); RuntimeError when it is not an index this reader knows."""
    if len(data) < SHOT_INDEX_HEADER_SIZE:
        raise RuntimeError('index.bin too short')
    magic, version, entry_size, count, next_id, _pad = INDEX_HEADER.unpack_from(data, 0)
    if (magic, version, entry_size) != (SHOT_INDEX_MAGIC, SHOT_INDEX_VERSION, SHOT_INDEX_ENTRY_SIZE):
        raise RuntimeError(f'Unsupported shot index: magic={magic:x}, version={version}, entry={entry_size}')
    entries = []
    for n in range(count):
        start = SHOT_INDEX_HEADER_SIZE + n * entry_size
        sid, stamp, duration, weight, rating, flags, pid, pname, avg_t, max_p, avg_f, _res = INDEX_ENTRY.unpack(data[start:start + entry_size])
        entries.append(Entry(sid, stamp, duration, weight / 10, rating, flags, cstr(pid), cstr(pname),
                             _scaled(avg_t, 10, 1), _scaled(max_p, 10, 1), _scaled(avg_f, 100, 2)))
    return {'magic': 'SIDX', 'version': version, 'entry_size': entry_size, 'entry_count': count, 'next_id': next_id}, entries


def sysinfo(word, has_active_scale_bit=False, has_process_bits=False):
    """Decode a sample's system-info word. `active_scale_connected` (a scale of either kind is healthy) exists from v8 and in the
    hardware-scale v6; in older files it falls back to the Bluetooth bit, so a missing bit is not read as a lost scale. The
    process/target bits exist from v8 only; before that they are None (not recorded), not False."""
    def bit(mask, present=True):
        return bool(word & mask) if present else None
    return {
        'raw': word,
        'shot_started_volumetric': bit(S_VOL_START),
        'currently_volumetric': bit(S_VOL_CURRENT),
        'bluetooth_scale_connected': bit(S_SCALE),
        'volumetric_available': bit(S_VOL_AVAILABLE),
        'extended_recording': bit(S_EXTENDED),
        'process_is_brew': bit(S_PROCESS_IS_BREW, has_process_bits),
        'target_is_volumetric': bit(S_TARGET_IS_VOLUMETRIC, has_process_bits),
        'phase_has_volumetric': bit(S_PHASE_HAS_VOLUMETRIC, has_process_bits),
        'active_scale_connected': bit(S_ACTIVE_SCALE if has_active_scale_bit else S_SCALE),
    }


def _cumulative_water(samples):
    """Keep `water_pumped_ml` cumulative. The machine's pump counter starts again from 0 when the brew ends while the recording goes
    on (the scale settling), so the series dropped back to about 0 for the last seconds. From such a drop on the value before it is
    added. Returns the sample indexes where the counter restarted (the archived .slog keeps the raw values)."""
    carried, previous, restarts = 0.0, None, []
    for sample in samples:
        raw = sample.get('water_pumped_ml')
        if raw is None:
            continue
        if previous is not None and raw < previous - 0.5:
            carried += previous
            restarts.append(sample['sample_index'])
        previous = raw
        sample['water_pumped_ml'] = round(raw + carried, 1)
    return restarts


@dataclass
class _Layout:
    """What a file's version means for reading its samples."""
    record: struct.Struct
    elapsed_ms: bool         # the first field is milliseconds (else a tick count)
    active_scale_bit: bool
    process_bits: bool
    legacy_scale_v6: bool = False


def _layout(version, record_size, fields_mask):
    legacy = version == 6 and record_size == SHOT_SAMPLE_V5.size and fields_mask == LEGACY_SCALE_V6_MASK
    record = SHOT_SAMPLE_V5 if legacy else SHOT_SAMPLE_STRUCTS.get(version)
    if record is None:
        raise RuntimeError(f'unsupported slog version {version}; supports v{SHOT_LOG_MIN_VERSION}-v{SHOT_LOG_MAX_VERSION}')
    return _Layout(record, elapsed_ms=version >= 6 and not legacy, active_scale_bit=version >= 8 or legacy, process_bits=version >= 8, legacy_scale_v6=legacy)


def _phase_table(data, interval_ms):
    """The header's phase transitions (oldest sample first), the final exit reason and the brew delay."""
    tail = SHOT_HEADER_BASE.size + PHASE_SLOTS * PHASE_TRANSITION.size
    used, exit_reason = data[tail], data[tail + 1]
    (delay_ms,) = struct.unpack_from('<H', data, tail + 2)
    phases = []
    for slot in range(min(used, PHASE_SLOTS)):
        at, number, reason, name = PHASE_TRANSITION.unpack_from(data, SHOT_HEADER_BASE.size + slot * PHASE_TRANSITION.size)
        phases.append({'sample_index': at, 'phase_number': number, 'phase_name': cstr(name), 'transition_reason': reason,
                       'transition_reason_name': EXIT_NAMES.get(reason, f'unknown_{reason}'),
                       'time_ms': at * interval_ms, 'time_s': round(at * interval_ms / 1000, 3)})
    phases.sort(key=lambda p: p['sample_index'])
    return phases, exit_reason, delay_ms


def _sample(index, fields, layout, interval_ms, phase):
    tick, tt, ct, tp, cp, pump_flow, target_flow, puck_flow, scale_flow, scale_w, est_w, resistance, info = fields[:13]
    water = fields[13] if len(fields) > 13 else None
    ms = tick if layout.elapsed_ms else tick * interval_ms
    return {
        'sample_index': index, 'tick': tick, 'time_ms': ms, 'time_s': round(ms / 1000, 3),
        'target_temperature_c': round(tt / 10, 1), 'temperature_c': round(ct / 10, 1),
        'target_pressure_bar': round(tp / 10, 1), 'pressure_bar': round(cp / 10, 1),
        'pump_flow_ml_s': round(pump_flow / 100, 2), 'target_flow_ml_s': round(target_flow / 100, 2),
        'puck_flow_ml_s': round(puck_flow / 100, 2), 'scale_flow_ml_s': round(scale_flow / 100, 2),
        'scale_weight_g': round(scale_w / 10, 1), 'estimated_weight_g': round(est_w / 10, 1),
        'puck_resistance': round(resistance / 100, 2),
        'phase_number': phase[0], 'phase_name': phase[1],
        'system_info': sysinfo(info, layout.active_scale_bit, layout.process_bits),
        'water_pumped_ml': round(water / 10, 1) if water is not None else None,
    }


def parse_slog(data, shot_id):
    """One .slog file -> {format, shot, phase_transitions, samples}; RuntimeError for a file that is not a readable shot log."""
    if len(data) < SHOT_HEADER_BASE.size:
        raise RuntimeError('slog too short')
    (magic, version, record_size, header_size, interval_ms, _r, fields_mask, count, duration_ms, started,
     profile_id, profile_name, final_weight) = SHOT_HEADER_BASE.unpack_from(data, 0)
    if magic != SHOT_LOG_MAGIC:
        raise RuntimeError('invalid SHOT magic')
    layout = _layout(version, record_size, fields_mask)
    record_size = record_size or layout.record.size
    if header_size != SHOT_LOG_HEADER_SIZE or record_size != layout.record.size:
        raise RuntimeError(f'unexpected v{version} layout header={header_size} sample={record_size}')
    phases, exit_reason, brew_delay = _phase_table(data, interval_ms)
    body = len(data) - header_size
    physical, trailing = max(0, body // record_size), max(0, body % record_size)
    parsed = min(count, physical) if count else physical
    samples, next_phase, phase = [], 0, (None, None)
    for index in range(parsed):
        while next_phase < len(phases) and phases[next_phase]['sample_index'] <= index:
            phase = (phases[next_phase]['phase_number'], phases[next_phase]['phase_name'])
            next_phase += 1
        fields = layout.record.unpack_from(data, header_size + index * record_size)
        samples.append(_sample(index, fields, layout, interval_ms, phase))
    restarts = _cumulative_water(samples)
    return {
        'format': {'magic': 'SHOT', 'version': version, 'header_size': header_size, 'sample_size': record_size, 'sample_interval_ms': interval_ms,
                   'fields_mask': fields_mask, 'legacy_scale_v6': layout.legacy_scale_v6, 'parser_revision': PARSER_REVISION},
        'shot': {'water_pumped_resets': restarts, 'id': shot_id, 'timestamp': started, 'timestamp_iso_utc': iso(started),
                 'profile_id': cstr(profile_id), 'profile_name': cstr(profile_name), 'duration_ms': duration_ms,
                 'duration_s': round(duration_ms / 1000, 3), 'final_weight_g': round(final_weight / 10, 1),
                 'sample_count_header': count, 'sample_count_parsed': parsed, 'incomplete_header': count == 0,
                 'physical_sample_count': physical, 'trailing_bytes': trailing, 'final_exit_reason': exit_reason,
                 'final_exit_reason_name': EXIT_NAMES.get(exit_reason, f'unknown_{exit_reason}'), 'brew_delay_ms': brew_delay},
        'phase_transitions': phases,
        'samples': samples,
    }
