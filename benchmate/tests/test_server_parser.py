import testmode  # noqa: F401  (first: no connection off this computer)
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from shot_log import SHOT_HEADER_BASE, PHASE_TRANSITION, SHOT_SAMPLE_V5, SHOT_SAMPLE_V6, SHOT_SAMPLE_V7
from shot_log import parse_slog, SHOT_LOG_MAGIC

def cbuf(text, n):
    raw=text.encode('utf-8')[:n-1]+b'\x00'
    return raw.ljust(n,b'\x00')

def build_header(version, sample_size, interval=250, mask=8191):
    header=bytearray(512)
    SHOT_HEADER_BASE.pack_into(header,0,SHOT_LOG_MAGIC,version,sample_size,512,interval,0,mask,2,500,1786596120,cbuf('pid',32),cbuf('Profile X',48),123)
    off=SHOT_HEADER_BASE.size
    PHASE_TRANSITION.pack_into(header,off,0,0,0,cbuf('Brew',25))
    phase_count_offset=SHOT_HEADER_BASE.size+12*PHASE_TRANSITION.size
    header[phase_count_offset]=1
    header[phase_count_offset+1]=1
    struct.pack_into('<H',header,phase_count_offset+2,0)
    return header

# v5: leading field is a sample tick (index), converted to ms via sampleInterval.
header=build_header(5,26)
s1=SHOT_SAMPLE_V5.pack(0,940,935,72,30,210,210,205,180,10,12,90,15)
s2=SHOT_SAMPLE_V5.pack(1,940,934,72,29,210,210,204,181,15,17,88,15)
obj=parse_slog(bytes(header)+s1+s2,123)
assert obj['shot']['profile_name']=='Profile X'
assert obj['shot']['sample_count_parsed']==2
assert obj['samples'][1]['phase_name']=='Brew'
assert obj['samples'][0]['system_info']['bluetooth_scale_connected'] is True
assert obj['samples'][1]['time_ms']==250
assert obj['samples'][1]['water_pumped_ml'] is None
print('Server v5 parser test passed.')

# v6: leading field is elapsed ms directly (u32), no water-pumped field.
header=build_header(6,28)
s1=SHOT_SAMPLE_V6.pack(0,940,935,72,30,210,210,205,180,10,12,90,15)
s2=SHOT_SAMPLE_V6.pack(260,940,934,72,29,210,210,204,181,15,17,88,15)
obj=parse_slog(bytes(header)+s1+s2,124)
assert obj['shot']['sample_count_parsed']==2
assert obj['samples'][1]['time_ms']==260
assert obj['samples'][1]['water_pumped_ml'] is None
print('Server v6 parser test passed.')

# v7: elapsed ms directly (u32) plus cumulative water-pumped (0.1 ml resolution).
header=build_header(7,30)
s1=SHOT_SAMPLE_V7.pack(0,940,935,72,30,210,210,205,180,10,12,90,15,0)
s2=SHOT_SAMPLE_V7.pack(260,940,934,72,29,210,210,204,181,15,17,88,15,342)
obj=parse_slog(bytes(header)+s1+s2,125)
assert obj['shot']['sample_count_parsed']==2
assert obj['samples'][1]['time_ms']==260
assert obj['samples'][1]['water_pumped_ml']==34.2
print('Server v7 parser test passed.')

# v7 has no source-neutral scale bit: active_scale_connected mirrors the Bluetooth bit (0x0004).
assert obj['samples'][1]['system_info']['active_scale_connected'] is True
s3=SHOT_SAMPLE_V7.pack(520,940,934,72,29,210,210,204,181,15,17,88,0x0100|0x0008,350)
obj=parse_slog(bytes(header)+s1+s3,125)
assert obj['samples'][1]['system_info']['active_scale_connected'] is False

# v8 (firmware 1.9.0): v7 record layout, plus process/scale bits. A hardware scale sets
# 0x0100 without the Bluetooth bit and must count as a connected scale.
header=build_header(8,30,mask=0x3FFF)
header[SHOT_HEADER_BASE.size+12*PHASE_TRANSITION.size+1]=9  # final exit: ratio target
s1=SHOT_SAMPLE_V7.pack(0,940,935,72,30,210,210,205,180,10,12,90,0x0100|0x0020|0x0040|0x0080|0x0008,0)
s2=SHOT_SAMPLE_V7.pack(255,940,934,72,29,210,210,204,181,15,17,88,0x0004,120)
obj=parse_slog(bytes(header)+s1+s2,126)
assert obj['format']['version']==8
assert obj['samples'][1]['time_ms']==255
assert obj['samples'][1]['water_pumped_ml']==12.0
si0,si1=obj['samples'][0]['system_info'],obj['samples'][1]['system_info']
assert si0['active_scale_connected'] is True and si0['bluetooth_scale_connected'] is False
assert si0['process_is_brew'] and si0['target_is_volumetric'] and si0['phase_has_volumetric']
assert si1['bluetooth_scale_connected'] is True and si1['active_scale_connected'] is False
assert obj['shot']['final_exit_reason_name']=='target_ratio'
print('Server v8 parser test passed.')

# Legacy hardware-scale v6: 26-byte records with a u16 tick (v5 layout), sample size 26,
# fields mask 0x1FFF, and it does record the active-scale bit.
header=build_header(6,26,interval=250,mask=0x1FFF)
s1=SHOT_SAMPLE_V5.pack(0,940,935,72,30,210,210,205,180,10,12,90,0x0100)
s2=SHOT_SAMPLE_V5.pack(2,940,934,72,29,210,210,204,181,15,17,88,0x0004)
obj=parse_slog(bytes(header)+s1+s2,127)
assert obj['format']['legacy_scale_v6'] is True
assert obj['samples'][1]['time_ms']==500
assert obj['samples'][0]['system_info']['active_scale_connected'] is True
assert obj['samples'][1]['system_info']['active_scale_connected'] is False
print('Server legacy hardware-scale v6 parser test passed.')

# Unsupported version still raises a clear error rather than silently misreading bytes.
header=build_header(9,32)
try:
    parse_slog(bytes(header),128)
    raise SystemExit('expected RuntimeError for unsupported slog version')
except RuntimeError as e:
    assert 'unsupported slog version 9' in str(e)
print('Server unsupported-version test passed.')

# Before v8 the process/target bits were not recorded: None, not False.
header=build_header(7,30)
s1=SHOT_SAMPLE_V7.pack(0,940,935,72,30,210,210,205,180,10,12,90,0x0020|0x000D,0)
obj=parse_slog(bytes(header)+s1,129)
si=obj['samples'][0]['system_info']
assert si['process_is_brew'] is None and si['target_is_volumetric'] is None and si['phase_has_volumetric'] is None
assert si['extended_recording'] is False and si['bluetooth_scale_connected'] is True

# Water pumped stays cumulative: the firmware's pump counter restarts at the end of the brew while
# extended recording goes on (shot #259: 80.3 -> 0.2 ml). The raw .slog keeps the original values.
header=build_header(7,30)
rows=[(0,0),(250,400),(500,803),(750,2),(1000,5)]
struct.pack_into('<I',header,16,len(rows))  # sample count
data=bytes(header)+b''.join(SHOT_SAMPLE_V7.pack(t,940,935,72,30,210,210,205,180,10,12,90,0x0010 if wp<100 and t>500 else 0,wp) for t,wp in rows)
obj=parse_slog(data,130)
assert [s['water_pumped_ml'] for s in obj['samples']]==[0.0,40.0,80.3,80.5,80.8], [s['water_pumped_ml'] for s in obj['samples']]
assert obj['shot']['water_pumped_resets']==[3]
assert obj['format']['parser_revision']>=2
print('Server pre-v8 bits and cumulative water test passed.')
