"""Milk inventory (Inventory -> Milk): the cartons, the drinks logged against them, the drink presets, consumption and cost.
Files under data/: milk/<id>.json (one carton), milk-log.json (the drinks, oldest first), milk-settings.json (the presets).
The log is the truth: what is left of a carton is its volume minus what the log took from it, never a stored counter."""
import base64
import binascii
import json
import math
import re
import secrets
import threading
from datetime import date, datetime, timedelta

from common import NotFound, keep_aside, utc_now, write_json

DEFAULT_PRESETS = [{'id': 'cortado', 'name': 'Cortado', 'ml': 50}, {'id': 'cappuccino', 'name': 'Cappuccino', 'ml': 85}]
EMPTY_BELOW_ML = 1       # a carton with less left than this is empty
LOG_SHOWN = 400          # rows GET /api/milk sends
OTHER_ML = (1, 1000)     # the ml of an 'other' drink
PRESET_ML = (5, 1000)
VOLUME_ML = (50, 5000)
_ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,40}$')
_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_SITE_RE = re.compile(r'^https?://[^\s/]+\S*$', re.I)
_LOCK = threading.RLock()  # one write at a time: two phones never overwrite each other


def _now():
    return datetime.now().astimezone()


def _text(value, limit):
    return re.sub(r'\s+', ' ', str(value or '')).strip()[:limit]


def _new_id(prefix):
    return f'{prefix}-{secrets.token_hex(3)}'


def _carton_path(data_dir, carton_id):
    carton_id = str(carton_id or '')
    if not _ID_RE.match(carton_id):
        raise ValueError('invalid carton id')
    return data_dir / 'milk' / f'{carton_id}.json'


# -- the log -----------------------------------------------------------------------------------------------------------
def load_log(data_dir):
    path = data_dir / 'milk-log.json'
    try:
        rows = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        keep_aside(path)
        return []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get('ml'), (int, float))] if isinstance(rows, list) else []


def _save_log(data_dir, rows):
    write_json(data_dir / 'milk-log.json', rows)


def used_ml(log, carton_id):
    return sum(float(r['ml']) for r in log if r.get('carton_id') == carton_id)


def left_ml(carton, log):
    if carton.get('status') == 'empty':
        return 0.0
    return max(0.0, float(carton['volume_ml']) - used_ml(log, carton['id']) - float(carton.get('adjust_ml') or 0))


# -- cartons -------------------------------------------------------------------------------------------------------------
def sanitise_carton(data):
    if not isinstance(data, dict):
        raise ValueError('a carton must be an object')
    name = _text(data.get('name'), 60)
    if not name:
        raise ValueError('the carton needs a name, e.g. "Mizo 2.8 %"')
    try:
        volume = int(round(float(data.get('volume_ml'))))
    except (TypeError, ValueError, OverflowError):
        raise ValueError('the volume must be a number of ml') from None
    if not VOLUME_ML[0] <= volume <= VOLUME_ML[1]:
        raise ValueError(f'the volume must be {VOLUME_ML[0]}-{VOLUME_ML[1]} ml')
    price = data.get('price')
    if price in (None, ''):
        price = None
    else:
        try:
            price = round(float(price), 2)
        except (TypeError, ValueError, OverflowError):
            raise ValueError('the price must be a number') from None
        if not math.isfinite(price):
            raise ValueError('the price must be a number')
        if price < 0:
            raise ValueError('the price cannot be negative')
    expires = _text(data.get('expires_on'), 10)
    if expires:
        if not _DATE_RE.match(expires):
            raise ValueError('the expiry must be a date, YYYY-MM-DD')
        try:
            date.fromisoformat(expires)
        except ValueError:
            raise ValueError('the expiry is not a real date') from None
    website = _text(data.get('website'), 300)
    if website and not _SITE_RE.match(website):
        raise ValueError('the website must start with http:// or https://')
    return {'name': name, 'volume_ml': volume, 'price': price, 'currency': _text(data.get('currency'), 8), 'expires_on': expires, 'website': website}


def load_carton(data_dir, carton_id):
    path = _carton_path(data_dir, carton_id)
    if not path.is_file():
        raise NotFound('carton not found')
    return json.loads(path.read_text(encoding='utf-8'))


def _list_cartons(data_dir):
    folder = data_dir / 'milk'
    cartons, broken = [], []
    for path in sorted(folder.glob('*.json')) if folder.is_dir() else []:
        try:
            carton = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(carton, dict) or carton.get('id') != path.stem or carton.get('status') not in ('sealed', 'open', 'empty'):
                raise ValueError('not a carton')
            cartons.append(carton)
        except (OSError, ValueError):
            broken.append(path.name)
    return cartons, broken


def _pick_order(carton):
    # the open cartons first (the one opened first), then the sealed ones by expiry (no date last), the oldest first
    return (0 if carton['status'] == 'open' else 1, carton.get('opened_at') or '' if carton['status'] == 'open' else carton.get('expires_on') or '9999-99-99',
            carton.get('created_at') or '')


def _expired(carton, day):
    return bool(carton.get('expires_on')) and carton['expires_on'] < day.isoformat() and carton['status'] != 'empty'


def _take_order(cartons, log, day):
    """The cartons a drink takes from: the open ones, then the sealed ones: the brand in use first (the open carton's, else the last drink's), by expiry, the expired ones last."""
    live = sorted((c for c in cartons if c['status'] != 'empty'), key=_pick_order)
    last = next((r['carton_id'] for r in reversed(log) if r.get('carton_id')), None)
    brand = live[0]['name'] if live and live[0]['status'] == 'open' else next((c['name'] for c in cartons if c['id'] == last), None)
    return sorted(live, key=lambda c: (c['status'] == 'sealed', c['status'] == 'sealed' and _expired(c, day), c['status'] == 'sealed' and c['name'] != brand))   # stable: the expiry order stays


COUNT_MAX = 24


def save_carton(data_dir, data):
    """Create (no id) or update (id) one carton. A new carton is sealed. Lowering the volume below what was already taken is refused.
    `count` (new cartons only, 1-24) makes that many identical ones at once and returns {created, cartons}; without it, the carton."""
    with _LOCK:
        fields = sanitise_carton(data)
        carton_id = str(data.get('id') or '')
        if 'count' in data:
            if carton_id:
                raise ValueError('a count is only for new cartons')
            try:
                count = int(data['count'])
            except (TypeError, ValueError):
                raise ValueError('the count must be a whole number') from None
            if not 1 <= count <= COUNT_MAX:
                raise ValueError(f'make 1 to {COUNT_MAX} cartons at a time')
            made = []
            for _ in range(count):
                carton = {'id': _new_id('milk'), 'status': 'sealed', 'opened_at': '', 'emptied_at': '', 'emptied_by': '', 'created_at': utc_now(), **fields}
                write_json(_carton_path(data_dir, carton['id']), carton)
                made.append(carton)
            return {'created': count, 'cartons': made}
        if carton_id:
            carton = load_carton(data_dir, carton_id)
            taken = used_ml(load_log(data_dir), carton_id) + max(0.0, float(carton.get('adjust_ml') or 0))
            if fields['volume_ml'] < taken:
                raise ValueError(f'already used more than that ({round(taken)} ml)')
            carton.update(fields)
        else:
            carton = {'id': _new_id('milk'), 'status': 'sealed', 'opened_at': '', 'emptied_at': '', 'emptied_by': '', 'created_at': utc_now(), **fields}
        write_json(_carton_path(data_dir, carton['id']), carton)
        return carton


def open_carton(data_dir, carton_id):
    with _LOCK:
        carton = load_carton(data_dir, carton_id)
        if carton['status'] == 'empty':
            raise ValueError('this carton is empty')
        if carton['status'] != 'open':
            carton.update(status='open', opened_at=_now().date().isoformat())
            write_json(_carton_path(data_dir, carton_id), carton)
        return carton


def seal_carton(data_dir, carton_id):
    """An open carton nobody has taken milk from goes back to sealed (opened by mistake). Once a drink or a hand-set amount touches it, it stays open."""
    with _LOCK:
        carton = load_carton(data_dir, carton_id)
        if carton['status'] != 'open':
            raise ValueError('only an open carton can be sealed again')
        if used_ml(load_log(data_dir), carton_id) > 0 or carton.get('adjust_ml'):
            raise ValueError('milk has been taken from this carton: it cannot be sealed again')
        carton.update(status='sealed', opened_at='')
        write_json(_carton_path(data_dir, carton_id), carton)
        return carton


def set_carton_left(data_dir, carton_id, left):
    """The amount left in an OPEN carton, set by hand (poured away, or measured): `adjust_ml` is the milk that went without a drink
    (positive = less milk than the drinks say, negative = more), so it is no consumption and costs nothing in the figures."""
    with _LOCK:
        carton = load_carton(data_dir, carton_id)
        if carton['status'] != 'open':
            raise ValueError('only an open carton can be measured: a sealed one is full, an empty one is empty')
        try:
            left = round(float(left), 1)
        except (TypeError, ValueError):
            raise ValueError('give the milk left in ml') from None
        if not 1 <= left <= float(carton['volume_ml']):
            raise ValueError(f"the milk left must be 1-{carton['volume_ml']} ml (use Out of milk when it is gone)")
        carton['adjust_ml'] = round(float(carton['volume_ml']) - used_ml(load_log(data_dir), carton_id) - left, 1)
        write_json(_carton_path(data_dir, carton_id), carton)
        return carton


def empty_carton(data_dir, carton_id):
    """The manual 'Out of milk': what was left is not consumption (it is not in the log)."""
    with _LOCK:
        carton = load_carton(data_dir, carton_id)
        if carton['status'] != 'empty':
            carton.update(status='empty', emptied_at=utc_now(), emptied_by='manual')
            write_json(_carton_path(data_dir, carton_id), carton)
        return carton


def delete_carton(data_dir, carton_id):
    with _LOCK:
        path = _carton_path(data_dir, carton_id)
        if not path.is_file():
            raise NotFound('carton not found')
        path.unlink()
        _save_log(data_dir, [r for r in load_log(data_dir) if r.get('carton_id') != carton_id])
        return {'deleted': carton_id}


# -- logos: one picture per milk name (data/milk-logos.json, {name in lower case: data URL}), shown on the cartons and the stock --
LOGO_MAX_BYTES = 150 * 1024
LOGO_MAX_COUNT = 40
_DATA_URL_RE = re.compile(r'^data:(image/[a-z+.-]+);base64,([A-Za-z0-9+/=\s]+)$')


def logo_key(name):
    return _text(name, 60).lower()


def sniff_image(data):
    """The MIME type of a picture by its first bytes (never by what a server said): png, jpeg, gif, webp, svg (without scripts); else None."""
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    head = data[:2000].lstrip(b'\xef\xbb\xbf \r\n\t').lower()
    if (head.startswith(b'<svg') or (head.startswith(b'<?xml') and b'<svg' in head)) and not re.search(rb'<script|\son\w+\s*=|javascript:|<foreignobject', data.lower()):
        return 'image/svg+xml'
    return None


def to_data_url(data, limit=LOGO_MAX_BYTES):
    """A checked picture as a data URL; ValueError says what is wrong. `limit`: the size cap (a candidate the browser will shrink may be larger)."""
    if not data or len(data) > limit:
        raise ValueError(f'the picture must be under {limit // 1024} KB')
    mime = sniff_image(data)
    if mime is None:
        raise ValueError('a PNG, JPEG, GIF, WebP or SVG picture is expected')
    return f'data:{mime};base64,' + base64.b64encode(data).decode('ascii')


def _read_data_url(value):
    m = _DATA_URL_RE.match(str(value or '').strip())
    if not m:
        raise ValueError('a picture is expected')
    try:
        data = base64.b64decode(re.sub(r'\s+', '', m.group(2)), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError('the picture could not be read') from None
    return to_data_url(data)   # re-encoded from the sniffed type: what was claimed does not count


def load_logos(data_dir):
    try:
        logos = json.loads((data_dir / 'milk-logos.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        keep_aside(data_dir / 'milk-logos.json')
        return {}
    return {k: v for k, v in logos.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(logos, dict) else {}


def save_logo(data_dir, name, image):
    with _LOCK:
        key = logo_key(name)
        if not key:
            raise ValueError('give the milk a name first')
        value = _read_data_url(image)
        logos = load_logos(data_dir)
        if key not in logos and len(logos) >= LOGO_MAX_COUNT:
            raise ValueError(f'at most {LOGO_MAX_COUNT} logos')
        logos[key] = value
        write_json(data_dir / 'milk-logos.json', logos)
        return {'name': key, 'logo': value}


def delete_logo(data_dir, name):
    with _LOCK:
        logos = load_logos(data_dir)
        if logos.pop(logo_key(name), None) is None:
            raise NotFound('no logo for this milk')
        write_json(data_dir / 'milk-logos.json', logos)
        return {'deleted': logo_key(name)}


# -- presets ---------------------------------------------------------------------------------------------------------------
def load_presets(data_dir):
    try:
        items = json.loads((data_dir / 'milk-settings.json').read_text(encoding='utf-8')).get('presets')
    except (OSError, ValueError, AttributeError):
        items = None
    return items if isinstance(items, list) and items else [dict(p) for p in DEFAULT_PRESETS]


def save_presets(data_dir, items):
    if not isinstance(items, list) or not 1 <= len(items) <= 8:
        raise ValueError('give 1 to 8 drinks')
    presets, seen = [], set()
    for item in items:
        name = _text(item.get('name') if isinstance(item, dict) else '', 30)
        if not name:
            raise ValueError('every drink needs a name')
        try:
            ml = int(round(float(item.get('ml'))))
        except (TypeError, ValueError):
            raise ValueError(f'{name}: the amount must be a number of ml') from None
        if not PRESET_ML[0] <= ml <= PRESET_ML[1]:
            raise ValueError(f'{name}: the amount must be {PRESET_ML[0]}-{PRESET_ML[1]} ml')
        slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'drink'
        if slug == 'other':
            slug = 'other-drink'
        base, n = slug, 2
        while slug in seen:
            slug, n = f'{base}-{n}', n + 1
        seen.add(slug)
        presets.append({'id': slug, 'name': name, 'ml': ml})
    with _LOCK:
        write_json(data_dir / 'milk-settings.json', {'presets': presets})
    return presets


# -- logging a drink ----------------------------------------------------------------------------------------------------------
SHOT_SERVINGS = 2   # a shot is a double: two cortados, or two cappuccinos


class NewCartonNeeded(Exception):
    """The drink needs milk from a sealed carton that nobody has opened: the caller asks the person (open it, or go without).
    `info` = {name, remaining_ml}."""

    def __init__(self, info):
        super().__init__('a new carton would have to be opened')
        self.info = info


def consume(data_dir, drink, ml=None, now=None, shot=None, servings=1, milk=None, total_ml=None, open_new=True, replace=None, prefer=None):
    """Log one drink: a preset id (with `ml`, this one time, the drink takes that amount instead of the preset's and keeps its name), or 'other' with ml. Taken from the open carton, then a sealed one of the same brand,
    then the one that expires first (_take_order); an expired carton is opened only when it is chosen (`prefer`);
    a drink larger than what is left takes the rest and the remainder from the next carton (two rows, one drink).
    With no milk at all the row has carton_id None, so the count of drinks stays right. `shot` ({id, ts}) ties the drink to a shot
    (Shot viewer); `servings` is how many of the drink it is (a shot: 2), each taking the preset's ml. `milk` (a carton name) takes the milk only from cartons of that name; what they cannot give is 'no milk'
    (carton_id None), never another brand. `total_ml` is the whole amount of the drink(s), typed by hand: it replaces `ml` x `servings`.
    `open_new`: True opens the next sealed carton when the open ones run out (the Milk page's way), None raises NewCartonNeeded before anything
    is written, False leaves sealed cartons sealed (what the open ones cannot give is 'no milk'). `replace` (a drink id) takes that drink back
    in the same step, so a question that is answered 'no' or never answered changes nothing. `prefer` (a carton id) is the sealed carton to open first when one has to be opened. Returns {drink_id, rows}."""
    with _LOCK:
        if drink == 'other':
            try:
                amount = int(round(float(ml)))
            except (TypeError, ValueError):
                raise ValueError('give the amount in ml') from None
            if not OTHER_ML[0] <= amount <= OTHER_ML[1]:
                raise ValueError(f'the amount must be {OTHER_ML[0]}-{OTHER_ML[1]} ml')
            name = 'Other'
        else:
            preset = next((p for p in load_presets(data_dir) if p['id'] == drink), None)
            if preset is None:
                raise ValueError('unknown drink')
            amount, name = preset['ml'], preset['name']
            if ml not in (None, ''):  # this one drink with another amount; the preset itself stays
                try:
                    amount = int(round(float(ml)))
                except (TypeError, ValueError):
                    raise ValueError('give the amount in ml') from None
                if not OTHER_ML[0] <= amount <= OTHER_ML[1]:
                    raise ValueError(f'the amount must be {OTHER_ML[0]}-{OTHER_ML[1]} ml')
        amount = float(total_ml) if total_ml is not None else amount * servings
        now = now or _now()
        log = load_log(data_dir)
        cartons, _ = _list_cartons(data_dir)
        dirty = {}   # the cartons that change, written once the drink is settled (a question asked on the way writes nothing)
        if replace:
            gone = {r.get('carton_id') for r in log if r.get('drink_id') == replace}
            log = [r for r in log if r.get('drink_id') != replace]
            for c in cartons:   # a carton the replaced drink had emptied is open again (as undo_drink does)
                if c['id'] in gone and c['status'] == 'empty' and c.get('emptied_by') == 'used' and left_ml({**c, 'status': 'open'}, log) >= EMPTY_BELOW_ML:
                    c.update(status='open', emptied_at='', emptied_by='')
                    dirty[c['id']] = c
        order = _take_order([c for c in cartons if not milk or c['name'] == milk], log, now.date())
        if prefer:   # the sealed carton the person chose is opened before the others
            order.sort(key=lambda c: c['id'] != prefer and c['status'] == 'sealed')
        drink_id, rows, remaining = _new_id('drink'), [], float(amount)
        tie = ({'shot_id': shot['id'], 'shot_ts': shot['ts']} if shot else {}) | ({'servings': servings} if servings != 1 else {}) | ({'milk': milk} if milk else {})
        for carton in order:
            if remaining <= 0:
                break
            have = left_ml(carton, log + rows)
            if have < EMPTY_BELOW_ML:
                carton.update(status='empty', emptied_at=utc_now(), emptied_by='used')
                dirty[carton['id']] = carton
                continue
            if carton['status'] == 'sealed':
                if open_new is None:
                    raise NewCartonNeeded({'name': carton['name'], 'remaining_ml': round(remaining, 1),
                                           'cartons': [{'id': c['id'], 'name': c['name'], 'volume_ml': c['volume_ml'], 'expires_on': c.get('expires_on') or '', 'expired': _expired(c, now.date())}
                                                       for c in order if c['status'] == 'sealed']})
                if not open_new or (carton['id'] != prefer and _expired(carton, now.date())):
                    continue
                carton.update(status='open', opened_at=now.date().isoformat())
            take = min(remaining, have)
            rows.append({'id': f'{drink_id}-{len(rows) + 1}', 'drink_id': drink_id, 'at': now.astimezone().isoformat(timespec='seconds'), 'drink': drink,
                         'name': name, 'ml': round(take, 1), 'carton_id': carton['id'], **tie})
            remaining -= take
            if have - take < EMPTY_BELOW_ML:
                carton.update(status='empty', emptied_at=utc_now(), emptied_by='used')
            dirty[carton['id']] = carton
        if remaining > 0:
            rows.append({'id': f'{drink_id}-{len(rows) + 1}', 'drink_id': drink_id, 'at': now.astimezone().isoformat(timespec='seconds'), 'drink': drink,
                         'name': name, 'ml': round(remaining, 1), 'carton_id': None, **tie})
        for carton in dirty.values():
            write_json(_carton_path(data_dir, carton['id']), carton)
        _save_log(data_dir, log + rows)
        return {'drink_id': drink_id, 'rows': rows}


_SHOT_ID_RE = re.compile(r'^[0-9A-Za-z_-]{1,40}$')


def shot_drinks(data_dir):
    """The drink tagged on each shot: {'<id>|<time>': {drink, name, ml, drink_id, milk, used}} (the Shot viewer's chips; milk = the brand chosen
    ('' = automatic), used = the cartons the milk really came from). A shot is its id and its time:
    a wiped machine reuses ids, and the older shot of that id is another shot."""
    names = {c['id']: c['name'] for c in _list_cartons(data_dir)[0]}
    found = {}
    for row in load_log(data_dir):
        if row.get('shot_id'):
            slot = found.setdefault(f"{row['shot_id']}|{row.get('shot_ts') or ''}", {'drink': row.get('drink'), 'name': row.get('name'), 'ml': 0.0,
                                                                                    'servings': row.get('servings', 1), 'drink_id': row.get('drink_id'), 'milk': row.get('milk') or '', 'used': ''})
            used = names.get(row.get('carton_id'))
            if used and used not in slot['used'].split(' + '):
                slot['used'] = f"{slot['used']} + {used}" if slot['used'] else used
            slot['ml'] = round(slot['ml'] + float(row['ml']), 1)
    return found


def shot_costs(data_dir):
    """What the milk of each tagged shot cost: {'<id>|<time>': {'cost': {currency: amount}, 'unpriced': bool}}. Milk without a priced carton
    is flagged, never counted as free."""
    cartons = {c['id']: c for c in _list_cartons(data_dir)[0]}
    found = {}
    for row in load_log(data_dir):
        if not row.get('shot_id'):
            continue
        slot = found.setdefault(f"{row['shot_id']}|{row.get('shot_ts') or ''}", {'cost': {}, 'unpriced': False})
        carton = cartons.get(row.get('carton_id'))
        if carton and carton.get('price') is not None:
            currency = carton.get('currency') or ''
            slot['cost'][currency] = round(slot['cost'].get(currency, 0) + carton['price'] / carton['volume_ml'] * float(row['ml']), 2)
        else:
            slot['unpriced'] = True
    return found


def brands(data_dir):
    """The milk names that still have a carton to take from (sealed or open), for the Shot viewer's Milk choice."""
    cartons, _ = _list_cartons(data_dir)
    return sorted({c['name'] for c in cartons if c['status'] != 'empty'}, key=str.lower)


SHOT_ML = (1, 2000)     # the milk of one shot, typed by hand


def set_shot_drink(data_dir, shot_id, shot_ts, drink, milk=None, total_ml=None, open_new=True, prefer=None):
    """Tag a shot with a drink (a preset id) or clear it (None / ''). A shot is two servings (a double): two cortados take 100 ml, two
    cappuccinos 170 ml, and count as two drinks. The drink takes its milk like any other; a changed tag
    gives the first drink back; the same tag again takes nothing twice. `milk` is the carton name to take it from ('' = automatic).
    `total_ml` (typed by hand, Shot viewer -> Edit) is the shot's whole milk instead of the preset's: another amount than the tagged one
    gives the first drink back and takes the new one; None keeps what is tagged (a typed amount stays until another drink is chosen).
    `open_new` (see consume): None raises NewCartonNeeded when the milk would have to come from a sealed carton, and then nothing has changed.
     A shot is its id and its time (a wiped machine reuses ids).
    Never written to the GaggiMate."""
    with _LOCK:
        shot_id, shot_ts = str(shot_id or ''), str(shot_ts or '')
        if not _SHOT_ID_RE.match(shot_id):
            raise ValueError('invalid shot id')
        if not shot_ts and drink:
            raise ValueError('the shot needs its time')
        if total_ml in (None, ''):
            total_ml = None
        else:
            try:
                total_ml = round(float(total_ml), 1)
            except (TypeError, ValueError):
                raise ValueError('give the milk in ml') from None
            if not SHOT_ML[0] <= total_ml <= SHOT_ML[1]:
                raise ValueError(f'the milk must be {SHOT_ML[0]}-{SHOT_ML[1]} ml')
        current = shot_drinks(data_dir).get(f'{shot_id}|{shot_ts}')
        milk = _text(milk, 60) if milk else ''
        if current and current['drink'] == drink and current.get('milk', '') == milk and (total_ml is None or abs(current['ml'] - total_ml) < 0.05):
            return {'shot_id': shot_id, 'drink': drink, 'name': current['name'], 'servings': current['servings'], 'drink_id': current['drink_id'], 'milk': milk}
        if not drink:
            if current:   # the earlier drink of this shot goes back
                undo_drink(data_dir, current['drink_id'])
            return {'shot_id': shot_id, 'drink': None, 'name': None, 'servings': 0, 'drink_id': None}
        # the earlier drink of this shot goes back in the same step that takes the new one
        made = consume(data_dir, drink, shot={'id': shot_id, 'ts': shot_ts}, servings=SHOT_SERVINGS, milk=milk, total_ml=total_ml,
                       open_new=open_new, replace=current['drink_id'] if current else None, prefer=prefer)
        return {'shot_id': shot_id, 'drink': drink, 'name': made['rows'][0]['name'], 'servings': SHOT_SERVINGS, 'drink_id': made['drink_id'], 'milk': milk,
                'ml': round(sum(float(x['ml']) for x in made['rows']), 1)}


def undo_drink(data_dir, drink_id):
    """Remove every row of one drink; a carton the drink had emptied (not a manual 'Out of milk') is open again."""
    with _LOCK:
        log = load_log(data_dir)
        gone = [r for r in log if r.get('drink_id') == drink_id]
        if not gone:
            raise NotFound('drink not found')
        kept = [r for r in log if r.get('drink_id') != drink_id]
        for carton_id in {r['carton_id'] for r in gone if r.get('carton_id')}:
            try:
                carton = load_carton(data_dir, carton_id)
            except NotFound:
                continue
            if carton['status'] == 'empty' and carton.get('emptied_by') == 'used' and left_ml({**carton, 'status': 'open'}, kept) >= EMPTY_BELOW_ML:
                carton.update(status='open', emptied_at='', emptied_by='')
                write_json(_carton_path(data_dir, carton_id), carton)
        _save_log(data_dir, kept)
        return {'undone': drink_id, 'rows': len(gone)}


# -- the overview ----------------------------------------------------------------------------------------------------------------
def _local_day(at, tz):
    stamp = datetime.fromisoformat(str(at).replace('Z', '+00:00'))
    return (stamp.astimezone(tz) if tz else stamp.astimezone()).date()


def _monday(day):
    return day - timedelta(days=day.weekday())


def summarise(log, cartons, today, tz=None):
    """Consumption: ml a day for 14 days, the drinks by name, and every week (from its Monday) with milk, the oldest first: its ml, drinks
    and cost per currency (`drinks` there: how many drinks took priced milk). A carton without a price costs nothing here and its drinks
    are counted in `unpriced`, never shown as free."""
    by_id = {c['id']: c for c in cartons}
    days = {today - timedelta(days=i): 0.0 for i in range(13, -1, -1)}
    weeks, drinks, seen = {}, {}, set()   # seen: a drink from two cartons is two rows, counted once
    for row in log:
        day, ml, drink, name = _local_day(row['at'], tz), float(row['ml']), row.get('drink_id'), row.get('name') or 'Other'
        servings = row.get('servings', 1)   # how many drinks it was (a shot: 2)
        if day in days:
            days[day] += ml
        week = weeks.setdefault(_monday(day), {'ml': 0.0, 'count': 0, 'unpriced': 0, 'drinks': {}, 'cost': {}})
        kind = week['drinks'].setdefault(name, {'count': 0, 'ml': 0.0})
        week['ml'] += ml
        kind['ml'] += ml
        if drink not in seen:
            seen.add(drink)
            drinks[name] = drinks.get(name, 0) + servings
            week['count'] += servings
            kind['count'] += servings
        carton = by_id.get(row.get('carton_id'))
        priced = carton and carton.get('price') is not None
        key = (drink, (carton.get('currency') or '') if priced else None)
        if priced:
            slot = week['cost'].setdefault(key[1], {'amount': 0.0, 'drinks': 0})
            slot['amount'] += carton['price'] / carton['volume_ml'] * ml
        if key not in seen:
            seen.add(key)
            if priced:
                slot['drinks'] += servings
            else:
                week['unpriced'] += servings
    return {'days': [{'day': d.isoformat(), 'ml': round(v)} for d, v in days.items()],
            'weeks': [{'week': d.isoformat(), 'ml': round(w['ml']), 'count': w['count'], 'unpriced': w['unpriced'],
                       'drinks': {n: {'count': k['count'], 'ml': round(k['ml'])} for n, k in w['drinks'].items()},
                       'cost': {c: {'amount': round(v['amount'], 2), 'drinks': v['drinks']} for c, v in w['cost'].items()}} for d, w in sorted(weeks.items())],
            'drinks': [{'name': n, 'count': c} for n, c in sorted(drinks.items(), key=lambda kv: (-kv[1], kv[0]))],
            'drink_count': sum(drinks.values())}


def overview(data_dir, today=None, tz=None):
    """GET /api/milk: the cartons (open first, then sealed by expiry, then the empty ones, newest first), the presets,
    the newest log rows, the carton opened next and the summary."""
    today = today or (datetime.now(tz) if tz else datetime.now().astimezone()).date()
    log = load_log(data_dir)
    cartons, broken = _list_cartons(data_dir)
    shown = []
    for c in sorted((c for c in cartons if c['status'] != 'empty'), key=_pick_order) + sorted(
            (c for c in cartons if c['status'] == 'empty'), key=lambda c: c.get('emptied_at') or '', reverse=True):
        left = left_ml(c, log)
        shown.append({**c, 'left_ml': round(left), 'used_ml': round(used_ml(log, c['id'])),
                      'expired': _expired(c, today)})
    types = {}
    for c in shown:
        slot = types.setdefault(c['name'], {'name': c['name'], 'full': 0, 'started': 0, 'empty': 0, 'left_ml': 0, 'volume_ml': 0, 'cartons': []})
        slot['cartons'].append({'id': c['id'], 'status': c['status'], 'left_ml': c['left_ml'], 'volume_ml': c['volume_ml'], 'expired': c['expired']})
        if c['status'] == 'empty':
            slot['empty'] += 1
        else:
            slot['full' if c['status'] == 'sealed' else 'started'] += 1
            slot['left_ml'] += c['left_ml']
            slot['volume_ml'] += c['volume_ml']
    following = next((c for c in _take_order(cartons, log, today) if c['status'] == 'sealed' and not _expired(c, today)), None)   # the carton the next drink opens when the open one runs out
    return {'cartons': shown, 'next': following and {k: following.get(k) for k in ('id', 'name', 'expires_on')}, 'types': sorted(types.values(), key=lambda x: x['name'].lower()), 'broken': broken, 'presets': load_presets(data_dir), 'logos': load_logos(data_dir), 'log': list(reversed(log))[:LOG_SHOWN],
            'summary': summarise(log, cartons, today, tz)}
