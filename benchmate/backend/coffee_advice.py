"""Coffee advice (Inventory -> Beans): the owner's ratings of their coffees (1-10 and the optional taste aspects) and the
coffees' properties, with the roasters the owner typed in, to an AI (Gemini with Google Search for products, else the
next service of Settings -> AI) for what to look for next and which products to buy. Sent: properties and ratings only
(no price, pack size, bags, usage, shots, no address). Only on the button. The checked answer is kept in
data/coffee-advice/last.json, the roaster list in roasters.json. It never reaches the GaggiMate. Standard library only.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import bean_import
import gemini_client
from gemini_client import GeminiError, clean, extract_json
from common import write_json

MIN_RATED = 3
MAX_BEANS = 50
MAX_ROASTERS = 20
MAX_PRODUCTS = 6
MAX_LIST = 6          # look_for / avoid items
MAX_SEARCH_VALUES = 6  # values per field of search_for
SEARCH_LISTS = ('countries', 'regions', 'processes', 'fermentations', 'varieties', 'roasts', 'notes', 'avoid')
MAX_OUTPUT_TOKENS = 8192
TEMPERATURE = 0.3
ROASTERS_FILE, LAST_FILE = 'roasters.json', 'last.json'

INSTRUCTION = """You advise an espresso drinker what coffee to buy next. Input (JSON): "rated" = the coffees the drinker
rated, best first: rating 1-10 (their own overall mark: 10 = loved it), the coffee's properties (origins, region, producer,
farm, variety, process, base_process, fermentation, roast, roast_profile, altitude, tasting_notes, roaster_score = the
roaster's own cupping score 0-100, NOT the drinker's taste) and optional "aspects": the drinker's own 1-10 marks of how
STRONG acidity, body, sweetness, bitterness, aftertaste or balance seemed (10 = very acidic / full / sweet / bitter), not
how good they were; an aspect that is not listed was left unfilled: it says nothing, do not read it as low. "unrated" =
coffees they have but did not rate (no taste information). "roasters" = the roasters the drinker buys from (name, website).

Rules:
- Learn from the high AND the low ratings: what the highest-rated coffees share is what to look for; what the lowest share
  is what to avoid. Name the pattern (origin, process, roast, notes, aspects), never a single coffee as proof, and say how
  many coffees it rests on.
- If the ratings are all alike, or there are few of them, or no pattern shows, say so plainly in "caveat" and in the
  headline ("little to go on") instead of inventing a taste. Never invent ratings or properties.
- "search_for": what the drinker can type into a roaster's search or filter, from the ratings only: countries, regions (growing
  areas), processes (Washed, Natural, Honey...), fermentations (e.g. Anaerobic), varieties, roasts (Light, Omni...), altitude
  (one range as text), notes (flavours) and "avoid" (values of those fields to stay away from). Short plain words, at most 6 per
  list. Leave a list empty (and altitude "") when the ratings do not support it; never fill a field to look complete.
- "look_for" and "avoid": at most 6 each, a short trait and a "why" that points to the ratings.
- "products": only coffees you actually found on the websites of the listed roasters with the search tool, each with that
  page's address (the link must be on the roaster's own website, never a shop or a marketplace). Never a roaster that is not listed, never a made-up coffee or address. When unsure leave the list empty
  and say so in "caveat". Stock and prices change: say that the drinker should check the page.
- Answer in English, short and concrete."""

PLAIN_INSTRUCTION = INSTRUCTION + """
- No web search is available now: leave "products" empty and say in "caveat" that products need the search."""

_ANSWER_HELP = """

Answer with ONLY this JSON: {"headline": "one line", "summary": "two or three sentences on the pattern", "search_for": {"countries": ["..."],
"regions": ["..."], "processes": ["..."], "fermentations": ["..."], "varieties": ["..."], "roasts": ["..."], "altitude": "1700-2000 m",
"notes": ["..."], "avoid": ["..."]}, "look_for": [{"trait": "...",
"why": "..."}], "avoid": [{"trait": "...", "why": "..."}], "products": [{"name": "...", "roaster": "a listed roaster", "url":
"https://...", "why": "..."}], "confidence": "low|medium|high", "caveat": "what is uncertain"}"""

_ITEM = {'type': 'OBJECT', 'properties': {'trait': {'type': 'STRING'}, 'why': {'type': 'STRING'}}, 'required': ['trait']}
RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'headline': {'type': 'STRING'}, 'summary': {'type': 'STRING'},
        'search_for': {'type': 'OBJECT', 'properties': {**{k: {'type': 'ARRAY', 'items': {'type': 'STRING'}} for k in SEARCH_LISTS},
                                                       'altitude': {'type': 'STRING'}}},
        'look_for': {'type': 'ARRAY', 'items': _ITEM}, 'avoid': {'type': 'ARRAY', 'items': _ITEM},
        'products': {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {
            'name': {'type': 'STRING'}, 'roaster': {'type': 'STRING'}, 'url': {'type': 'STRING'}, 'why': {'type': 'STRING'}},
            'required': ['name', 'roaster', 'url']}},
        'confidence': {'type': 'STRING'}, 'caveat': {'type': 'STRING'},
    },
    'required': ['headline', 'look_for'],
}


def _text(v, limit):
    return clean(v, limit) if isinstance(v, str) else ''


def clean_roasters(items):
    """[{name, url}]: a name (60) and an http(s) address (or none); no duplicates by name; at most MAX_ROASTERS."""
    out, seen = [], set()
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        name, url = _text(it.get('name'), 60), _text(it.get('url'), 300)
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({'name': name, 'url': url if url.lower().startswith(('http://', 'https://')) else ''})
    return out[:MAX_ROASTERS]


def _read(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def load_roasters(dir_):
    data = _read(Path(dir_) / ROASTERS_FILE, {})
    return clean_roasters(data.get('roasters') if isinstance(data, dict) else None)


def save_roasters(dir_, items):
    if not isinstance(items, list):
        raise ValueError('roasters must be a list')
    roasters = clean_roasters(items)
    write_json(Path(dir_) / ROASTERS_FILE, {'roasters': roasters})
    return roasters


def load_last(dir_):
    rec = _read(Path(dir_) / LAST_FILE, None)
    return rec if isinstance(rec, dict) else None


def _rated(beans):
    return sorted((b for b in beans if isinstance(b.get('my_rating'), int) and not isinstance(b.get('my_rating'), bool)),
                  key=lambda b: (-b['my_rating'], b.get('name') or ''))


def ratings_key(beans):
    """The ratings and taste marks as one string: the page computes the same (coffee-advice.js ratingsKey), so it can tell the
    answer is outdated without asking."""
    rows = sorted(([b.get('id') or b.get('name'), b['my_rating'],
                    {k: v for k, v in sorted((b.get('my_aspects') or {}).items()) if isinstance(v, int)}] for b in _rated(beans)),
                  key=lambda r: str(r[0]))
    return json.dumps(rows, ensure_ascii=False, separators=(',', ':'))


def _origins(bean):
    return [o['country'] for o in bean.get('origins') or [] if isinstance(o, dict) and o.get('country')]


def _one(bean):
    level = bean.get('roast_level')
    row = {'name': bean.get('name') or '', 'roaster': bean.get('roaster') or '', 'rating': bean['my_rating'],
           'origins': _origins(bean), 'region': bean.get('region') or '', 'producer': bean.get('producer') or '',
           'farm': bean.get('farm') or '', 'variety': bean.get('variety') or '', 'process': bean.get('process') or '',
           'base_process': bean.get('base_process') or '', 'fermentation': bean.get('fermentation') or '',
           'roast': bean_import.ROAST_LABELS[level] if isinstance(level, int) and 0 <= level < len(bean_import.ROAST_LABELS) else '',
           'roast_profile': bean.get('roast_profile') or '', 'altitude': bean.get('altitude') or '',
           'tasting_notes': list(bean.get('tasting_notes') or [])[:20], 'roaster_score': bean.get('score')}
    row = {k: v for k, v in row.items() if v not in ('', None, [])}
    aspects = {k: v for k, v in (bean.get('my_aspects') or {}).items() if k in bean_import.ASPECTS and isinstance(v, int)}
    if aspects:
        row['aspects'] = aspects
    return row


def build_context(beans, roasters):
    """What goes to the AI: the rated coffees' properties and marks (best first, at most MAX_BEANS), the others by name,
    the roasters. Never price, pack size, bags, usage or shots."""
    rated = _rated(beans)[:MAX_BEANS]
    rated_ids = {id(b) for b in _rated(beans)}
    unrated = [{'name': b.get('name') or '', 'roaster': b.get('roaster') or ''} for b in beans if id(b) not in rated_ids][:MAX_BEANS]
    return {'rated': [_one(b) for b in rated], 'unrated': unrated, 'roasters': clean_roasters(roasters)}


def _values(raw):
    """Short distinct strings (no case-only duplicates), at most MAX_SEARCH_VALUES."""
    out, seen = [], set()
    for v in raw if isinstance(raw, list) else []:
        t = _text(v, 60)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:MAX_SEARCH_VALUES]


def _search_for(raw):
    """What to type into a roaster's search: only the known fields, only those with something in them."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: _values(raw.get(k)) for k in SEARCH_LISTS}
    out['altitude'] = _text(raw.get('altitude'), 40)
    return {k: v for k, v in out.items() if v}


def _items(raw):
    out = []
    for it in raw if isinstance(raw, list) else []:
        if isinstance(it, dict) and _text(it.get('trait'), 120):
            out.append({'trait': _text(it['trait'], 120), 'why': _text(it.get('why'), 240)})
    return out[:MAX_LIST]


def _host(url):
    try:
        host = (urlsplit(url).hostname or '').lower()
    except ValueError:
        return ''
    return host[4:] if host.startswith('www.') else host


def site_mark(url, site):
    """'ok': the link is on the roaster's own website (that host or a subdomain of it); 'other': it is somewhere else;
    'unchecked': no website was given for the roaster, so there is nothing to compare with."""
    want = _host(site)
    if not want:
        return 'unchecked'
    got = _host(url)
    return 'ok' if got and (got == want or got.endswith('.' + want)) else 'other'


def parse_answer(text, roasters):
    """The checked answer. `roasters`: the saved list [{name, url}] (names alone also work: then no link can be compared).
    Products: only of a listed roaster, with an http(s) address, at most MAX_PRODUCTS; each carries `site` (see site_mark),
    a link that is not on the roaster's website is shown, marked, not left out. GeminiError when there is nothing to show."""
    data = extract_json(text)
    if not isinstance(data, dict):
        raise GeminiError('The AI did not answer with the expected JSON.')
    listed = {(r['name'] if isinstance(r, dict) else r).lower(): (r.get('url') if isinstance(r, dict) else '') or '' for r in roasters}
    products = []
    for p in data.get('products') if isinstance(data.get('products'), list) else []:
        if not isinstance(p, dict):
            continue
        url = _text(p.get('url'), 400)
        name, roaster = _text(p.get('name'), 120), _text(p.get('roaster'), 60)
        if name and roaster.lower() in listed and url.lower().startswith(('http://', 'https://')):
            products.append({'name': name, 'roaster': roaster, 'url': url, 'why': _text(p.get('why'), 240),
                             'site': site_mark(url, listed[roaster.lower()])})
    conf = _text(data.get('confidence'), 12).lower()
    out = {'headline': _text(data.get('headline'), 200), 'summary': _text(data.get('summary'), 800),
           'search_for': _search_for(data.get('search_for')), 'look_for': _items(data.get('look_for')), 'avoid': _items(data.get('avoid')), 'products': products[:MAX_PRODUCTS],
           'confidence': conf if conf in ('low', 'medium', 'high') else '', 'caveat': _text(data.get('caveat'), 400)}
    if not out['headline'] and not out['summary'] and not out['look_for'] and not out['search_for']:
        raise GeminiError('The AI gave an empty answer.')
    return out


def advise(advice_dir, beans_dir):
    """Ask the AI and keep the checked answer. ValueError (400): fewer than MIN_RATED rated coffees. GeminiError (503/502): no AI
    set up, or none answered (the last kept answer stays)."""
    beans = bean_import.list_beans(Path(beans_dir))
    rated = _rated(beans)
    if len(rated) < MIN_RATED:
        raise ValueError(f'rate at least {MIN_RATED} coffees first ({len(rated)} rated)')
    roasters = load_roasters(advice_dir)
    body = json.dumps(build_context(beans, roasters), ensure_ascii=False, separators=(',', ':'))
    if roasters:  # products need Google Search (Gemini); the other services answer without products
        text, model, web = gemini_client.generate(INSTRUCTION + _ANSWER_HELP, body, max_output_tokens=MAX_OUTPUT_TOKENS,
                                                  response_schema=RESPONSE_SCHEMA, temperature=TEMPERATURE, search=True, first='gemini',
                                                  validate=lambda t: parse_answer(t, roasters),
                                                  plain_instruction=PLAIN_INSTRUCTION + _ANSWER_HELP, plain_schema=RESPONSE_SCHEMA)
    else:
        text, model = gemini_client.generate(INSTRUCTION + _ANSWER_HELP, body, max_output_tokens=MAX_OUTPUT_TOKENS,
                                             response_schema=RESPONSE_SCHEMA, temperature=TEMPERATURE,
                                             validate=lambda t: parse_answer(t, roasters))
        web = []
    service = gemini_client.provider_of(model)
    rec = {'model': model, 'service': service, 'roasters_listed': bool(roasters), 'searched': bool(roasters) and service == 'gemini',
           'created_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ'), 'ratings_key': ratings_key(beans),
           'rated_count': len(rated), 'answer': parse_answer(text, roasters), 'web_sources': web if isinstance(web, list) else []}
    write_json(Path(advice_dir) / LAST_FILE, rec)
    return rec
