"""The coffee library: reading, checking and keeping bean records (GaggiMate Diagnostics V1.5.0; the fetching and the page reading are split out in 1.5.22).

`sanitise_bean` makes any record a clean one, `save_bean` / `load_bean` / `list_beans` / `delete_bean` / `import_beans` keep them as files in data/beans.
This module still offers everything the import used to (`fetch_page`, `extract_bean`, `import_bean`, the vocabulary ...): the code lives in page_fetch.py and
bean_parse.py, and `import bean_import` keeps working for every caller. A test that replaces `_check_public_host` does it on page_fetch."""
from __future__ import annotations

import json
import re
import secrets
import threading

from bean_parse import (
    ASPECTS,
    BAG_STATES,
    BASE_PROCESSES,
    COFFEE_COUNTRIES,
    FERMENTATIONS,
    ROAST_LABELS,
    ROAST_PROFILES,
    SPECIES,
    _complete_brew,
    _fold,
    _now_iso,
    _score10,
    empty_bean,
    parse_altitude,
    split_notes,
)
from page_fetch import (  # noqa: F401  (the names this module used to define: callers keep `import bean_import`)
    BeanImportError,
    FETCH_TIMEOUT_S,
    MAX_PAGE_BYTES,
    MAX_REDIRECTS,
    USER_AGENT,
    _PinnedHTTPConnection,
    _PinnedHTTPSConnection,
    fetch_page,
    fetch_resource,
)
from common import write_json
from bean_parse import (  # noqa: F401  (the names this module used to define: callers keep `import bean_import`)
    BLOCK_TAGS,
    FIELD_LABELS,
    MULTI_FIELDS,
    SKIP_TAGS,
    _PageReader,
    detect_roast_profile,
    detect_species,
    extract_bean,
    find_countries,
    import_bean,
    normalise_process,
    normalise_roast,
    parse_date,
    parse_recipe,
    parse_score,
    parse_weight_g,
)


# --------------------------------------------------------------------------- inventory store

_ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,80}$')


_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _num(value, lo, hi, digits=1):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return round(v, digits) if lo <= v <= hi else None


def _text(value, limit=500):
    return str(value)[:limit].strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ''


def _date(value):
    value = _text(value, 10)
    return value if _DATE_RE.match(value) else ''


def _ratio_value(value):
    """A ratio as a number: 2.25, "2.25", "1:2.25" or "1/2,25"; None otherwise."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    m = re.fullmatch(r'\s*(?:1\s*[:/]\s*)?(\d+(?:[.,]\d+)?)\s*', str(value or ''))
    return float(m.group(1).replace(',', '.')) if m else None


def new_bean_id(name):
    stem = re.sub(r'[^a-z0-9]+', '-', _fold(name or 'bean')).strip('-')[:48] or 'bean'
    return f'{stem}-{secrets.token_hex(3)}'


def sanitise_bean(data):
    """Validated copy of a bean coming from the UI: unknown keys dropped, types enforced."""
    if not isinstance(data, dict) or not _text(data.get('name')):
        raise ValueError('a bean needs at least a name')
    bean = empty_bean()
    for key in ('name', 'roaster', 'region', 'farm', 'producer', 'altitude', 'variety', 'process', 'roast',
                'harvest', 'importer', 'certification', 'currency', 'url', 'image'):
        bean[key] = _text(data.get(key))
    for key in ('description', 'notes'):
        bean[key] = _text(data.get(key), 3000)
    for key in ('url', 'image'):
        if bean[key] and not re.match(r'^https?://', bean[key], re.I):
            bean[key] = ''
    bean['id'] = _text(data.get('id'), 90) if _ID_RE.match(_text(data.get('id'), 90)) else ''
    bean['enabled'] = data.get('enabled', True) is not False
    bean['decaf'] = data.get('decaf') is True
    bean['species'] = data.get('species') if data.get('species') in SPECIES else ''
    bean['category'] = 'specialty' if data.get('category') == 'specialty' else 'normal'
    bean['roast_profile'] = data.get('roast_profile') if data.get('roast_profile') in ROAST_PROFILES else ''
    bean['base_process'] = data.get('base_process') if data.get('base_process') in BASE_PROCESSES else None
    bean['fermentation'] = data.get('fermentation') if data.get('fermentation') in FERMENTATIONS else None
    level = data.get('roast_level')
    bean['roast_level'] = level if isinstance(level, int) and not isinstance(level, bool) and 0 <= level < len(ROAST_LABELS) else None
    origins = [{'country': _text(item.get('country'), 60), 'percent': _num(item.get('percent'), 0, 100, 0)}
               for item in data.get('origins') or [] if isinstance(item, dict) and _text(item.get('country'), 60)]
    bean['origins'] = origins[:8]
    if len(origins) > 1 and not bean['species']:
        bean['species'] = 'Blend'
    notes = data.get('tasting_notes') or []
    notes = split_notes(notes) if isinstance(notes, str) else notes
    bean['tasting_notes'] = [n for n in (_text(x, 40) for x in notes) if n][:20]
    bean['altitude_min_m'] = _num(data.get('altitude_min_m'), 0, 4000, 0)
    bean['altitude_max_m'] = _num(data.get('altitude_max_m'), 0, 4000, 0)
    if bean['altitude'] and bean['altitude_min_m'] is None:
        bean['altitude_min_m'], bean['altitude_max_m'] = parse_altitude(bean['altitude'])
    bean['score'] = _num(data.get('score'), 0, 100)
    bean['my_rating'] = _score10(data.get('my_rating'))
    aspects = data.get('my_aspects') if isinstance(data.get('my_aspects'), dict) else {}
    bean['my_aspects'] = {k: _score10(aspects.get(k)) for k in ASPECTS}
    bean['price'] = _num(data.get('price'), 0, 1_000_000, 2)
    bean['pack_weight_g'] = _num(data.get('pack_weight_g'), 1, 100_000, 0)
    bean['my_dose_g'] = _num(data.get('my_dose_g'), 1, 40)   # what the owner uses per shot; brew.dose_g is the roaster's
    brew = data.get('brew') if isinstance(data.get('brew'), dict) else {}
    bean['brew'] = _complete_brew({
        'temperature_c': _num(brew.get('temperature_c'), 60, 110),
        'dose_g': _num(brew.get('dose_g'), 1, 40),
        'ratio': _num(_ratio_value(brew.get('ratio')), 0.5, 20, 2),
        'yield_g': _num(brew.get('yield_g'), 5, 200),
        'time_s': _num(brew.get('time_s'), 1, 600, 0),
        'note': _text(brew.get('note'), 300),
    })
    bags = []
    for bag in data.get('bags') or []:
        if not isinstance(bag, dict):
            continue
        usage = []
        for use in bag.get('usage') if isinstance(bag.get('usage'), list) else []:
            grams = _num(use.get('g') if isinstance(use, dict) else None, -100_000, 100_000)
            if grams is not None and abs(grams) >= 0.1:  # negative = manual correction
                row = {'at': _text(use.get('at'), 25), 'g': grams}
                shot = use.get('shot')
                if isinstance(shot, int) and not isinstance(shot, bool) and 0 <= shot < 1_000_000:
                    row['shot'] = shot  # dose of a rated shot (shot_notes), counted once per shot
                if use.get('adj') is True:
                    row['adj'] = True  # a correction typed in the editor, not a dose
                usage.append(row)
        bags.append({
            'id': _text(bag.get('id'), 20) or secrets.token_hex(4),
            'roast_date': _date(bag.get('roast_date')),
            'weight_g': _num(bag.get('weight_g'), 1, 100_000, 0),
            'price': _num(bag.get('price'), 0, 1_000_000, 2),   # this bag's own price (the coffee's currency); None: the coffee's
            'batch': _text(bag.get('batch'), 60),
            'opened_at': _date(bag.get('opened_at')),
            'status': bag.get('status') if bag.get('status') in BAG_STATES else 'unopened',
            'usage': usage[-2000:],
        })
    bean['bags'] = bags[:50]
    bean['roast_date'] = _date(data.get('roast_date'))
    for key in ('created_at', 'imported_at'):
        bean[key] = _text(data.get(key), 25)
    sources = data.get('sources')
    bean['sources'] = {k: _text(v, 20) for k, v in sources.items() if isinstance(k, str)} if isinstance(sources, dict) else {}
    return bean


def _bean_path(beans_dir, bean_id):
    bean_id = str(bean_id or '')
    if not _ID_RE.match(bean_id):
        raise ValueError('invalid bean id')
    return beans_dir / f'{bean_id}.json'


BEANS_LOCK = threading.RLock()   # one read-modify-write of a bean at a time (the editor, the Viewer and the bot all save beans)


def save_bean(beans_dir, data, require_bag_weights=False):
    with BEANS_LOCK:
        return _save_bean(beans_dir, data, require_bag_weights)


def _save_bean(beans_dir, data, require_bag_weights=False):
    """Create (no id) or replace (existing id) one bean. Returns the stored record.
    require_bag_weights (POST /api/beans, the Beans page): a bag in stock (not empty) must have a weight, else
    ValueError; a rated shot's dose (shot_notes) saves without it, so an older bag without a weight never blocks it."""
    bean = sanitise_bean(data)
    if require_bag_weights:
        missing = [i + 1 for i, bag in enumerate(bean['bags']) if bag['status'] != 'empty' and not bag['weight_g']]
        if missing:
            raise ValueError(f"bag {', '.join(map(str, missing))} has no weight: add the weight of every bag in stock")
    beans_dir.mkdir(parents=True, exist_ok=True)
    if not bean['id']:
        bean['id'] = new_bean_id(bean['name'])
        bean['created_at'] = _now_iso()
    elif not _bean_path(beans_dir, bean['id']).exists():
        raise FileNotFoundError(f'bean {bean["id"]} not found')
    bean['created_at'] = bean['created_at'] or _now_iso()
    bean['updated_at'] = _now_iso()
    path = _bean_path(beans_dir, bean['id'])
    seen = str((data or {}).get('updated_at') or '')
    if seen and path.exists():   # a copy older than the file (an editor opened before a shot used the bag) would write the old stock back
        try:
            on_disk = str(json.loads(path.read_text(encoding='utf-8')).get('updated_at') or '')
        except (OSError, ValueError):
            on_disk = ''
        if on_disk and seen < on_disk:
            raise ValueError('this coffee changed since you opened it (a shot used it): reload and save again')
    write_json(path, bean)
    return bean


IMPORT_JSON_MAX = 500


def import_beans(beans_dir, items):
    """Beans from a JSON file of this app's format (POST /api/beans/import-json): [bean, ...], each one as
    data/beans/<id>.json holds it. Every bean goes through sanitise_bean. A bean already in the library is
    skipped, never overwritten: the same id, or (without an id) the same name and roaster. A new id keeps
    the file's id, else one is made. Returns {'imported': [{id, name}], 'skipped': [{id, name, reason}]}."""
    if not isinstance(items, list) or not items:
        raise ValueError('no coffee in the file')
    if len(items) > IMPORT_JSON_MAX:
        raise ValueError(f'at most {IMPORT_JSON_MAX} coffees at once')
    beans_dir.mkdir(parents=True, exist_ok=True)
    have = list_beans(beans_dir)
    same = lambda b: (_fold((b.get('name') or '').strip()), _fold((b.get('roaster') or '').strip()))
    known = {same(b) for b in have}
    imported, skipped = [], []
    for item in items:
        if not isinstance(item, dict):
            skipped.append({'id': '', 'name': '', 'reason': 'not a coffee'})
            continue
        try:
            bean = sanitise_bean(item)
        except ValueError as e:  # e.g. no name
            skipped.append({'id': str(item.get('id') or '')[:90], 'name': '', 'reason': str(e)})
            continue
        if bean['id'] and _bean_path(beans_dir, bean['id']).exists():
            skipped.append({'id': bean['id'], 'name': bean['name'], 'reason': 'already in the library'})
            continue
        if not bean['id'] and same(bean) in known:
            skipped.append({'id': '', 'name': bean['name'], 'reason': 'already in the library (same name and roaster)'})
            continue
        bean['id'] = bean['id'] or new_bean_id(bean['name'])
        bean['created_at'] = bean['created_at'] or _now_iso()
        bean['updated_at'] = _now_iso()
        path = _bean_path(beans_dir, bean['id'])
        write_json(path, bean)
        known.add(same(bean))
        imported.append({'id': bean['id'], 'name': bean['name']})
    return {'imported': imported, 'skipped': skipped}


def list_beans(beans_dir):
    beans_dir.mkdir(parents=True, exist_ok=True)
    beans = []
    for f in sorted(beans_dir.glob('*.json')):
        try:
            beans.append(json.loads(f.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    beans.sort(key=lambda b: (not b.get('enabled', True), (b.get('name') or '').lower()))
    return beans


def load_bean(beans_dir, bean_id):
    path = _bean_path(beans_dir, bean_id)
    if not path.exists():
        raise FileNotFoundError(f'bean {bean_id} not found')
    return json.loads(path.read_text(encoding='utf-8'))


def delete_bean(beans_dir, bean_id):
    path = _bean_path(beans_dir, bean_id)
    if not path.exists():
        raise FileNotFoundError(f'bean {bean_id} not found')
    path.unlink()
    return {'ok': True, 'id': bean_id}


# the names offered as you type a coffee's Variety (a plain list of common names, the first ones the usual; the field stays free text)
VARIETY_SUGGESTIONS = [
    'Bourbon', 'Red Bourbon', 'Pink Bourbon', 'Caturra', 'Catuai', 'Typica',
    'Gesha', 'SL28', 'SL34', 'Ruiru 11', 'Batian', 'Castillo',
    'Pacamara', 'Maragogype', 'Heirloom', '74110', '74112', 'Sidra',
    'Wush Wush', 'Java', 'Mundo Novo', 'Catimor', 'Parainema', 'Villa Sarchi',
    'AB3', 'Anacafe 14', 'Bourbon Mayaguez 139', 'Bourbon Mayaguez 71', 'BP 534', 'BP 936',
    'BP 939', 'BPL10', 'BRS 1216', 'BRS 2299', 'BRS 2314', 'BRS 2336',
    'BRS 2357', 'BRS 3137', 'BRS 3193', 'BRS 3210', 'BRS 3213', 'BRS 3220',
    'Caripe', 'Casiopea', 'Catigua MG2', 'Catimor 129', 'Catisic', 'Centroamericano',
    'Costa Rica 95', 'Cuscatleco', 'EC15', 'Esperanza', 'Evaluna', 'Fronton',
    'Geisha (Panama)', 'H3', 'Harar Rwanda', 'IAPAR 59', 'IHCAFE 90', 'INIFAP 00-24',
    'INIFAP 00-28', 'INIFAP 95-9', 'INIFAP 97-14', 'INIFAP 97-15', 'IPR 103', 'IPR 107',
    'Jackson 2/1257', 'K7', 'Kartika 1', 'KP423', 'Lempira', 'Limani',
    'Maragogipe', 'Marsellesa', 'Mibirizi', 'Milenio', 'Monte Claro', 'Mundo Maya',
    'NARO-Kituza Robusta 1', 'NARO-Kituza Robusta 10', 'NARO-Kituza Robusta 2', 'NARO-Kituza Robusta 3', 'NARO-Kituza Robusta 4', 'NARO-Kituza Robusta 5',
    'NARO-Kituza Robusta 6', 'NARO-Kituza Robusta 7', 'NARO-Kituza Robusta 8', 'NARO-Kituza Robusta 9', 'Nayarita', 'Nemaya (Coffea canephora)',
    'Nyasaland', 'Obata (Red)', 'Oro Azteca', 'Pacas', 'Pache', 'Paraiso',
    'Perdenia', 'Pop3303/21', 'RAB C15', 'Roubi 1', 'Roubi 10', 'Roubi 2',
    'Roubi 4', 'Roubi 5', 'Roubi 6', 'Roubi 7', 'Roubi 8', 'Roubi 9',
    'S4808', 'S795', 'SA 237', 'SL14', 'Sln.1R', 'Sln.2R',
    'Sln.3R', 'Sln.5B', 'Sln.6', 'Starmaya', 'T5175', 'T5296',
    'T8667', 'Tekisic', 'TR11', 'TR4', 'TR9', 'TRS1',
    'Venecia', 'Xanh lun',
]

def library_meta():
    """Vocabulary the Beans page offers as choices and suggestions."""
    return {
        'countries': [{'name': n, 'code': c} for n, c, _ in COFFEE_COUNTRIES],
        'species': list(SPECIES), 'roast_profiles': list(ROAST_PROFILES), 'roast_labels': list(ROAST_LABELS),
        'base_processes': list(BASE_PROCESSES), 'fermentations': list(FERMENTATIONS),
        'process_suggestions': ['Washed', 'Natural', 'Honey', 'Anaerobic natural', 'Anaerobic washed', 'Carbonic maceration', 'Wet-hulled', 'Semi-washed', 'Black honey', 'Red honey', 'Yellow honey', 'Double fermentation', 'Thermal shock'],
        'variety_suggestions': VARIETY_SUGGESTIONS,
    }
