# Variety pictogram card (1.4.0-rc54)

Mock-up (approved variant A): the WCR-style card with a pictogram per scale, in the Porcelain / Espresso look.

## Scope

- The **short card dialog on Beans** (`#varietyDialog`, `beans.html` ~l. 1350) and the **entry of one variety on the Varieties page** (`detailHtml`, `varieties-page.js`) show the nine scaled fields as a three-column grid of pictogram cells (one column on a phone):
  stature, leaf tip colour, bean size, yield potential, quality at high altitude, optimal altitude, coffee leaf rust, nematode, coffee berry disease.
- The other scaled fields (first production, nutrition, ripening, outturn) and the text fields (planting density, lineage, breeder, genetic description) stay a plain list under the grid.
- Browse cards and the compare table keep the existing segment bars (`varieties-bar.js`); out of scope.

## Design

- New pure module `web/varieties-picto.js`: `pictoGridHtml(variety, lang)` returns the grid HTML (all text escaped), built from `SCALES`, `scaleIndex`, `valueText`, `altitudeLevels`, `fieldLabel`. No data leaves the app, no new request.
- Each cell: field label (sentence case), value in `--gm-font-display`, the pictogram, the scale's end words (Hungarian through `HU_VALUE`).
- Pictograms are our own inline SVG (no WCR artwork): two plants (stature), two overlapping leaves (leaf tip colour: green, bronze, both), four beans (size), five sacks (yield), five cups (quality), a three-step mountain (altitude), three bars (resistance).
- Lit steps are cumulative up to the value (as `barHtml` does); optimal altitude lights the named levels; a value off the scale (Unknown, Not applicable) shows a dash. Resistance bars use `--gm-crit` (1 of 3), `--gm-warn` (2), `--gm-accent` (3): new tokens only in `theme.css`, no colour literals in pages.
- Accessibility: each pictogram `role="img"` with the label and value as `aria-label`; the word is always printed, colour never the only signal.
- Phone: `repeat(auto-fit, minmax(230px, 1fr))` inside `minmax(0, 1fr)` tracks; no horizontal scroll; the dialog keeps its 44 px targets.

## Tests

- `tests/run-varieties-picto.mjs`: every field and level (lit counts, altitude lists, off-scale dash, HU words, escaping).
- `tests/test_varieties_page.py` / `test_theme_contrast.py`: the new classes and the `--gm-warn` pair at WCAG AA in both themes; `test_no_hardcoded_colours.py` stays green.
- `python tests/capture_pages.py` for the four devices, both themes.

## Release

`APP_VERSION` → `1.4.0-rc54`, README version history, `docs/claude/beans.md` and Info page texts. No commit or push until asked.

## Open points (defaults chosen)

1. Yield: lit up to the value (not only the one sack, as on the WCR page).
2. Leaf tip colour: one drawing; Green, Bronze and Green-or-Bronze change the fills (light and dark bronze share the bronze).
