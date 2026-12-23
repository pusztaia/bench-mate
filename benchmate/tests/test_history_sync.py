"""One incremental shot sync: index.bin decides what is downloaded; .slog once (archive), data/shots
parsed from it; changed index rows refresh only the note; deleted shots are marked. Also: the
automatic sync after a brew, the index row after a machine write, and batch rating."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bean_import
import shot_log
import netio
import machine_notes
import history_sync
import shot_list
import server
import shot_notes as sn
from test_shot_archive import cbuf, make_slog

C, N, D = shot_log.SHOT_FLAG_COMPLETED, shot_log.SHOT_FLAG_HAS_NOTES, shot_log.SHOT_FLAG_DELETED


def make_index(rows):
    """rows: [(id, rating, flags, duration_ms, weight_g)]"""
    out = shot_log.INDEX_HEADER.pack(shot_log.SHOT_INDEX_MAGIC, shot_log.SHOT_INDEX_VERSION, shot_log.SHOT_INDEX_ENTRY_SIZE,
                                   len(rows), max(r[0] for r in rows) + 1, b'\x00' * 16)
    for sid, rating, flags, dur, weight in rows:
        out += shot_log.INDEX_ENTRY.pack(sid, 1786596120 + sid, dur, int(weight * 10), rating, flags,
                                       cbuf('pid-1', 32), cbuf('Archive Profile', 48), 940, 72, 210, b'\x00' * 26)
    return out


machine = {'index': b'', 'notes': {}, 'slog': {1: make_slog(1), 2: make_slog(2)}}
gets = []


def fake_http_get(url, timeout=15, retries=3, allow_404=False):
    path = url.split('/api/history/', 1)[1]
    gets.append(path)
    if path == 'index.bin':
        return machine['index']
    if path.endswith('.slog'):
        return machine['slog'][int(path[:6])]
    if path.endswith('.json'):
        note = machine['notes'].get(int(path.split('.')[0]))
        if note is None:
            if allow_404:
                return None
            raise RuntimeError('404')
        return json.dumps(note).encode()
    raise RuntimeError(f'unexpected URL {url}')


def shot(shots, sid):
    return json.loads((shots / f'shot-{sid:06d}.json').read_text(encoding='utf-8'))


original = netio.http_get
netio.http_get = fake_http_get
try:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        archive, shots = root / 'archive', root / 'shots'

        def sync():
            gets.clear()
            return history_sync.sync_history('127.0.0.1', archive, delay_ms=0, shots_dir=shots)

        # shot 2 is still recording (extended recording): not completed yet
        machine['index'] = make_index([(1, 3, C | N, 500, 12.3), (2, 0, 0, 400, 0)])
        machine['notes'] = {1: {'rating': 3, 'beanType': 'Old'}}
        r = sync()
        assert r['created'] == 2 and r['shots_parsed'] == 2 and r['notes_created'] == 1, r
        assert sorted(gets) == ['000001.slog', '000002.slog', '1.json', 'index.bin'], gets  # each file once
        assert shot(shots, 1)['notes'] == {'rating': 3, 'beanType': 'Old'}
        assert shot(shots, 1)['source']['archive'] == 'shots/000001.slog'
        assert (archive / 'shots' / '000001.slog').read_bytes() == machine['slog'][1]

        # nothing changed: only the index is read
        r = sync()
        assert gets == ['index.bin'] and r['skipped'] == 2 and r['shots_parsed'] == 0, (gets, r)

        # shot 1 rated on the machine (rating in the index changes); shot 2 finished recording
        machine['index'] = make_index([(1, 5, C | N, 500, 36.0), (2, 0, C, 520, 30.1)])
        machine['notes'] = {1: {'rating': 5, 'beanType': 'Gakenke', 'doseOut': '36'}}
        machine['slog'][2] = make_slog(2) + b'\x00' * 30  # the finished file
        before = (shots / 'shot-000001.json').read_text(encoding='utf-8')
        r = sync()
        assert sorted(gets) == ['000002.slog', '1.json', 'index.bin'], gets
        assert r['index_changed'] == 2 and r['notes_updated'] == 1 and r['redownloaded'] == 1 and r['created'] == 0, r
        one = shot(shots, 1)
        assert one['notes']['beanType'] == 'Gakenke' and one['index_entry']['rating'] == 5
        assert (shots / 'shot-000001.json').read_text(encoding='utf-8') != before
        assert (archive / 'shots' / '000002.slog').read_bytes() == machine['slog'][2]
        manifest = json.loads((archive / 'manifest.json').read_text(encoding='utf-8'))
        assert all(e['sha256'] for e in manifest['entries'])

        # hashes of unchanged files are reused, not computed again
        real_sha = history_sync.hashlib.sha256
        history_sync.hashlib.sha256 = lambda *_a: (_ for _ in ()).throw(AssertionError('rehashed'))
        try:
            sync()
        finally:
            history_sync.hashlib.sha256 = real_sha

        # deleted on the machine: marked, the file stays
        machine['index'] = make_index([(1, 5, C | N | D, 500, 36.0), (2, 0, C, 520, 30.1)])
        r = sync()
        assert r['deleted_marked'] == 1 and (shots / 'shot-000001.json').exists()
        rows = {row['id']: row for row in shot_list.shot_list_rows(shots, root / 'notes')}
        assert rows[1]['deleted'] is True and rows[2]['deleted'] is False

        # a data/shots file that went missing is parsed again from the archive (no download)
        (shots / 'shot-000002.json').unlink()
        r = sync()
        assert gets == ['index.bin'] and r['shots_parsed'] == 1

        # data/shots from an older parser: rebuilt once from the archive (no download), keeping the
        # newest synced note; the marker makes the next sync skip it
        assert history_sync._parser_revision(shots) == shot_log.PARSER_REVISION
        old = shot(shots, 2)
        old['format'].pop('parser_revision', None)
        old['notes'] = {'rating': 2, 'beanType': 'Kept'}
        (shots / 'shot-000002.json').write_text(json.dumps(old), encoding='utf-8')
        (shots / history_sync.PARSER_REVISION_FILE).unlink()
        r = sync()
        assert gets == ['index.bin'] and r['shots_parsed'] == 2, (gets, r)
        assert shot(shots, 2)['format']['parser_revision'] == shot_log.PARSER_REVISION
        assert shot(shots, 2)['notes'] == {'rating': 2, 'beanType': 'Kept'}
        assert shot(shots, 1)['format']['parser_revision'] == shot_log.PARSER_REVISION  # deleted ones too, still marked
        assert shot(shots, 1)['index_entry']['deleted'] is True
        assert history_sync._parser_revision(shots) == shot_log.PARSER_REVISION
        assert sync()['shots_parsed'] == 0

        # after "write to GaggiMate" the index row follows (the firmware copies rating and yield)
        machine_notes.store_shot_file_notes(shots, 2, {'rating': 4, 'doseOut': '33.5'}, written=True)
        two = shot(shots, 2)
        assert two['index_entry']['rating'] == 4 and two['index_entry']['final_weight_g'] == 33.5
        assert {row['id']: row for row in shot_list.shot_list_rows(shots, root / 'notes')}[2]['rating'] == 4

        # the archive job runs the same sync and keeps data/shots in step
        job_server = SimpleNamespace(archive_dir=archive, shots_dir=shots, archive_job_lock=threading.Lock(),
                                     archive_job={'state': 'idle'})
        ok, _ = history_sync.start_archive_job(job_server, '127.0.0.1', delay_ms=0)
        deadline = time.time() + 3
        while time.time() < deadline and history_sync._archive_job_snapshot(job_server).get('state') not in ('done', 'failed'):
            time.sleep(0.02)
        assert ok and history_sync._archive_job_snapshot(job_server)['state'] == 'done'

        # ---------------------------------------------------------------- batch rating
        notes_dir, beans_dir = root / 'notes', root / 'beans'
        bean = bean_import.save_bean(beans_dir, {'name': 'Nifty', 'bags': [{'weight_g': 250, 'status': 'open'}]})
        srv = SimpleNamespace(beans_dir=beans_dir, notes_dir=notes_dir, shots_dir=shots, archive_dir=archive)
        machine_notes._NOTES_OFFLINE['until'] = time.monotonic() + 600  # no machine reads in this part
        try:
            ts1 = shot(shots, 1)['shot']['timestamp_iso_utc']
            res = server.save_shot_ratings_batch(srv, '127.0.0.1', [{'shot_id': 1, 'shot_ts': ts1}, {'shot_id': 2}],
                                                 {'rating': 4, 'bean_id': bean['id'], 'doseIn': '18'})
            assert res['ok'] and len(res['results']) == 2, res
            one = sn.load_local(notes_dir, 1)
            assert one['rating'] == 4 and one['beanType'] == 'Nifty' and one['doseOut'] == '36'  # the rest stays
            assert bean_import.load_bean(beans_dir, bean['id'])['bags'][0]['usage'][-1]['shot'] == 2
            assert sum(u['g'] for u in bean_import.load_bean(beans_dir, bean['id'])['bags'][0]['usage']) == 36  # once per shot
            # a second batch only changes what it fills in
            server.save_shot_ratings_batch(srv, '127.0.0.1', [{'shot_id': 1, 'shot_ts': ts1}], {'notes': 'sweet'})
            one = sn.load_local(notes_dir, 1)
            assert one['rating'] == 4 and one['notes'] == 'sweet' and one['beanType'] == 'Nifty'
            for bad in ([], [{'shot_id': 'x'}], [{'shot_id': i} for i in range(51)]):
                try:
                    server.save_shot_ratings_batch(srv, '127.0.0.1', bad, {'rating': 3})
                    raise AssertionError('accepted bad batch')
                except sn.NotesError:
                    pass
            assert sn.merge_form({'doseIn': '18.333', 'balanceTaste': 'odd', 'rating': '2'}, {'notes': 'x'}) == \
                sn.sanitise({'rating': 2, 'notes': 'x'})
        finally:
            machine_notes._NOTES_OFFLINE['until'] = 0.0
finally:
    netio.http_get = original


# ---------------------------------------------------------------- the automatic sync after a brew
class FakeLink:
    def __init__(self):
        self.cond = threading.Condition()
        self.status, self.gen = {}, 1

    def frame(self, **status):
        self.status.update(status)
        watcher({'tp': 'evt:status'})


calls = []
real_start, real_snapshot = history_sync.start_archive_job, history_sync._archive_job_snapshot
results = iter([{'created': 0}, {'created': 1}])
history_sync.start_archive_job = lambda srv, host, delay_ms=200: (calls.append(host) or True, {})
history_sync._archive_job_snapshot = lambda srv: {'state': 'done', 'result': next(results)}
try:
    link = FakeLink()
    watcher = server.BrewEndSync(SimpleNamespace(default_gaggimate='mock'), link)
    watcher.DELAYS_S = (0.05, 0.1, 0.15)
    link.frame(m=1, process={'a': 0})
    link.frame(process={'a': 1, 's': 'brew'})  # brewing
    link.frame(process={'a': 1, 's': 'brew', 'e': 9000})
    assert not calls
    link.frame(process={'a': 0, 's': 'brew'})  # ended
    deadline = time.time() + 2
    while time.time() < deadline and len(calls) < 2:
        time.sleep(0.02)
    time.sleep(0.3)
    assert calls == ['mock', 'mock'], calls  # tried again until the new shot arrived, then stopped
    calls.clear()
    link.frame(process={'a': 1, 'u': 1})  # a flush (utility) run: no sync
    link.frame(process={'a': 0, 'u': 1})
    time.sleep(0.3)
    assert calls == []

    # firmware 1.10.0 says when the shot is saved (evt:history-shot-saved): the sync starts at once, and the timers of that brew stand down
    calls.clear()
    results = iter([{'created': 1}, {'created': 1}])
    link = FakeLink()
    watcher = server.BrewEndSync(SimpleNamespace(default_gaggimate='mock'), link)
    watcher.DELAYS_S = (0.4, 0.8)
    notified = []
    watcher.on_synced.append(notified.append)
    link.frame(m=1, process={'a': 0})
    link.frame(process={'a': 1, 's': 'brew'})
    link.frame(process={'a': 0, 's': 'brew'})   # ended: the timers start
    watcher({'tp': 'evt:history-shot-saved', 'id': 12})
    deadline = time.time() + 0.3
    while time.time() < deadline and not notified:
        time.sleep(0.02)
    assert calls == ['mock'] and notified == [{'created': 1}], f'the event syncs at once, before the first timer: {calls} {notified}'
    time.sleep(1.2)
    assert calls == ['mock'] and len(notified) == 1, f'the timers of the same brew did not sync again: {calls}'
    # a shot saved without the end of a brew seen (the link was down meanwhile): the event alone is enough
    calls.clear()
    results = iter([{'created': 1}])
    notified.clear()
    watcher({'tp': 'evt:history-shot-saved', 'id': 13})
    time.sleep(0.4)
    assert calls == ['mock'] and notified == [{'created': 1}], (calls, notified)
    # a sync that brought nothing (the row is not there yet) does not notify, and the timers of a later brew still work
    calls.clear()
    results = iter([{'created': 0, 'redownloaded': 0}])
    notified.clear()
    watcher({'tp': 'evt:history-shot-saved', 'id': 14})
    time.sleep(0.4)
    assert calls == ['mock'] and notified == [], (calls, notified)
    # a second event while the sync runs: one more sync afterwards, never two at once
    calls.clear()
    results = iter([{'created': 1}, {'created': 1}])
    gate = threading.Event()
    slow = history_sync._archive_job_snapshot
    history_sync._archive_job_snapshot = lambda srv: (gate.wait(2.0), {'state': 'done', 'result': next(results)})[1]
    notified.clear()
    watcher({'tp': 'evt:history-shot-saved', 'id': 15})
    time.sleep(0.15)
    watcher({'tp': 'evt:history-shot-saved', 'id': 16})
    assert calls == ['mock'], f'one at a time: {calls}'
    gate.set()
    deadline = time.time() + 2
    while time.time() < deadline and len(calls) < 2:
        time.sleep(0.02)
    time.sleep(0.2)
    assert calls == ['mock', 'mock'] and len(notified) == 2, (calls, notified)
    history_sync._archive_job_snapshot = slow
finally:
    history_sync.start_archive_job, history_sync._archive_job_snapshot = real_start, real_snapshot

print('Shot history sync test passed.')
