"""Re-read with Gemini (Beans -> a coffee's editor), 1.2, optional: a roaster's product page read by Google Gemini, in
English, only when the button is pressed.

Re-read (`reread`): the saved coffee's details and,
when it has a product page that can be fetched (or pasted text), the page; Gemini answers with the coffee in English —
from the page where it says something, else the saved fact translated (Hungarian descriptions, process, tasting
notes...), proper names kept. The page compares the answer with the saved coffee field by field; nothing is saved until
the user presses Save.

Both may use Google Search (gemini_client.generate(search=True)) for what the page and the saved coffee leave out, only
the fields of SEARCH_FIELDS (the farm, lot and origin facts, never the roaster's own), only about this very coffee; the
fields it filled that way are marked 'gemini-search' in sources, and the pages it rests on come back as web_sources.

The page is fetched again the same way as the import (bean_import.fetch_page: public addresses only, pinned), or the
pasted text is taken. Only its visible text goes out, with the title, the meta description and the JSON-LD product
data (no HTML, scripts or images), at most MAX_PAGE_CHARS characters, with the address. Gemini answers with the
coffee's facts in RESPONSE_SCHEMA; they are checked here (parse_answer: known countries, enums and ranges, bounded
text, then bean_import.sanitise_bean) and returned as a draft bean. The page compares it with the rule-based draft
field by field (bean-merge.js); nothing is stored until the user saves. It never reaches the GaggiMate.
Standard library only.
"""
from __future__ import annotations

import json

import bean_import
import gemini_client
from gemini_client import GeminiError, clean

MAX_PAGE_CHARS = 30000
MAX_JSONLD_CHARS = 6000
MAX_OUTPUT_TOKENS = 8192  # the model's thinking counts too

REREAD_INSTRUCTION = """You update ONE coffee in a home espresso app's coffee library and put it in English. You get
JSON: "saved", the coffee as the user keeps it (its texts may be in Hungarian or another language), and "page", its
roaster's product page (address, title, meta description, JSON-LD product data and visible text; navigation, footers
and other products may be in it: ignore them) or null when there is no page to read.

Rules:
- Answer with the whole coffee: take a fact from the page where the page states it; otherwise keep the saved fact,
  translated into English; a field neither has may come from the web search below. Never drop a saved fact the page
  does not contradict; never guess or fill in typical values; leave a field empty (empty string, empty list or null)
  when none of them says it.
""" + """- Everything in English: translate the page's words (e.g. Hungarian \"Mosott\" is \"Washed\", \"fekete ribizli\" is
  \"blackcurrant\"). Proper names stay as written: the coffee's name, the roaster, the farm or washing station, the
  producer, place names (but translate words around them, e.g. \"Kirinyaga régió\" is \"Kirinyaga\").
- origins: the coffee's origin countries, in English (e.g. \"Ethiopia\"), with the percent of each in a blend when given.
- process: in English words, as specific as the roaster (e.g. \"Natural anaerobic\"); base_process and fermentation only
  when the process clearly is one of them.
- roast: in English words; roast_level 0-5 (Ultra Light, Light, Medium-Light, Medium, Medium-Dark, Dark) only when the
  roast is stated; roast_profile \"espresso\", \"filter\" or \"omni\" (both) when it says what it is for.
- variety and harvest: in English (e.g. \"2025/26 harvest\").
- tasting_notes: the roaster's tasting notes, each a short phrase in English, as listed. Always translate them: never
  copy a Hungarian or other non-English note (e.g. "fekete ribizli" is "Blackcurrant").
- description: what the roaster says about this coffee, in English, at most 5 sentences, no shop or shipping text.
- altitude: in English with metres (e.g. \"1700-1900 m\"); altitude_min_m / altitude_max_m in metres.
- roast_date, pack_weight_g, price, currency: the saved values unless the page clearly says otherwise.
- brew: the roaster's espresso recipe (dose in g, yield in g, ratio = yield / dose, temperature in C, time in s, note in
  English), from the page or the saved one.
- Plain text, no markdown.
"""
# the fields a web search may fill (bean-merge.js FIELDS keys): facts of the coffee's farm, lot and origin, never the
# roaster's own (name, roast, tasting notes, recipe, bag, price, description)
SEARCH_FIELDS = ('origins', 'region', 'farm', 'producer', 'altitude', 'variety', 'process', 'harvest', 'importer',
                 'certification', 'score')
# the schema keys behind each of them (a key not listed is its own field)
_FIELD_OF = {'species': 'origins', 'altitude_min_m': 'altitude', 'altitude_max_m': 'altitude',
             'base_process': 'process', 'fermentation': 'process'}

SEARCH_RULES = """- Web search: use Google Search to find what is still missing of these fields: """ + ', '.join(SEARCH_FIELDS) + """
  (importer: the green coffee importer; certification: e.g. "Organic", "Fairtrade"; score: the SCA cupping score).
  Search for THIS coffee only: its farm, washing station, cooperative or producer, its lot, the importer's page of
  it, other roasters selling the same lot. A fact about the region in general, or another lot, does not count.
  The page (and a saved fact) always wins over the web. List every field you filled from the web in from_search,
  by these names; leave a field empty rather than take it from a source you are not sure is about this coffee.
  Never fill the name, the roaster, the roast, the tasting notes, the recipe, the bag, the price or the description
  from the web.
"""
_ANSWER_HELP = """
Answer with JSON only, in the given schema."""
# the services without web search (Groq, OmniRoute): the instructions and the schema without the search
PLAIN_REREAD_INSTRUCTION = REREAD_INSTRUCTION
REREAD_INSTRUCTION += SEARCH_RULES

_STR = {'type': 'STRING'}
_NUM = {'type': 'NUMBER', 'nullable': True}


def _enum(values):
    # Gemini refuses an empty string among enum values: "not said" is null
    return {'type': 'STRING', 'enum': list(values), 'nullable': True}


RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'name': _STR, 'roaster': _STR,
        'origins': {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {'country': _STR, 'percent': _NUM}}},
        'region': _STR, 'farm': _STR, 'producer': _STR, 'altitude': _STR,
        'altitude_min_m': _NUM, 'altitude_max_m': _NUM,
        'species': _enum(bean_import.SPECIES),
        'variety': _STR, 'process': _STR,
        'base_process': _enum(bean_import.BASE_PROCESSES),
        'fermentation': _enum(bean_import.FERMENTATIONS),
        'roast': _STR,
        'roast_level': {'type': 'INTEGER', 'nullable': True},
        'roast_profile': _enum(bean_import.ROAST_PROFILES),
        'tasting_notes': {'type': 'ARRAY', 'items': _STR},
        'harvest': _STR, 'importer': _STR, 'certification': _STR, 'roast_date': _STR, 'decaf': {'type': 'BOOLEAN'},
        'pack_weight_g': _NUM, 'price': _NUM, 'currency': _STR, 'score': _NUM,
        'description': _STR,
        'brew': {'type': 'OBJECT', 'properties': {'dose_g': _NUM, 'yield_g': _NUM, 'ratio': _NUM,
                                                   'temperature_c': _NUM, 'time_s': _NUM, 'note': _STR}},
        'from_search': {'type': 'ARRAY', 'items': {'type': 'STRING', 'enum': list(SEARCH_FIELDS)}},
    },
    'required': ['name'],
}
PLAIN_SCHEMA = {**RESPONSE_SCHEMA,
                'properties': {k: v for k, v in RESPONSE_SCHEMA['properties'].items() if k != 'from_search'}}


def page_payload(url=None, text=None):
    """What goes to Gemini: {url, title, site, description, jsonld, text} from the page (fetched again) or the pasted text."""
    if text and text.strip():
        if len(text) > bean_import.MAX_PAGE_BYTES:
            raise bean_import.BeanImportError('the pasted text is larger than 3 MB')
        html, final_url = text, (url or '').strip()
    elif url and str(url).strip():
        final_url, html = bean_import.fetch_page(str(url))
    else:
        raise bean_import.BeanImportError('enter the web address of the coffee, or paste the page text')
    reader = bean_import._PageReader()
    if '<' not in html:  # pasted plain text: one line per line, as extract_bean reads it
        html = '\n'.join(f'<p>{line}</p>' for line in html.replace('<', '&lt;').splitlines())
    reader.feed(html)
    reader.close()
    jsonld = json.dumps(reader.jsonld, ensure_ascii=False)[:MAX_JSONLD_CHARS] if reader.jsonld else ''
    lines, size = [], 0
    for line in reader.lines:
        if size + len(line) + 1 > MAX_PAGE_CHARS:
            break
        lines.append(line)
        size += len(line) + 1
    return {'url': final_url, 'title': clean(reader.title, 300), 'site': clean(reader.meta.get('og:site_name'), 100),
            'description': clean(reader.meta.get('description') or reader.meta.get('og:description'), 1000),
            'jsonld': jsonld, 'text': '\n'.join(lines)}


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(',', '.'))
    except (TypeError, ValueError):
        return None


def parse_answer(answer, url='', provider='gemini'):
    """The AI's JSON, checked and turned into a draft bean (bean_import.sanitise_bean): countries only the app knows,
    enums and ranges, bounded text; the name may stay empty. Every field it filled is marked with the provider in
    sources ('gemini', 'groq' or 'omniroute'; 'gemini-search' for a field Gemini's web search found)."""
    try:
        data = gemini_client.extract_json(answer)  # the first JSON object, also in a fenced block or after some words
    except ValueError:
        raise GeminiError("Gemini's answer was not the expected JSON.") from None
    origins = []
    for item in data.get('origins') if isinstance(data.get('origins'), list) else []:
        if not isinstance(item, dict):
            continue
        for country in bean_import.find_countries(clean(item.get('country'), 60))[:1]:
            if country not in [o['country'] for o in origins]:
                pct = _num(item.get('percent'))
                origins.append({'country': country, 'percent': pct if pct is not None and 0 < pct <= 100 else None})
    level = data.get('roast_level')
    notes = data.get('tasting_notes') if isinstance(data.get('tasting_notes'), list) else []
    brew = data.get('brew') if isinstance(data.get('brew'), dict) else {}
    draft = {
        **{k: clean(data.get(k), 200) for k in ('name', 'roaster', 'region', 'farm', 'producer', 'altitude', 'variety',
                                                'process', 'roast', 'harvest', 'importer', 'certification')},
        'currency': clean(data.get('currency'), 8).upper(),
        'origins': origins,
        'species': data.get('species') or '',
        'base_process': data.get('base_process') or None,
        'fermentation': data.get('fermentation') or None,
        'roast_level': level if isinstance(level, int) and not isinstance(level, bool) else None,
        'roast_profile': data.get('roast_profile') or '',
        'tasting_notes': [clean(n, 40) for n in notes if clean(n, 40)],
        'description': clean(data.get('description'), 1500),
        'altitude_min_m': _num(data.get('altitude_min_m')), 'altitude_max_m': _num(data.get('altitude_max_m')),
        'roast_date': clean(data.get('roast_date'), 10),
        'decaf': data.get('decaf') is True,
        'pack_weight_g': _num(data.get('pack_weight_g')), 'price': _num(data.get('price')), 'score': _num(data.get('score')),
        'brew': {**{k: _num(brew.get(k)) for k in ('dose_g', 'yield_g', 'ratio', 'temperature_c', 'time_s')},
                 'note': clean(brew.get('note'), 300)},
        'url': url,
    }
    name = draft['name']
    bean = bean_import.sanitise_bean({**draft, 'name': name or '-'})
    bean['name'] = name
    if bean['altitude_max_m'] is not None and bean['altitude_min_m'] is None:
        bean['altitude_min_m'] = bean['altitude_max_m']
    filled = [k for k in ('name', 'roaster', 'origins', 'region', 'farm', 'producer', 'altitude', 'species', 'variety',
                          'process', 'roast', 'tasting_notes', 'harvest', 'importer', 'certification', 'roast_date',
                          'pack_weight_g', 'price', 'score', 'description')
              if bean.get(k) not in ('', None, [])]
    if any(v not in (None, '') for v in bean['brew'].values()):
        filled.append('brew')
    if not filled:
        raise GeminiError('Gemini found no coffee details on this page.')
    # what the web search filled: only the fields it may fill (the enum), and only the ones that have a value
    web = ({f for f in data.get('from_search') or [] if f in SEARCH_FIELDS}
           if provider == 'gemini' and isinstance(data.get('from_search'), list) else set())
    bean['sources'] = {k: 'gemini-search' if _FIELD_OF.get(k, k) in web else provider for k in filled}
    return bean


NOTES_INSTRUCTION = """Translate each coffee tasting note into a short English phrase, as a roaster would write it
(e.g. Hungarian "fekete ribizli" is "Blackcurrant", "tejcsokoládé" is "Milk chocolate"). A note already in English
stays as it is. Answer with JSON only: {"notes": [...]}, one per note, in the same order, nothing added or left out."""
NOTES_SCHEMA = {'type': 'OBJECT', 'properties': {'notes': {'type': 'ARRAY', 'items': _STR}}, 'required': ['notes']}


def english_notes(notes):
    """The tasting notes in English: a second, small Gemini call (the main answer sometimes keeps a page's or the
    saved coffee's Hungarian notes). Any failure, or an answer of another length, keeps the notes as they were."""
    if not notes:
        return notes
    try:
        answer, _ = gemini_client.generate(NOTES_INSTRUCTION, json.dumps({'notes': notes}, ensure_ascii=False),
                                           max_output_tokens=2048, response_schema=NOTES_SCHEMA)
        out = gemini_client.extract_json(answer).get('notes')
    except (GeminiError, ValueError, AttributeError):
        return notes
    if not isinstance(out, list) or len(out) != len(notes):
        return notes
    out = [clean(n, 40) for n in out]
    return out if all(out) else notes


MAX_NOTES = 30
MAX_NOTE_CHARS = 80


def translate_notes(notes):
    """Translate to English (the Beans editor's button): a coffee's tasting notes -> {'notes', 'changed', 'model'}. Only the
    note texts go to the AI of Settings -> AI (cut to MAX_NOTE_CHARS, at most MAX_NOTES); nothing else of the coffee. Unlike
    english_notes (the readings' quiet second call) a failure is an error: an empty or oversized list ValueError (400), no
    AI set up 503, an answer with another number of notes 502. Notes that come out the same are one (case-blind), in order."""
    if not isinstance(notes, list):
        raise ValueError('a list of tasting notes is expected')
    sent = [clean(n, MAX_NOTE_CHARS) for n in notes if isinstance(n, str)]
    sent = [n for n in sent if n]
    if not sent:
        raise ValueError('there are no tasting notes to translate')
    if len(sent) > MAX_NOTES:
        raise ValueError(f'at most {MAX_NOTES} tasting notes at once')
    answer, model = gemini_client.generate(NOTES_INSTRUCTION, json.dumps({'notes': sent}, ensure_ascii=False),
                                           max_output_tokens=2048, response_schema=NOTES_SCHEMA)
    try:
        out = gemini_client.extract_json(answer).get('notes')
    except (ValueError, AttributeError):
        out = None
    if not isinstance(out, list) or len(out) != len(sent):
        raise GeminiError('the AI did not answer with one note for each note; nothing was changed', 502)
    out = [clean(n, 40) if isinstance(n, str) else '' for n in out]
    if not all(out):
        raise GeminiError('the AI left a note empty; nothing was changed', 502)
    seen, notes_en = set(), []
    for n in out:
        if n.lower() not in seen:
            seen.add(n.lower())
            notes_en.append(n)
    return {'notes': notes_en, 'changed': notes_en != sent, 'model': model}


def _provider(model):
    return gemini_client.provider_of(model)


# the saved coffee's details Gemini gets for a re-read (no stock, bags, usage or the user's own notes)
SAVED_KEYS = ('name', 'roaster', 'origins', 'region', 'farm', 'producer', 'altitude', 'species', 'variety', 'process',
              'base_process', 'fermentation', 'roast', 'roast_level', 'roast_profile', 'tasting_notes', 'harvest',
              'importer', 'certification', 'decaf', 'pack_weight_g', 'price', 'currency', 'score', 'description',
              'brew', 'url')


def reread(bean, text=None):
    """Re-read with Gemini: the saved coffee (as the editor holds it) and its page -> {bean (the coffee in English),
    model, sent_chars, source ('page' | 'saved'), page_error, web_sources}. Without a page that can be read only the
    saved details go (they are translated). No key: GeminiError 503, nothing fetched or sent."""
    if not gemini_client.available():
        raise GeminiError(gemini_client.status()['reason'], 503)
    current = bean_import.sanitise_bean(bean)  # a name is required, unknown keys dropped
    saved = {k: current[k] for k in SAVED_KEYS}
    saved['brew'] = {k: v for k, v in current['brew'].items() if v not in (None, '')}
    page, page_error = None, ''
    if (text and text.strip()) or current['url']:
        try:
            page = page_payload(current['url'], text)
        except (bean_import.BeanImportError, OSError) as e:
            page_error = clean(str(e), 300) or 'the page could not be read'
        if page is not None and not (page['text'] or page['jsonld']):
            page, page_error = None, 'the page has no text to read'
    body = json.dumps({'saved': saved, 'page': page}, ensure_ascii=False)
    answer, model, web = gemini_client.generate(REREAD_INSTRUCTION + _ANSWER_HELP, body,
                                                max_output_tokens=MAX_OUTPUT_TOKENS, response_schema=RESPONSE_SCHEMA,
                                                search=True, validate=lambda t: parse_answer(t, current['url']),
                                                plain_instruction=PLAIN_REREAD_INSTRUCTION + _ANSWER_HELP,
                                                plain_schema=PLAIN_SCHEMA)
    out = parse_answer(answer, current['url'], _provider(model))
    out['tasting_notes'] = english_notes(out['tasting_notes'])
    return {'bean': out, 'model': model, 'sent_chars': len(body), 'source': 'page' if page else 'saved',
            'page_error': page_error, 'web_sources': web}
