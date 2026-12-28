"""Full backup (backup.py, Settings -> BenchMate -> Download full backup): every file under data/ as data/... in one ZIP (caches too,
no *.tmp), sent as a download with its name and length, the temp file removed, the summary; offline."""
import testmode  # noqa: F401  (first: no connection off this computer)
import io
import json
import os
import sys
import tempfile
import threading
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import backup  # noqa: E402
import history_sync
import server  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp) / 'data'
    (data / 'beans').mkdir(parents=True)
    (data / 'shots').mkdir()
    (data / 'beans' / 'kenya-abc123.json').write_text('{"name": "Kenya"}', encoding='utf-8')
    (data / 'settings.json').write_text('{"gaggimate_host": "127.0.0.1:9"}', encoding='utf-8')
    (data / 'shots' / 'shot-000001.json').write_bytes(os.urandom(300 * 1024))
    (data / 'shots' / '.shot-list-cache.json').write_text('{}', encoding='utf-8')
    (data / 'beans' / 'x.json.tmp').write_text('half', encoding='utf-8')
    (data / 'gdrive.json').write_text('{"refresh_token": "secret"}', encoding='utf-8')   # never in a ZIP
    want = ['data/beans/kenya-abc123.json', 'data/settings.json', 'data/shots/.shot-list-cache.json', 'data/shots/shot-000001.json']

    # --- the ZIP: everything under data/ as data/..., caches included, half-written temp files left out
    buf = io.BytesIO()
    assert backup.make_zip(data, buf) == {'files': 4, 'skipped': []}
    assert sorted(zipfile.ZipFile(buf).namelist()) == want
    s = backup.summary(data)
    assert s['files'] == 4 and s['bytes'] == sum((data / n[5:]).stat().st_size for n in want), s
    assert backup.backup_name().startswith(backup.NAME_PREFIX) and backup.backup_name().endswith('.zip')

    # --- the fingerprint: what the daily Drive backup compares; its own state file does not count
    mark = backup.fingerprint(data)
    assert backup.fingerprint(data) == mark
    (data / 'gdrive.json').write_text('{"refresh_token": "secret", "last_ok": 1}', encoding='utf-8')
    assert backup.fingerprint(data) == mark
    (data / 'settings.json').write_text('{"gaggimate_host": "127.0.0.1:10"}', encoding='utf-8')
    assert backup.fingerprint(data) != mark
    (data / 'settings.json').write_text('{"gaggimate_host": "127.0.0.1:9"}', encoding='utf-8')
    s = backup.summary(data)

    # --- the routes: the summary, and the download
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
    httpd.data_dir = data
    httpd.default_gaggimate = '127.0.0.1:9'
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/backup/status', timeout=10) as r:
        assert json.loads(r.read()) == s
    before = set(Path(tempfile.gettempdir()).glob(f'{backup.NAME_PREFIX}*.zip'))
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/backup/download', timeout=30) as r:
        body = r.read()
        assert r.status == 200 and r.headers['Content-Type'] == 'application/zip', r.headers
        assert int(r.headers['Content-Length']) == len(body) and r.headers['X-Backup-Files'] == '4', r.headers
        disp = r.headers['Content-Disposition']
        assert disp.startswith(f'attachment; filename="{backup.NAME_PREFIX}') and disp.endswith('.zip"'), disp
    z = zipfile.ZipFile(io.BytesIO(body))
    assert sorted(z.namelist()) == want and z.read('data/beans/kenya-abc123.json') == b'{"name": "Kenya"}'
    # the server removes the temporary ZIP after it has sent the last byte, which can be a moment after the client has read it (seen on a slow Linux runner): wait for it, briefly
    import time
    for _ in range(50):
        if set(Path(tempfile.gettempdir()).glob(f'{backup.NAME_PREFIX}*.zip')) == before:
            break
        time.sleep(0.1)
    assert set(Path(tempfile.gettempdir()).glob(f'{backup.NAME_PREFIX}*.zip')) == before, 'the temp ZIP is removed'

    # --- the shot sync's lock is held while packing: the download waits for a running sync
    history_sync._SYNC_LOCK.acquire()
    got = {}
    t = threading.Thread(target=lambda: got.update(body=urllib.request.urlopen(f'http://127.0.0.1:{port}/api/backup/download', timeout=30).read()))
    t.start()
    t.join(0.5)
    assert t.is_alive() and not got, 'packing waits for the sync'
    history_sync._SYNC_LOCK.release()
    t.join(10)
    assert sorted(zipfile.ZipFile(io.BytesIO(got['body'])).namelist()) == want
    httpd.shutdown()

print('backup ok')
