"""Reading coffee details out of a page or pasted text (split out of bean_import.py in 1.5.22).

Standard library only. `extract_bean` turns a roaster page's HTML (or pasted page text) into one flat, editable bean record: name, roaster, origin,
variety, process, altitude, tasting notes, roast level, harvest, weight, score, price. `import_bean` fetches a page and extracts it.

Sources, best first: schema.org JSON-LD ``Product`` (incl. ``additionalProperty``), label/value pairs from tables and definition lists, ``Label: value``
text (also several labels on one line, as in shop descriptions), and finally OpenGraph / meta tags. Labels are recognised in English and Hungarian
(accents ignored). Every value is plain text taken from the page; nothing is executed, and the UI escapes it before display."""
from __future__ import annotations

import json
import math
import re
import secrets
import unicodedata
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from page_fetch import BeanImportError, MAX_PAGE_BYTES, fetch_page


# The generator's vocabulary (profile-engine.js BASE_PROCESSING / FERMENTATIONS / ROAST_LABELS).
BASE_PROCESSES = ('Washed', 'Natural', 'Honey')


FERMENTATIONS = ('None', 'Anaerobic', 'Carbonic maceration')


ROAST_LABELS = ('Ultra Light', 'Light', 'Medium-Light', 'Medium', 'Medium-Dark', 'Dark')


ASPECTS = ('acidity', 'body', 'sweetness', 'bitterness', 'aftertaste', 'balance')  # the owner's taste marks (1-10, how strong)


def _score10(value):
    """An integer 1-10 (a whole float too), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        return None
    return int(value) if 1 <= int(value) <= 10 else None


# field -> label synonyms, lower-case and without accents. The longest matching synonym wins,
# so "brew method" beats "method" and "tasting notes" beats "notes".
FIELD_LABELS = {
    'country': ['country', 'country of origin', 'origin', 'origins', 'orszag', 'szarmazas', 'szarmazasi hely', 'szarmazasi orszag', 'eredet', 'pays', 'origen', 'origo'],
    'region': ['region', 'regio', 'terulet', 'area', 'district', 'province', 'departamento', 'zone', 'termoterulet'],
    'farm': ['farm', 'estate', 'finca', 'hacienda', 'fazenda', 'washing station', 'station', 'cooperative', 'coop', 'mill', 'birtok', 'ultetveny', 'farm neve'],
    'producer': ['producer', 'producers', 'farmer', 'grower', 'produced by', 'termelo', 'termelok', 'gazda', 'productor'],
    'variety': ['variety', 'varietal', 'varietals', 'varieties', 'cultivar', 'cultivars', 'fajta', 'fajtak', 'kavefajta', 'varians', 'variansok', 'varietas', 'variedad', 'botanical variety', 'species and varietal', 'species and variety', 'species & varietal',
                'faj es fajta'],
    'process': ['process', 'processing', 'processing method', 'process method', 'method', 'feldolgozas', 'feldolgozasi mod', 'feldolgozasi eljaras', 'eljaras', 'proceso', 'procesamiento'],
    'altitude': ['altitude', 'elevation', 'masl', 'grown at', 'growing altitude', 'height', 'tengerszint feletti magassag', 'magassag', 'fekves', 'termoterulet magassaga', 'termesztesi magassag', 'altitud'],
    'tasting_notes': ['tasting notes', 'tasting note', 'notes', 'flavour notes', 'flavor notes', 'flavours', 'flavors', 'cup notes', 'cup profile', 'cupping notes', 'taste', 'tastes like', 'we taste', 'izjegyek', 'izjegy', 'izek', 'izprofil', 'iz', 'aromak', 'aromajegyek', 'jegyek', 'notas', 'notas de cata'],
    'roast': ['roast', 'roast level', 'roast degree', 'roast profile', 'porkoles', 'porkolesi profil', 'porkoles profil', 'porkolesi fok', 'porkolesi szint', 'porkoles foka', 'porkoles merteke'],
    'harvest': ['harvest', 'harvest year', 'harvest season', 'crop', 'crop year', 'szuret', 'betakaritas', 'cosecha'],
    'weight': ['weight', 'net weight', 'size', 'bag size', 'package size', 'tomeg', 'netto tomeg', 'kiszereles', 'suly', 'peso'],
    'score': ['sca score', 'cupping score', 'score', 'q score', 'sca', 'pontszam', 'sca pontszam'],
    'brew_method': ['brew method', 'brew methods', 'recommended for', 'suitable for', 'best for', 'ideal for', 'brewing', 'ajanlott', 'ajanlott elkeszites', 'elkeszites', 'elkeszitesi mod'],
    'roast_date': ['roast date', 'roasted on', 'porkolesi datum', 'porkoles datuma', 'porkoles ideje', 'porkolesi ido', 'porkolve'],
    'importer': ['importer', 'imported by', 'green importer', 'importor'],
    'certification': ['certification', 'certifications', 'certified', 'tanusitvany', 'minosites'],
    # what the roast is meant for (espresso / filter / omni), e.g. a WooCommerce "Pörkölés típusa" variation
    'roast_for': ['roasted for', 'roast type', 'roast style', 'roast for', 'porkoles tipusa', 'porkolesi tipus',
                  'porkoles celja', 'ajanlott elkeszitesi mod'],
    # fermentation details ("fermentation: spontaneous / anaerobic 72 h") refine the process mapping
    'fermentation_note': ['fermentation', 'fermentation method', 'fermentation type', 'erjesztes', 'erjesztesi mod',
                          'fermentacio'],
    'species': ['species', 'coffee species', 'faj', 'kavefaj', 'bean type'],
    # a recipe block on the product page ("Dose: 19 grams", "Brew Ratio: 1:2") -> brew recommendation
    'brew_dose': ['dose', 'brew dose', 'coffee dose', 'dose in', 'adag', 'dozis', 'orlemeny mennyisege', 'bemeno',
                  'bemeno mennyiseg', 'orlemeny', 'be'],
    'brew_yield': ['yield', 'beverage weight', 'dose out', 'output', 'kifolyo mennyiseg', 'eszpresszo tomege', 'kijovo',
                   'kijovo mennyiseg', 'kifolyo', 'ki'],
    'brew_ratio': ['brew ratio', 'ratio', 'arany', 'kifolyasi arany'],
    'brew_temperature': ['brew temperature', 'water temperature', 'temperature', 'homerseklet', 'vizhomerseklet',
                         'fozesi homerseklet', 'vizhofok', 'hofok', 'viz'],
    'brew_recipe': ['recipe', 'espresso recipe', 'recept', 'espresso recept', 'receptura'],
    'brew_time': ['brew time', 'extraction time', 'shot time', 'time', 'extrakcios ido', 'kifolyasi ido', 'fozesi ido', 'ido'],
}


# Fields where a blend lists one value per component; all distinct values are kept.
MULTI_FIELDS = ('country', 'variety', 'producer', 'farm', 'process', 'region')


BLOCK_TAGS = {
    'address', 'article', 'aside', 'blockquote', 'br', 'dd', 'div', 'dl', 'dt', 'figcaption', 'footer',
    'form', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header', 'hr', 'li', 'main', 'nav', 'ol', 'p', 'pre',
    'section', 'table', 'tbody', 'td', 'tfoot', 'th', 'thead', 'tr', 'ul', 'option', 'summary', 'details',
}


SKIP_TAGS = {'script', 'style', 'noscript', 'svg', 'template', 'iframe', 'canvas', 'select', 'button'}


# --------------------------------------------------------------------------- HTML reading

class _PageReader(HTMLParser):
    """Collects visible text lines, table/dl label-value pairs, meta tags, title, h1 and JSON-LD."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.pairs, self.meta, self.jsonld = [], [], {}, []
        self.seg_pairs = []
        self.title = self.h1 = ''
        self._buf = []
        self._segs = []  # finished text chunks of the current line
        self._seg = []   # chunk being read
        self._skip = 0
        self._in_ld = False
        self._ld_buf = []
        self._in_title = self._in_h1 = False
        self._row = None
        self._cell = None
        self._dt = None
        self._dd = None
        self._select = None  # [selected option texts, all option texts, text being read] while inside a <select>

    def _cut(self):
        chunk = _clean(''.join(self._seg))
        self._seg = []
        if chunk:
            self._segs.append(chunk)

    def _flush(self):
        self._cut()
        segs, self._segs = self._segs, []
        text = _clean(''.join(self._buf))
        self._buf = []
        if text:
            self.lines.append(text)
            # a data-sheet row: label and value are separate elements on one line, without a colon
            if len(segs) == 2 and len(segs[0]) <= 40 and len(segs[1]) <= 300:
                self.seg_pairs.append((segs[0], segs[1]))

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or '') for k, v in attrs}
        if tag == 'script' and 'ld+json' in a.get('type', '').lower():
            self._in_ld, self._ld_buf = True, []
            return
        if tag == 'select':
            self._select = [[], [], None]
        elif tag == 'option' and self._select is not None:
            self._select[2] = {'text': '', 'selected': 'selected' in a, 'value': a.get('value', '')}
        if tag in SKIP_TAGS:
            self._skip += 1
            return
        if not self._skip:
            self._cut()
        if tag == 'meta':
            key = (a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
            if key and a.get('content') and key not in self.meta:
                self.meta[key] = _clean(a['content'])
            return
        if tag == 'title':
            self._in_title = True
        if tag == 'h1' and not self.h1:
            self._in_h1 = True
        if tag in BLOCK_TAGS:
            self._flush()
            if self._cell is not None:  # list items / links in one cell must not run together
                self._cell.append(' ')
        elif tag in ('a', 'label', 'button') and self._cell is not None:
            self._cell.append(' ')
        if tag == 'tr':
            self._row = []
        elif tag in ('td', 'th') and self._row is not None:
            self._cell = []
        elif tag == 'dt':
            self._dt, self._dd = [], None
        elif tag == 'dd' and self._dt is not None:
            self._dd = []

    def handle_endtag(self, tag):
        if tag == 'script' and self._in_ld:
            self._in_ld = False
            self.jsonld.append(''.join(self._ld_buf))
            return
        if tag == 'option' and self._select is not None and self._select[2] is not None:
            opt = self._select[2]
            if opt['value']:  # the empty-value option is the "choose one" placeholder
                (self._select[0] if opt['selected'] else self._select[1]).append(_clean(opt['text']))
            self._select[2] = None
        if tag == 'select' and self._select is not None:
            chosen = self._select[0] or (self._select[1] if len(self._select[1]) == 1 else [])
            if chosen and self._cell is not None and not ''.join(self._cell).strip():
                self._cell.append(', '.join(chosen))
            self._select = None
        if tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
            return
        if not self._skip:
            self._cut()
        if tag == 'title':
            self._in_title = False
        if tag == 'h1':
            self._in_h1 = False
        if tag in ('td', 'th') and self._cell is not None and self._row is not None:
            self._row.append(_clean(''.join(self._cell)))
            self._cell = None
        elif tag == 'tr' and self._row is not None:
            cells = [c for c in self._row if c]
            if len(cells) == 2:
                self.pairs.append((cells[0], cells[1]))
            self._row = None
        elif tag == 'dd' and self._dd is not None:
            self.pairs.append((_clean(''.join(self._dt)), _clean(''.join(self._dd))))
            self._dt = self._dd = None
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if self._in_ld:
            self._ld_buf.append(data)
            return
        if self._select is not None and self._select[2] is not None:
            self._select[2]['text'] += data
        if self._skip:
            return
        if self._in_title:
            self.title += data
        if self._in_h1:
            self.h1 += data
        if self._cell is not None:
            self._cell.append(data)
        if self._dd is not None:
            self._dd.append(data)
        elif self._dt is not None:
            self._dt.append(data)
        self._buf.append(data)
        self._seg.append(data)

    def close(self):
        super().close()
        self._flush()


def _clean(text):
    return re.sub(r'\s+', ' ', (text or '').replace('\xa0', ' ')).strip()


def _fold(text):
    """Lower-case, accent-free copy with exactly one output char per input char (indices line up)."""
    out = []
    for ch in text:
        base = unicodedata.normalize('NFKD', ch)
        base = next((c for c in base if not unicodedata.combining(c)), ch)
        low = base.lower()
        out.append(low[0] if low else ch)
    return ''.join(out)


def _strip_html(text):
    if '<' not in (text or ''):
        return text or ''
    reader = _PageReader()
    reader.feed(text)
    reader.close()
    return '\n'.join(reader.lines)


# --------------------------------------------------------------------------- label matching

_SYNONYMS = sorted(((syn, field) for field, syns in FIELD_LABELS.items() for syn in syns),
                   key=lambda s: -len(s[0]))


_LABEL_RE = re.compile(
    r'(?<![\w])(' + '|'.join(re.escape(s) for s, _ in _SYNONYMS) + r')\s*(?:\([^)]{0,20}\))?\s*[:：]',
)


_FIELD_OF = {syn: field for syn, field in _SYNONYMS}


def _label_field(label):
    """The field a short label names, or None ("Tasting notes" -> tasting_notes)."""
    folded = _clean(_fold(label)).rstrip(':： ').strip()
    folded = re.sub(r'\s*\([^)]*\)$', '', folded)
    if not folded or len(folded) > 40:
        return None
    if folded in _FIELD_OF:
        return _FIELD_OF[folded]
    for syn, field in _SYNONYMS:  # longest first
        if re.search(r'(?<!\w)' + re.escape(syn) + r'(?!\w)', folded) and len(folded) <= len(syn) + 18:
            return field
    return None


def _pairs_from_text(lines):
    """`Label: value` pairs, including several labels on one line and a label line + value line."""
    found = []
    for i, line in enumerate(lines):
        folded = _fold(line)
        matches = list(_LABEL_RE.finditer(folded))
        if matches:
            for j, m in enumerate(matches):
                end = matches[j + 1].start() if j + 1 < len(matches) else len(line)
                value = line[m.end():end].strip(' -–—|•·;,')
                if value:
                    found.append((_FIELD_OF[m.group(1)], value))
            continue
        field = _FIELD_OF.get(_clean(_fold(line)).rstrip(':： ').strip()) if len(line) <= 40 else None
        if field and i + 1 < len(lines) and len(lines[i + 1]) <= 300 and not _label_field(lines[i + 1]):
            found.append((field, lines[i + 1]))
    return found


# --------------------------------------------------------------------------- JSON-LD

def _jsonld_products(blobs):
    nodes = []

    def walk(node):
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            types = node.get('@type')
            types = types if isinstance(types, list) else [types]
            if any(str(t).lower() in ('product', 'productgroup', 'individualproduct') for t in types):
                nodes.append(node)
            for key in ('@graph', 'mainEntity', 'itemListElement', 'hasVariant'):
                if key in node:
                    walk(node[key])

    for blob in blobs:
        try:
            walk(json.loads(blob.strip().rstrip(';')))
        except (ValueError, TypeError, RecursionError):   # deeply nested JSON-LD from a hostile page
            continue
    return nodes


def _ld_text(value):
    if isinstance(value, dict):
        return _ld_text(value.get('name') or value.get('value') or value.get('@value'))
    if isinstance(value, list):
        return ', '.join(t for t in (_ld_text(v) for v in value) if t)
    return _clean(str(value)) if value not in (None, '') else ''


# --------------------------------------------------------------------------- normalisation

def normalise_process(text):
    """('Natural', 'Anaerobic') style mapping onto the generator's process vocabulary."""
    f = _fold(text or '')
    fermentation = None
    if re.search(r'carbonic|\bcm\b|szensav', f):
        fermentation = 'Carbonic maceration'
    elif re.search(r'anaerob|anoxic|thermal shock|double ferment|yeast|koji|erjesztett|fermented|fermentation', f):
        fermentation = 'Anaerobic'
    base = None
    if re.search(r'honey|mezes|miel|pulped natural|semi[- ]?natural|black honey|red honey|yellow honey', f):
        base = 'Honey'
    elif re.search(r'natur|\bdry\b|dry[- ]process|sun[- ]?dried|szaraz', f):
        base = 'Natural'
    elif re.search(r'washed|mosott|\bwet\b|lavado|wet[- ]process|semi[- ]?washed|wet[- ]hulled|giling', f):
        base = 'Washed'
    if base is None and fermentation is None:
        return None, None
    return base, fermentation or 'None'


_ROAST_PATTERNS = [
    (0, r'ultra[- ]?light|extra[- ]?light|very light|nordic|nagyon vilagos|extra vilagos'),
    (2, r'medium[- ]?light|light[- ]?medium|light to medium|kozepesen vilagos|vilagos[- ]kozepes|kozepes[- ]vilagos'),
    (4, r'medium[- ]?dark|dark[- ]?medium|medium to dark|kozepesen sotet|kozepes[- ]sotet|sotet[- ]kozepes'),
    (1, r'\blight\b|vilagos|filter roast|filterporkoles|filter porkoles|cinnamon'),
    (5, r'\bdark\b|sotet|french|italian|vienna'),
    (3, r'\bmedium\b|kozepes|espresso roast|eszpresszo porkoles|city|omni'),
]


def normalise_roast(text):
    f = _fold(text or '')
    for level, pattern in _ROAST_PATTERNS:
        if re.search(pattern, f):
            return level
    return None


def parse_altitude(text):
    """'1,800 – 2,100 masl' -> (1800, 2100). Feet are converted to metres."""
    f = _fold(text or '')
    numbers = [int(n.replace(',', '').replace('.', '').replace(' ', ''))
               for n in re.findall(r'\d{1,2}[.,  ]\d{3}(?!\d)|\d{3,4}(?!\d)', f)]
    feet = re.search(r'\bft\b|feet|\blab\b', f) is not None  # "láb" = feet
    if feet:
        numbers = [round(n / 3.281) for n in numbers]
    numbers = [n for n in numbers if 300 <= n <= 3500]
    if not numbers:
        return None, None
    return min(numbers[:2]), max(numbers[:2])


def parse_weight_g(text):
    f = _fold(text or '').replace(',', '.')
    sizes = []
    # (?<!\d) here and in parse_recipe: a number is read from its first digit only, else a long run of digits takes quadratic time
    for value, unit in re.findall(r'(?<!\d)(\d+(?:\.\d+)?)\s*(kg|g|gr|gramm|gram|grams|oz|lb)(?![a-z])', f):
        grams = float(value) * {'kg': 1000, 'oz': 28.3495, 'lb': 453.592}.get(unit, 1)
        if 10 <= grams <= 10000:
            sizes.append(round(grams))
    return min(sizes) if sizes else None


def split_notes(text):
    parts = re.split(r'\s*(?:[,;/|•·+]|\band\b|\bés\b|\bes\b|&|\s-\s)\s*', text or '', flags=re.I)
    notes = []
    for part in parts:
        part = part.strip(' .!:"\'„”“')
        if 1 < len(part) <= 40 and part.lower() not in (n.lower() for n in notes):
            notes.append(part[:1].upper() + part[1:])
    return notes[:12]


def parse_date(text):
    """'2026-10-01', '01.10.2026', '2026. 10. 01.' -> '2026-10-01' (else '')."""
    t = text or ''
    m = re.search(r'(20\d{2})[.\-/ ]+(\d{1,2})[.\-/ ]+(\d{1,2})', t)
    if m:
        y, mo, d = m.groups()
    else:
        m = re.search(r'(\d{1,2})[.\-/ ]+(\d{1,2})[.\-/ ]+(20\d{2})', t)
        if not m:
            return ''
        d, mo, y = m.groups()
    try:
        return datetime(int(y), int(mo), int(d)).strftime('%Y-%m-%d')
    except ValueError:
        return ''


def _numbers(text):
    return [float(n.replace(',', '.')) for n in re.findall(r'\d+(?:[.,]\d+)?', text or '')]


def parse_recipe(raw):
    """Brew recommendation from a recipe block; every value is optional."""
    brew = {'temperature_c': None, 'dose_g': None, 'ratio': None, 'time_s': None, 'note': ''}
    recipe = raw.get('brew_recipe', '')
    grams = [float(n.replace(',', '.')) for n in re.findall(r'(?<!\d)(\d+(?:[.,]\d+)?)\s*(?:g|gr|gramm)\b', _fold(recipe))]
    if grams and not raw.get('brew_dose') and 5 <= grams[0] <= 40:
        raw = {**raw, 'brew_dose': f'{grams[0]} g'}
        if len(grams) > 1 and not raw.get('brew_yield'):
            raw['brew_yield'] = f'{grams[1]} g'
    if not raw.get('brew_ratio') and re.search(r'1\s*[:/]\s*\d', recipe):
        raw = {**raw, 'brew_ratio': recipe}
    dose = [n for n in _numbers(raw.get('brew_dose')) if 5 <= n <= 40]
    if dose:
        brew['dose_g'] = dose[0]
    ratio = re.search(r'1\s*[:/]\s*(\d+(?:[.,]\d+)?)', raw.get('brew_ratio', ''))
    if ratio:
        brew['ratio'] = float(ratio.group(1).replace(',', '.'))
    elif ratios := [n for n in _numbers(raw.get('brew_ratio')) if 1 <= n <= 20]:
        brew['ratio'] = ratios[0]
    out = [n for n in _numbers(raw.get('brew_yield')) if 10 <= n <= 120]
    if out:
        brew['yield_g'] = out[0]
    _complete_brew(brew)
    temp = raw.get('brew_temperature', '')
    celsius = [n for n in _numbers(re.sub(r'(?<!\d)\d+(?:[.,]\d+)?\s*[º°]?\s*f\b', ' ', temp, flags=re.I)) if 80 <= n <= 100]
    fahrenheit = [n for n in _numbers(temp) if 176 <= n <= 212]
    if celsius:
        brew['temperature_c'] = round(sum(celsius[:2]) / len(celsius[:2]), 1)
    elif fahrenheit:
        brew['temperature_c'] = round((sum(fahrenheit[:2]) / len(fahrenheit[:2]) - 32) / 1.8, 1)
    seconds = [n for n in _numbers(raw.get('brew_time')) if 5 <= n <= 300]  # "26 mp", "28-32 sec"
    if seconds:
        brew['time_s'] = round(sum(seconds[:2]) / len(seconds[:2]))
    return brew


def parse_score(text):
    m = re.search(r'\b(8\d(?:[.,]\d{1,2})?|9\d(?:[.,]\d{1,2})?)\b', text or '')
    return float(m.group(1).replace(',', '.')) if m else None


# --------------------------------------------------------------------------- countries

# Coffee-growing countries: (English name, ISO 3166 code, other spellings incl. Hungarian).
COFFEE_COUNTRIES = [
    ('Bolivia', 'BO', []), ('Brazil', 'BR', ['brazilia', 'brasil']),
    ('Burundi', 'BI', []), ('Cameroon', 'CM', []), ('China', 'CN', ['kina', 'yunnan']),
    ('Colombia', 'CO', ['kolumbia']), ('Costa Rica', 'CR', []), ('Cuba', 'CU', []),
    ('DR Congo', 'CD', ['congo', 'kongo', 'drc', 'democratic republic of the congo', 'kongoi demokratikus koztarsasag']),
    ('Dominican Republic', 'DO', ['dominika', 'dominikai koztarsasag']),
    ('Ecuador', 'EC', []), ('El Salvador', 'SV', ['salvador']),
    ('Ethiopia', 'ET', ['etiopia']), ('Guatemala', 'GT', []),
    ('Haiti', 'HT', []), ('Honduras', 'HN', []), ('India', 'IN', []),
    ('Indonesia', 'ID', ['indonezia', 'sumatra', 'java', 'sulawesi', 'bali', 'flores']),
    ('Jamaica', 'JM', []), ('Kenya', 'KE', []), ('Laos', 'LA', []),
    ('Malawi', 'MW', []), ('Mexico', 'MX', []), ('Myanmar', 'MM', ['burma']),
    ('Nepal', 'NP', []), ('Nicaragua', 'NI', []), ('Panama', 'PA', []),
    ('Papua New Guinea', 'PG', ['png', 'papua uj-guinea']), ('Peru', 'PE', []),
    ('Philippines', 'PH', ['fulop-szigetek']), ('Rwanda', 'RW', []),
    ('Taiwan', 'TW', []), ('Tanzania', 'TZ', ['tanzania']), ('Thailand', 'TH', ['thaifold']),
    ('Timor-Leste', 'TL', ['east timor', 'kelet-timor', 'timor']),
    ('Uganda', 'UG', []), ('United States', 'US', ['hawaii', 'kona', 'usa']),
    ('Venezuela', 'VE', []), ('Vietnam', 'VN', []), ('Yemen', 'YE', []),
    ('Zambia', 'ZM', []), ('Zimbabwe', 'ZW', []),
]


_COUNTRY_INDEX = {}


for _name, _code, _aliases in COFFEE_COUNTRIES:
    for _alias in [_name, _code, *_aliases]:
        _COUNTRY_INDEX[_fold(_alias)] = _name


def find_countries(text):
    """Every coffee country named in text, in order ('Ethiopia & Colombia' -> both)."""
    folded = _fold(text or '')
    hits = []
    for alias, name in sorted(_COUNTRY_INDEX.items(), key=lambda kv: -len(kv[0])):
        if len(alias) <= 2:  # ISO codes only when they are the whole value
            if folded.strip() == alias and name not in [n for _, n in hits]:
                hits.append((0, name))
            continue
        for m in re.finditer(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', folded):
            if name not in [n for _, n in hits]:
                hits.append((m.start(), name))
    return [name for _, name in sorted(hits)]


# --------------------------------------------------------------------------- extraction

SPECIES = ('Arabica', 'Robusta', 'Liberica', 'Blend')


ROAST_PROFILES = ('espresso', 'filter', 'omni')


BAG_STATES = ('unopened', 'open', 'empty')


def _now_iso():
    return datetime.now(UTC).isoformat(timespec='seconds').replace('+00:00', 'Z')


def empty_bean():
    """The inventory record. Every field is optional except the name."""
    return {
        'id': '', 'name': '', 'roaster': '', 'enabled': True,
        'origins': [],  # [{'country': 'Ethiopia', 'percent': None}] - more than one = blend
        'region': '', 'farm': '', 'producer': '', 'altitude': '', 'altitude_min_m': None, 'altitude_max_m': None,
        'species': '', 'category': 'normal', 'variety': '', 'decaf': False,
        'process': '', 'base_process': None, 'fermentation': None,
        'tasting_notes': [], 'roast': '', 'roast_level': None, 'roast_profile': '',
        'roast_date': '',  # when no bag is tracked; a bag's own roast date wins (the bag in use)
        'harvest': '', 'importer': '', 'certification': '', 'score': None,
        'my_rating': None,  # the owner's own mark, 1-10 (not `score`: that is the roaster's cupping score)
        'my_aspects': {k: None for k in ASPECTS},  # optional 1-10 marks: how acidic, full-bodied, sweet... the owner finds it
        'price': None, 'currency': '', 'pack_weight_g': None, 'url': '', 'image': '',
        'description': '', 'notes': '',
        'brew': {'temperature_c': None, 'dose_g': None, 'ratio': None, 'yield_g': None, 'time_s': None, 'note': ''},
        'bags': [],  # [{'id','roast_date','weight_g','batch','opened_at','status','usage':[{'at','g'}]}]
        'created_at': '', 'updated_at': '', 'imported_at': '', 'sources': {},
    }


def detect_roast_profile(*texts):
    f = _fold(' '.join(t or '' for t in texts))
    if re.search(r'\bomni|omniroast|universal', f):
        return 'omni'
    espresso = re.search(r'espresso|eszpresszo', f) is not None
    filt = re.search(r'filter|pour[- ]?over|v60|chemex|aeropress|szuro', f) is not None
    if espresso and filt:
        return 'omni'
    return 'espresso' if espresso else 'filter' if filt else ''


def detect_species(text):
    f = _fold(text or '')
    found = [s for s in SPECIES[:3] if s.lower() in f]
    return 'Blend' if len(found) > 1 else (found[0] if found else '')


def extract_bean(html, url=''):
    """Turn a product page (HTML, or plain pasted text) into a draft bean record + warnings."""
    reader = _PageReader()
    text = html or ''
    if '<' not in text:  # pasted plain text: one line per line
        text = '\n'.join(f'<p>{line}</p>' for line in text.replace('<', '&lt;').splitlines())
    reader.feed(text)
    reader.close()

    bean = empty_bean()
    bean['url'] = url or ''
    raw, description = _collect_fields(reader, bean)
    _fill_from_meta(bean, reader, url, description)
    _fill_details(bean, raw, url)
    return bean, _import_warnings(bean)


def _collect_fields(reader, bean):
    """Every "label: value" the page offers (JSON-LD, tables, label/value blocks, the description, the
    text), first source wins per field; bean['sources'] records which. Also fills what JSON-LD's
    Product gives directly. Returns (raw field texts, the description)."""
    sources = bean['sources']
    raw = {}
    every = {}

    def offer(field, value, source):
        value = _clean(value)
        if not value or len(value) > 500:
            return
        if field == 'roast' and re.fullmatch(r'(?:espresso|eszpresszo|filter|filteres|omni|omniroast)[\s,/&]*'
                                             r'(?:espresso|eszpresszo|filter|filteres|omni)?', _fold(value)):
            field = 'roast_for'
        if field not in raw:
            raw[field] = value
            sources[field] = source
        elif len(value) > len(raw[field]) and value.lower().startswith(raw[field].lower()):
            raw[field] = value  # the earlier value was cut off (e.g. a truncated JSON-LD description)
            sources[field] = source
            every[field] = [value]
        if sources[field] == source and value.lower() not in (v.lower() for v in every.setdefault(field, [])):
            every[field].append(value)  # blends repeat the block once per component

    product = max(_jsonld_products(reader.jsonld), key=len, default=None)
    description = _fill_from_jsonld(bean, product, offer) if product else ''
    for label, value in reader.pairs:
        field = _label_field(label)
        if field:
            offer(field, value, 'table')
    for label, value in reader.seg_pairs:
        field = _label_field(label)
        if field:
            offer(field, value, 'sheet')
    if description:
        for field, value in _pairs_from_text([_clean(line) for line in description.splitlines() if _clean(line)]):
            offer(field, value, 'description')
    for field, value in _pairs_from_text(reader.lines[:6000]):
        offer(field, value, 'text')

    for field in MULTI_FIELDS:
        if len(every.get(field, [])) > 1:
            raw[field] = ' / '.join(every[field][:6])
    return raw, description


def _fill_from_jsonld(bean, product, offer):
    """Name, roaster, image, price and labelled properties of a JSON-LD Product; returns its description."""
    bean['name'] = _ld_text(product.get('name'))
    bean['roaster'] = _ld_text(product.get('brand')) or _ld_text(product.get('manufacturer'))
    desc = product.get('description')
    description = _strip_html(desc if isinstance(desc, str) else _ld_text(desc))
    image = product.get('image')
    if isinstance(image, list):
        image = image[0] if image else ''
    bean['image'] = _ld_text(image.get('url') if isinstance(image, dict) else image)
    for prop in product.get('additionalProperty') or []:
        if isinstance(prop, dict):
            field = _label_field(_ld_text(prop.get('name')))
            if field:
                offer(field, _ld_text(prop.get('value')), 'json-ld')
    offers = product.get('offers')
    offers = offers[0] if isinstance(offers, list) and offers else offers
    if isinstance(offers, dict):
        price = offers.get('price') or offers.get('lowPrice')
        try:
            bean['price'] = float(str(price).replace(',', '.')) if price not in (None, '') else None
        except ValueError:
            bean['price'] = None
        if bean['price'] is not None and not math.isfinite(bean['price']):   # NaN / 1e999 are not JSON
            bean['price'] = None
        bean['currency'] = _ld_text(offers.get('priceCurrency'))
        if not bean['roaster']:
            bean['roaster'] = _ld_text(offers.get('seller'))
    if product.get('weight'):
        offer('weight', _ld_text(product['weight']), 'json-ld')
    if product.get('countryOfOrigin'):
        offer('country', _ld_text(product['countryOfOrigin']), 'json-ld')
    return description


def _fill_from_meta(bean, reader, url, description):
    """Name, roaster, description, image and price from the page's meta tags and title where JSON-LD gave none."""
    meta = reader.meta
    if not bean['name']:
        bean['name'] = _clean(meta.get('og:title') or reader.h1 or reader.title)
    if not bean['name']:  # pasted text: the first short line that is not "Label: value"
        bean['name'] = next((line for line in reader.lines[:5] if len(line) <= 120 and not _LABEL_RE.search(_fold(line))), '')
    if not bean['roaster']:
        bean['roaster'] = meta.get('og:site_name') or meta.get('application-name') or ''
    # page titles carry the shop: "Ethiopia Guji | Example Roasters" -> name + roaster
    m = re.match(r'^(.{3,}?)\s+[|–—]\s+([^|–—]{2,40})$', bean['name'])
    if m and not re.search(r'\d', m.group(2)):  # "Kolumbia Huila – 250 g" is a pack size, not a shop
        bean['name'] = m.group(1).strip()
        bean['roaster'] = bean['roaster'] or m.group(2).strip()
    shop = _fold(bean['roaster'] or meta.get('og:site_name', ''))
    parts = re.split(r'\s+[|–—-]\s+', bean['name'], maxsplit=1)
    if shop and len(parts) == 2:
        for i in (0, 1):
            if len(_fold(parts[i])) >= 3 and _fold(parts[i]) in shop:
                bean['name'] = parts[1 - i].strip()
                break
    if not bean['roaster'] and url:
        bean['roaster'] = re.sub(r'^www\.', '', urlsplit(url).hostname or '')
    if not description:
        description = meta.get('og:description') or meta.get('description') or meta.get('twitter:description') or ''
    bean['description'] = _clean(description)[:1500]
    if not bean['image']:
        bean['image'] = meta.get('og:image') or meta.get('twitter:image') or ''
    if bean['image'] and url:
        bean['image'] = urljoin(url, bean['image'])
    if not re.match(r'^https?://', bean['image'] or ''):
        bean['image'] = ''
    if bean['price'] is None:
        price = meta.get('product:price:amount') or meta.get('og:price:amount')
        try:
            bean['price'] = float(price.replace(',', '.')) if price else None
        except ValueError:
            bean['price'] = None
        if bean['price'] is not None and not math.isfinite(bean['price']):
            bean['price'] = None
        bean['currency'] = bean['currency'] or meta.get('product:price:currency') or meta.get('og:price:currency') or ''


def _fill_details(bean, raw, url):
    """The coffee details from the collected field texts, normalised for the profile generator."""
    sources = bean['sources']
    for field in ('region', 'farm', 'producer', 'variety', 'harvest', 'importer', 'certification'):
        bean[field] = raw.get(field, '')
    countries = find_countries(raw.get('country', ''))
    if not countries and raw.get('country'):
        countries = [raw['country']]
    if not countries:  # "Ethiopia Guji Natural": the name often carries the origin
        countries = find_countries(bean['name'])[:1]
        if countries:
            sources['country'] = 'name'
    bean['origins'] = [{'country': c, 'percent': None} for c in countries[:6]]
    bean['process'] = raw.get('process', '')
    if raw.get('fermentation_note') and raw['fermentation_note'].lower() not in bean['process'].lower():
        bean['process'] = f"{bean['process']} ({raw['fermentation_note']})" if bean['process'] else raw['fermentation_note']
    bean['base_process'], bean['fermentation'] = normalise_process(bean['process'])
    if bean['base_process'] is None and bean['fermentation'] is None:
        base, ferm = normalise_process(bean['name'])
        if base:
            bean['base_process'], bean['fermentation'] = base, ferm
            bean['process'] = bean['process'] or base
            sources['process'] = 'name'
    bean['altitude'] = raw.get('altitude', '')
    bean['altitude_min_m'], bean['altitude_max_m'] = parse_altitude(bean['altitude'])
    bean['tasting_notes'] = split_notes(raw.get('tasting_notes', ''))
    bean['roast'] = raw.get('roast', '')
    bean['roast_level'] = normalise_roast(bean['roast'])
    if bean['roast_level'] is None:
        # (cut: the search takes cubic time on a long unbroken text)
        haystack = ' '.join([bean['name'][:200], raw.get('brew_method', '')[:200], bean['description'][:600]])
        m = re.search(r'([\w-]+(?:[- ][\w-]+)?)\s+(?:roast|porkoles)', _fold(haystack))
        level = normalise_roast(m.group(1)) if m else None
        if level is not None:
            bean['roast_level'] = level
            bean['roast'] = bean['roast'] or ROAST_LABELS[level]
            sources['roast'] = 'description'
    bean['roast_profile'] = detect_roast_profile(raw.get('roast_for', ''), raw.get('roast', ''),
                                                 raw.get('brew_method', ''), bean['name'])
    if not bean['roast_profile'] and url:
        bean['roast_profile'] = detect_roast_profile(' '.join(re.split(r'[=&_+-]', urlsplit(url).query)))
    bean['species'] = detect_species(' '.join([raw.get('species', ''), raw.get('variety', ''), bean['name']]))
    bean['decaf'] = re.search(r'decaf|koffeinmentes|descafeinado', _fold(bean['name'])) is not None
    bean['pack_weight_g'] = parse_weight_g(raw.get('weight', '')) or parse_weight_g(bean['name'])
    bean['score'] = parse_score(raw.get('score', ''))
    bean['brew'] = parse_recipe(raw)
    if bean['score'] is not None:
        bean['category'] = 'specialty'
    bean['imported_at'] = _now_iso()
    roast_date = parse_date(raw.get('roast_date', ''))
    bean['roast_date'] = roast_date
    if bean['pack_weight_g']:
        # a starting bag the user confirms in the editor; nothing is in stock until saved. Without a weight there is
        # no bag (a bag in stock needs one): the roast date stays with the coffee
        bean['bags'] = [{'id': secrets.token_hex(4), 'roast_date': roast_date, 'weight_g': bean['pack_weight_g'],
                         'batch': '', 'opened_at': '', 'status': 'unopened', 'usage': []}]


def _import_warnings(bean):
    """What the user should check before saving the imported coffee."""
    warnings = []
    if not (bean['origins'] or bean['process'] or bean['variety'] or bean['tasting_notes'] or bean['roast']):
        warnings.append('No coffee details (origin, process, variety, tasting notes, roast) were recognised on '
                        'this page. If the shop builds the page with JavaScript, paste the page text instead.')
    if bean['process'] and bean['base_process'] is None:
        warnings.append(f'Process "{bean["process"]}" does not map onto Washed / Natural / Honey; '
                        'pick one before creating a profile.')
    if bean['roast'] and bean['roast_level'] is None:
        warnings.append(f'Roast "{bean["roast"]}" does not map onto a roast level; pick one before creating a profile.')
    return warnings


def import_bean(url=None, text=None):
    """Fetch (or take pasted page text) and extract. Nothing is saved here."""
    if text and text.strip():
        if len(text) > MAX_PAGE_BYTES:
            raise BeanImportError('the pasted text is larger than 3 MB')
        bean, warnings = extract_bean(text, (url or '').strip())
        return {'bean': bean, 'warnings': warnings, 'source': 'pasted'}
    if not url or not str(url).strip():
        raise BeanImportError('enter the web address of the coffee, or paste the page text')
    final_url, html = fetch_page(str(url))
    bean, warnings = extract_bean(html, final_url)
    return {'bean': bean, 'warnings': warnings, 'source': 'fetched'}


def _complete_brew(brew):
    """Ratio and yield follow each other through the dose: the missing one is worked out. When both
    are given they stay as given (the editor keeps them in step; a typed yield is not rounded away)."""
    dose, ratio, out = brew.get('dose_g'), brew.get('ratio'), brew.get('yield_g')
    if dose and ratio and not out:
        brew['yield_g'] = round(dose * ratio, 1)
    elif dose and out and not ratio:
        brew['ratio'] = round(out / dose, 2)
    return brew
