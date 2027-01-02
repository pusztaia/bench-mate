"""Full backup (Settings -> BenchMate, 1.4; the Info page in 1.2): every file under data/ packed into one ZIP that the browser downloads to the user's
computer when the Download button is pressed; gdrive.py uploads the same ZIP to the owner's Google Drive once that is connected. Standard library only.

The ZIP holds data/ as `data/...` (so unzipping it next to the data folder restores it), caches included, and is
made in the system temp directory (deleted once sent) while the shot sync's lock is held, so a sync does not write
half a file into it. Temp files of the app's own atomic writes (*.tmp) are left out.
"""
from __future__ import annotations

import hashlib
import zipfile
from datetime import datetime

import history_sync

NAME_PREFIX = 'benchmate-backup-'
EXCLUDE_SUFFIXES = ('.tmp', '.part')
EXCLUDE_DIRS = ('machine-backups', 'support')   # backups of backups: the machine backups hold the archive already and have their own download
EXCLUDE_FILES = ('gdrive.json',)   # the Google Drive sign-in token and the upload's own state (gdrive.py)
SYNC_WAIT_S = 600  # how long the backup waits for a running shot sync before it packs anyway


def backup_files(data_dir):
    """The files that go into the backup: everything under data/ but half-written temp files and links."""
    return [p for p in sorted(data_dir.rglob('*'))
            if not p.is_symlink() and p.is_file() and not p.name.endswith(EXCLUDE_SUFFIXES)
            and p.relative_to(data_dir).parts[0] not in EXCLUDE_DIRS
            and p.relative_to(data_dir).as_posix() not in EXCLUDE_FILES]


def summary(data_dir):
    """What a backup would hold now: {files, bytes} (uncompressed)."""
    files = backup_files(data_dir)
    total = 0
    for p in files:
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return {'files': len(files), 'bytes': total}


def make_zip(data_dir, target):
    """data/ packed into `target` (a path or a file object) as data/...: {files, skipped (names that could not be read)}."""
    files = backup_files(data_dir)
    skipped = []
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            arc = 'data/' + p.relative_to(data_dir).as_posix()
            try:
                z.write(p, arc)
            except OSError:
                skipped.append(arc)
    return {'files': len(files) - len(skipped), 'skipped': skipped}


def pack(data_dir, target):
    """make_zip while no shot sync runs (waited for up to SYNC_WAIT_S, then packed anyway), so no file goes in half written."""
    held = history_sync._SYNC_LOCK.acquire(timeout=SYNC_WAIT_S)
    try:
        return make_zip(data_dir, target)
    finally:
        if held:
            history_sync._SYNC_LOCK.release()


def fingerprint(data_dir):
    """Changes when a file of the backup is added, removed or written."""
    digest = hashlib.sha256()
    for p in backup_files(data_dir):
        if p.name in ('link-events.json', 'uptime.json', 'firmware.json'):   # these logs grow by themselves: in the ZIP, but no reason for a new one
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        digest.update(f'{p.relative_to(data_dir).as_posix()}:{st.st_size}:{st.st_mtime_ns}\n'.encode())
    return digest.hexdigest()


def backup_name(now=None):
    return f'{NAME_PREFIX}{(now or datetime.now()).strftime("%Y%m%d-%H%M%S")}.zip'
