"""Profiles built by the generator page and saved under data/profiles/generated: list, save, rename, delete (disk only)."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote

from common import write_json


def save_generated_profile(generated_dir, filename, profile):
    """Persist a profile built by generator.html to local disk only (see send_profile_to_machine)."""
    name = Path(unquote(str(filename or ''))).name
    if not name or not isinstance(profile, dict):
        raise ValueError('filename and profile are required')
    if not name.endswith('.json'):
        name += '.json'
    generated_dir.mkdir(parents=True, exist_ok=True)
    write_json(generated_dir / name, profile)
    return {'ok': True, 'file': name}


def list_generated_profiles(generated_dir):
    generated_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in sorted(generated_dir.glob('*.json')):
        try:
            stat = f.stat()
            label = json.loads(f.read_text(encoding='utf-8')).get('label', f.name)
        except Exception:
            stat = None
            label = f.name
        rows.append({'file': f.name, 'label': label, 'size': stat.st_size if stat else None, 'modified_utc': datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat().replace('+00:00', 'Z') if stat else None})
    return rows


def rename_generated_profile(generated_dir, from_name, to_name):
    src = Path(unquote(str(from_name or ''))).name
    dst = Path(unquote(str(to_name or ''))).name
    if not src or not dst:
        raise ValueError('from and to filenames are required')
    if not dst.endswith('.json'):
        dst += '.json'
    src_path = generated_dir / src
    dst_path = generated_dir / dst
    if not src_path.exists():
        raise FileNotFoundError(f'{src} not found')
    if dst != src and dst_path.exists():
        raise ValueError(f'{dst} already exists')
    src_path.rename(dst_path)
    return {'ok': True, 'file': dst}


def delete_generated_profile(generated_dir, filename):
    name = Path(unquote(str(filename or ''))).name
    if not name:
        raise ValueError('filename is required')
    path = generated_dir / name
    if not path.exists():
        raise FileNotFoundError(f'{name} not found')
    path.unlink()
    return {'ok': True, 'file': name}
