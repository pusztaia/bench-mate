"""The Profiles page's list in one answer (GET /api/profiles/library): the machine's profiles, the ones saved here and the kept ones that are gone from the
machine, each with its phases, so the page can draw them all without a request each. Disk only: nothing is asked of the machine and nothing is written."""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import profile_versions
from generated_profiles import list_generated_profiles
from profile_cache import list_machine_profiles

FIELDS = ('label', 'description', 'temperature', 'dose')


def _read(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _plain(value):  # 10.0 and 10 are one number: the machine writes back floats
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def phase_key(profile):
    """Two profiles with the same key brew the same phases (name, time, pump, targets), whatever their id and name are."""
    phases = [[p.get('name'), _plain(p.get('duration')), _plain(p.get('pump')), _plain(p.get('targets') or [])] for p in profile.get('phases') or [] if isinstance(p, dict)]
    return hashlib.sha256(json.dumps(phases, sort_keys=True).encode('utf-8')).hexdigest()[:16]


@lru_cache(maxsize=4096)
def _version_key(path):  # a version file is named after its content, so it never changes
    data = _read(path)
    return phase_key(data) if data else None


def _row(profile, where, **extra):
    phases = [p for p in profile.get('phases') or [] if isinstance(p, dict)]
    return {**{k: profile.get(k) for k in FIELDS}, 'phases': phases, 'where': where, 'selected': False, 'utility': False, 'versions': 0, **extra}


def library(profiles_dir, generated_dir):
    """{profiles: [row], keys: {version file: phase key}}; a saved row carries its own `key`, so the page finds the shots pulled with it."""
    profiles_dir, generated_dir = Path(profiles_dir), Path(generated_dir)
    rows, keys, indexes = [], {}, {}
    root = profiles_dir / 'versions'
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        index = profile_versions.load_index(profiles_dir, folder.name) if folder.is_dir() else None
        if not index or index.get('id') is None:
            continue
        indexes[index['id']] = index
        for meta in index['versions'].values():
            file = f"versions/{folder.name}/{meta['file']}"   # as a shot row's profile_file
            if key := _version_key(str(profiles_dir / file)):
                keys[file] = key
    on_machine = set()
    for item in list_machine_profiles(profiles_dir):
        profile = _read(profiles_dir / item['file'])
        if not profile:
            continue
        on_machine.add(item['id'])
        kept = indexes.get(item['id'])
        keys[item['file']] = phase_key(profile)
        rows.append(_row(profile, 'machine', id=item['id'], file=item['file'], label=item['label'], selected=item['selected'], utility=item['utility'],
                         versions=len(kept['versions']) if kept else 0))
    for item in list_generated_profiles(generated_dir):
        profile = _read(generated_dir / item['file'])
        if profile:
            rows.append(_row(profile, 'saved', id=item['file'], file=item['file'], label=item['label'], modified_utc=item['modified_utc'], key=phase_key(profile)))
    for pid, index in indexes.items():
        if pid in on_machine:
            continue
        profile = profile_versions.latest_profile(profiles_dir, pid)
        if profile:
            rows.append(_row(profile, 'gone', id=pid, versions=len(index['versions'])))
    return {'profiles': rows, 'keys': keys}
