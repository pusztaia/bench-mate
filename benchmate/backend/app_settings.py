"""App settings in data/settings.json: the machine address, your location (places.json), the currency and the AI order."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import threading
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

import gemini_client
from common import write_json


_HOST_RE = re.compile(r'^(?:https?://)?[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?(?::\d{1,5})?/?$')


def load_settings(data_dir):
    """App settings saved from the Diagnose page (data/settings.json); {} when none."""
    try:
        data = json.loads((data_dir / 'settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


_LOCK = threading.Lock()


def _save_setting(data_dir, key, value):
    with _LOCK:   # one read-modify-write at a time: two saves must not lose each other
        settings = load_settings(data_dir)
        if value is None:
            settings.pop(key, None)
        else:
            settings[key] = value
        write_json(data_dir / 'settings.json', settings)
        return value


def _on_the_internet(host):
    """Does the address, or anything its name resolves to, lie on the public internet? A name that does not resolve now (the machine is off) does not."""
    try:
        infos = socket.getaddrinfo(urlsplit(host if '//' in host else '//' + host).hostname, None, type=socket.SOCK_STREAM)
        return any(ipaddress.ip_address(info[4][0].split('%')[0]).is_global for info in infos)
    except (OSError, ValueError):   # UnicodeError is a ValueError
        return False


def save_machine_host(data_dir, host):
    """Store the GaggiMate address every page uses (Settings)."""
    host = str(host or '').strip()
    if not _HOST_RE.match(host):
        raise ValueError('enter the GaggiMate address as an IP or host name, e.g. gaggimate.local or 192.168.1.50')
    if _on_the_internet(host):
        raise ValueError('the GaggiMate address must be on your own network')
    return _save_setting(data_dir, 'gaggimate_host', host.rstrip('/'))


def proxy_enabled(data_dir):
    """Is the GaggiMate's own interface served through BenchMate (Settings -> GaggiMate)? Off until switched on."""
    value = load_settings(data_dir).get('gaggimate_proxy')
    return bool(isinstance(value, dict) and value.get('enabled') is True)


def save_proxy(data_dir, enabled):
    if not isinstance(enabled, bool):
        raise ValueError('enabled must be true or false')
    _save_setting(data_dir, 'gaggimate_proxy', {'enabled': enabled})
    return enabled


PLACES_FILE = Path(__file__).resolve().parents[1] / 'web' / 'places.json'  # Natural Earth cities: country -> [city, lat, lon, capital]
_PLACES = None


def _places():
    global _PLACES
    if _PLACES is None:
        _PLACES = json.loads(PLACES_FILE.read_text(encoding='utf-8'))['countries']
    return _PLACES


def _fold_name(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(text)) if not unicodedata.combining(c)).casefold().strip()


def resolve_place(country, city=''):
    """{country, city, lat, lon} for a country and (optionally) one of its cities in places.json; no city = its
    capital (or its largest city). Names match without case and accents ('gyor' finds Győr)."""
    places = _places()
    want = _fold_name(country)
    name = next((c for c in places if _fold_name(c) == want), None)
    if name is None:
        raise ValueError(f'"{country}" is not in the country list: pick one of the suggestions')
    rows = places[name]
    if str(city or '').strip():
        row = next((r for r in rows if _fold_name(r[0]) == _fold_name(city)), None)
        if row is None:
            raise ValueError(f'"{city}" is not in the city list of {name}: pick a listed city nearby')
    else:
        row = rows[0]
    return {'country': name, 'city': row[0], 'lat': row[1], 'lon': row[2]}


def save_home_location(data_dir, location):
    """Settings -> BenchMate: {country, city} (city optional: then the capital); None/empty removes it.

    Only the start of the routes on the Beans world map; it is kept here and never sent anywhere.
    """
    location = location if isinstance(location, dict) else {}
    country = ' '.join(str(location.get('country') or '').split())[:80]
    if not country:
        return _save_setting(data_dir, 'home_location', None)
    return _save_setting(data_dir, 'home_location', resolve_place(country, ' '.join(str(location.get('city') or '').split())[:80]))


def save_currency(data_dir, value):
    """Settings -> BenchMate: the currency of a bean's price when the bean has none (the Beans page's cost per
    dose, and the editor's default for a new bean). Up to 8 characters ("HUF", "EUR", "Ft", "€"); empty removes it."""
    text = ' '.join(str(value or '').split())
    if len(text) > 8 or any(not (c.isalnum() or c in '€$£¥₽₺₹₩¢. ') for c in text):
        raise ValueError('the currency is a code or symbol of up to 8 characters, e.g. HUF or €')
    iso = len(text) == 3 and text.isascii() and text.isalpha()  # an ISO code is written in capitals ("huf" -> HUF)
    return _save_setting(data_dir, 'currency', text.upper() if iso else (text or None))


def save_ai_settings(data_dir, ai):
    """Settings -> AI: the services' order, which are off, their models and OmniRoute's address (never a key: the
    keys are host files). Checked by gemini_client.sanitise_settings, stored, and used from the next request on."""
    clean = gemini_client.sanitise_settings(ai)
    _save_setting(data_dir, 'ai', clean)
    gemini_client.set_settings(clean)
    return gemini_client.overview()


def home_location(settings):
    """The saved location, or None (also for the plain-text value of an earlier version)."""
    loc = settings.get('home_location')
    return loc if isinstance(loc, dict) and {'country', 'city', 'lat', 'lon'} <= loc.keys() else None
