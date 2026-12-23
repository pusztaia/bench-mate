"""Technical inventory (Inventory -> Gear): the grinders, baskets, puck screens and scales the user owns, with their properties and a note for the AI,
and which one of each kind is in use. One file, data/equipment.json: {"items": [...], "active": {"grinder": id, "basket": id, "screen": id, "scale": id}}.
The profile suggestion (profile_suggest.py) and Explain this shot get current_setup(). Nothing here reaches the GaggiMate."""
import json
import math
import re
import secrets
import threading
from datetime import datetime

from common import _atomic_write, keep_aside, NotFound

KINDS = ('grinder', 'basket', 'screen', 'scale')
SUMMARY_KEY = {'grinder': 'grinder', 'basket': 'basket', 'screen': 'puck_screen', 'scale': 'scale'}  # the key of each kind in what the AI gets
NAME_MAX, NOTES_MAX, PER_KIND, IMPORT_MAX = 40, 600, 20, 60
# field -> ('enum', values) | ('num', low, high, step) | ('text', limit)
FIELDS = {
    'grinder': {'type': ('enum', ('flat', 'conical', 'other')), 'burr_mm': ('num', 30, 100, 0.1), 'burr_material': ('text', 60),
                'burr_profile': ('text', 60), 'grind_scale': ('text', 60), 'espresso_range': ('text', 60)},
    'basket': {'type': ('enum', ('standard', 'precision', 'ridgeless', 'other')), 'diameter_mm': ('num', 40, 70, 0.1),
               'dose_min_g': ('num', 5, 30, 0.5), 'dose_max_g': ('num', 5, 30, 0.5)},
    'screen': {'diameter_mm': ('num', 40, 70, 0.1), 'thickness_mm': ('num', 0.1, 3, 0.1), 'material': ('text', 40)},
    'scale': {'connection': ('enum', ('bluetooth', 'wired', 'other')), 'capacity_g': ('num', 100, 10000, 1), 'resolution_g': ('num', 0.01, 1, 0.01),
              'response_ms': ('num', 10, 2000, 10)},
}
_ID_RE = re.compile(r'^(grinder|basket|screen|scale)-[a-z0-9]{2,12}$')
_LOCK = threading.RLock()  # one write at a time: two phones never overwrite each other


def _text(value, limit):
    return re.sub(r'[ \t]+', ' ', str(value or '')).strip()[:limit]


def _notes(value):
    text = str(value or '').replace('\r\n', '\n').strip()
    if len(text) > NOTES_MAX:
        raise ValueError(f'the notes for the AI are at most {NOTES_MAX} characters')
    return text


def _number(name, value, low, high, step):
    if isinstance(value, bool):
        raise ValueError(f'{name} must be a number')
    try:
        number = float(str(value).strip().replace(',', '.'))
    except ValueError:
        raise ValueError(f'{name} must be a number') from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f'{name} must be between {low:g} and {high:g}')
    return round(round(number / step) * step, 2)


def sanitise(kind, data):
    """The item's fields from what the page sent: unknown fields dropped, empty ones removed, anything out of range a ValueError."""
    if kind not in KINDS:
        raise ValueError('kind must be grinder, basket, screen or scale')
    if not isinstance(data, dict):
        raise ValueError('send an object')
    name = _text(data.get('name'), 1000)
    if not name:
        raise ValueError('give it a name')
    if len(name) > NAME_MAX:
        raise ValueError(f'the name is at most {NAME_MAX} characters')
    out = {'name': name}
    for field, spec in FIELDS[kind].items():
        value = data.get(field)
        if value is None or str(value).strip() == '':
            continue
        if spec[0] == 'enum':
            if value not in spec[1]:
                raise ValueError(f'{field} must be one of {", ".join(spec[1])}')
            out[field] = value
        elif spec[0] == 'num':
            out[field] = _number(field, value, *spec[1:])
        else:
            text = _text(value, 100000)
            if len(text) > spec[1]:
                raise ValueError(f'{field} is at most {spec[1]} characters')
            out[field] = text
    if kind == 'basket' and 'dose_min_g' in out and 'dose_max_g' in out and out['dose_min_g'] > out['dose_max_g']:
        raise ValueError('the smallest dose cannot be above the largest')
    notes = _notes(data.get('ai_notes'))
    if notes:
        out['ai_notes'] = notes
    return out


def _path(data_dir):
    return data_dir / 'equipment.json'


def _empty():
    return {'items': [], 'active': {k: '' for k in KINDS}}


def _load(data_dir):
    path = _path(data_dir)
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            raise ValueError('not an object')
    except FileNotFoundError:
        return _empty()
    except ValueError:  # not JSON (or not an object): keep what could not be read, and never overwrite an older backup
        keep_aside(path)
        return _empty()
    items = []
    for entry in raw.get('items') if isinstance(raw.get('items'), list) else []:
        try:
            if not isinstance(entry, dict) or not _ID_RE.match(str(entry.get('id'))) or entry.get('kind') not in KINDS \
                    or not str(entry['id']).startswith(entry['kind'] + '-'):
                continue
            items.append({'id': entry['id'], 'kind': entry['kind'], **sanitise(entry['kind'], entry), 'created_at': str(entry.get('created_at') or '')})
        except ValueError:
            continue  # an entry that no longer validates is skipped, not fatal
    active = raw.get('active') if isinstance(raw.get('active'), dict) else {}
    ids = {k: {i['id'] for i in items if i['kind'] == k} for k in KINDS}
    return {'items': items, 'active': {k: active.get(k) if isinstance(active.get(k), str) and active.get(k) in ids[k] else '' for k in KINDS}}


def _save(data_dir, store):
    _atomic_write(_path(data_dir), (json.dumps(store, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def overview(data_dir):
    with _LOCK:
        return _load(data_dir)


def save_item(data_dir, body):
    """Create an item (`kind` + fields), or replace the fields of the one with `id` (its kind cannot change)."""
    if not isinstance(body, dict):
        raise ValueError('send an object')
    with _LOCK:
        store = _load(data_dir)
        item_id = body.get('id')
        if item_id:
            old = next((i for i in store['items'] if i['id'] == item_id), None)
            if old is None:
                raise NotFound('that item is gone (deleted in another window?)')
            if body.get('kind') not in (None, '', old['kind']):
                raise ValueError('the kind of an item cannot change')
            item = {'id': old['id'], 'kind': old['kind'], **sanitise(old['kind'], body), 'created_at': old['created_at']}
            store['items'] = [item if i['id'] == item_id else i for i in store['items']]
        else:
            kind = body.get('kind')
            fields = sanitise(kind, body)
            if sum(1 for i in store['items'] if i['kind'] == kind) >= PER_KIND:
                raise ValueError(f'at most {PER_KIND} items of one kind')
            item = {'id': f'{kind}-{secrets.token_hex(3)}', 'kind': kind, **fields, 'created_at': datetime.now().astimezone().isoformat(timespec='seconds')}
            store['items'].append(item)
            if not store['active'][kind]:
                store['active'][kind] = item['id']
        _save(data_dir, store)
        return item


def import_items(data_dir, body):
    """Add the items of a JSON list (`[...]` or `{"items": [...]}`; each `kind` + fields as on the page; ids, dates and `active` are
    made here). The same kind and name as one already there is skipped. One bad item refuses the whole file and writes nothing."""
    raw = body.get('items') if isinstance(body, dict) else body
    if not isinstance(raw, list) or not raw:
        raise ValueError('the file needs a list of items')
    if len(raw) > IMPORT_MAX:
        raise ValueError(f'at most {IMPORT_MAX} items at once')
    with _LOCK:
        store = _load(data_dir)
        have = {(i['kind'], i['name'].lower()) for i in store['items']}
        counts = {k: sum(1 for i in store['items'] if i['kind'] == k) for k in KINDS}
        new, skipped = [], 0
        for n, entry in enumerate(raw, 1):
            label = f'item {n}'
            if not isinstance(entry, dict):
                raise ValueError(f'{label}: not an object')
            try:
                kind = entry.get('kind')
                fields = sanitise(kind, entry)
            except ValueError as e:
                raise ValueError(f'{label} ({str(entry.get("name") or "no name")[:40]}): {e}') from None
            if (kind, fields['name'].lower()) in have:
                skipped += 1
                continue
            if counts[kind] >= PER_KIND:
                raise ValueError(f'{label}: at most {PER_KIND} items of one kind')
            counts[kind] += 1
            have.add((kind, fields['name'].lower()))
            new.append({'id': f'{kind}-{secrets.token_hex(3)}', 'kind': kind, **fields, 'created_at': datetime.now().astimezone().isoformat(timespec='seconds')})
        for item in new:
            if not store['active'][item['kind']]:
                store['active'][item['kind']] = item['id']
        store['items'].extend(new)
        if new:
            _save(data_dir, store)
        return {'added': len(new), 'skipped': skipped, 'items': new}


def delete_item(data_dir, item_id):
    with _LOCK:
        store = _load(data_dir)
        item = next((i for i in store['items'] if i['id'] == item_id), None)
        if item is None:
            raise NotFound('that item is gone (deleted in another window?)')
        store['items'] = [i for i in store['items'] if i['id'] != item_id]
        if store['active'][item['kind']] == item_id:
            store['active'][item['kind']] = ''
        _save(data_dir, store)
        return {'deleted': item_id}


def set_active(data_dir, kind, item_id):
    """The item in use for a kind; an empty id clears it."""
    if kind not in KINDS:
        raise ValueError('kind must be grinder, basket, screen or scale')
    with _LOCK:
        store = _load(data_dir)
        if item_id:
            item = next((i for i in store['items'] if i['id'] == item_id), None)
            if item is None:
                raise NotFound('that item is gone (deleted in another window?)')
            if item['kind'] != kind:
                raise ValueError(f'that is not a {kind}')
        store['active'][kind] = item_id or ''
        _save(data_dir, store)
        return store


def _active_item(store, kind):
    return next((i for i in store['items'] if i['id'] == store['active'][kind]), None)


def active_names(data_dir):
    """The names of the basket and the puck screen in use, under the shot note's field names: {'basket': ..., 'puckScreen': ...} (a kind without one is left out)."""
    store = overview(data_dir)
    out = {}
    for kind, key in (('basket', 'basket'), ('screen', 'puckScreen')):
        item = _active_item(store, kind)
        if item and item.get('name'):
            out[key] = item['name']
    return out


def current_setup(data_dir):
    """What the profile suggestion sends: the item in use of each kind with its fields and notes, without id, kind or date."""
    store = overview(data_dir)
    out = {}
    for kind in KINDS:
        item = _active_item(store, kind)
        if item:
            out[SUMMARY_KEY[kind]] = {k: v for k, v in item.items() if k not in ('id', 'kind', 'created_at')}
    return out
