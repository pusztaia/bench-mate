"""The shots already saved since the machine started counting again move to the new numbering (1.5.89).

After an erase of the machine its new shots get low numbers. Where BenchMate's archive does not hold those numbers, the sync saves them under them, and later it would
reach an archived number. *Start a new numbering* (history_sync.start_new_numbering) therefore takes those shots along: local number + the new offset, with everything
filed under the number: the shot file, the raw log and note, the rating, the explanation, the pins and marks, the coffee and milk use, the removal list and the
Telegram bot's state. Every file is copied to data/renumber-backup-<offset>/ before it changes. Nothing here touches the GaggiMate. Standard library only."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import bean_import
import machine_notes
import milk_store
import shot_favorites
import shot_remove
from bot_state import BotState
from common import _atomic_write, write_json


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def starts(shots_dir):
    """{number: start time (unix, from the machine's index row)} of the shot files."""
    out = {}
    for path in Path(shots_dir).glob('shot-*.json'):
        try:
            out[int(path.stem[5:])] = int(_read(path)['index_entry']['timestamp'])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def after_restart(shots_dir, offset):
    """The numbers (of the present numbering) of the shots pulled after the highest-numbered one: the numbering had started again by then."""
    t = starts(shots_dir)
    top = max(t, default=None)
    if top is None or not t[top]:
        return [], 0
    return sorted(i for i in t if offset <= i < top and t[i] > t[top]), t[top]


def _per_shot(store):
    """(backup folder name, folder, file name pattern) of every file that is named by its shot number."""
    archive = Path(store.archive_dir)
    return (('shots', Path(store.shots_dir), 'shot-{:06d}.json'), ('archive-shots', archive / 'shots', '{:06d}.slog'), ('archive-notes', archive / 'notes', '{:06d}.json'),
            ('notes', Path(store.notes_dir), '{:06d}.json'), ('explanations', Path(store.explain_dir), '{:06d}.json'))


def move(store, ids, shift, since):
    """Move the shots `ids` to id + shift. `store` is the server (its data folders, its running bot); `since` is the ISO start time of the last shot before the restart:
    a coffee dose, a drink or a removal recorded before it belongs to an older shot of the same number and stays. Returns how many moved.
    shortcut: not atomic across the files; after a failure half way, put data/renumber-backup-<offset>/ back by hand."""
    data, archive, beans = Path(store.data_dir), Path(store.archive_dir), Path(store.beans_dir)
    new = {i: i + shift for i in ids}
    folders = _per_shot(store)
    for _, folder, name in folders:
        taken = [n for n in new.values() if (folder / name.format(n)).exists()]
        if taken:
            raise ValueError(f'shot #{taken[0]} is already there: nothing was moved')
    shared = {'data': [data / n for n in ('shot-pins.json', shot_favorites.FAVORITES_FILE, shot_favorites.TESTS_FILE, 'milk-log.json')] + [data / 'telegram' / 'state.json'],
              'archive': [archive / n for n in (shot_remove.REMOVED_FILE, 'manifest.json', 'index.bin')],
              'beans': sorted(beans.glob('*.json'))}
    backup = data / f'renumber-backup-{shift}'
    backup.mkdir(parents=True)   # (an earlier copy is never written over)
    copies = [(kind, p) for kind, paths in shared.items() for p in paths] + [(kind, folder / name.format(i)) for kind, folder, name in folders for i in ids]
    for kind, path in copies:
        if path.exists():
            (backup / kind).mkdir(exist_ok=True)
            shutil.copy2(path, backup / kind / path.name)

    for kind, folder, name in folders:
        for i, n in new.items():
            old = folder / name.format(i)
            if not old.exists():
                continue
            if kind == 'shots':
                d = _read(old)
                d['shot']['id'] = d['index_entry']['id'] = n
                d.get('source', {})['archive'] = f'shots/{n:06d}.slog'
                machine_notes._write_shot_file(folder / name.format(n), d)
                old.unlink()
                continue
            old.rename(folder / name.format(n))
            if kind in ('notes', 'explanations'):
                write_json(folder / name.format(n), {**_read(folder / name.format(n)), 'shot_id': n})

    files = {shot_favorites.file_for(i): shot_favorites.file_for(n) for i, n in new.items()}
    for path in (data / 'shot-pins.json', data / shot_favorites.FAVORITES_FILE, data / shot_favorites.TESTS_FILE):
        if path.exists():
            _atomic_write(path, json.dumps([files.get(f, f) for f in _read(path)]).encode('utf-8'))

    with bean_import.BEANS_LOCK:
        for path in shared['beans']:
            bean, changed = _read(path), False
            for bag in bean.get('bags') or []:
                for use in bag.get('usage') or []:
                    if use.get('shot') in new and str(use.get('at') or '') >= since:
                        use['shot'], changed = new[use['shot']], True
            if changed:
                write_json(path, bean)

    by_text = {str(i): str(n) for i, n in new.items()}
    with milk_store._LOCK:
        log = milk_store.load_log(data)
        moved = [r for r in log if str(r.get('shot_id')) in by_text and str(r.get('shot_ts') or '') >= since]
        for row in moved:
            row['shot_id'] = by_text[str(row['shot_id'])]
        if moved:
            milk_store._save_log(data, log)

    removed = archive / shot_remove.REMOVED_FILE
    if removed.exists():
        rows = _read(removed).get('removed', [])
        for row in rows:
            if row.get('id') in new and str(row.get('ts') or '') >= since:
                row['id'] = new[row['id']]
        write_json(removed, {'removed': rows})

    bot = getattr(store, 'telegram', None)
    state_path = data / 'telegram' / 'state.json'
    if bot or state_path.exists():
        state = bot.state if bot else BotState(state_path)
        with state.lock:
            q = state['q']
            state.update(last_shot_id=new.get(state['last_shot_id'], state['last_shot_id']), queue=[new.get(i, i) for i in state['queue']],
                         q={**q, 'sid': new.get(q['sid'], q['sid'])} if q else q)

    machine_notes._NOTES_CACHE.clear()
    return len(new)
