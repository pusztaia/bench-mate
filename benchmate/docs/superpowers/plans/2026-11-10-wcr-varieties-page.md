# Varieties page (WCR Coffee Varieties Catalog, Arabica) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Varieties page that reproduces the Arabica part of the WCR *Coffee Varieties Catalog* (70 varieties, the chapter, the field definitions): browse and filter, full entry, compare up to three, guide; English and Hungarian; reached from Info, the Lexicon sub-nav and Beans.

**Architecture:** Read-only `GET /api/varieties` (and a light `/api/varieties/index`) serves three private files from `data/` (never in git, never in the image). Pure, Node-tested modules (`varieties-scales.js`, `varieties-filter.js`, `varieties-match.js`, `varieties-text.js`) feed one page (`varieties.html` + `varieties-page.js`). The Hungarian lives in `data/varieties-hu.json`, built in checked batches by a developer tool. Tests use an invented fixture, never catalogue text.

**Tech Stack:** Python stdlib backend; plain ES modules, no build; Node for pure tests; Playwright (developer scripts) for the browser check; pdfplumber (already used) for the guide extraction.

**Spec:** `docs/superpowers/specs/2026-11-10-wcr-varieties-page-design.md`

## Global Constraints

- Licence CC BY-NC-ND 4.0: **no catalogue content (English or Hungarian) in the repository, the image, `web/` or `tests/`**; it lives only in `data/varieties.json`, `data/varieties-guide.json`, `data/varieties-hu.json` (git-ignored). Fixtures and tests use invented names and text.
- The page shows the catalogue's values as printed, with a visible credit to World Coffee Research and the licence line; every Hungarian card, guide section and the credit say "unofficial translation, not from the WCR".
- Read only: no write, no request to the outside; the one outside address is a user-clicked link to `https://varieties.worldcoffeeresearch.org`.
- Arabica only: the server serves records with `species == "arabica"`; the Robusta chapter and fields are not used.
- No colour literal outside `theme.css` (tokens only, `var(--gm-*)`); both themes (Porcelain light, Espresso dark); controls at least 44 px on a touch screen; no horizontal page scroll; iPhone 16 Pro Max and iPad 10th gen, upright and sideways.
- Language: `localStorage['gm-flavour-lang']` ('en' | 'hu'), English when the storage refuses; every text through `varieties-text.js` or `varieties-hu.json`; the same keys in both languages.
- Every text from data or from the URL reaches the page escaped. Tests: `tests/test_*.py` start with `import testmode`; Node tests are `tests/run-*.mjs` registered in the list in `tests/run_all.py`; developer scripts `tests/check_*.py` are not run by it.
- A commit or push only when the owner asks (project rule).

## Review Focus

1. **Missing, partial or corrupt data files**: no crash; the page says which file to copy to `data/` (Task 1 test, Task 7 check).
2. **Catalogue text leaking into git** through a fixture, a test or a doc: a test compares tracked files with the real data when it exists (Task 5).
3. **Hostile or odd text** in a variety (markup, quotes, very long names): escaped everywhere, layout holds (Task 3 filter test, Task 7 check).
4. **Hungarian that does not match**: a missing field, a number that differs, a scale word not in the glossary fails `test_varieties_data.py` (Task 5).
5. **Beans variety text**: several varieties in one field, odd punctuation, no match, an unknown `#v=` slug: neutral behaviour, never an error (Tasks 3 and 8).

---

### Task 1: The backend route and its fixture

**Files:**
- Create: `backend/varieties.py`, `tests/fixtures/varieties-sample/varieties.json`, `tests/fixtures/varieties-sample/varieties-guide.json`, `tests/fixtures/varieties-sample/varieties-hu.json`
- Modify: `backend/server.py` (import, two handlers, two routes)
- Test: `tests/test_varieties.py`

**Interfaces:**
- Produces: `varieties.slug(name) -> str`; `varieties.overview(data_dir) -> {available, missing, source, licence, guide, varieties, hu}`; `varieties.index(data_dir) -> {available, varieties: [{slug, name}]}`.
- The served `varieties` list holds the catalogue records of species `arabica`, each with an added `slug`. `hu` is `{note_hu, varieties: {slug: {...translated text fields}}, guide: {...}}` (Task 5 fills it).

- [ ] **Step 1: The invented fixture (three made-up varieties, none from the catalogue)**

`tests/fixtures/varieties-sample/varieties.json`:
```json
{
  "source": "Invented sample for tests, not catalogue data",
  "licence": "none",
  "varieties": [
    {"species": "arabica", "name": "Testa One", "summary": "An invented tall test variety.", "stature": "Tall", "leaf_tip_color": "Bronze", "bean_size": "Large",
     "yield_potential": "High", "quality_potential_high_altitude": "Very Good", "optimal_altitude": "Medium , High", "coffee_leaf_rust": "Highly resistant",
     "nematode": "Susceptible", "coffee_berry_disease": "Unknown", "year_of_first_production": "Year 3", "nutrition_requirement": "High", "ripening_of_fruit": "Average",
     "cherry_to_green_bean_outturn": "Average", "planting_density": "1000-2000 plants/ha", "additional_agronomic_information": "Invented note <b>one</b>.",
     "genetic_description": "Invented group (alpha related)", "lineage": "Invented lineage A", "breeder": "Invented Institute", "page": 17},
    {"species": "arabica", "name": "Testa Two (Red)", "summary": "An invented compact test variety.", "stature": "Dwarf/Compact", "leaf_tip_color": "Green", "bean_size": "Average",
     "yield_potential": "Medium", "quality_potential_high_altitude": "Good", "optimal_altitude": "Low , Medium", "coffee_leaf_rust": "Low resistance/susceptible",
     "nematode": "Resistant", "coffee_berry_disease": "Tolerant", "year_of_first_production": "Year 2", "nutrition_requirement": "Medium", "ripening_of_fruit": "Early",
     "cherry_to_green_bean_outturn": "High", "planting_density": "", "additional_agronomic_information": "", "genetic_description": "Invented group (beta related)",
     "lineage": "Invented lineage B", "breeder": "Invented Institute", "page": 18},
    {"species": "robusta", "name": "Robo Nine", "summary": "An invented robusta, never served.", "page": 99},
    {"species": "arabica", "name": "Gesha Sample", "summary": "An invented variety with a name that has an alias.", "stature": "Tall", "leaf_tip_color": "Light Bronze", "bean_size": "Very Large",
     "yield_potential": "Low", "quality_potential_high_altitude": "Exceptional", "optimal_altitude": "High", "coffee_leaf_rust": "Intermediate resistance", "nematode": "Tolerant",
     "coffee_berry_disease": "Susceptible", "year_of_first_production": "Year 4", "nutrition_requirement": "Very High", "ripening_of_fruit": "Late",
     "cherry_to_green_bean_outturn": "Low", "planting_density": "500-1000 plants/ha", "additional_agronomic_information": "", "genetic_description": "Invented group (alpha related)",
     "lineage": "Invented lineage A", "breeder": "Invented Institute", "page": 19}
  ]
}
```

`tests/fixtures/varieties-sample/varieties-guide.json`:
```json
{"source": "Invented sample", "sections": [{"id": "about", "title": "About the invented sample", "page": 3, "text": "An invented paragraph.\n\nAnother invented paragraph."}],
 "fields": {"stature": {"label": "STATURE", "text": "An invented definition of stature."}, "yield_potential": {"label": "YIELD POTENTIAL", "text": "An invented definition of yield."}}}
```

`tests/fixtures/varieties-sample/varieties-hu.json`:
```json
{"note_hu": "Kitalált minta, nem katalógusadat.", "varieties": {"testa-one": {"summary": "Egy kitalált, magas tesztfajta.", "genetic_description": "Kitalált csoport (alfa)", "lineage": "Kitalált származás A",
  "additional_agronomic_information": "Kitalált megjegyzés egy.", "planting_density": "1000-2000 tő/ha"}},
 "guide": {"sections": {"about": {"title": "A kitalált mintáról", "text": "Egy kitalált bekezdés.\n\nMásik kitalált bekezdés."}}, "fields": {"stature": {"text": "A termet kitalált meghatározása."}}}}
```

- [ ] **Step 2: Write the failing test** `tests/test_varieties.py`

```python
"""The Varieties route (backend/varieties.py): the Arabica records with a slug, the guide and the Hungarian text from the three files of data/, a light index, and a clean answer
when a file is missing, empty or corrupt. Read only, no request to the outside. Uses an invented fixture (tests/fixtures/varieties-sample), never catalogue text."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import shutil
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'backend'))
import varieties  # noqa: E402

SAMPLE = APP / 'tests' / 'fixtures' / 'varieties-sample'
assert varieties.slug('Geisha (Panama)') == 'geisha-panama' and varieties.slug('SL28') == 'sl28' and varieties.slug('  Bourbon Mayaguez 139 ') == 'bourbon-mayaguez-139'
assert varieties.slug('') == ''

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    # nothing there: not available, all three files named
    r = varieties.overview(data)
    assert r == {'available': False, 'missing': list(varieties.FILES)}, r
    assert varieties.index(data) == {'available': False, 'varieties': []}
    # all there
    for f in varieties.FILES:
        shutil.copy(SAMPLE / f, data / f)
    r = varieties.overview(data)
    assert r['available'] and r['missing'] == [] and r['source'].startswith('Invented')
    names = [v['name'] for v in r['varieties']]
    assert names == ['Testa One', 'Testa Two (Red)', 'Gesha Sample'], names          # Arabica only, the file's order
    assert [v['slug'] for v in r['varieties']] == ['testa-one', 'testa-two-red', 'gesha-sample']
    assert r['guide']['sections'][0]['id'] == 'about' and r['hu']['varieties']['testa-one']['summary'].startswith('Egy kitalált')
    assert varieties.index(data) == {'available': True, 'varieties': [{'slug': 'testa-one', 'name': 'Testa One'}, {'slug': 'testa-two-red', 'name': 'Testa Two (Red)'}, {'slug': 'gesha-sample', 'name': 'Gesha Sample'}]}
    # the guide or the Hungarian file missing: the page still has the records
    (data / 'varieties-hu.json').unlink()
    r = varieties.overview(data)
    assert r['available'] and r['missing'] == ['varieties-hu.json'] and r['hu'] == {}
    # a corrupt or odd file is the same as a missing one; a record that is not a dict or has no name is skipped
    (data / 'varieties-guide.json').write_text('{not json', encoding='utf-8')
    (data / 'varieties.json').write_text(json.dumps({'varieties': [1, None, {'species': 'arabica'}, {'species': 'arabica', 'name': 'Ok One'}]}), encoding='utf-8')
    r = varieties.overview(data)
    assert r['available'] and [v['name'] for v in r['varieties']] == ['Ok One'] and set(r['missing']) == {'varieties-guide.json', 'varieties-hu.json'}, r
    (data / 'varieties.json').write_text('[1, 2]', encoding='utf-8')
    assert varieties.overview(data)['available'] is False
    # a changed file is read again (the cache follows the file)
    (data / 'varieties.json').write_text(json.dumps({'varieties': [{'species': 'arabica', 'name': 'Changed'}]}), encoding='utf-8')
    assert [v['name'] for v in varieties.overview(data)['varieties']] == ['Changed']

# the route is registered, read only
server = (APP / 'backend' / 'server.py').read_text(encoding='utf-8')
assert "('/api/varieties', get_varieties)" in server and "('/api/varieties/index', get_varieties_index)" in server and 'import varieties' in server
mod = (APP / 'backend' / 'varieties.py').read_text(encoding='utf-8')
for banned in ('urllib', 'requests', 'socket', 'write_text', 'open(', 'http.client'):
    assert banned not in mod, f'varieties.py must stay read only and local: {banned}'
print('Varieties route test passed.')
```

- [ ] **Step 3: Run it and watch it fail**

Run: `python tests/test_varieties.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'varieties'`

- [ ] **Step 4: The module** `backend/varieties.py`

```python
"""The Varieties page's data (Arabica part of the World Coffee Research Coffee Varieties Catalog).

The catalogue is licensed CC BY-NC-ND 4.0, so none of it is part of this repository: three private files in data/ hold it (varieties.json, the records, made by
devtools/extract_wcr_varieties.py; varieties-guide.json, the chapters and the field definitions, made by devtools/extract_wcr_guide.py; varieties-hu.json, the Hungarian text,
built with devtools/varieties_hu_tool.py). This module only reads them: `overview` for the page, `index` (names and slugs) for the Beans link. Standard library only; no write, no network."""
from __future__ import annotations

import json
import re
from pathlib import Path

FILES = ('varieties.json', 'varieties-guide.json', 'varieties-hu.json')
_CACHE: dict = {}   # path -> ((mtime_ns, size), parsed)


def slug(name) -> str:
    return re.sub(r'[^a-z0-9]+', '-', str(name or '').lower()).strip('-')


def _read(path: Path):
    """The parsed object of a file (a dict), or None when it is missing, unreadable, not JSON or not an object. Cached until the file changes."""
    try:
        st = path.stat()
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    hit = _CACHE.get(str(path))
    if hit and hit[0] == key:
        return hit[1]
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = None
    data = data if isinstance(data, dict) else None
    _CACHE[str(path)] = (key, data)
    return data


def _arabica(catalogue) -> list:
    out = []
    for v in catalogue.get('varieties') if isinstance(catalogue.get('varieties'), list) else []:
        if isinstance(v, dict) and v.get('species') == 'arabica' and str(v.get('name') or '').strip():
            out.append({**v, 'slug': slug(v['name'])})
    return out


def overview(data_dir) -> dict:
    d = Path(data_dir)
    parsed = {f: _read(d / f) for f in FILES}
    missing = [f for f in FILES if parsed[f] is None]
    cat = parsed['varieties.json']
    if cat is None:
        return {'available': False, 'missing': missing}
    return {'available': True, 'missing': missing, 'source': cat.get('source', ''), 'licence': cat.get('licence', ''), 'guide': parsed['varieties-guide.json'] or {},
            'varieties': _arabica(cat), 'hu': parsed['varieties-hu.json'] or {}}


def index(data_dir) -> dict:
    cat = _read(Path(data_dir) / 'varieties.json')
    if cat is None:
        return {'available': False, 'varieties': []}
    return {'available': True, 'varieties': [{'slug': v['slug'], 'name': v['name']} for v in _arabica(cat)]}
```

- [ ] **Step 5: Register the route** in `backend/server.py`

Next to the other module imports add `import varieties`. Next to `get_beans_meta` add:
```python
    def get_varieties(self, _):
        return varieties.overview(self.server.data_dir)

    def get_varieties_index(self, _):
        return varieties.index(self.server.data_dir)
```
and in the GET route table, after `('/api/beans/meta', get_beans_meta),` add:
```python
        ('/api/varieties', get_varieties),
        ('/api/varieties/index', get_varieties_index),
```
Add `varieties` to the module list wherever `bean_import` is named for the project map (`projekt-terkep/build_map.py`, `PY` dict, done in Task 9).

- [ ] **Step 6: Run the test**

Run: `python tests/test_varieties.py`
Expected: `Varieties route test passed.`

- [ ] **Step 7: Run the server smoke** (the route answers over HTTP in a test run)

Run: `python tests/run_all.py varieties`
Expected: `1 passed` (run_all filters by name part).

- [ ] **Step 8: Commit** (only when the owner asks)

```bash
git add backend/varieties.py backend/server.py tests/test_varieties.py tests/fixtures/varieties-sample
git commit -m "Varieties: read-only route for the private catalogue files"
```

---

### Task 2: The scale vocabulary (words, no catalogue prose)

**Files:**
- Create: `web/varieties-scales.js`
- Test: `tests/run-varieties-scales.mjs`
- Modify: `tests/run_all.py` (register the three new `.mjs` tests of Tasks 2 and 3)

**Interfaces:**
- Produces: `SCALES` (field → ordered values), `HU_VALUE` (value → Hungarian word), `altitudeLevels(text) -> ['Low','Medium',...]`, `scaleIndex(field, value) -> int (-1 when not on the scale)`, `valueText(field, value, lang) -> string`, `FIELD_ORDER`.

- [ ] **Step 1: Failing test** `tests/run-varieties-scales.mjs`

```js
// The catalogue's scale words (web/varieties-scales.js): order, the altitude list, the Hungarian words. Words only, no catalogue prose.
import assert from 'node:assert/strict';
import { SCALES, HU_VALUE, FIELD_ORDER, altitudeLevels, scaleIndex, valueText } from '../web/varieties-scales.js';

assert.deepEqual(SCALES.yield_potential, ['Very Low', 'Low', 'Medium', 'High', 'Very High']);
assert.deepEqual(SCALES.quality_potential_high_altitude, ['Very Low', 'Low', 'Good', 'Very Good', 'Exceptional']);
assert.deepEqual(SCALES.coffee_leaf_rust, ['Low resistance/susceptible', 'Intermediate resistance', 'Highly resistant']);
assert.deepEqual(SCALES.nematode, ['Susceptible', 'Tolerant', 'Resistant']);
assert.equal(scaleIndex('yield_potential', 'High'), 3);
assert.equal(scaleIndex('yield_potential', 'Unknown'), -1);
assert.equal(scaleIndex('stature', 'Tall'), 1);
assert.equal(scaleIndex('nope', 'x'), -1);
assert.deepEqual(altitudeLevels('Low , Medium'), ['Low', 'Medium']);
assert.deepEqual(altitudeLevels('High , Medium'), ['Medium', 'High'], 'always low to high');
assert.deepEqual(altitudeLevels('Not applicable'), []);
assert.deepEqual(altitudeLevels(null), []);
// every value of every scale has a Hungarian word, and so do the words that are off a scale
for (const values of Object.values(SCALES)) for (const v of values) assert.ok(HU_VALUE[v], `${v} has a Hungarian word`);
for (const v of ['Unknown', 'Not applicable', 'Green', 'Bronze', 'Light Bronze', 'Dark Bronze', 'Green or Bronze']) assert.ok(HU_VALUE[v], v);
assert.equal(valueText('coffee_leaf_rust', 'Highly resistant', 'hu'), 'Erősen ellenálló');
assert.equal(valueText('coffee_leaf_rust', 'Highly resistant', 'en'), 'Highly resistant');
assert.equal(valueText('optimal_altitude', 'Low , Medium', 'hu'), 'Alacsony, közepes');
assert.equal(valueText('optimal_altitude', 'Low , Medium', 'en'), 'Low, Medium');
assert.equal(valueText('yield_potential', 'Something new', 'hu'), 'Something new', 'an unknown word is shown as it is');
assert.equal(valueText('yield_potential', '', 'en'), '–');
assert.ok(FIELD_ORDER.includes('optimal_altitude') && FIELD_ORDER.length === new Set(FIELD_ORDER).size);
console.log('Varieties scales test passed.');
```

- [ ] **Step 2: Run, see it fail**

Run: `node tests/run-varieties-scales.mjs`
Expected: FAIL (`Cannot find module '../web/varieties-scales.js'`)

- [ ] **Step 3: The module** `web/varieties-scales.js`

```js
// The words the catalogue's variables use, in scale order, with their Hungarian words (an unofficial translation). Words only: the catalogue's own text stays in data/.
export const SCALES = {
  stature: ['Dwarf/Compact', 'Tall'],
  bean_size: ['Below Average', 'Average', 'Large', 'Very Large'],
  yield_potential: ['Very Low', 'Low', 'Medium', 'High', 'Very High'],
  quality_potential_high_altitude: ['Very Low', 'Low', 'Good', 'Very Good', 'Exceptional'],
  coffee_leaf_rust: ['Low resistance/susceptible', 'Intermediate resistance', 'Highly resistant'],
  nematode: ['Susceptible', 'Tolerant', 'Resistant'],
  coffee_berry_disease: ['Susceptible', 'Tolerant', 'Resistant'],
  year_of_first_production: ['Year 2', 'Year 3', 'Year 4'],
  nutrition_requirement: ['Low', 'Medium', 'High', 'Very High'],
  ripening_of_fruit: ['Early', 'Average', 'Late', 'Very Late'],
  cherry_to_green_bean_outturn: ['Low', 'Average', 'High', 'Very High'],
  optimal_altitude: ['Low', 'Medium', 'High'],
};

export const HU_VALUE = {
  'Dwarf/Compact': 'Törpe/kompakt', 'Tall': 'Magas', 'Below Average': 'Átlag alatti', 'Average': 'Átlagos', 'Large': 'Nagy', 'Very Large': 'Nagyon nagy',
  'Very Low': 'Nagyon alacsony', 'Low': 'Alacsony', 'Medium': 'Közepes', 'High': 'Magas', 'Very High': 'Nagyon magas',
  'Good': 'Jó', 'Very Good': 'Nagyon jó', 'Exceptional': 'Kiemelkedő',
  'Low resistance/susceptible': 'Alacsony ellenállás / fogékony', 'Intermediate resistance': 'Közepes ellenállás', 'Highly resistant': 'Erősen ellenálló',
  'Susceptible': 'Fogékony', 'Tolerant': 'Toleráns', 'Resistant': 'Ellenálló',
  'Year 2': '2. év', 'Year 3': '3. év', 'Year 4': '4. év',
  'Early': 'Korai', 'Late': 'Késői', 'Very Late': 'Nagyon késői',
  'Unknown': 'Ismeretlen', 'Not applicable': 'Nem értelmezhető',
  'Green': 'Zöld', 'Bronze': 'Bronz', 'Light Bronze': 'Világos bronz', 'Dark Bronze': 'Sötét bronz', 'Green or Bronze': 'Zöld vagy bronz',
};

/** The order the catalogue lists a variety's variables in. */
export const FIELD_ORDER = ['stature', 'leaf_tip_color', 'bean_size', 'yield_potential', 'quality_potential_high_altitude', 'optimal_altitude', 'coffee_leaf_rust', 'nematode',
  'coffee_berry_disease', 'year_of_first_production', 'nutrition_requirement', 'ripening_of_fruit', 'cherry_to_green_bean_outturn', 'planting_density',
  'additional_agronomic_information', 'genetic_description', 'lineage', 'breeder'];

/** "Low , Medium" -> ['Low', 'Medium'], always from low to high; nothing for "Not applicable" or an empty value. */
export function altitudeLevels(text) {
  const found = new Set(String(text ?? '').split(',').map(s => s.trim()).filter(s => SCALES.optimal_altitude.includes(s)));
  return SCALES.optimal_altitude.filter(l => found.has(l));
}

/** The position of a value on its field's scale, -1 when the field has no scale or the value is off it (Unknown, Not applicable). */
export function scaleIndex(field, value) {
  const scale = SCALES[field];
  return scale ? scale.indexOf(String(value ?? '')) : -1;
}

/** A value for the page in the chosen language; an altitude list as "Low, Medium"; an unknown word as it is; an empty value as a dash. */
export function valueText(field, value, lang) {
  const v = String(value ?? '').trim();
  if (!v) return '–';
  const word = w => (lang === 'hu' ? (HU_VALUE[w] ?? w) : w);
  if (field === 'optimal_altitude') {
    const levels = altitudeLevels(v);
    if (levels.length) return levels.map((l, i) => (lang === 'hu' && i ? word(l).toLowerCase() : word(l))).join(', ');
  }
  return word(v);
}
```

- [ ] **Step 4: Run, see it pass**

Run: `node tests/run-varieties-scales.mjs`
Expected: `Varieties scales test passed.`

- [ ] **Step 5: Register** the Node tests in `tests/run_all.py`: append `'run-varieties-scales.mjs', 'run-varieties-filter.mjs', 'run-varieties-match.mjs', 'run-varieties-text.mjs'` to the explicit list that already holds `'run-trend-filter.mjs'`.

- [ ] **Step 6: Commit** (only when asked): `git add web/varieties-scales.js tests/run-varieties-scales.mjs tests/run_all.py`

---

### Task 3: Filter, match and text modules (pure)

**Files:**
- Create: `web/varieties-filter.js`, `web/varieties-match.js`, `web/varieties-text.js`
- Test: `tests/run-varieties-filter.mjs`, `tests/run-varieties-match.mjs`, `tests/run-varieties-text.mjs`

**Interfaces:**
- Consumes: `varieties-scales.js` (`SCALES`, `scaleIndex`, `altitudeLevels`, `FIELD_ORDER`).
- Produces (filter): `FILTER_FIELDS`, `norm(s)`, `valuesOf(variety, field)`, `searchText(variety, hu)`, `applyFilters(list, { query, selected }, huOf)`, `facets(list, field, { query, selected }, huOf)`, `sortVarieties(list, key)`, `compareRows(list, fields)`.
- Produces (match): `matchVarieties(text, index) -> [{ token, slug, name }]`.
- Produces (text): `TEXT`, `FIELD_LABELS`, `tr(lang, key)`, `fieldLabel(lang, field)`.

- [ ] **Step 1: Failing filter test** `tests/run-varieties-filter.mjs`

```js
// The Varieties filter (web/varieties-filter.js) with an invented list: search in both languages (accent and case free), filters that add up (OR inside a field, AND across fields), facet counts that
// ignore their own field, sorting by scale, and the compare rows. No catalogue text.
import assert from 'node:assert/strict';
import { FILTER_FIELDS, norm, valuesOf, applyFilters, facets, sortVarieties, compareRows } from '../web/varieties-filter.js';

const v = (name, o = {}) => ({ name, slug: name.toLowerCase().replace(/[^a-z0-9]+/g, '-'), summary: '', lineage: '', breeder: '', genetic_description: 'G1', stature: 'Tall', bean_size: 'Large', yield_potential: 'High',
  quality_potential_high_altitude: 'Good', optimal_altitude: 'High', coffee_leaf_rust: 'Highly resistant', nematode: 'Susceptible', coffee_berry_disease: 'Unknown', ...o });
const list = [
  v('Alfa', { yield_potential: 'Low', optimal_altitude: 'Low , Medium', summary: 'Tall and sweet', coffee_leaf_rust: 'Low resistance/susceptible' }),
  v('Béta', { yield_potential: 'Very High', quality_potential_high_altitude: 'Exceptional', stature: 'Dwarf/Compact', genetic_description: 'G2', lineage: 'Ethiopian landrace' }),
  v('Gamma', { yield_potential: 'Medium', optimal_altitude: 'Medium , High', quality_potential_high_altitude: 'Very Good' }),
  v('Delta <b>x</b>', { yield_potential: 'Unknown', optimal_altitude: 'Not applicable' }),
];
const hu = { 'beta': { summary: 'Nagyon édes és fűszeres' }, 'alfa': { summary: 'Magas és édes' } };
const huOf = s => hu[s.slug] ?? null;

assert.equal(norm('  Béta-Ő!  '), 'beta o');
assert.ok(FILTER_FIELDS.includes('optimal_altitude') && FILTER_FIELDS.includes('genetic_description'));
assert.deepEqual(valuesOf(list[0], 'optimal_altitude'), ['Low', 'Medium']);
assert.deepEqual(valuesOf(list[3], 'optimal_altitude'), []);
assert.deepEqual(valuesOf(list[0], 'yield_potential'), ['Low']);

// search: name, summary, lineage, breeder; accents and case do not matter; the Hungarian text is searched too
const names = (q, sel = {}) => applyFilters(list, { query: q, selected: sel }, huOf).map(x => x.name);
assert.deepEqual(names('beta'), ['Béta']);
assert.deepEqual(names('BÉTA'), ['Béta']);
assert.deepEqual(names('landrace'), ['Béta']);
assert.deepEqual(names('sweet'), ['Alfa']);
assert.deepEqual(names('édes'), ['Alfa', 'Béta'], 'a Hungarian word finds the Hungarian text');
assert.deepEqual(names('edes'), ['Alfa', 'Béta'], 'without the accent too');
assert.deepEqual(names('zzz'), []);
assert.deepEqual(names('  '), list.map(x => x.name), 'an empty search lists everything');
assert.deepEqual(names('('), list.map(x => x.name), 'a search of odd characters only is an empty search: nothing breaks');
assert.deepEqual(names('(x'), ['Delta <b>x</b>'], 'markup in a name is plain text to the search');

// filters: OR inside a field, AND across fields; the altitude list matches any of its levels
assert.deepEqual(names('', { yield_potential: new Set(['Low', 'Medium']) }), ['Alfa', 'Gamma']);
assert.deepEqual(names('', { yield_potential: new Set(['Low', 'Medium']), optimal_altitude: new Set(['High']) }), ['Gamma']);
assert.deepEqual(names('', { optimal_altitude: new Set(['Medium']) }), ['Alfa', 'Gamma']);
assert.deepEqual(names('', { stature: new Set() }), list.map(x => x.name), 'an empty choice is no filter');
assert.deepEqual(names('sweet', { stature: new Set(['Dwarf/Compact']) }), []);

// facets: the counts of one field with every OTHER filter applied
const f = facets(list, 'yield_potential', { query: '', selected: { optimal_altitude: new Set(['High']) } }, huOf);
assert.deepEqual(f, [{ value: 'Medium', count: 1 }, { value: 'Very High', count: 1 }], 'only the two varieties that suit a high altitude are counted, in scale order');
const own = facets(list, 'yield_potential', { query: '', selected: { yield_potential: new Set(['Low']) } }, huOf);
assert.ok(own.find(x => x.value === 'Medium'), 'a field does not filter its own counts');
assert.deepEqual(facets(list, 'optimal_altitude', { query: '', selected: {} }, huOf).map(x => [x.value, x.count]), [['Low', 1], ['Medium', 2], ['High', 2]], 'scale order, an altitude list counted per level');

// sorting
assert.deepEqual(sortVarieties(list, 'name').map(x => x.name), ['Alfa', 'Béta', 'Delta <b>x</b>', 'Gamma']);
assert.deepEqual(sortVarieties(list, 'yield').map(x => x.name), ['Béta', 'Gamma', 'Alfa', 'Delta <b>x</b>'], 'high to low, off the scale last');
assert.deepEqual(sortVarieties(list, 'quality').map(x => x.name)[0], 'Béta');
assert.deepEqual(sortVarieties(list, 'rust').map(x => x.name), ['Béta', 'Delta <b>x</b>', 'Gamma', 'Alfa'], 'the most resistant first, ties by name');
assert.equal(list[0].name, 'Alfa', 'the input is not reordered');

// compare rows: which rows differ
const rows = compareRows([list[0], list[1], list[2]], ['stature', 'yield_potential', 'bean_size']);
assert.deepEqual(rows.map(r => [r.field, r.differs]), [['stature', true], ['yield_potential', true], ['bean_size', false]]);
assert.deepEqual(rows[1].values, ['Low', 'Very High', 'Medium']);
assert.deepEqual(compareRows([], ['stature']), []);
console.log('Varieties filter test passed.');
```

- [ ] **Step 2: Run, see it fail**

Run: `node tests/run-varieties-filter.mjs`
Expected: FAIL (`Cannot find module '../web/varieties-filter.js'`)

- [ ] **Step 3: The module** `web/varieties-filter.js`

```js
// Search, filters, facet counts, sorting and compare rows of the Varieties page. Pure: arrays in, arrays out (tests/run-varieties-filter.mjs).
import { SCALES, altitudeLevels, scaleIndex } from './varieties-scales.js';

export const FILTER_FIELDS = ['quality_potential_high_altitude', 'optimal_altitude', 'coffee_leaf_rust', 'nematode', 'coffee_berry_disease', 'yield_potential', 'bean_size', 'stature', 'genetic_description'];

/** Lower case, no accents, every run of other characters one space. */
export const norm = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

/** The values of a field for filtering: the levels of an altitude list, else the one value (nothing when empty). */
export function valuesOf(variety, field) {
  if (field === 'optimal_altitude') return altitudeLevels(variety?.[field]);
  const v = variety?.[field];
  return v == null || String(v).trim() === '' ? [] : [String(v)];
}

/** What a search looks in: the name, summary, lineage, genetic description and breeder, in English and (when there is one) Hungarian. */
export function searchText(variety, hu) {
  const parts = [variety.name, variety.summary, variety.lineage, variety.genetic_description, variety.breeder];
  if (hu) parts.push(hu.summary, hu.lineage, hu.genetic_description);
  return norm(parts.filter(Boolean).join(' '));
}

const matches = (variety, query, selected, huOf, skipField = null) => {
  const q = norm(query);
  if (q && !searchText(variety, huOf?.(variety)).includes(q)) return false;
  for (const [field, set] of Object.entries(selected ?? {})) {
    if (field === skipField || !set || !set.size) continue;
    if (!valuesOf(variety, field).some(v => set.has(v))) return false;
  }
  return true;
};

export const applyFilters = (list, { query = '', selected = {} } = {}, huOf = () => null) => (Array.isArray(list) ? list : []).filter(v => matches(v, query, selected, huOf));

/** [{ value, count }] of one field, counted over what every OTHER filter and the search leave; in scale order, the rest after, alphabetical. */
export function facets(list, field, { query = '', selected = {} } = {}, huOf = () => null) {
  const count = new Map();
  for (const v of Array.isArray(list) ? list : []) {
    if (!matches(v, query, selected, huOf, field)) continue;
    for (const value of valuesOf(v, field)) count.set(value, (count.get(value) ?? 0) + 1);
  }
  const scale = SCALES[field] ?? [];
  const rank = value => { const i = scale.indexOf(value); return i < 0 ? scale.length : i; };
  return [...count].map(([value, n]) => ({ value, count: n })).sort((a, b) => rank(a.value) - rank(b.value) || a.value.localeCompare(b.value));
}

const SORT_FIELD = { yield: 'yield_potential', quality: 'quality_potential_high_altitude', rust: 'coffee_leaf_rust' };

/** A sorted copy: 'name' A to Z; 'yield', 'quality', 'rust' from the best down, a value off the scale last. */
export function sortVarieties(list, key) {
  const copy = [...(Array.isArray(list) ? list : [])];
  const byName = (a, b) => String(a.name).localeCompare(String(b.name));
  const field = SORT_FIELD[key];
  if (!field) return copy.sort(byName);
  return copy.sort((a, b) => {
    const ia = scaleIndex(field, a[field]), ib = scaleIndex(field, b[field]);
    return (ib < 0 ? -2 : ib) - (ia < 0 ? -2 : ia) || byName(a, b);
  });
}

/** One row per field: the value of each variety and whether they differ. */
export function compareRows(list, fields) {
  if (!Array.isArray(list) || !list.length) return [];
  return fields.map(field => {
    const values = list.map(v => (v[field] == null ? '' : String(v[field])));
    return { field, values, differs: new Set(values).size > 1 };
  });
}
```

- [ ] **Step 4: Run, see it pass**

Run: `node tests/run-varieties-filter.mjs`
Expected: `Varieties filter test passed.`

- [ ] **Step 5: Failing match test** `tests/run-varieties-match.mjs`

```js
// A Beans coffee's variety text to catalogue varieties (web/varieties-match.js): several in a field, aliases, spacing and case, the parenthesis in a name, and no false hit.
import assert from 'node:assert/strict';
import { matchVarieties, compact } from '../web/varieties-match.js';

const index = [{ slug: 'caturra', name: 'Caturra' }, { slug: 'catuai', name: 'Catuai' }, { slug: 'geisha-panama', name: 'Geisha (Panama)' }, { slug: 'sl28', name: 'SL28' },
  { slug: 'bourbon', name: 'Bourbon' }, { slug: 'bourbon-mayaguez-139', name: 'Bourbon Mayaguez 139' }, { slug: 'obata-red', name: 'Obata (Red)' }, { slug: 'jackson-2-1257', name: 'Jackson 2/1257' }];
const slugs = text => matchVarieties(text, index).map(m => m.slug);

assert.equal(compact('SL-28'), 'sl28');
assert.deepEqual(slugs('Caturra'), ['caturra']);
assert.deepEqual(slugs('caturra, Catuai'), ['caturra', 'catuai']);
assert.deepEqual(slugs('Caturra & Catuai'), ['caturra', 'catuai']);
assert.deepEqual(slugs('Caturra and Catuai'), ['caturra', 'catuai']);
assert.deepEqual(slugs('Caturra / Bourbon; SL 28'), ['caturra', 'bourbon', 'sl28']);
assert.deepEqual(slugs('SL-28'), ['sl28']);
assert.deepEqual(slugs('geisha'), ['geisha-panama'], 'the name without its parenthesis');
assert.deepEqual(slugs('Gesha'), ['geisha-panama'], 'an alias');
assert.deepEqual(slugs('Geisha (Panama)'), ['geisha-panama']);
assert.deepEqual(slugs('Obata'), ['obata-red']);
assert.deepEqual(slugs('Bourbon Mayaguez 139'), ['bourbon-mayaguez-139'], 'the whole name wins over a part of it');
assert.deepEqual(slugs('Bourbon'), ['bourbon']);
assert.deepEqual(slugs('Jackson 2/1257'), ['jackson-2-1257'], 'a name that contains a separator is tried whole first');
assert.deepEqual(slugs('Pink Bourbon'), [], 'not a catalogue name: no guess');
assert.deepEqual(slugs('Heirloom'), []);
assert.deepEqual(slugs('Caturra, Caturra'), ['caturra'], 'listed once');
for (const odd of ['', '   ', null, undefined, 5, '((', ',,,', 'x'.repeat(5000)]) assert.deepEqual(matchVarieties(odd, index), []);
assert.deepEqual(matchVarieties('Caturra', null), []);
assert.deepEqual(matchVarieties('Caturra', []), []);
console.log('Varieties match test passed.');
```

- [ ] **Step 6: Run, see it fail** — `node tests/run-varieties-match.mjs` → FAIL (module not found).

- [ ] **Step 7: The module** `web/varieties-match.js`

```js
// Finds the catalogue varieties named in a coffee's free-text "variety" (Beans). Exact names only, no guessing: the whole token must be a name, a name without its parenthesis or an alias.
import { norm } from './varieties-filter.js';

/** Letters and digits only, lower case, no accents: "SL-28", "SL 28" and "sl28" are one key. */
export const compact = s => norm(s).replace(/ /g, '');
const ALIASES = { gesha: 'geisha', 'sl 28': 'sl28' };
const SPLIT = /[,;/&+]|\band\b|\bund\b|\bés\b|\bet\b/i;

export function matchVarieties(text, index) {
  if (typeof text !== 'string' || !Array.isArray(index) || !index.length) return [];
  const keys = new Map();   // compact key -> variety (the first wins)
  for (const v of index) {
    for (const k of [compact(v.name), compact(String(v.name).replace(/\(.*?\)/g, ''))]) if (k && !keys.has(k)) keys.set(k, v);
  }
  const out = [], seen = new Set();
  const short = text.slice(0, 400);
  for (const raw of [short, ...short.split(SPLIT)]) {   // the whole text first (a name may hold a "/"), then its parts
    let k = compact(raw);
    if (!k) continue;
    if (ALIASES[k]) k = compact(ALIASES[k]);
    else if (ALIASES[norm(raw)]) k = compact(ALIASES[norm(raw)]);
    const v = keys.get(k);
    if (v && !seen.has(v.slug)) { seen.add(v.slug); out.push({ token: raw.trim(), slug: v.slug, name: v.name }); }
  }
  return out;
}
```

- [ ] **Step 8: Run, see it pass** — `node tests/run-varieties-match.mjs` → `Varieties match test passed.`

- [ ] **Step 9: Failing text test** `tests/run-varieties-text.mjs`

```js
// The Varieties page's own words (web/varieties-text.js): the same keys in English and Hungarian, a translation for each, every key the page uses exists, and the field labels cover the catalogue's fields.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { TEXT, FIELD_LABELS, tr, fieldLabel } from '../web/varieties-text.js';
import { FIELD_ORDER } from '../web/varieties-scales.js';

assert.deepEqual(Object.keys(TEXT.hu).sort(), Object.keys(TEXT.en).sort(), 'the same keys in both languages');
const SAME = new Set(['title']);
for (const k of Object.keys(TEXT.en)) { assert.ok(TEXT.en[k] && TEXT.hu[k], k); if (!SAME.has(k)) assert.notEqual(TEXT.hu[k], TEXT.en[k], `${k} is translated`); }
for (const f of FIELD_ORDER) { assert.ok(FIELD_LABELS.en[f] && FIELD_LABELS.hu[f], `a label for ${f}`); assert.notEqual(FIELD_LABELS.hu[f], FIELD_LABELS.en[f], `${f} is translated`); }
assert.deepEqual(Object.keys(FIELD_LABELS.hu).sort(), Object.keys(FIELD_LABELS.en).sort());
const html = fs.readFileSync(new URL('../web/varieties.html', import.meta.url), 'utf8');
const js = fs.readFileSync(new URL('../web/varieties-page.js', import.meta.url), 'utf8');
const used = new Set([...html.matchAll(/data-t(?:-ph|-aria)?="([a-zA-Z]+)"/g)].map(m => m[1]));
for (const m of js.matchAll(/\bt\('([a-zA-Z]+)'\)/g)) used.add(m[1]);
assert.ok(used.size >= 20, `the page uses its texts through keys (${used.size})`);
for (const k of used) assert.ok(k in TEXT.en, `the page uses ${k}, which is not defined`);
assert.equal(tr('hu', 'nope'), 'nope'); assert.equal(tr('xx', 'browse'), TEXT.en.browse);
assert.equal(fieldLabel('hu', 'stature'), FIELD_LABELS.hu.stature); assert.equal(fieldLabel('en', 'unknown_field'), 'unknown_field');
console.log('Varieties text test passed.');
```

- [ ] **Step 10: The module** `web/varieties-text.js` (the words of the page; the catalogue's content is in data/)

```js
// The Varieties page's own words in both languages. Pure data (tests/run-varieties-text.mjs checks the keys). The catalogue's content is not here: it is in data/ (CC BY-NC-ND).
export const TEXT = {
  en: {
    title: 'Varieties · Tools for GaggiMate', h1: 'Varieties',
    lead: 'The Arabica part of the World Coffee Research Coffee Varieties Catalog: 70 varieties with their agronomic and cup-quality data.',
    subnavLabel: 'Coffee knowledge', lexicon: 'Lexicon', varieties: 'Varieties',
    search: 'Search a variety, lineage or breeder…', searchLabel: 'Search the varieties', langLabel: 'Language', viewLabel: 'View',
    browse: 'Browse', guide: 'Guide', sort: 'Sort', sortName: 'Name', sortYield: 'Yield', sortQuality: 'Quality', sortRust: 'Rust resistance',
    clear: 'Clear filters', shown: 'varieties shown', noMatch: 'No variety matches. Loosen a filter or the search.',
    compare: 'Compare', compareAdd: 'Compare', compareFull: 'Three at most', compareHint: 'Pick two or three varieties to compare.', compareClear: 'Clear', compareBack: 'Back to the list',
    differs: 'differs', close: 'Close', definition: 'What this means', page: 'Catalogue page', latest: 'Latest at WCR', open: 'Open', back: 'Back',
    summary: 'Summary', genetics: 'Genetics and lineage', agronomics: 'Agronomics', cup: 'Cup and growing',
    missingTitle: 'No variety data on this server', missingBody: 'Copy the catalogue files to the data folder of this server, then reload:',
    guideTitle: 'The catalogue', guideFields: 'The variables', loading: 'Loading the varieties…', failed: 'The varieties could not be loaded. Reload the page to try again.',
    unknown: 'This variety is not in the catalogue.', credit: 'Source: World Coffee Research, Coffee Varieties Catalog (Arabica), revised 4 September 2025. Copyright World Coffee Research, 2025. Licensed CC BY-NC-ND 4.0: the data is shown unchanged and is not to be altered or redistributed.',
    unofficial: 'Hungarian text: unofficial translation, not from the WCR.', scaleOf: 'of',
  },
  hu: {
    title: 'Fajták · Tools for GaggiMate', h1: 'Fajták',
    lead: 'A World Coffee Research Coffee Varieties Catalog arabica része: 70 fajta mezőgazdasági és csésze-minőségi adatokkal.',
    subnavLabel: 'Kávéismeretek', lexicon: 'Lexikon', varieties: 'Fajták',
    search: 'Keress egy fajtát, származást vagy nemesítőt…', searchLabel: 'Keresés a fajták között', langLabel: 'Nyelv', viewLabel: 'Nézet',
    browse: 'Böngészés', guide: 'Útmutató', sort: 'Rendezés', sortName: 'Név', sortYield: 'Termés', sortQuality: 'Minőség', sortRust: 'Rozsdaellenállás',
    clear: 'Szűrők törlése', shown: 'fajta látszik', noMatch: 'Nincs találat. Lazíts egy szűrőn vagy a keresésen.',
    compare: 'Összehasonlítás', compareAdd: 'Összehasonlít', compareFull: 'Legfeljebb három', compareHint: 'Válassz két vagy három fajtát az összehasonlításhoz.', compareClear: 'Törlés', compareBack: 'Vissza a listához',
    differs: 'eltér', close: 'Bezár', definition: 'Mit jelent', page: 'Katalógus oldal', latest: 'Legfrissebb a WCR-nél', open: 'Megnyit', back: 'Vissza',
    summary: 'Összefoglaló', genetics: 'Genetika és származás', agronomics: 'Agronómia', cup: 'Csésze és termesztés',
    missingTitle: 'Nincs fajtaadat ezen a szerveren', missingBody: 'Másold a katalógus fájljait a szerver data mappájába, majd töltsd újra az oldalt:',
    guideTitle: 'A katalógus', guideFields: 'A változók', loading: 'A fajták betöltése…', failed: 'A fajtákat nem sikerült betölteni. Töltsd újra az oldalt, és próbáld újra.',
    unknown: 'Ez a fajta nincs a katalógusban.', credit: 'Forrás: World Coffee Research, Coffee Varieties Catalog (Arabica), átdolgozva 2025. szeptember 4. Copyright World Coffee Research, 2025. CC BY-NC-ND 4.0 licenc: az adatok változatlanul látszanak, nem módosíthatók és nem terjeszthetők tovább.',
    unofficial: 'Magyar szöveg: nem hivatalos fordítás, nem a WCR-től.', scaleOf: '/',
  },
};
export const FIELD_LABELS = {
  en: { stature: 'Stature', leaf_tip_color: 'Leaf tip color', bean_size: 'Bean size', yield_potential: 'Yield potential', quality_potential_high_altitude: 'Quality potential at high altitude',
        optimal_altitude: 'Optimal altitude', coffee_leaf_rust: 'Coffee leaf rust', nematode: 'Nematode', coffee_berry_disease: 'Coffee berry disease', year_of_first_production: 'Year of first production',
        nutrition_requirement: 'Nutrition requirement', ripening_of_fruit: 'Ripening of fruit', cherry_to_green_bean_outturn: 'Cherry to green bean outturn', planting_density: 'Planting density',
        additional_agronomic_information: 'Additional agronomic information', genetic_description: 'Genetic description', lineage: 'Lineage', breeder: 'Breeder' },
  hu: { stature: 'Termet', leaf_tip_color: 'Levélcsúcs színe', bean_size: 'Szemcseméret', yield_potential: 'Termőképesség', quality_potential_high_altitude: 'Minőségi potenciál magas tengerszint feletti magasságon',
        optimal_altitude: 'Optimális magasság', coffee_leaf_rust: 'Kávélevél-rozsda', nematode: 'Fonálféreg', coffee_berry_disease: 'Kávébogyó-betegség', year_of_first_production: 'Az első termés éve',
        nutrition_requirement: 'Tápanyagigény', ripening_of_fruit: 'A termés érése', cherry_to_green_bean_outturn: 'Cseresznye–zöldbab kihozatal', planting_density: 'Ültetési sűrűség',
        additional_agronomic_information: 'További agronómiai információ', genetic_description: 'Genetikai leírás', lineage: 'Származás', breeder: 'Nemesítő' },
};
export const tr = (lang, key) => (TEXT[lang] && TEXT[lang][key]) ?? TEXT.en[key] ?? key;
export const fieldLabel = (lang, field) => (FIELD_LABELS[lang] && FIELD_LABELS[lang][field]) ?? FIELD_LABELS.en[field] ?? field;
```

The text test reads `varieties.html` and `varieties-page.js`, which Task 7 writes: until then run it in Task 7. Its Step 11 here only checks the first two groups of assertions: create both files as empty stubs now (`<!doctype html>` and `export {};`), then re-run with real files in Task 7.

- [ ] **Step 11: Run** `node tests/run-varieties-text.mjs` once the stubs exist; expected: it fails only on `the page uses its texts through keys (0)`, everything before it passes. It passes completely at the end of Task 7.

- [ ] **Step 12: Commit** (only when asked): `git add web/varieties-*.js tests/run-varieties-*.mjs`

---

### Task 4: The guide extractor (developer tool, pdfplumber)

**Files:**
- Create: `devtools/extract_wcr_guide.py`
- Test: `tests/test_varieties_data.py` (the guide part; the rest in Task 5)

**Interfaces:**
- Produces `data/varieties-guide.json`: `{ source, licence, sections: [{id, title, page, text}], fields: {<field_key>: {label, text}}, contact: "..." }`. `id` is a slug of the title; `text` paragraphs are separated by a blank line. `fields` holds the definitions of pages 13-16 (the catalogue's text, as printed).

- [ ] **Step 1: The extractor** `devtools/extract_wcr_guide.py`

```python
"""Reads the chapters and the field definitions of the WCR Coffee Varieties Catalog PDF (pages 1-16 and the contact page) into data/varieties-guide.json.

    python devtools/extract_wcr_guide.py --pdf PATH/complete-1769602232.pdf [--out data/varieties-guide.json]

CC BY-NC-ND 4.0: the output is private working data under data/ (git-ignored, never committed or published). The text is copied as the PDF prints it, only line breaks inside a
paragraph are joined. A heading is a line set clearly larger than the body text. Needs pdfplumber (a developer tool). Prints the outline it found so it can be checked by eye;
exit code 1 when fewer sections or field definitions than expected were found."""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

import pdfplumber

LABELS = {  # the variables of pages 13-16 -> the key the records use
    'STATURE': 'stature', 'LEAF TIP COLOR': 'leaf_tip_color', 'BEAN SIZE': 'bean_size', 'YIELD POTENTIAL': 'yield_potential',
    'QUALITY POTENTIAL AT HIGH ALTITUDE': 'quality_potential_high_altitude', 'OPTIMAL ALTITUDE': 'optimal_altitude', 'COFFEE LEAF RUST': 'coffee_leaf_rust', 'NEMATODE': 'nematode',
    'COFFEE BERRY DISEASE': 'coffee_berry_disease', 'YEAR OF FIRST PRODUCTION': 'year_of_first_production', 'NUTRITION REQUIREMENT': 'nutrition_requirement',
    'RIPENING OF FRUIT': 'ripening_of_fruit', 'CHERRY TO GREEN BEAN OUTTURN': 'cherry_to_green_bean_outturn', 'PLANTING DENSITY': 'planting_density',
    'ADDITIONAL AGRONOMIC INFORMATION': 'additional_agronomic_information', 'GENETIC DESCRIPTION': 'genetic_description', 'LINEAGE': 'lineage', 'BREEDER': 'breeder',
}
slug = lambda s: re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
clean = lambda s: re.sub(r'[ \t]+', ' ', s.replace('­', '')).strip()


def lines_of(page):
    """[(text, size)] of the page, top to bottom: the words grouped by their vertical position, the size of a line the largest of its words."""
    words = page.extract_words(extra_attrs=['size'], keep_blank_chars=False, use_text_flow=False)
    rows = {}
    for w in words:
        rows.setdefault(round(w['top'] / 3), []).append(w)
    out = []
    for key in sorted(rows):
        ws = sorted(rows[key], key=lambda w: w['x0'])
        out.append((clean(' '.join(w['text'] for w in ws)), max(w['size'] for w in ws)))
    return out


def sections_of(pdf, first, last):
    """Sections between pages first..last (1-based): a heading line starts one, the lines after it are its paragraphs."""
    all_lines = [(n, lines_of(pdf.pages[n - 1])) for n in range(first, last + 1)]
    body = statistics.median(size for _n, ls in all_lines for _t, size in ls) if all_lines else 10
    sections, current = [], None
    for n, ls in all_lines:
        for text, size in ls:
            if not text:
                continue
            if size >= body * 1.25 and len(text) < 90:
                if current and not current['text'].strip() and current['page'] == n:   # a heading of two lines
                    current['title'] = clean(current['title'] + ' ' + text)
                else:
                    current = {'title': text, 'page': n, 'text': ''}
                    sections.append(current)
            elif current is not None:
                current['text'] += (' ' if current['text'] and not current['text'].endswith('\n') else '') + text
    for s in sections:
        s['id'] = slug(s['title'])
        s['text'] = clean(s['text'])
    return [s for s in sections if s['text']]


def field_definitions(pdf, first, last):
    text = '\n'.join(pdf.pages[n - 1].extract_text() or '' for n in range(first, last + 1))
    pattern = re.compile(r'^(' + '|'.join(re.escape(k) for k in sorted(LABELS, key=len, reverse=True)) + r')\s*$', re.M)
    found = list(pattern.finditer(text))
    out = {}
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(text)
        out[LABELS[m.group(1)]] = {'label': m.group(1), 'text': clean(re.sub(r'\s*\n\s*', ' ', text[m.end():end]))}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdf', required=True)
    ap.add_argument('--out', default='data/varieties-guide.json')
    args = ap.parse_args(argv)
    with pdfplumber.open(args.pdf) as pdf:
        sections = sections_of(pdf, 3, 12)
        fields = field_definitions(pdf, 13, 16)
        contact = clean(pdf.pages[len(pdf.pages) - 1].extract_text() or '')
    print('sections:', *[f'p{s["page"]} {s["title"]!r} ({len(s["text"])} chars)' for s in sections], sep='\n  ')
    print('fields:', ', '.join(fields))
    if len(sections) < 5 or len(fields) < 15:
        print('FINDING: fewer sections or field definitions than expected')
        return 1
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    data = {'source': 'World Coffee Research, Coffee Varieties Catalog (Arabica + Robusta), date revised 2025-09-04, varieties.worldcoffeeresearch.org',
            'licence': 'CC BY-NC-ND 4.0: private working data, not to be committed, altered or distributed', 'sections': sections, 'fields': fields, 'contact': contact}
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    print('wrote', args.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
```

- [ ] **Step 2: Run it on the real PDF and read the outline**

Run: `python devtools/extract_wcr_guide.py --pdf ../coffee_types/complete-1769602232.pdf`
Expected: an outline of at least 5 sections for pages 3-12 (About the Catalog, What's included, Partners and reviewers, the Arabica chapter's headings) and at least 15 field names; `wrote data/varieties-guide.json`. If the heading rule finds too many or too few (a heading line split, a pull-quote taken for a heading), adjust the `1.25` factor or the 90-character limit in `sections_of`, re-run, and read the outline again until each section title is a real heading of the PDF. The owner's eyes decide this step.

- [ ] **Step 3: Failing then passing guide check** in `tests/test_varieties_data.py` (the file Task 5 completes; it skips itself when `data/varieties*.json` do not exist):

```python
"""The real catalogue files in data/ (they exist on the owner's machine, never in the repository; every check skips itself without them): 70 Arabica varieties, the guide, and the
Hungarian text complete and consistent (Task 5), and no catalogue text in any tracked file."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import re
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
DATA = APP / 'data'
if not (DATA / 'varieties.json').exists():
    print('Varieties data test skipped: no data/varieties.json here.')
    sys.exit(0)

cat = json.loads((DATA / 'varieties.json').read_text(encoding='utf-8'))
arabica = [v for v in cat['varieties'] if v['species'] == 'arabica']
assert len(arabica) == 70, len(arabica)

if (DATA / 'varieties-guide.json').exists():
    guide = json.loads((DATA / 'varieties-guide.json').read_text(encoding='utf-8'))
    assert len(guide['sections']) >= 5 and all(s['title'] and s['text'] for s in guide['sections'])
    assert len(guide['fields']) >= 15 and {'stature', 'yield_potential', 'coffee_leaf_rust', 'optimal_altitude'} <= set(guide['fields'])

# Hungarian (Task 5 appends its checks here)
print('Varieties data test passed.')
```

Run: `python tests/test_varieties_data.py`
Expected: `Varieties data test passed.` on the owner's machine after Step 2; the skip line elsewhere.

- [ ] **Step 4: Commit** (only when asked): `git add devtools/extract_wcr_guide.py tests/test_varieties_data.py` (the guide file itself stays in `data/`).

---

### Task 5: The scale glossary check and the Hungarian text (in batches)

**Files:**
- Create: `devtools/varieties_hu_tool.py`
- Modify: `tests/test_varieties_data.py`
- Produces (data, not committed): `data/varieties-hu.json`

**Interfaces:**
- `data/varieties-hu.json` shape: `{ "note_hu": "A magyar szöveg nem hivatalos fordítás, nem a WCR kiadványából való.", "varieties": { "<slug>": { "summary", "genetic_description", "lineage", "additional_agronomic_information", "planting_density" } }, "guide": { "sections": { "<id>": { "title", "text" } }, "fields": { "<key>": { "text" } } } }`. A text field that is empty in English is empty (or absent) in Hungarian.
- Translated fields of a variety: `summary`, `genetic_description`, `lineage`, `additional_agronomic_information`, `planting_density`. Names, breeders, numbers, units and Latin names stay as they are; scale words come from `HU_VALUE` in code.

- [ ] **Step 1: The tool** `devtools/varieties_hu_tool.py`

```python
"""Helps to build data/varieties-hu.json, the Hungarian text of the Arabica varieties and of the guide, in batches. Private working data (CC BY-NC-ND 4.0), never committed.

    python devtools/varieties_hu_tool.py show N          # batch N (10 varieties, 1-7): the English text to translate, as JSON on stdout
    python devtools/varieties_hu_tool.py guide           # the guide's sections and field definitions to translate, as JSON on stdout
    python devtools/varieties_hu_tool.py merge FILE      # merge a translated batch (the same shape, Hungarian text) into data/varieties-hu.json
    python devtools/varieties_hu_tool.py status          # how much is translated"""
import json
import sys
from pathlib import Path

DATA = Path('data')
FIELDS = ('summary', 'genetic_description', 'lineage', 'additional_agronomic_information', 'planting_density')
NOTE = 'A magyar szöveg nem hivatalos fordítás, nem a WCR kiadványából való.'
slug = lambda s: __import__('re').sub(r'[^a-z0-9]+', '-', str(s).lower()).strip('-')


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default


def arabica():
    return [v for v in load('varieties.json', {'varieties': []})['varieties'] if v.get('species') == 'arabica']


def show(n):
    batch = arabica()[(n - 1) * 10:n * 10]
    print(json.dumps({slug(v['name']): {f: v.get(f) or '' for f in FIELDS if v.get(f)} for v in batch}, ensure_ascii=False, indent=1))


def guide():
    g = load('varieties-guide.json', {})
    print(json.dumps({'sections': {s['id']: {'title': s['title'], 'text': s['text']} for s in g.get('sections', [])},
                      'fields': {k: {'text': v['text']} for k, v in g.get('fields', {}).items()}}, ensure_ascii=False, indent=1))


def merge(path):
    hu = load('varieties-hu.json', {'note_hu': NOTE, 'varieties': {}, 'guide': {'sections': {}, 'fields': {}}})
    batch = json.loads(Path(path).read_text(encoding='utf-8'))
    if 'sections' in batch or 'fields' in batch:   # a guide batch
        for part in ('sections', 'fields'):
            hu.setdefault('guide', {}).setdefault(part, {}).update(batch.get(part, {}))
    else:
        hu.setdefault('varieties', {}).update(batch)
    hu['note_hu'] = NOTE
    (DATA / 'varieties-hu.json').write_text(json.dumps(hu, ensure_ascii=False, indent=1), encoding='utf-8')
    status()


def status():
    hu = load('varieties-hu.json', {})
    have = hu.get('varieties', {})
    want = arabica()
    done = sum(1 for v in want if all((not v.get(f)) or have.get(slug(v['name']), {}).get(f) for f in FIELDS))
    g = load('varieties-guide.json', {})
    gs = sum(1 for s in g.get('sections', []) if hu.get('guide', {}).get('sections', {}).get(s['id'], {}).get('text'))
    gf = sum(1 for k in g.get('fields', {}) if hu.get('guide', {}).get('fields', {}).get(k, {}).get('text'))
    print(f'varieties {done}/{len(want)}, guide sections {gs}/{len(g.get("sections", []))}, field definitions {gf}/{len(g.get("fields", {}))}')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    {'show': lambda: show(int(sys.argv[2])), 'guide': guide, 'merge': lambda: merge(sys.argv[2]), 'status': status}[cmd]()
```

- [ ] **Step 2: Failing consistency checks** appended to `tests/test_varieties_data.py` (before the final `print`), active when `data/varieties-hu.json` exists:

```python
from itertools import chain
sys.path.insert(0, str(APP / 'devtools'))

HU_FIELDS = ('summary', 'genetic_description', 'lineage', 'additional_agronomic_information', 'planting_density')
slug = lambda s: re.sub(r'[^a-z0-9]+', '-', str(s).lower()).strip('-')
digits = lambda s: re.findall(r'\d+(?:[.,]\d+)?', str(s))

# every scale word the records use is in the glossary (web/varieties-scales.js): read the module's two tables with Node
glossary = json.loads(subprocess.run(['node', '-e', "import('./web/varieties-scales.js').then(m=>console.log(JSON.stringify({s:m.SCALES,h:m.HU_VALUE})))"], cwd=APP, capture_output=True, text=True, check=True).stdout)
known = set(glossary['h'])
for v in arabica:
    for field in ('stature', 'leaf_tip_color', 'bean_size', 'yield_potential', 'quality_potential_high_altitude', 'coffee_leaf_rust', 'nematode', 'coffee_berry_disease', 'year_of_first_production',
                  'nutrition_requirement', 'ripening_of_fruit', 'cherry_to_green_bean_outturn'):
        assert v.get(field) in known, f'{v["name"]}: {field} = {v.get(field)!r} is not in HU_VALUE'
    for level in str(v.get('optimal_altitude', '')).split(','):
        assert level.strip() in known, f'{v["name"]}: altitude {level!r}'

hu_path = DATA / 'varieties-hu.json'
if hu_path.exists():
    hu = json.loads(hu_path.read_text(encoding='utf-8'))
    assert 'nem hivatalos' in hu['note_hu']
    for v in arabica:
        h = hu['varieties'].get(slug(v['name']))
        assert h, f'{v["name"]}: no Hungarian entry'
        for f in HU_FIELDS:
            if v.get(f):
                assert h.get(f), f'{v["name"]}: {f} is not translated'
                assert digits(h[f]) == digits(v[f]), f'{v["name"]}: the numbers of {f} differ: {digits(v[f])} vs {digits(h[f])}'
                assert h[f] != v[f] or len(v[f]) < 25 or f in ('lineage', 'genetic_description'), f'{v["name"]}: {f} is the English text'
            else:
                assert not h.get(f), f'{v["name"]}: Hungarian {f} where the English is empty'
    if (DATA / 'varieties-guide.json').exists():
        g = json.loads((DATA / 'varieties-guide.json').read_text(encoding='utf-8'))
        for s in g['sections']:
            t = hu['guide']['sections'].get(s['id'], {})
            assert t.get('title') and t.get('text'), f'guide section {s["id"]} is not translated'
            assert digits(t['text']) == digits(s['text']), f'guide section {s["id"]}: the numbers differ'
        for key, fdef in g['fields'].items():
            assert hu['guide']['fields'].get(key, {}).get('text'), f'field definition {key} is not translated'

# no catalogue text in any tracked file: the longest English texts of the data must not appear in git
try:
    tracked = subprocess.run(['git', 'ls-files'], cwd=APP, capture_output=True, text=True, check=True).stdout.split('\n')
except (OSError, subprocess.CalledProcessError):
    tracked = []
needles = [v['summary'] for v in arabica if len(v.get('summary', '')) > 60] + [v['additional_agronomic_information'] for v in arabica if len(v.get('additional_agronomic_information') or '') > 60]
if tracked and needles:
    for rel in tracked:
        p = APP / rel
        if p.suffix.lower() not in ('.py', '.js', '.html', '.css', '.json', '.md', '.mjs', '.txt', '') or not p.is_file() or p.stat().st_size > 2_000_000:
            continue
        text = p.read_text(encoding='utf-8', errors='replace')
        for n in needles:
            assert n not in text, f'catalogue text in a tracked file: {rel}'
```

Run: `python tests/test_varieties_data.py`
Expected: FAIL at the glossary check if a scale word is missing from `HU_VALUE` (fix the glossary), then at `no Hungarian entry` (the data is not translated yet): that is the red state for the batches.

- [ ] **Step 3: Batches 1-7 (70 varieties).** For each N from 1 to 7:
  - [ ] `python devtools/varieties_hu_tool.py show N > "$TEMP/hu-batch-N-en.json"`, read it.
  - [ ] Write the Hungarian in `$TEMP/hu-batch-N.json` (same keys, Hungarian values), by these rules: one glossary (the scale words of `HU_VALUE`; "yield" termés, "rust" rozsda, "cup quality" csészeminőség, "cherry" cseresznye, "green bean" zöldbab, "landrace" tájfajta, "drought" aszály), botanical and variety names unchanged (Latin names too), numbers, ranges and units exactly as in English (the catalogue's units are metric), plain sentences, no additions, no omissions.
  - [ ] `python devtools/varieties_hu_tool.py merge "$TEMP/hu-batch-N.json"` and read `varieties X/70`.
  - [ ] `python tests/test_varieties_data.py`: a batch passes when its varieties no longer appear in the failures (the first failure now names a variety of a later batch).

- [ ] **Step 4: The guide.** `python devtools/varieties_hu_tool.py guide > "$TEMP/hu-guide-en.json"`; translate in chunks of at most 8 sections or 8 definitions into `$TEMP/hu-guide-K.json` (`{"sections": {id: {title, text}}}` or `{"fields": {key: {text}}}`), merge each, and run the test. The chapter text keeps its paragraph breaks (a blank line) and every number.

- [ ] **Step 5: Run** `python tests/test_varieties_data.py`
Expected: `Varieties data test passed.`; and `python devtools/varieties_hu_tool.py status` shows `varieties 70/70` and every guide part complete.

- [ ] **Step 6: The owner reads a sample.** Ask the owner to read the Hungarian of five varieties and two guide sections before it is relied on (it is an unofficial translation); fix what they mark by editing `data/varieties-hu.json` with the tool's `merge`.

- [ ] **Step 7: Commit** (only when asked): `git add devtools/varieties_hu_tool.py tests/test_varieties_data.py` (never `data/`).

---

### Task 6: Theme and shared sub-nav

**Files:**
- Modify: `web/lexicon.html` (a sub-nav), `web/info.html` (the Coffee knowledge card), `web/theme.css` only if a token is missing (the page uses existing `--gm-*` tokens: no new token is planned)
- Test: `tests/test_varieties_page.py`

**Interfaces:**
- Produces: on `lexicon.html` and `varieties.html`, `<nav class="gm-subnav" aria-label="Coffee knowledge">` with two links; on `info.html`, `<section class="card kn-card" id="knowledge">` with a link to each page (replaces the single Lexicon card).

- [ ] **Step 1: Failing static test** `tests/test_varieties_page.py`

```python
"""The Varieties page wiring (static): the shell every page has, no outside address but the user-clicked WCR link, the sub-nav on both pages, the Info card, the Beans link,
44 px controls, no colour literal."""
import testmode  # noqa: F401  (first: no connection off this computer)
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / 'web'
read = lambda p: (WEB / p).read_text(encoding='utf-8')
html, page = read('varieties.html'), read('varieties-page.js')

assert '<link rel="stylesheet" href="theme.css">' in html and "localStorage.getItem('gm-theme')" in html and '<script src="shell.js"></script>' in html and 'class="gm-bar"' in html
assert '<script type="module" src="varieties-page.js"></script>' in html
for want in ('id="varSearch"', 'id="varMain"', 'data-lang="en"', 'data-lang="hu"', 'data-view="browse"', 'data-view="guide"', 'aria-label="Coffee knowledge"', 'href="lexicon.html"'):
    assert want in html, want
# only the WCR link may be an outside address, and only as a link
for name, text in (('varieties.html', html), ('varieties-page.js', page)):
    for url in re.findall(r'https?://[^\s"\'`<>)]+', text):
        assert url.startswith('https://varieties.worldcoffeeresearch.org'), f'{name}: outside address {url}'
assert 'fetch(' in page and page.count('fetch(') == 1 and "'/api/varieties'" in page and 'XMLHttpRequest' not in page and 'sendBeacon' not in page
assert re.search(r'min-height:44px', html) and "const LANG_KEY = 'gm-flavour-lang';" in page and "localStorage.getItem(LANG_KEY) === 'hu' ? 'hu' : 'en'" in page
assert not re.search(r'#[0-9a-fA-F]{3,8}\b', re.sub(r'&#\d+;', '', html.split('<style>')[1].split('</style>')[0])), 'no colour literal in the page CSS'
# the sub-nav on the Lexicon page, the Info card, the Beans link
lex = read('lexicon.html')
assert 'aria-label="Coffee knowledge"' in lex and 'href="varieties.html"' in lex
info = read('info.html')
assert 'id="knowledge"' in info and 'href="varieties.html"' in info and 'href="lexicon.html"' in info
beans = read('beans.html')
assert "'/api/varieties/index'" in beans and 'varieties-match.js' in beans and 'varieties.html#v=' in beans
print('Varieties page test passed.')
```

- [ ] **Step 2: Run it, see it fail**: `python tests/test_varieties_page.py` → FAIL (`varieties.html` not found).

- [ ] **Step 3: The sub-nav** in `web/lexicon.html`, inside `<div class="gm-page-head compact">` after the `<h1>`:

```html
    <nav class="gm-subnav" aria-label="Coffee knowledge"><a href="lexicon.html" aria-current="page" data-t="lexicon">Lexicon</a><a href="varieties.html" data-t="varieties">Varieties</a></nav>
```
Add the keys `lexicon: 'Lexicon'`, `varieties: 'Varieties'`, `subnavLabel: 'Coffee knowledge'` to `web/lexicon-text.js` (English; Hungarian `Lexikon`, `Fajták`, `Kávéismeretek`) and `data-t-aria="subnavLabel"` on the nav. `tests/run-lexicon-text.mjs` keeps passing (same keys both languages, translated).

- [ ] **Step 4: The Info card.** In `web/info.html` replace the `lex-card` section with one card holding two buttons:

```html
    <section class="card lex-card" id="knowledge" aria-labelledby="knTitle">
      <div>
        <h2 id="knTitle">Coffee knowledge</h2>
        <p>The World Coffee Research Sensory Lexicon on the SCA flavour wheel, and the Arabica part of the World Coffee Research Coffee Varieties Catalog, in English and Hungarian.</p>
      </div>
      <span class="kn-buttons"><a class="lex-open" id="lexicon" href="lexicon.html"><span>Lexicon</span></a><a class="lex-open" href="varieties.html"><span>Varieties</span></a></span>
    </section>
```
with `.kn-buttons{display:flex;flex-wrap:wrap;gap:8px}` next to the `.lex-open` rules. Update `tests/test_lexicon_page.py` (`href="lexicon.html"` check on info) accordingly: it asserts `class="lex-open" href="lexicon.html"`; change to `href="lexicon.html"` inside the `knowledge` section.

- [ ] **Step 5: Commit** (only when asked) after Task 7 and 8 make the test pass.

---

### Task 7: The Varieties page

**Files:**
- Create: `web/varieties.html`, `web/varieties-page.js`
- Test: `tests/test_varieties_page.py` (Task 6), `tests/run-varieties-text.mjs` (Task 3), `tests/check_varieties.py` (Task 9)

**Interfaces:**
- Consumes: `/api/varieties`, `varieties-scales.js`, `varieties-filter.js`, `varieties-text.js`.
- Produces: the page; deep links `varieties.html#v=<slug>` (a variety) and `#guide`.

- [ ] **Step 1: The markup** `web/varieties.html`: the same `<head>` and app bar as `lexicon.html` (copy them: theme script, `theme.css`, `shell.js`, icons, `<meta name="color-scheme">`), `<title data-t>`, then:

```html
<main class="shell">
  <div class="gm-page-head compact"><h1 class="gm-page-title" data-t="h1">Varieties</h1>
    <nav class="gm-subnav" aria-label="Coffee knowledge" data-t-aria="subnavLabel"><a href="lexicon.html" data-t="lexicon">Lexicon</a><a href="varieties.html" aria-current="page" data-t="varieties">Varieties</a></nav></div>
  <p class="var-lead" data-t="lead">The Arabica part of the World Coffee Research Coffee Varieties Catalog: 70 varieties with their agronomic and cup-quality data.</p>
  <section class="var-bar" aria-label="Search and settings">
    <label class="var-find"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/></svg><input id="varSearch" type="search" data-t-ph="search" placeholder="Search a variety, lineage or breeder…" data-t-aria="searchLabel" aria-label="Search the varieties" autocomplete="off" maxlength="60"></label>
    <span class="var-group" role="group" data-t-aria="langLabel" aria-label="Language"><button type="button" class="var-chip" data-lang="en" aria-pressed="true">English</button><button type="button" class="var-chip" data-lang="hu" aria-pressed="false">Magyar</button></span>
    <span class="var-group" role="group" data-t-aria="viewLabel" aria-label="View"><button type="button" class="var-chip" data-view="browse" aria-pressed="true" data-t="browse">Browse</button><button type="button" class="var-chip" data-view="guide" aria-pressed="false" data-t="guide">Guide</button></span>
  </section>
  <div id="varMain" aria-live="polite"></div>
  <div id="varTray" class="var-tray" hidden></div>
  <p class="var-credit" id="varCredit"></p>
</main>
<script type="module" src="varieties-page.js"></script>
<script src="shell.js"></script>
```
The page `<style>` (tokens only): `.var-bar` like `.lex-bar` (flex, wrap, surface, border, radius panel); `.var-chip`, `.var-find input`, `.var-group` as the Lexicon page's `.lex-chip`, `.lex-find`, `.lex-group` (44 px); `.var-layout{display:grid;grid-template-columns:minmax(220px,260px) minmax(0,1fr);gap:16px}` becoming one column at 900 px; `.var-filters` a panel with `<fieldset>` groups of `.var-opt` toggle buttons (`min-height:44px`, `aria-pressed`, the count in `<small>`); `.var-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}`; `.var-card` (surface, `--gm-line` border, `--gm-radius-panel`, a `<button>` name area, mini bars, a compare toggle); `.vbar{display:inline-grid;grid-auto-flow:column;gap:2px}` with `.vbar i{width:14px;height:8px;border-radius:2px;background:var(--gm-line)}` and `.vbar i.on{background:var(--gm-accent)}` (resistance fields `i.on` use `--gm-good`; a field off its scale shows a dash); the detail `.var-detail` (a sticky panel on ≥1000 px, a full-screen `dialog`-like overlay on a phone: `position:fixed;inset:0;overflow:auto` below 700 px, with a 44 px close button); `.var-tray` fixed at the bottom with the safe-area inset; `.var-table` for compare (a scroll container `overflow-x:auto`, differing rows `background:var(--gm-accent-soft)`); `.var-guide` two columns (an anchor list, the text at 65 characters). Focus rings via `:focus-visible`.

- [ ] **Step 2: The script** `web/varieties-page.js` (module). Complete code:

```js
// The Varieties page: browse and filter the Arabica part of the WCR Coffee Varieties Catalog, read a full entry, compare up to three, read the guide; English or Hungarian.
// Read only: one same-origin request (/api/varieties); the only outside address is a link the person clicks.
import { SCALES, FIELD_ORDER, scaleIndex, valueText, altitudeLevels } from './varieties-scales.js';
import { FILTER_FIELDS, applyFilters, facets, sortVarieties, compareRows, valuesOf } from './varieties-filter.js';
import { tr, fieldLabel } from './varieties-text.js';

const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const LANG_KEY = 'gm-flavour-lang';
const readLang = () => { try { return localStorage.getItem(LANG_KEY) === 'hu' ? 'hu' : 'en'; } catch { return 'en'; } };
const keepLang = l => { try { localStorage.setItem(LANG_KEY, l); } catch { /* not kept */ } };
const WCR = 'https://varieties.worldcoffeeresearch.org';

const st = { lang: readLang(), view: 'browse', data: null, failed: false, query: '', selected: {}, sort: 'name', open: '', compare: [] };
const t = key => tr(st.lang, key);
const huOf = v => st.data?.hu?.varieties?.[v.slug] ?? null;
const list = () => st.data?.varieties ?? [];
const bySlug = slug => list().find(v => v.slug === slug) ?? null;

/** The text of a record's field in the chosen language: the Hungarian text when there is one, else the catalogue's own. */
function text(v, field) {
  const hu = st.lang === 'hu' ? huOf(v)?.[field] : null;
  return hu || v[field] || '';
}
const sectionTitle = s => (st.lang === 'hu' && st.data.hu?.guide?.sections?.[s.id]?.title) || s.title;
const sectionText = s => (st.lang === 'hu' && st.data.hu?.guide?.sections?.[s.id]?.text) || s.text;
const defOf = key => (st.lang === 'hu' && st.data.hu?.guide?.fields?.[key]?.text) || st.data.guide?.fields?.[key]?.text || '';

function translateStatic() {
  document.documentElement.lang = st.lang;
  document.title = t('title');
  document.querySelectorAll('[data-t]').forEach(e => { e.textContent = t(e.dataset.t); });
  document.querySelectorAll('[data-t-ph]').forEach(e => { e.placeholder = t(e.dataset.tPh); });
  document.querySelectorAll('[data-t-aria]').forEach(e => e.setAttribute('aria-label', t(e.dataset.tAria)));
  $('varCredit').textContent = t('credit') + (st.lang === 'hu' ? ' ' + t('unofficial') : '');
}

/** A scale as segments: how far along its scale a value is (an altitude list lights its levels); off the scale, a dash. */
function bar(field, value) {
  const scale = SCALES[field];
  if (!scale) return '';
  const label = `${fieldLabel(st.lang, field)}: ${valueText(field, value, st.lang)}`;
  let on;
  if (field === 'optimal_altitude') { const levels = altitudeLevels(value); on = scale.map(l => levels.includes(l)); if (!levels.length) return `<span class="vdash" aria-label="${esc(label)}">–</span>`; }
  else { const i = scaleIndex(field, value); if (i < 0) return `<span class="vdash" aria-label="${esc(label)}">–</span>`; on = scale.map((_, k) => k <= i); }
  const good = ['coffee_leaf_rust', 'nematode', 'coffee_berry_disease'].includes(field) ? ' good' : '';
  return `<span class="vbar${good}" role="img" aria-label="${esc(label)}">${on.map(o => `<i class="${o ? 'on' : ''}"></i>`).join('')}</span>`;
}

// ---- the filters (a panel of toggle buttons with live counts)
function filtersHtml() {
  const state = { query: st.query, selected: st.selected };
  const groups = FILTER_FIELDS.map(field => {
    const opts = facets(list(), field, state, huOf);
    if (!opts.length) return '';
    return `<fieldset class="var-fs"><legend>${esc(fieldLabel(st.lang, field))}</legend>${opts.map(o => {
      const on = st.selected[field]?.has(o.value);
      const sample = field === 'genetic_description' ? list().find(v => v.genetic_description === o.value) : null;
      const word = field === 'genetic_description' ? (st.lang === 'hu' && huOf(sample)?.genetic_description) || o.value : valueText(field, o.value, st.lang);
      return `<button type="button" class="var-opt" data-filter="${esc(field)}" data-value="${esc(o.value)}" aria-pressed="${!!on}">${esc(word)} <small>${o.count}</small></button>`;
    }).join('')}</fieldset>`;
  }).join('');
  return `<aside class="var-filters" aria-label="Filters">${groups}<button type="button" class="var-clear" data-clear>${esc(t('clear'))}</button></aside>`;
}

function cardHtml(v) {
  const inCmp = st.compare.includes(v.slug), full = st.compare.length >= 3 && !inCmp;
  const mini = ['quality_potential_high_altitude', 'yield_potential', 'coffee_leaf_rust'].map(f => `<div class="vrow"><span>${esc(fieldLabel(st.lang, f))}</span>${bar(f, v[f])}</div>`).join('');
  return `<article class="var-card"><button type="button" class="var-name" data-open="${esc(v.slug)}"><b>${esc(v.name)}</b><span>${esc(text(v, 'summary'))}</span></button>${mini}`
    + `<label class="var-cmp${full ? ' off' : ''}"><input type="checkbox" data-cmp="${esc(v.slug)}"${inCmp ? ' checked' : ''}${full ? ' disabled' : ''}> ${esc(full ? t('compareFull') : t('compareAdd'))}</label></article>`;
}

function drawBrowse(box) {
  const shown = sortVarieties(applyFilters(list(), { query: st.query, selected: st.selected }, huOf), st.sort);
  const sorts = [['name', 'sortName'], ['yield', 'sortYield'], ['quality', 'sortQuality'], ['rust', 'sortRust']];
  box.innerHTML = `<div class="var-layout">${filtersHtml()}<section><div class="var-head"><span>${shown.length} ${esc(t('shown'))}</span>`
    + `<label>${esc(t('sort'))} <select id="varSort">${sorts.map(([k, key]) => `<option value="${k}"${st.sort === k ? ' selected' : ''}>${esc(t(key))}</option>`).join('')}</select></label></div>`
    + (shown.length ? `<div class="var-grid">${shown.map(cardHtml).join('')}</div>` : `<p class="hint">${esc(t('noMatch'))}</p>`) + `</section></div>`;
}

// ---- the entry of one variety
function detailHtml(v) {
  const hu = st.lang === 'hu';
  const rows = FIELD_ORDER.filter(f => v[f] !== undefined && v[f] !== null && String(v[f]).trim() !== '').map(f => {
    const scaled = SCALES[f];
    const value = ['planting_density', 'additional_agronomic_information', 'lineage', 'breeder', 'genetic_description'].includes(f) ? text(v, f) : valueText(f, v[f], st.lang);
    const def = defOf(f);
    return `<dt><button type="button" class="var-def" data-def="${esc(f)}" aria-expanded="false" title="${esc(t('definition'))}">${esc(fieldLabel(st.lang, f))}</button></dt>`
      + `<dd>${scaled ? bar(f, v[f]) + ' ' : ''}${esc(value)}${def ? `<p class="var-defbox" data-defbox="${esc(f)}" hidden>${esc(def)}</p>` : ''}</dd>`;
  }).join('');
  return `<div class="var-detail" role="region" aria-label="${esc(v.name)}"><div class="var-dhead"><h2>${esc(v.name)}</h2><button type="button" class="var-close" data-close aria-label="${esc(t('close'))}">✕</button></div>`
    + `<p class="var-sum">${esc(text(v, 'summary'))}</p><dl class="var-facts">${rows}</dl>`
    + `<p class="var-meta">${esc(t('page'))} ${esc(v.page)} · <a href="${WCR}" target="_blank" rel="noopener">${esc(t('latest'))} ↗</a>${hu ? ` · ${esc(t('unofficial'))}` : ''}</p></div>`;
}

function drawCompare(box) {
  const picked = st.compare.map(bySlug).filter(Boolean);
  const rows = compareRows(picked, FIELD_ORDER.filter(f => SCALES[f] || ['genetic_description', 'lineage'].includes(f)));
  box.innerHTML = `<p><button type="button" class="var-chip" data-view="browse">← ${esc(t('compareBack'))}</button></p><div class="var-scroll"><table class="var-table"><thead><tr><th></th>${picked.map(v => `<th><button type="button" data-open="${esc(v.slug)}">${esc(v.name)}</button></th>`).join('')}</tr></thead><tbody>`
    + rows.map(r => `<tr class="${r.differs ? 'diff' : ''}"><th scope="row">${esc(fieldLabel(st.lang, r.field))}${r.differs ? `<small> · ${esc(t('differs'))}</small>` : ''}</th>${picked.map((v, i) => `<td>${SCALES[r.field] ? bar(r.field, v[r.field]) + ' ' : ''}${esc(SCALES[r.field] ? valueText(r.field, v[r.field], st.lang) : text(v, r.field))}</td>`).join('')}</tr>`).join('')
    + `</tbody></table></div>`;
}

function drawGuide(box) {
  const sections = st.data?.guide?.sections ?? [], fields = st.data?.guide?.fields ?? {};
  const toc = sections.map(s => `<li><a href="#g-${esc(s.id)}">${esc(sectionTitle(s))}</a></li>`).join('');
  const body = sections.map(s => `<section id="g-${esc(s.id)}"><h3>${esc(sectionTitle(s))}</h3>${sectionText(s).split(/\n\s*\n/).map(p => `<p>${esc(p)}</p>`).join('')}</section>`).join('');
  const defs = Object.keys(fields).map(k => `<dt>${esc(fieldLabel(st.lang, k))}</dt><dd>${esc(defOf(k))}</dd>`).join('');
  box.innerHTML = `<div class="var-guide"><nav aria-label="${esc(t('guideTitle'))}"><ul>${toc}</ul></nav><div><h2>${esc(t('guideTitle'))}</h2>${body}<h2>${esc(t('guideFields'))}</h2><dl class="var-facts">${defs}</dl></div></div>`;
}

function drawMissing(box) {
  const files = (st.data?.missing?.length ? st.data.missing : ['varieties.json', 'varieties-guide.json', 'varieties-hu.json']);
  box.innerHTML = `<div class="var-empty"><h2>${esc(t('missingTitle'))}</h2><p>${esc(t('missingBody'))}</p><ul>${files.map(f => `<li><code>data/${esc(f)}</code></li>`).join('')}</ul></div>`;
}

function drawTray() {
  const tray = $('varTray');
  const picked = st.compare.map(bySlug).filter(Boolean);
  tray.hidden = !picked.length || st.view === 'guide';
  if (tray.hidden) return;
  tray.innerHTML = `<span>${picked.map(v => `<b>${esc(v.name)}</b>`).join(' · ')}${picked.length < 2 ? ` <small>${esc(t('compareHint'))}</small>` : ''}</span>`
    + `<button type="button" class="var-chip" data-view="compare"${picked.length < 2 ? ' disabled' : ''}>${esc(t('compare'))} (${picked.length})</button><button type="button" class="var-chip" data-cmp-clear>${esc(t('compareClear'))}</button>`;
}

function draw() {
  translateStatic();
  document.querySelectorAll('[data-lang]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.lang === st.lang)));
  document.querySelectorAll('[data-view]').forEach(b => { if (b.closest('.var-bar')) b.setAttribute('aria-pressed', String(b.dataset.view === (st.view === 'compare' ? 'browse' : st.view))); });
  const box = $('varMain');
  if (st.failed) { box.innerHTML = `<p class="hint">${esc(t('failed'))}</p>`; return; }
  if (!st.data) { box.innerHTML = `<p class="hint">${esc(t('loading'))}</p>`; return; }
  if (!st.data.available) return drawMissing(box);
  if (st.view === 'guide') drawGuide(box);
  else if (st.view === 'compare') drawCompare(box);
  else drawBrowse(box);
  const v = st.open ? bySlug(st.open) : null;
  if (st.open && !v) box.insertAdjacentHTML('afterbegin', `<p class="hint">${esc(t('unknown'))}</p>`);
  if (v) box.insertAdjacentHTML('beforeend', detailHtml(v));
  drawTray();
}

function fromHash() {
  const h = location.hash.slice(1);
  if (h === 'guide') { st.view = 'guide'; st.open = ''; }
  else if (h.startsWith('v=')) { st.view = 'browse'; st.open = decodeURIComponent(h.slice(2)).slice(0, 80); }
  else { st.open = ''; }
}

document.addEventListener('click', e => {
  const lang = e.target.closest('[data-lang]'); if (lang) { st.lang = lang.dataset.lang === 'hu' ? 'hu' : 'en'; keepLang(st.lang); return draw(); }
  const view = e.target.closest('[data-view]'); if (view) { st.view = view.dataset.view; st.open = ''; history.replaceState(null, '', st.view === 'guide' ? '#guide' : location.pathname); return draw(); }
  const opt = e.target.closest('[data-filter]');
  if (opt) { const f = opt.dataset.filter, set = st.selected[f] ??= new Set(); set.has(opt.dataset.value) ? set.delete(opt.dataset.value) : set.add(opt.dataset.value); return draw(); }
  if (e.target.closest('[data-clear]')) { st.selected = {}; st.query = ''; $('varSearch').value = ''; return draw(); }
  const open = e.target.closest('[data-open]'); if (open) { st.open = open.dataset.open; history.replaceState(null, '', `#v=${encodeURIComponent(st.open)}`); draw(); return $('varMain').querySelector('.var-detail')?.scrollIntoView({ block: 'nearest' }); }
  if (e.target.closest('[data-close]')) { st.open = ''; history.replaceState(null, '', location.pathname); return draw(); }
  const def = e.target.closest('[data-def]');
  if (def) { const box = document.querySelector(`[data-defbox="${CSS.escape(def.dataset.def)}"]`); if (box) { box.hidden = !box.hidden; def.setAttribute('aria-expanded', String(!box.hidden)); } return; }
  if (e.target.closest('[data-cmp-clear]')) { st.compare = []; if (st.view === 'compare') st.view = 'browse'; return draw(); }
});
document.addEventListener('change', e => {
  const cmp = e.target.closest('[data-cmp]');
  if (cmp) { const s = cmp.dataset.cmp; st.compare = cmp.checked ? [...st.compare.filter(x => x !== s), s].slice(0, 3) : st.compare.filter(x => x !== s); return draw(); }
  if (e.target.id === 'varSort') { st.sort = e.target.value; draw(); }
});
document.addEventListener('keydown', e => { if (e.key === 'Escape' && st.open) { st.open = ''; history.replaceState(null, '', location.pathname); draw(); } });
$('varSearch').addEventListener('input', e => { st.query = String(e.target.value).slice(0, 60); if (st.view !== 'browse') st.view = 'browse'; draw(); });
window.addEventListener('hashchange', () => { fromHash(); draw(); });

fromHash();
draw();
fetch('/api/varieties').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(data => { st.data = data; draw(); }).catch(() => { st.failed = true; draw(); });
```

How it hangs together: a `<button data-view="compare">` in the tray is found by the generic `[data-view]` handler, which sets `st.view = 'compare'`; the search field keeps its focus because only `#varMain` and the tray are redrawn; the Hungarian of a genetic description in the filter list comes from the first variety that has that value.

- [ ] **Step 3: Run the static test and the text test**

Run: `python tests/test_varieties_page.py` (passes once Tasks 6 and 8 are in) and `node tests/run-varieties-text.mjs`
Expected: `Varieties text test passed.` (the page now uses at least 20 keys: `data-t` plus `t('...')`).

- [ ] **Step 4: Look at it** with the developer script of Task 9 against the invented fixture; fix what the pictures show (this is where layout details are settled).

- [ ] **Step 5: Commit** (only when asked): `git add web/varieties.html web/varieties-page.js web/lexicon.html web/lexicon-text.js web/info.html tests/test_varieties_page.py tests/test_lexicon_page.py`

---

### Task 8: The Beans link

**Files:**
- Modify: `web/beans.html`
- Test: `tests/test_varieties_page.py` (the Beans lines), `tests/check_varieties.py` (Task 9)

**Interfaces:**
- Consumes: `GET /api/varieties/index`, `matchVarieties` from `varieties-match.js`.
- Produces: in a Beans card's *Variety* fact, each catalogue variety found in the text becomes a link `varieties.html#v=<slug>` with a small "WCR" mark; nothing when there is no data on this server or no match.

- [ ] **Step 1: The module script** in `web/beans.html`, next to the flavour module script:

```html
<script type="module">
  import { matchVarieties } from './varieties-match.js';
  let index = [];
  const linkText = text => matchVarieties(String(text ?? ''), index);
  window.gmVarieties = { linkText };
  fetch('/api/varieties/index').then(r => (r.ok ? r.json() : null)).then(d => {
    if (d && d.available && Array.isArray(d.varieties)) { index = d.varieties; document.dispatchEvent(new CustomEvent('gm-varieties-ready')); }
  }).catch(() => { /* no data here: no links */ });
</script>
```
and `document.addEventListener('gm-varieties-ready', () => { if (BEANS.length) render(); });` next to the existing `gm-flavor-ready` listener.

- [ ] **Step 2: The card.** In `beanCard`, change the facts rendering to:

```js
  ].filter(Boolean).map(([k, v]) => `<dt>${k}</dt><dd>${k === 'Variety' ? varietyHtml(v) : esc(v)}</dd>`).join('');
```
and define next to `beanCard`:

```js
// a catalogue variety named in the text becomes a link to its entry on the Varieties page (nothing extra when there is no data or no match)
function varietyHtml(text) {
  const found = window.gmVarieties ? window.gmVarieties.linkText(text) : [];
  if (!found.length) return esc(text);
  return `${esc(text)} ${found.map(m => `<a class="wcr-link" href="varieties.html#v=${encodeURIComponent(m.slug)}" title="${esc(m.name)} · WCR Coffee Varieties Catalog" aria-label="${esc(m.name)}: WCR Varieties">WCR</a>`).join(' ')}`;
}
```
with `.wcr-link{display:inline-flex;align-items:center;min-height:24px;padding:0 8px;border:1px solid var(--gm-line);border-radius:99px;font-size:12px;font-weight:600;color:var(--gm-accent);text-decoration:none}` and `.wcr-link:hover{border-color:var(--gm-accent)}` (on a touch screen: `@media (pointer:coarse){.wcr-link{min-height:44px}}`).

- [ ] **Step 3: Run** `python tests/test_varieties_page.py` → `Varieties page test passed.`; `python tests/test_beans_flavor.py` still passes.

- [ ] **Step 4: Commit** (only when asked): `git add web/beans.html`

---

### Task 9: The browser check, the project map, the docs, the credit

**Files:**
- Create: `tests/check_varieties.py`
- Modify: `tests/capture_pages.py` (PAGES: add `'varieties'`), `NOTICE`, `README.md`, `projekt-terkep/build_map.py` (outside the repo), `docs/claude/*.md`, `backend/common.py` (version, when the owner asks for the release)

**Interfaces:**
- `tests/check_varieties.py` copies the invented fixture into the rig's `data/` and drives the page.

- [ ] **Step 1: The developer script** `tests/check_varieties.py` (pattern of `check_lexicon_page.py` and `check_trends.py`): `with c.Rig() as rig`, copy the three files of `tests/fixtures/varieties-sample` into `rig.copy / 'data'`, then for theme light/dark and device laptop (1280x900), ipad (820x1180), upright (440x956), sideways (956x440), both languages, check:
  - the page loads, three cards (the fixture's Arabica ones), the Robusta one is absent, no page error, no request outside `127.0.0.1`;
  - the search `beta`-style word narrows the list; a filter button toggles (`aria-pressed`) and the counts change; *Clear filters* restores;
  - a card opens its detail (`.var-detail`), a label opens its definition (`data-defbox` visible), Esc closes it, `#v=testa-one` opens it on load, `#v=nope` shows the neutral line;
  - compare: tick two cards, the tray shows, *Compare* draws a table with a differing row marked; a third tick is allowed, the fourth box is disabled;
  - Guide view lists the fixture's section and the field definition; Hungarian: the Hungarian summary of `testa-one` shows and the notice `nem hivatalos fordítás` is on the page; English: no Hungarian;
  - markup in a record (`<b>one</b>` in the fixture's agronomic note) shows as text (no `<b>` element in `.var-facts`);
  - no horizontal overflow, controls at least 44 px (`.var-opt`, `.var-chip`, `.var-name`, `.var-close`, `.var-def`), no console error;
  - with the fixture files removed the page says which files to copy (`.var-empty` lists the three).
  - Beans: add a coffee with variety `Testa One, Unknown` through `POST /api/beans` and check its card has exactly one `.wcr-link` pointing at `varieties.html#v=testa-one`; a coffee with `Heirloom` has none.
  Pictures go to `OUT_DIR` when given; exit code 1 on a failure.

- [ ] **Step 2: Run it**: `python tests/check_varieties.py "$TEMP/var"` → `the Varieties page works ...`; read the pictures of laptop light, iPad upright dark and iPhone upright light, fix what they show.

- [ ] **Step 3: capture_pages**: add `'varieties'` to `PAGES` in `tests/capture_pages.py` (the existing 44 px and overflow checks then cover it without data: the empty state).

- [ ] **Step 4: Credit and licence lines.** `NOTICE`: a paragraph that the Varieties page shows data of the WCR Coffee Varieties Catalog (CC BY-NC-ND 4.0, Copyright World Coffee Research, 2025) read from the server's `data/` at run time, that the data is not part of this repository, and that the Hungarian text is an unofficial translation for private use. `README.md`: a line under the 1.4 features.

- [ ] **Step 5: Project map and docs.** `projekt-terkep/build_map.py`: add `'varieties'` to `PY` (group "Adattárak"), `'varieties-filter'`, `'varieties-match'`, `'varieties-scales'`, `'varieties-text'`, `'varieties-page'` to `JS` (group "Kávé és íz"), `'varieties'` to `PAGES`, and a route entry mapping `/api/varieties` to `varieties`; run `python projekt-terkep/build_map.py`. `docs/claude/`: a *Varieties* paragraph in `live-view.md` (beside the flavour wheel and the Lexicon page: files, data location and licence, the route, the page's views, the Beans link, the tests), an update of the `data-dirs.md` bullet (the three files and their tools) and of `beans.md` (the link is built).

- [ ] **Step 6: Full run**: `python tests/run_all.py` → all passed (the new Python and Node tests included; `test_varieties_data.py` skips itself on a machine without `data/varieties.json`).

- [ ] **Step 7: Deployment note for the owner (not an action):** the three files in `data/` must be copied to the Pi's data folder, like the other data; without them the page shows the "No variety data on this server" message.

- [ ] **Step 8: Commit and push only when the owner asks** (the next release number is the owner's call).
