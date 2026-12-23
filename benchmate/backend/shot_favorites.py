"""The owner's marks on shots, each a list of shot file names (like shot_pins.py) kept on the server so the Viewer, the phone and the Telegram bot agree:
- 'favorites' (data/shot-favorites.json): the signal for "a good shot" in Beans -> What works;
- 'tests' (data/shot-tests.json, 1.5.71): a test shot, not coffee (a blind basket, a trial): left out of /api/insights and not asked about.
Nothing here touches the GaggiMate and a mark is not a field of the shot's note."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from common import NotFound, _atomic_write

MAX_FAVORITES = 2000   # per kind
FAVORITES_FILE = 'shot-favorites.json'
TESTS_FILE = 'shot-tests.json'
KINDS = {'favorites': FAVORITES_FILE, 'tests': TESTS_FILE}
_NAME = re.compile(r'shot-\d{1,9}\.json')
_LOCK = threading.RLock()


def _path(data_dir, kind):
    if kind not in KINDS:
        raise ValueError(f'no such mark: {kind}')
    return Path(data_dir) / KINDS[kind]


def file_for(shot_id):
    """'shot-000257.json' for the shot id 257; ValueError for anything that is not a whole number from 0 to 999999999."""
    if isinstance(shot_id, bool):
        raise ValueError('not a shot id')
    try:
        n = int(shot_id)
    except (TypeError, ValueError):
        raise ValueError('not a shot id') from None
    if not 0 <= n <= 999_999_999:
        raise ValueError('not a shot id')
    return f'shot-{n:06d}.json'


def load(data_dir, kind='favorites'):
    path = _path(data_dir, kind)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [n for n in data if isinstance(n, str) and _NAME.fullmatch(n)] if isinstance(data, list) else []


def set_favorite(data_dir, file, favorite, shots_dir=None):
    return set_mark(data_dir, file, favorite, shots_dir, 'favorites')


def set_mark(data_dir, file, on, shots_dir=None, kind='favorites'):
    """Mark or unmark one shot file; returns that kind's list, oldest first. ValueError for another kind of name or a 2001st mark, NotFound for marking a shot
    that is not in `shots_dir`. With `shots_dir`, marks whose shot file is gone are dropped on every write."""
    path = _path(data_dir, kind)
    if not isinstance(file, str) or not _NAME.fullmatch(file):
        raise ValueError('not a shot file name')
    with _LOCK:
        names = load(data_dir, kind)
        if on:
            if shots_dir is not None and not (Path(shots_dir) / file).is_file():
                raise NotFound(f'shot {file} not found')
            if file in names:
                return names
            if len(names) >= MAX_FAVORITES:
                raise ValueError(f'at most {MAX_FAVORITES} shots can be marked' if kind != 'favorites' else f'at most {MAX_FAVORITES} shots can be favourites')
            names.append(file)
        elif file in names:
            names.remove(file)
        else:
            return names
        if shots_dir is not None:
            names = [n for n in names if (Path(shots_dir) / n).is_file()]
        _atomic_write(path, json.dumps(names).encode('utf-8'))
        return names
