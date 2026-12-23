# 06 — Component architecture

Status: proposal for review. Planning only. Technical architecture of the shared UI layer, written for the actual stack: static HTML + ES modules served by the Python server, no framework, no build step.

## 1. Architecture

### 1.1 Constraints
- **No build step, no framework, no npm in the app.** Static HTML + ES modules served as-is from `web/` by the Python server; pure engines are shared with Node and tested in `tests/run-*.mjs`. Components are **CSS classes + small ES modules that return HTML strings or enhance existing markup** (the style of `fold.js`, `varieties-picto.js`, `readout-card.js`).
- The server serves only `web/`; new folders there are served the same way. No CDN, no new fonts or icon fonts, nothing fetched at load.
- Contract tests read markup (7 tests reference `gm-bar`/`gm-nav`/`aria-current`; `test_page_consistency.py`, `test_phone_view.py`, `test_fold_pages.py`). They are updated in the same commit as the markup they guard, never loosened.
- `tools-for-gaggimate-v1.4/` stays for fixes; redesign changes are made only in 1.5.

### 1.2 File layout (`web/`)
```
theme.css            tokens + base (exists)
ui.css               components of 03, in cascade layers: reset, tokens, components, pages
ui-specimen.html     every component, both themes and densities, 3 device widths (review + regression picture)
ui/  shell.js nav.js dialog.js field.js stat.js chip.js scale.js table.js empty.js notice.js i18n.js
charts/  core.js svg.js timeseries.js radar.js bars.js heat.js
shots/navigator.js
(existing page modules stay: live-view.js, viewer/*, analysis-*.js, profile-engine.js …)
```

### 1.3 Shell
Today the 13-line `<header class="gm-bar">` with six links and inline SVGs is copied into 12 pages. Target: `<header class="gm-bar" data-area="shots"></header>`; `ui/shell.js` holds the area list once and renders top bar and tab bar, sets `aria-current`, runs before first paint (like the theme script), size reserved by `--gm-bar-h`. Migration is progressive: a header that already has children is left alone, pages convert one by one with their tests, the static copies are deleted at the end. Settings, lamp, theme switch and offline banner move unchanged (`test_theme_shell.py` guards them).

### 1.4 CSS
`theme.css` (tokens) → `ui.css` (components) → page `<style>` (layout of that page only). Per page: switch to shared classes, delete duplicate rules, keep legacy aliases only until the page is done. Start: index 461 lines, generator 269, beans 246, diagnose 209, viewer 157, insights 148, milk 105 … (~1,900 total; target < 600). New lints: no colour literals outside `theme.css` (exists); breakpoints only from the ladder in `04`; type sizes from the scale; no raw `env()` or `100vh` outside `ui.css`; `:hover` only inside `(hover:hover)`; no component selectors in inline styles.

### 1.5 Component contracts (examples)
```js
statHtml({ label, value, unit, target, lamp, hint })          // ui/stat.js, pure
scaleHtml({ steps, value, labels, tone, pictogram })           // ui/scale.js, pure; Beans rating, Varieties, sliders
const d = gmDialog({ title, body, actions, sheet: 'auto' });   // header fixed; bottom sheet on compact; focus trap native
```
Builders escape all text (as `varieties-picto.js` does) and are covered by `tests/run-ui-*.mjs`; CSS-only components are covered by a markup-contract test per page.

### 1.6 Chart kit
One implementation of axes, legend, cursor, tooltip, phase bands, zoom and table fallback for every time series; pages only supply series:
```js
createTimeSeries(host, { lanes:[{ id, unit, series:[{ id, token, get, target }] }], phases, window, onCursor, labels })
  // -> { setData, setVisible, zoom, destroy }
```
Pure parts (ticks, scales, path building, band geometry, nearest-sample lookup, text summary) are tested in Node, and **a test asserts that drawn points equal the input samples** (the guard for "never alter measurements for looks"). Touch: pointer events with `touch-action: pan-y` kept; pinch/two-finger zoom and +/− buttons added; the phone shows one lane at a time with a lane switch (landscape: all). Migration order: Viewer → Analysis → Dashboard (`dash-lanes.js`) → Insights (`bars.js`, `heat.js`) → Profiles (radar, curve) → Milk bars; each compared old vs new with screenshots and the existing engine tests.

### 1.7 State and data
No global store. Pages keep their own state; cross-page UI state in `localStorage` (theme, folds, language, density) and the URL hash for deep links (`#v=<slug>` pattern). The single machine websocket (`MachineLink`) and the polling loop are not touched.

### 1.8 i18n
English/Hungarian exist on Lexicon and Varieties (`data-t`, `lexicon-text.js`, `varieties-text.js`); nothing else is translated today. `ui/i18n.js` is a small `t(lang, key)` helper so shared components take labels as parameters. Making other pages bilingual is out of scope unless you decide otherwise (`07` §3, item 8). Everything that exists keeps working in both languages.

---

