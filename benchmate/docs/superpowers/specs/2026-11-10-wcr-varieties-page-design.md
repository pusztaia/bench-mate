# Varieties page: the WCR Coffee Varieties Catalog in Tools (design)

Date: 2026-11-10 · Tools for GaggiMate 1.4 (branch `v1.4-dev`) · Status: for review

## Purpose

A **Varieties** page that reproduces the whole *World Coffee Research Coffee Varieties Catalog* (**the Arabica part only**: 70 varieties, pages 1-100 of the 147-page catalogue, revised 4 September 2025; the Robusta chapter and the 47 Robusta varieties are left out) in the app,
interactive and modern: browse and filter, read a variety's full catalogue entry, compare up to three, read the catalogue's chapters and field definitions. English and Hungarian,
chosen by the person. It is reached from the Info page and from a coffee's *Variety* on Beans, and it sits beside the Lexicon page (the WCR Sensory Lexicon) under one shared sub-nav.

Decisions made with the owner (2026-11-10): both uses (look up my coffee's variety, and browse/compare the whole catalogue); the **whole** catalogue is reproduced; the language is
selectable; **everything** is translated into Hungarian (chapters, field definitions, all 70 Arabica varieties' texts, labels and scale values); the page is tied to the WCR through the
Lexicon sub-nav, a "Latest at WCR" link per variety and (optionally, the owner's call) a permission request for the translation.

## Licence constraint (decides where the data lives)

The catalogue is licensed **CC BY-NC-ND 4.0** ("may not alter the catalogs or data in any way", must be shared freely, with credit to World Coffee Research). Therefore:

- No catalogue content (English or Hungarian) is committed, packed into the image or served as a repository file. It lives in the server's `data/` folder (private, git-ignored), as the
  existing `data/varieties.json` already does. The owner copies the files to the Pi like the other data.
- The page shows the values **as the catalogue prints them**, with a visible credit and the licence line; the Hungarian text is marked "unofficial translation, not from the WCR"
  (a translation is an adaptation: private, non-commercial use only, never published; the owner may ask WCR for permission, a draft letter is offered, nothing is sent).
- Tests and fixtures use **invented** varieties, never catalogue text; one test proves that no catalogue text is tracked by git.
- The only outside address is a user-clicked link to varieties.worldcoffeeresearch.org; the app never fetches from it.

## Data (all under data/, none in the repository)

| File | Content |
|---|---|
| `varieties.json` | exists: `{source, licence, varieties[117]}`, the 47 Robusta records among them; the server serves the 70 `species: "arabica"` ones only; a record has `species, name, summary, stature, leaf_tip_color, bean_size, yield_potential, quality_potential_high_altitude, optimal_altitude, coffee_leaf_rust, nematode, coffee_berry_disease, year_of_first_production, nutrition_requirement, ripening_of_fruit, cherry_to_green_bean_outturn, planting_density, additional_agronomic_information, genetic_description, lineage, breeder, page` (the Robusta-only fields `type, country_of_release, mucilage_in_cherry, coffee_berry_borer, shoot_hole_borer` are not used) |
| `varieties-guide.json` | new: the catalogue's own text, by page: front matter (about, what is included, partners and countries), the Arabica chapter (history, genetic groups, official statements), the field definitions (pages 13-16) with their allowed values, the contact page |
| `varieties-hu.json` | new: the Hungarian text keyed like the two files above (every text field of every variety, every guide section, every label and every scale value), plus `note_hu` |

A fixed **scale glossary** lists every scale value the catalogue uses (Low … Very high, Highly resistant … Susceptible, Dwarf/Compact …) with its position and its Hungarian word, so the
sliders, filters and translations agree. The extractor (`devtools/extract_wcr_varieties.py`, a developer tool) is extended to produce the guide file; it needs PyMuPDF, which is not an
app dependency and is not installed in this Python (installing it needs the owner's go-ahead).

## Server

`backend/varieties.py` (stdlib only) with `GET /api/varieties`: returns `{ available, source, licence, guide, varieties, hu }` read from the three files (about 300-400 KB), or
`{ available: false, missing: [...] }` with status 200 when they are not there (the page then says what to copy where). Read-only, no request to the outside, no write.
Registered in `server.py`'s routes and in the module list of the project map. Cached by file mtime.

## The page (`web/varieties.html`, `varieties-page.js`, `varieties-filter.js`, `varieties-data.js`, `varieties-text.js`)

- App bar and tokens as every page; a **sub-nav "Lexicon | Varieties"** at the top of both pages; the **EN/HU switch** is the Lexicon's (`localStorage['gm-flavour-lang']`, English when
  the storage refuses).
- **Browse** (default): search over name, lineage, breeder and summary (both languages, accent- and case-free); filter chips with live counts: quality potential at
  high altitude, optimal altitude, leaf rust, nematode, coffee berry disease, yield potential, bean size, stature, genetic group (Typica/Bourbon, introgressed, ...)ountry of
  sort by name, quality, yield, rust resistance. A card per variety: name, one-line summary, mini scale bars of the main variables, a "compare" check.
  A filter's empty result says which chip to loosen.
- **Detail** (a panel on a laptop/iPad, full-screen on a phone): the catalogue entry in full: summary, all variables as labelled scale bars (the catalogue's value written as well),
  genetics, lineage and breeder, agronomics, notes, the page number, "Latest at WCR" link, credit. Each variable's label opens its **definition** from the guide.
- **Compare** (up to three; a tray at the bottom): the variables side by side, differing rows marked, scale bars aligned.
- **Guide**: the catalogue's chapters and the field definitions, with an anchor list; the same language switch.
- Deep links `varieties.html#v=<slug>`; keyboard and screen reader operable; 44 px controls; both themes; works upright and sideways on iPhone 16 Pro Max and iPad 10th gen.
- Scale colours are tokens (`--gm-var-*`) in theme.css for both themes, never literals elsewhere; the bars are drawn from the values (the catalogue's small images are not copied).

## Language

Every text of the page comes through `varieties-text.js` (UI words, both languages, key parity tested) or from `varieties-hu.json` (the catalogue's content). English is the
catalogue's own text, unchanged; Hungarian is the owner-requested translation: one consistent glossary (scale values, agronomic terms, botanical names kept in Latin), numbers and
units unchanged (the catalogue's units are metric), and the "unofficial translation" notice on every Hungarian card, guide section and in the credit. A test requires every field of
every variety and every guide section to have a Hungarian text, and the digits of a Hungarian text to equal the English one's.

## Links to the rest of the app

- **Beans**: a coffee's *Variety* (free text, often several, separated by commas or "and") is matched to catalogue varieties by name and alias (`varieties-match.js`, the same
  accent/case/plural-free idea as `flavor-match.js`: "Geisha" finds "Geisha (Panama)", "SL28" finds "SL28"); a match shows a small "WCR" link to `varieties.html#v=...`. No match,
  or no data on this server: nothing is shown, no error.
- **Info**: a "Coffee knowledge" card with two buttons (Lexicon, Varieties).
- **Lexicon page**: the sub-nav. The Beans flavour-wheel dialog is unchanged.

## Out of scope

Editing the catalogue, importing a variety into a coffee, AI, fetching or syncing with the WCR site, searching by flavour (the catalogue has no flavour data and none is invented),
the catalogue's images, publishing any of the data.

## Tests

- `tests/run-varieties-filter.mjs`: filter, search (accents, both languages), sort, counts, compare diff, with an invented fixture.
- `tests/run-varieties-match.mjs`: Beans variety text to varieties (several per field, aliases, no false hit).
- `tests/run-varieties-text.mjs`: UI words key parity; every `data-t` key exists.
- `tests/test_varieties.py`: the route (data there, data missing, one file missing), read only, no outside request, path safety; `test_publishable`-style check that no catalogue text is
  tracked; theme tokens in both themes; page wiring (sub-nav, Info card, Beans link).
- `tests/test_varieties_data.py`: when the real `data/varieties*.json` exist (they do on the owner's machine, they are skipped in CI): 70 Arabica varieties, every field translated, digits equal,
  every scale value in the glossary.
- `tests/check_varieties.py` (developer, Playwright against a temporary app with the invented fixture): iPad and iPhone, upright and sideways, both themes, both languages: no overflow,
  44 px controls, filter, detail, compare, guide, deep link.

## Work plan (for the plan document)

1. Extractor: the guide file and a check of the existing records against the PDF.
2. Scale glossary and the Hungarian translation files (in chunks, each checked by `test_varieties_data.py`).
3. Backend route and its test.
4. Pure modules and their Node tests (filter, match, text).
5. The page: browse, detail, compare, guide; theme tokens; sub-nav on the Lexicon page; Info card; Beans link.
6. Browser check, project map, README/NOTICE credit lines.

## Risks

- **Translation volume** (about 70 varieties x several texts plus the Arabica chapter and the field definitions): done in chunks with automatic checks; the owner reads the Hungarian before it is relied on.
- **Licence**: the data never leaves `data/`; a public repository or image would breach it, hence the tracked-text test.
- **Pi**: forgetting to copy the three files shows the "no data" message, not an error.
