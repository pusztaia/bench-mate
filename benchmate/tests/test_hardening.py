"""1.5.36: a body `host` never picks the machine, a gzip bomb is refused, the build leaves data_real out, X-Frame-Options is sent, a huge websocket frame is refused."""
import testmode  # noqa: F401
import concurrent.futures
import gzip
import json
import threading
import urllib.request
import zlib
import socket
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'backend'))
import machine_ws
import page_fetch
import server


class S: default_gaggimate = '192.168.1.5'
class H:
    server = S()
try:
    server.Handler._host(H(), {'host': 'evil.example:80'})
    raise SystemExit('a foreign host was accepted')
except ValueError:
    pass
assert server.Handler._host(H(), {'host': '192.168.1.5'}) == '192.168.1.5'
assert server.Handler._host(H(), {}) == '192.168.1.5'

# a gzip / deflate bomb: 3 MB limit -> 12 MB of output allowed, 40 MB refused; a normal page passes
LIMIT = 1 << 20
bomb = gzip.compress(b'\0' * (LIMIT * 40))
try:
    page_fetch._inflate(bomb, 'gzip', LIMIT, 'too big')
    raise SystemExit('a gzip bomb was inflated')
except page_fetch.BeanImportError:
    pass
assert page_fetch._inflate(gzip.compress(b'<html>ok</html>'), 'gzip', LIMIT, 'x') == b'<html>ok</html>'
assert page_fetch._inflate(zlib.compress(b'abc'), 'deflate', LIMIT, 'x') == b'abc'
raw = zlib.compressobj(wbits=-15)
assert page_fetch._inflate(raw.compress(b'abc') + raw.flush(), 'deflate', LIMIT, 'x') == b'abc'
try:
    page_fetch._inflate(zlib.compress(b'\0' * (LIMIT * 40)), 'deflate', LIMIT, 'x')
    raise SystemExit('a deflate bomb was inflated')
except page_fetch.BeanImportError:
    pass

# a websocket frame that claims far more than MAX_FRAME is refused before it is read
a, b = socket.socketpair()
b.sendall(bytes([0x81, 127]) + (machine_ws.MAX_FRAME + 1).to_bytes(8, 'big'))
try:
    machine_ws._ws_recv_frame(a)
    raise SystemExit('a huge frame was read')
except RuntimeError:
    pass
a.close(); b.close()

# the real handler sends X-Frame-Options
httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
httpd.default_gaggimate = '127.0.0.1:9'
httpd.timeout = 5
threading.Thread(target=httpd.serve_forever, daemon=True).start()
try:
    with urllib.request.urlopen(f'http://127.0.0.1:{httpd.server_address[1]}/', timeout=5) as r:
        assert r.headers.get('X-Frame-Options') == 'DENY'
except Exception as exc:
    raise SystemExit(f'handler check failed: {exc!r}')
finally:
    httpd.shutdown()

assert 'data_real' in (root / '.dockerignore').read_text()
build = root / 'scripts' / 'build-benchmate.py'   # kept on the owner's computer only (gitignored): not there on GitHub
assert not build.exists() or "'data_real'" in build.read_text(encoding='utf-8')
# 1.5.37: a Beans save from a copy older than the file is refused; an unreadable history file is kept aside, not replaced
import tempfile
import bean_import
import pid_log
import shot_notes
with tempfile.TemporaryDirectory() as d:
    beans = Path(d) / 'beans'
    bean = bean_import.save_bean(beans, {'name': 'Test', 'bags': [{'weight_g': 250, 'status': 'open'}]})
    stale = dict(bean)
    shot_notes.record_usage(beans, 7, bean['id'], 18)   # a shot uses the bag: the file is newer than `stale`
    import time; time.sleep(1.1)
    shot_notes.record_usage(beans, 8, bean['id'], 18)
    try:
        bean_import.save_bean(beans, stale)
        raise SystemExit('a stale copy was saved')
    except ValueError:
        pass
    data = Path(d) / 'data'; data.mkdir()
    (data / 'pid-history.json').write_text('{not json', encoding='utf-8')
    assert pid_log.load_history(data) == [] and (data / 'pid-history.json.bad').exists()
# 1.5.39: the full backup leaves machine backups and support dumps out; JSON is written in one step; the profile cache keeps current files
import backup
import common
import machine_backup
with tempfile.TemporaryDirectory() as d:
    data = Path(d)
    for sub, name in (('machine-backups', 'b.zip'), ('support', 'dump.json'), ('shots', 'index.json')):
        (data / sub).mkdir(); (data / sub / name).write_text('x')
    names = {p.relative_to(data).as_posix() for p in backup.backup_files(data)}
    assert names == {'shots/index.json'}, names
    target = data / 'x.json'
    common.write_json(target, {'a': 1})
    assert json.loads(target.read_text(encoding='utf-8')) == {'a': 1} and not list(data.glob('*.part'))
assert machine_backup.MAX_BACKUPS <= 10

# 1.5.49: an AI summary loses prices, bags, usage, addresses and keys at any depth; the rest stays as it was
import gemini_client
ctx = {'coffee': {'name': 'Huila', 'price': 12, 'bags': [{'usage': [1]}], 'roaster': 'R', 'origins': [{'country': 'CO', 'url': 'x'}]}, 'host': '192.168.1.5', 'shots': [{'id': 7, 'Currency': 'HUF'}]}
assert gemini_client.strip_private(ctx) == {'coffee': {'name': 'Huila', 'roaster': 'R', 'origins': [{'country': 'CO'}]}, 'shots': [{'id': 7}]}
assert gemini_client.strip_private(None) is None and gemini_client.strip_private([1, 'a']) == [1, 'a']

# 1.5.46: two writers of one file each have their own temp file; a correction row keeps its mark
with tempfile.TemporaryDirectory() as d:
    target = Path(d) / 'one.json'
    seen, lock, real_replace = [], threading.Lock(), common.os.replace

    def replace(src, dst):   # recorded; one at a time (Windows refuses two replaces of one file at once: the Pi does not)
        with lock:
            seen.append(Path(src).name)
            real_replace(src, dst)
    common.os.replace = replace
    try:
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            [j.result() for j in [ex.submit(common.write_json, target, {'n': i}) for i in range(60)]]
    finally:
        common.os.replace = real_replace
    assert len({n.rsplit('.', 3)[-2] for n in seen}) > 1 or len(seen) < 2, 'the temp name carries the writer thread: two writers never share one'
    assert 'n' in json.loads(target.read_text(encoding='utf-8')) and not list(Path(d).glob('*.part'))
bean = bean_import.sanitise_bean({'name': 'X', 'bags': [{'weight_g': 100, 'usage': [{'at': '2026-11-20T10:00:00Z', 'g': 5, 'adj': True}, {'at': '2026-11-20T11:00:00Z', 'g': 18}]}]})
assert bean['bags'][0]['usage'][0].get('adj') is True and 'adj' not in bean['bags'][0]['usage'][1]
assert machine_backup.MAX_BACKUPS <= 10
# 1.5.40: parallel note saves and mark_written never leave half a file or lose the saved note
import concurrent.futures
with tempfile.TemporaryDirectory() as d:
    notes = Path(d)
    shot_notes.save_local(notes, 5, {'rating': 3}, 'ts')
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        jobs = [ex.submit(shot_notes.save_local, notes, 5, {'rating': 3 + i % 3}, 'ts') if i % 2 else ex.submit(shot_notes.mark_written, notes, 5) for i in range(40)]
        [j.result() for j in jobs]
    local = shot_notes.load_local(notes, 5)
    assert local and local['rating'] in (3, 4, 5) and not list(notes.glob('*.part'))
print('ok')
