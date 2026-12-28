"""Every JSON file of data/ is written through common._atomic_write / write_json: a temp file of the writer's own, then one replace. A temp name
shared by two writers lets one truncate what the other is still writing (two devices opening the same shot while its note changes)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / 'backend'
sys.path.insert(0, str(BACKEND))

import machine_notes

# no hand-made temp file left beside common.py's (machine_backup's ZIP has a name of its own per backup)
for f in sorted(BACKEND.glob('*.py')):
    if f.name in ('common.py', 'machine_backup.py', 'backup.py'):   # backup.py only lists the temp suffixes it leaves out of a ZIP
        continue
    src = f.read_text(encoding='utf-8')
    assert not re.search(r"""\.part['"]|\.tmp['"]\)""", src), f'{f.name} writes through a temp file of its own: use common.write_json / _atomic_write'

# two threads writing one shot file again and again: no error, and the file is always whole JSON
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'shot-000001.json'
    errors = []

    def writer(n):
        for i in range(150):
            try:
                machine_notes._write_shot_file(path, {'shot': {'id': 1}, 'writer': n, 'i': i, 'pad': 'x' * (n * 5000)})
            except PermissionError:
                if os.name != 'nt':   # Windows refuses two renames onto one file at once; Linux (the Pi) never does
                    raise
            except Exception as e:  # noqa: BLE001
                errors.append(f'{type(e).__name__}: {e}')

    threads = [threading.Thread(target=writer, args=(n,)) for n in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors[:3]
    assert json.loads(path.read_text(encoding='utf-8'))['shot'] == {'id': 1}
    assert [p.name for p in Path(tmp).iterdir()] == ['shot-000001.json'], 'no temp file left'
# an unreadable file is kept aside, and a second one never replaces the first (it may be the only copy of the old history)
import milk_store  # noqa: E402
import pid_log  # noqa: E402
import pump_model  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    reads = {'milk-log.json': lambda: milk_store.load_log(d), 'pid-history.json': lambda: pid_log.load_history(d),
             'pump-history.json': lambda: pump_model.history(d)}
    for text in ('{first', '{second'):
        for name, read in reads.items():
            (d / name).write_text(text, encoding='utf-8')
            read()
    for name in reads:
        kept = {p.read_text(encoding='utf-8') for p in d.glob(name + '.bad*')}
        assert kept == {'{first', '{second'}, (name, kept)
# a secret's file (the Drive token) is created with its mode, never readable in between
import common
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'gdrive.json'
    path.write_text('{}', encoding='utf-8')   # an older, world-readable file gets the mode on the next write
    common.write_json(path, {'a': 1}, mode=0o600)
    assert json.loads(path.read_text(encoding='utf-8')) == {'a': 1} and len(list(Path(tmp).iterdir())) == 1
    if os.name == 'posix':   # Windows has no such bits
        assert path.stat().st_mode & 0o777 == 0o600, oct(path.stat().st_mode)
print('atomic writes ok')
