"""The machine profiles cached in data/profiles: listing them, matching a shot's profile (exact id, else one with that label) and telling a backflush profile."""
from __future__ import annotations

import json

import profile_versions


BACKFLUSH_PROFILE_ID = 'flush'  # firmware ProfileManager.h: the built-in backflush profile


def is_backflush_profile(profile):
    """The built-in backflush profile (id 'flush') or any profile with "backflush" in its name."""
    return isinstance(profile, dict) and (profile.get('id') == BACKFLUSH_PROFILE_ID or 'backflush' in str(profile.get('label') or '').lower())


def _norm_label(s):
    return ' '.join(str(s or '').lower().split())


def match_cached_profile(profiles, profile_id, profile_name):
    """The cached profile row of a shot, by the same rule as the pages: exact id, else a unique label."""
    sid = str(profile_id or '').strip()
    if sid:
        exact = next((p for p in profiles if str(p.get('id') or '').strip() == sid), None)
        if exact:
            return exact
    name = _norm_label(profile_name)
    if name:
        same = [p for p in profiles if _norm_label(p.get('label')) == name]
        if len(same) == 1:
            return same[0]
    return None


def _on_machine(profiles_dir, row):
    """A cache row of a profile on the machine, with its version when that profile has been recorded."""
    ref = profile_versions.version_for_shot(profiles_dir, row.get('id'), None) if row.get('id') else None
    if ref:
        return {**row, 'file': ref['file'], 'version': ref['hash'], 'current': True, 'deleted': False}
    return {**row, 'version': None, 'current': True, 'deleted': False}


def match_shot_profile(profiles_dir, profiles, profile_id, profile_name, shot_end_iso=None, gone=None):
    """The profile a shot was pulled with: the version the machine had when the shot ended (by the shot's profile id), else the
    profile on the machine with that id (not recorded yet), else the one with that label (unique), else a unique label among
    the profiles deleted from the machine (`gone`: profile_versions.deleted_indexes, which a list of shots reads once for all of them). Never a 'similar' profile. A row like the cache rows, plus `version` (64 hex or None),
    `current` and `deleted`; None when nothing matches. `profiles` are the machine's cache rows (list_machine_profiles)."""
    sid = str(profile_id or '').strip()
    if sid:
        ref = profile_versions.version_for_shot(profiles_dir, sid, shot_end_iso)
        if ref:
            return {'file': ref['file'], 'id': sid, 'label': ref['label'], 'version': ref['hash'], 'current': ref['current'], 'deleted': ref['deleted']}
        exact = next((p for p in profiles if str(p.get('id') or '').strip() == sid), None)
        if exact:
            return _on_machine(profiles_dir, exact)
    name = _norm_label(profile_name)
    if name:
        same = [p for p in profiles if _norm_label(p.get('label')) == name]
        if len(same) == 1:
            return _on_machine(profiles_dir, same[0])
        deleted = [d for d in (profile_versions.deleted_indexes(profiles_dir) if gone is None else gone) if _norm_label(d['label']) == name]
        if not same and len(deleted) == 1:
            ref = profile_versions.version_for_shot(profiles_dir, deleted[0]['id'], shot_end_iso)
            if ref:
                return {'file': ref['file'], 'id': deleted[0]['id'], 'label': ref['label'], 'version': ref['hash'], 'current': False, 'deleted': True}
    return None


def list_machine_profiles(profiles_dir):
    """The cached machine profiles (data/profiles/machine-*.json) as list rows."""
    rows = []
    for f in sorted(profiles_dir.glob('machine-*.json')):
        if f.name == 'machine-profiles.json':
            continue
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict):
            phases = [p for p in d.get('phases') or [] if isinstance(p, dict)]
            weights = [t.get('value') for p in phases for t in p.get('targets') or [] if isinstance(t, dict) and t.get('type') == 'volumetric']
            rows.append({'temperature': d.get('temperature'), 'weight': weights[-1] if weights else None, 'phases': len(phases), 'file': f.name, 'id': d.get('id'), 'label': d.get('label', f.name), 'description': d.get('description', ''),
                         'selected': bool(d.get('selected')), 'utility': bool(d.get('utility'))})
    return rows
