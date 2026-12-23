import testmode  # noqa: F401  (first: no connection off this computer)
import json
import struct
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import shot_log
import netio
import history_sync
import server


def cbuf(text, n):
    raw = text.encode('utf-8')[: n - 1] + b'\x00'
    return raw.ljust(n, b'\x00')


def make_slog(shot_id=1):
    header = bytearray(512)
    shot_log.SHOT_HEADER_BASE.pack_into(
        header, 0,
        shot_log.SHOT_LOG_MAGIC, 5, 26, 512, 250, 0, 8191, 2, 500,
        1786596120, cbuf('pid-1', 32), cbuf('Archive Profile', 48), 123,
    )
    off = shot_log.SHOT_HEADER_BASE.size
    shot_log.PHASE_TRANSITION.pack_into(header, off, 0, 0, 0, cbuf('Brew', 25))
    phase_count_offset = shot_log.SHOT_HEADER_BASE.size + 12 * shot_log.PHASE_TRANSITION.size
    header[phase_count_offset] = 1
    header[phase_count_offset + 1] = 1
    struct.pack_into('<H', header, phase_count_offset + 2, 0)
    s1 = shot_log.SHOT_SAMPLE_V5.pack(0, 940, 935, 72, 30, 210, 210, 205, 180, 10, 12, 90, 15)
    s2 = shot_log.SHOT_SAMPLE_V5.pack(1, 940, 934, 72, 29, 210, 210, 204, 181, 15, 17, 88, 15)
    return bytes(header) + s1 + s2


def make_index():
    header = shot_log.INDEX_HEADER.pack(
        shot_log.SHOT_INDEX_MAGIC,
        shot_log.SHOT_INDEX_VERSION,
        shot_log.SHOT_INDEX_ENTRY_SIZE,
        1,
        2,
        b'\x00' * 16,
    )
    flags = shot_log.SHOT_FLAG_COMPLETED | shot_log.SHOT_FLAG_HAS_NOTES
    entry = shot_log.INDEX_ENTRY.pack(
        1, 1786596120, 500, 123, 4, flags,
        cbuf('pid-1', 32), cbuf('Archive Profile', 48),
        940, 72, 210, b'\x00' * 26,
    )
    return header + entry


slog = make_slog()
idx = make_index()
notes = json.dumps({'id': '000001', 'rating': 4, 'doseIn': 18.5}).encode()
original_http_get = netio.http_get


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    if url.endswith('/api/history/index.bin'):
        return idx
    if url.endswith('/api/history/000001.slog'):
        return slog
    if url.endswith('/api/history/000001.json'):
        return notes
    if allow_404:
        return None
    raise RuntimeError(f'unexpected URL {url}')


netio.http_get = fake_http_get
try:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        progress_events = []
        first = history_sync.archive_shot_logs('127.0.0.1', root, delay_ms=0, progress_cb=progress_events.append)
        assert first['created'] == 1
        assert first['skipped'] == 0
        assert any(e.get('phase') == 'downloading' and e.get('processed') == 1 for e in progress_events)
        assert progress_events[-1]['phase'] == 'finalizing'
        assert (root / 'shots' / '000001.slog').read_bytes() == slog
        assert (root / 'notes' / '000001.json').read_bytes() == notes
        manifest = json.loads((root / 'manifest.json').read_text())
        assert manifest['entries'][0]['archived'] is True
        assert manifest['entries'][0]['sha256']
        assert manifest['entries'][0]['size_bytes'] == len(slog)

        second = history_sync.archive_shot_logs('127.0.0.1', root, delay_ms=0)
        assert second['created'] == 0
        assert second['skipped'] == 1
        assert (root / 'shots' / '000001.slog').read_bytes() == slog

        rows = server.list_archived_shots(root)
        assert len(rows) == 1 and rows[0]['id'] == 1
        loaded = server.load_archived_shot(root, 1)
        assert loaded['shot']['profile_name'] == 'Archive Profile'
        assert loaded['notes']['doseIn'] == 18.5
        assert loaded['source']['original_bytes_preserved'] is True

        job_root = root / 'job-archive'
        fake_server = SimpleNamespace(
            archive_dir=job_root,
            archive_job_lock=threading.Lock(),
            archive_job={'state': 'idle'},
        )
        started, _snapshot = history_sync.start_archive_job(fake_server, '127.0.0.1', delay_ms=0)
        assert started is True
        deadline = time.time() + 2
        while time.time() < deadline and history_sync._archive_job_snapshot(fake_server).get('state') not in ('done', 'failed'):
            time.sleep(0.01)
        job = history_sync._archive_job_snapshot(fake_server)
        assert job['state'] == 'done', job
        assert job['percent'] == 100.0
        assert job['processed'] == 1 and job['total'] == 1
finally:
    netio.http_get = original_http_get

print('Raw shot archive test passed.')
