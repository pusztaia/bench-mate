"""Profile versions: every content the machine's profiles have had, and which one was current from when.

The profile cache (data/profiles/machine-*.json) is rewritten from the machine at every sync, so a deleted profile vanishes and an
edited one is replaced. Here each profile id keeps, under data/profiles/versions/<slug>/, one file per content it was seen with
(`<hash12>.json`, the profile as the machine sent it) and an index.json with a timeline (which hash was current from when).
A shot is then matched to the version the machine had when the shot ended (profile_cache.match_shot_profile). Read-only against
the machine; the store is part of data/ and so of the full backup. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from common import keep_aside, write_json


VOLATILE = ('selected', 'favorite')  # machine state, not content: a flip is no new version
SLACK_S = 120  # the profile sync at the end of a shot may run just before the shot's end time is final
_CACHE = {}  # index path -> ((mtime_ns, size), dict)
_LOCK = threading.Lock()  # record() is called from several threads (the syncs, BenchMate's own profile writes, the bot)


def content_hash(profile):
    """SHA-256 (hex) of a profile's content without the machine's `selected` and `favorite` flags."""
    body = {k: v for k, v in profile.items() if k not in VOLATILE}
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def id_slug(profile_id):
    """A folder name for a profile id: [A-Za-z0-9_-] only; an id that needed changing gets a short hash so ids never collide."""
    raw = str(profile_id)
    slug = re.sub(r'[^A-Za-z0-9_-]', '_', raw)[:60] or '_'
    if slug != raw:
        slug += '-' + hashlib.sha1(raw.encode('utf-8')).hexdigest()[:6]
    return slug


def _dir(profiles_dir, slug):
    return Path(profiles_dir) / 'versions' / slug


def _valid(index):
    """An index whose every timeline entry names a recorded version and a time: anything else is not trusted."""
    if not (isinstance(index, dict) and isinstance(index.get('timeline'), list) and isinstance(index.get('versions'), dict)):
        return False
    if not all(isinstance(v, dict) and isinstance(v.get('file'), str) for v in index['versions'].values()):
        return False
    return all(isinstance(e, dict) and isinstance(e.get('hash'), str) and e['hash'] in index['versions'] and isinstance(e.get('at'), str)
               for e in index['timeline'])


def _read_index(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if _valid(data) else None


def load_index(profiles_dir, slug):
    """The index of one profile id, or None. Cached by the file's mtime and size: callers must not modify it."""
    path = _dir(profiles_dir, slug) / 'index.json'
    try:
        st = path.stat()
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    hit = _CACHE.get(str(path))
    if hit and hit[0] == key:
        return hit[1]
    data = _read_index(path)
    if data is not None:
        _CACHE[str(path)] = (key, data)
    return data


def _save_index(profiles_dir, slug, index):
    path = _dir(profiles_dir, slug) / 'index.json'
    write_json(path, index)
    _CACHE.pop(str(path), None)  # the next reader sees what was just written


def record(profiles_dir, profiles, now, via='sync'):
    """Note the machine's current profiles (`via` says which kind of sync saw them: 'shots' for the one that runs when a shot ends,
    which version_for_shot gives a little slack; any other for the rest, taken at their time): a new content becomes a version (its file written) and a timeline entry, a profile
    that came back to an earlier content gets an entry again, a profile missing from the list is marked deleted (never removed),
    one that is listed again is unmarked. A profile without an id is skipped. An index that cannot be read (half written, edited by
    hand) is kept as index.json.bad and started again. Raises OSError when the store cannot be written."""
    with _LOCK:
        _record(profiles_dir, profiles, now, via)


def _record(profiles_dir, profiles, now, via):
    seen = set()
    for p in profiles:
        if not isinstance(p, dict) or not str(p.get('id') or '').strip():
            continue
        pid = str(p['id']).strip()
        slug = id_slug(pid)
        seen.add(slug)
        folder = _dir(profiles_dir, slug)
        index = _read_index(folder / 'index.json')
        if index is None:
            if (folder / 'index.json').exists():
                keep_aside(folder / 'index.json')  # never trusted, never silently overwritten
            index = {'id': pid, 'deleted_at': None, 'versions': {}, 'timeline': []}
            changed = True
        else:
            changed = index.get('deleted_at') is not None   # a profile that came back
        h = content_hash(p)
        if h not in index['versions'] or not (folder / f'{h[:12]}.json').exists():
            changed = True
            write_json(folder / f'{h[:12]}.json', p)
            index['versions'][h] = {'file': f'{h[:12]}.json', 'label': str(p.get('label') or '')}
        if not index['timeline'] or index['timeline'][-1]['hash'] != h:
            index['timeline'].append({'hash': h, 'at': now, 'via': via})
            changed = True
        index['deleted_at'] = None
        if changed:   # nothing new: no write after every sync
            _save_index(profiles_dir, slug, index)
    root = Path(profiles_dir) / 'versions'
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if folder.name in seen or not folder.is_dir():
            continue
        index = _read_index(folder / 'index.json')
        if index is not None and index.get('deleted_at') is None:
            index['deleted_at'] = now
            _save_index(profiles_dir, folder.name, index)


def _parse(iso):
    return datetime.fromisoformat(str(iso).replace('Z', '+00:00'))


def shot_end_iso(timestamp_iso_utc, duration_s):
    """A shot's end (its start plus its duration) as an ISO UTC string, None when the start is missing or unreadable."""
    try:
        start = _parse(timestamp_iso_utc)
    except (TypeError, ValueError):
        return None
    try:
        secs = float(duration_s or 0)
    except (TypeError, ValueError):
        secs = 0.0
    return (start + timedelta(seconds=secs)).isoformat().replace('+00:00', 'Z')


def version_for_shot(profiles_dir, profile_id, shot_end_iso):
    """The version of a profile id a shot belongs to: the latest timeline entry up to the shot's end (+ SLACK_S for an entry the sync at the end of a shot saw), else the first
    entry (a shot from before the first sync), the last one when the shot has no time. None when the id was never recorded."""
    pid = str(profile_id or '').strip()
    if not pid:
        return None
    slug = id_slug(pid)
    index = load_index(profiles_dir, slug)
    if not index or not index['timeline']:
        return None
    timeline = index['timeline']
    chosen = timeline[-1]
    if shot_end_iso:
        try:
            end = _parse(shot_end_iso)
            slack = timedelta(seconds=SLACK_S)
            # an edit sent from BenchMate or seen by another sync a minute after the shot is not the shot's; the sync that runs when a
            # shot ends may be just after the end time it computes
            chosen = next((e for e in reversed(timeline) if _parse(e['at']) <= end + (slack if e.get('via') == 'shots' else timedelta(0))), timeline[0])
        except (TypeError, ValueError, KeyError):
            chosen = timeline[-1]
    meta = index['versions'].get(chosen['hash'])
    if not meta:
        return None
    deleted = index.get('deleted_at') is not None
    return {'file': f"versions/{slug}/{meta['file']}", 'hash': chosen['hash'], 'label': meta.get('label') or '',
            'current': chosen is timeline[-1] and not deleted, 'deleted': deleted}


def deleted_indexes(profiles_dir):
    """[{id, label}] of the profiles the machine no longer lists; the label is that of their last version."""
    root = Path(profiles_dir) / 'versions'
    out = []
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        index = load_index(profiles_dir, folder.name) if folder.is_dir() else None
        if not index or index.get('deleted_at') is None or not index['timeline']:
            continue
        meta = index['versions'].get(index['timeline'][-1]['hash']) or {}
        out.append({'id': index.get('id'), 'label': meta.get('label') or ''})
    return out


def latest_profile(profiles_dir, profile_id):
    """The last known content of a profile id (for a profile the machine no longer lists), or None."""
    ref = version_for_shot(profiles_dir, profile_id, None)
    if not ref:
        return None
    try:
        data = json.loads((Path(profiles_dir) / ref['file']).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
