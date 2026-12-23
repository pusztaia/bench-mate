"""The shots pinned in the Analysis library (data/shot-pins.json, a list of shot file names), kept on the server so the phone and the tablet
agree. Nothing here touches the GaggiMate."""
from __future__ import annotations

import json
import re
import threading

from common import _atomic_write

MAX_PINS = 200
_NAME = re.compile(r'shot-\d{1,9}\.json')
_LOCK = threading.RLock()


def load(data_dir):
    try:
        data = json.loads((data_dir / 'shot-pins.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [n for n in data if isinstance(n, str) and _NAME.fullmatch(n)] if isinstance(data, list) else []


def set_pin(data_dir, file, pinned):
    """Pin or unpin one shot file ('shot-000257.json'); returns the pins, oldest first. ValueError for another kind of name or a 201st pin."""
    if not isinstance(file, str) or not _NAME.fullmatch(file):
        raise ValueError('not a shot file name')
    with _LOCK:
        pins = load(data_dir)
        if pinned and file not in pins:
            if len(pins) >= MAX_PINS:
                raise ValueError(f'at most {MAX_PINS} shots can be pinned')
            pins.append(file)
        elif not pinned and file in pins:
            pins.remove(file)
        else:
            return pins
        _atomic_write(data_dir / 'shot-pins.json', json.dumps(pins).encode('utf-8'))
        return pins
