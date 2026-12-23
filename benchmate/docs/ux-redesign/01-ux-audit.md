# 01 — UX audit (Tools for GaggiMate 1.5.0-rc1)

Status: proposal for review. Planning only; no application code was changed.
Evidence: the repository (`tools-for-gaggimate-v1.5/`, a copy of 1.4.0-rc55), the twelve screenshots that were in `screenshots/` (removed from the working tree after rc44; they are in git history (`git show a212a9d:tools-for-gaggimate-v1.5/screenshots/<file>`), and `tests/capture_overview.py` makes them again; 1400 px, Porcelain theme, invented sample data; made by `tests/capture_overview.py`) and the project's own docs in `docs/claude/`.

## 1. What the application is today

- **Stack.** No build step, no framework, no `node_modules`: static HTML pages with plain ES modules, served by a Python standard-library server (`backend/`). Pure engines (`*-engine.js`, `profile-engine.js`, `execution-score.js`, `pid-*.js`) are shared with the server through Node and are covered by `tests/run-*.mjs`. This is a strength: a redesign can stay incremental and every number stays testable.
- **Size.** 13 HTML pages, ~9,100 lines of HTML/CSS and ~8,900 lines of JS in `web/`. Three pages hold most of it: `generator.html` (1,684 lines), `beans.html` (1,385), `index.html` (1,366).
- **One design layer.** `theme.css` (643 lines, ~200 `--gm-*` tokens, Porcelain and Espresso themes, Newsreader + Figtree served locally) is shared by every page and is contrast-tested (`test_theme_contrast.py`, `test_no_hardcoded_colours.py`). The look is already coherent at the token level.
- **Contract tests that a redesign must keep green or update on purpose:** `test_page_consistency.py` (flat cards, one filled primary action per page, empty pages say one thing), `test_phone_view.py`, `test_inventory_nav.py`, `test_fold_pages.py`, `test_viewer_chart_phone.py`, `test_theme_contrast.py`, `test_flavour_contrast.py`, and the developer scripts `capture_pages.py` / `check_folds.py`.
- **Real users and devices.** One owner on an iPhone 16 Pro Max and an iPad 10th gen (portrait and landscape), plus a laptop. The phone is the counter device: it shows only what is used at the counter (`gm-wide-only`).
- **Localization today.** English and Hungarian exist only on Lexicon and Varieties (`data-t` attributes, `lexicon-text.js`, `varieties-text.js`). Every other page is English-only. The brief says to preserve "English/Hungarian localization": that means preserving those two pages and not making the rest worse; extending it is a separate decision (see `06`, open decisions).

## 2. Cross-cutting findings

Severity: **S1** blocks a main workflow or costs the redesign its coherence; **S2** costs time or clarity on every visit; **S3** polish. Impact: how often the owner meets it (every shot, daily, occasional).

| # | Finding | Evidence | Sev. | Impact |
|---|---|---|---|---|
| X1 | **The app bar is copy-pasted into 12 HTML files.** Any navigation change touches 12 pages and the tests that read their markup. | `grep 'class="gm-bar"'` finds it in 12 of 13 pages; `shell.js` only adds behaviour (theme, Settings, lamp). | S1 | every change |
| X2 | **~1,900 lines of CSS live inline in the pages**, and the same component is redefined per page. `.btn` rules exist in `styles.css` and in 7 pages; dialogs are styled separately in `beans`, `gear`, `generator`, `milk`, `shot-viewer`, `varieties`. Pages alias legacy variable names (`--surface`, `--border`) onto `--gm-*` in a local `:root`. | `web/*.html` `<style>` blocks: index 461, generator 269, beans 246, diagnose 209, viewer 157, insights 148, milk 105 … | S1 | every change; causes X5–X8 |
| X3 | **Four navigation patterns for the same job (move inside an area).** (a) `.gm-subnav` Viewer · Analysis · Insights, top right; (b) pill row Chart · Phases · Diagnosis on the Viewer; (c) anchor pills Health · PID · Cleaning · Backflush (Diagnose) and Installation · Writes · Water … (Info); (d) pills Coffee · Flavour · Name · Your profiles (Profiles). They look alike but (a) changes page and (b)–(d) scroll to a card. | screenshots 02, 03, 05, 09, 10 | S1 | daily |
| X4 | **Knowledge area is orphaned.** Lexicon and Varieties highlight the *Info* tab, are reached from two buttons inside Info, and have their own `Lexicon · Varieties` switch. A coffee reference used while buying and dialling in sits under "Info". | screenshots 10–12; `lexicon.html:78`, `varieties.html:128` | S2 | weekly |
| X5 | **Breakpoints are not a system.** ~14 distinct values in use: 560, 600, 640, 700, 701, 760, 761, 900, 1000 … with near-duplicates (700/701/760/761) that make a card reflow at a different width than its neighbour. | `grep @media` over `web/` | S2 | tablets (the owner's iPad at 820 px sits between 760 and 900) |
| X6 | **Chart code is repeated.** At least five drawing paths: `viewer/chart.js`, `analysis-chart.js`, `dash-lanes.js` + `live-view.js`, inline SVG in `shot-insights.html`, `generator.html` (radar + curve) and `milk.html` (bars). Axes, legends, phase bands and tooltips are re-implemented. The data colours are consistent (good), the behaviour is not (only the Viewer/Analysis charts have chip toggles, phase navigation, replay). | `grep` for SVG-drawing code per page | S1 for the Shots goal | every chart change |
| X7 | **Typography rules are only partly followed.** The project's own rule is "labels are sentence case, never uppercase with tracking", yet 12 places still use `text-transform:uppercase` (Varieties filter legends and fact labels, Lexicon section titles, generator table heads and eyebrows in a monospace stack that is not bundled). | `grep text-transform:uppercase` | S3 | visual noise |
| X8 | **Native controls vs. custom controls.** Selects, text inputs and number inputs are the browser's default look in Porcelain (visible in Profiles, Shots lists and Beans filters), next to custom segmented controls and chips. Row heights differ (42, 44, 36 px). | screenshots 02, 05, 06 | S2 | daily |
| X9 | **Empty and idle states waste the screen.** Tall panels for nothing (Dashboard chart while idle, Milk consumption charts with one bar, Lexicon's empty detail column, Beans' 500 px world map). The project already decided "an empty page says one thing" (`test_page_consistency.py`); it is not applied inside cards. | screenshots 01, 06, 07, 11 | S2 | daily |
| X10 | **Accessibility is good at the token level and uneven above it.** AA contrast is tested for tokens, targets are 44 px on coarse pointers, `prefers-reduced-motion` is honoured in `theme.css` and `index.html`. Gaps: Lexicon wedge labels on pale wedges (Jasmine, Papery, Salty) are low contrast; chart series are told apart by colour plus a dash swatch but there is no non-visual summary of a shot; focus styles are per page; only 34 `aria-live`/`role=status` uses for ~13 pages. | screenshot 11; `grep` | S2 | accessibility |

## 3. Findings per view

### 3.1 Dashboard (`index.html`) — screenshot 01
- **State is not designed for.** The same layout serves standby, heating, brewing and after a shot. At idle the chart ("last 15 s") fills ~60 % of the screen with three flat lines in three lanes; during a shot the same panel is too small to read details; after a shot nothing summarises the shot that just finished. **S1.**
- **Four equal gauges stacked in a tall column** (Temperature, Pressure, Flow, Weight) each with a full scale, a target line and ~140 px of height; the secondary figures (Pump power, Heater duty, Puck flow, Water pumped) are a second, smaller table with a different visual language. The primary reading (temperature at idle; pressure and weight during a shot) is not promoted. **S2.**
- **Controls compete.** Mode group (Standby · Brew · Steam · Hot water), filled *Start shot*, view switch (Instruments · Machine), pause toggle and a status lamp sit in one row. The rule "one filled primary action" holds, but the one filled button (*Start shot*, copper) is visually heavier than the mode group that decides whether the machine is ready for it. To check in phase 4: how the button behaves in Standby, Steam and Hot water. **S2.**
- **Strong points to keep:** big tabular figures in Newsreader, the pressure/flow/weight/temperature colours, the tick scales.

### 3.2 Shots → Viewer (`shot-viewer.html`) — screenshot 02
- **Two competing top bars.** Row 1 (Sync · Open files · Open folder · Viewer/Analysis/Insights) and row 2 (Chart · Phases · Diagnosis) are both "navigation or actions" at different weights; *Open files* and *Open folder* are rare actions displayed as equals of *Sync*. **S2.**
- **The shot list is a fixed 330 px column *and* a "Shots" drawer button above the chart** at 1400 px (the drawer exists for narrow screens but renders on wide ones too). **S2.**
- **The chart toolbar is dense:** 12 chips (each icon + dashed/solid swatch), 6 transport buttons, a phase stepper. The labels above phases are truncated ("1. Tea Wetti…", "6. Rosehi…") at the widest layout. **S2.**
- **The result of a shot is spread over five places**: header card (date, duration, yield, dose, ratio, grind, stop reason), rating stars + three icon buttons + a select + PID + pencil, chart, folded Phase analysis, folded Diagnosis (score and findings). The diagnosis ("Next: try one small step finer") is the most useful sentence in the app and is closed by default. **S1.**
- Temperature is a separate chart with a different y-axis and no shared cursor. **S3.**

### 3.3 Shots → Analysis (`shot-analysis.html`) — screenshot 03
- Same list, filters and chart as the Viewer with an added table, behind a `Shot · Compare · Statistics` switch. Viewer and Analysis are two pages that differ by a fold. The "Technical 100 · Machine 70/70 · Puck 29.7/30 · Next: …" strip is the Viewer's diagnosis in a smaller form. **S1** (duplication that confuses where to look).
- Unrated shots are dimmed to the point of looking disabled (screenshot: #256, #255, #253 …). **S3.**
- Hidden on phones by `gm-wide-only`; the Viewer remains. Any merge must keep that.

### 3.4 Shots → Insights (`shot-insights.html`) — screenshot 04
- A good page; the headline ("Improving. 14 shots … last week Ø 80 vs Ø 76") is correct and the cards are readable.
- The "technical" score line is flat at 100 (sample data) with a y-axis 60–100, so it carries no information when scores are high: autoscale per series or show deviation. **S3.**
- The AI coach card is an empty bar until a coffee is picked ("Pick a coffee above to ask the coach."), above the fold. **S3.**
- The coffee-year heatmap lacks a month axis alignment and its legend is tiny. **S3.**

### 3.5 Profiles (`generator.html`) — screenshot 05
- **The most valuable and the most crowded page.** Three accordion cards (1 Coffee & shot, 2 Flavour values, 3 Name & save) in the left column, radar + extraction curve + phases right, **"Your profiles" (the library, saved and on-machine) at the very bottom**, below ~2,000 px. Managing profiles (send, select, edit) is a frequent task; building a new one is occasional. **S1.**
- Flavour values appear twice (table of sliders and draggable radar) and a third time as "Predicted" column; the relationship between *Bean*, *Intended cup*, *Archetype* and *Predicted* is explained in a paragraph under the radar, not in the interface. **S2.**
- Native selects/inputs everywhere; `label.field` uses 11 px uppercase text and a monospace stack. **S2.**
- Archetype cards (#1 Recommended, #2, #3 + "Show 6 more") are the real decision, shown as text lists. A small radar thumbnail per archetype would let the user compare shapes. **S2.**

### 3.6 Inventory → Beans (`beans.html`) — screenshot 06
- Cards are tall (~500 px) because every card carries the 10-button rating row at all times, a recipe line, per-shot cost, last dose and three folded sections. Three cards per row show ~1 bean per screen on a phone. Rating is set rarely; stock, freshness and "Use 18 g" are used daily. **S1 for the phone, S2 on iPad.**
- The summary tiles show large zeros when there is no data ("0 / 0", "0") and the freshness chips (Resting · 6 d, Peak · 21 d) are the best status design in the app but are small. **S3.**
- The world map is 500 px high at the bottom of the page and the country filter chips are under it. **S3.**
- Search + 2 selects + Import + New bean are on one 42 px row (good) but the sort/filter controls are native selects. **S3.**

### 3.7 Inventory → Milk (`milk.html`) — screenshot 07
- **Visual outlier.** The Stock panel is a dark "crate" scene (`--gm-machine-*` tokens) in the middle of a light page, with 90 px bottles in a 160 px band. It is charming but gives the page two languages. **S2.**
- Two consumption bar charts are ~300 px tall each and show one bar. Cost tiles repeat "159.75 HUF" three times. **S2.**
- Drink log is a 5-row list with one Undo each; "Cartons" repeats the carton data already in Stock. **S3.**
- The fast action (log a drink) is correctly at the top.

### 3.8 Inventory → Gear (`gear.html`) — screenshot 08
- Clear and nearly empty: a "Current setup" strip, four panels with cards (In use · Edit · Delete). *Import JSON* sits inside the setup strip. **S3.**
- On phones it is hidden (`gm-wide-only`). Not a problem; the redesign should keep "gear in use" visible where it matters (shot notes, Profiles' scale line).

### 3.9 Diagnose (`diagnose.html`) — screenshot 09
- **The page opens on an empty state:** a status square showing "–", a dashed empty panel with one button. The health result is not auto-loaded although the check is read-only. **S1.**
- **Cards are inconsistent:** the PID card's sub-line sits under the chevron at x=49 while the title is at x=79; Cleaning is open and PID is folded with a "Refresh" button in both; header text ("Read only: …") appears in three different places and sizes. **S2.**
- Long explanatory sentences in 12–13 px grey are the main content ("From backflushes run or marked done here and the synced shots. The machine's settings could not be read, so Run backflush is not offered."). **S2.**
- Backflush and PID are folded by default; "Cleaning" shows "Not recorded" as the primary figure, which tells the user nothing about what to do next. **S2.**

### 3.10 Info (`info.html`) — screenshot 10
- A good top strip ("This installation": six facts). Below it, 13 near-identical collapsed cards ("What each page does") with a "More" disclosure each: documentation that cannot be scanned or searched. Cards in the two columns have different heights, leaving ragged white space ("How it works" vs "Your data and privacy"). **S2.**
- The page mixes status (installation facts), safety (what writes to the machine), reference (water recipes, privacy) and navigation (page list). **S2.**

### 3.11 Lexicon (`lexicon.html`) — screenshot 11
- The wheel is excellent and the right column ("Pick a wedge…") is an empty box beside a 900 px wheel. Detail should be a persistent, useful panel (definition, reference standards, "your coffees with this note"), not an empty card. **S2.**
- Light wedges with white text (Jasmine, Papery, Salty, Citric Acid) fail contrast; `test_flavour_contrast.py` covers the data, not the rendered labels at every ring. **S2.**
- The controls row (search, English/Magyar, Wheel/All sections) mixes a large search with two segmented controls; the "Lexicon · Varieties" switch is top right and unrelated to the Info tab that is lit. **S2.**

### 3.12 Varieties (`varieties.html`) — screenshot 12
- **The filter sidebar is a long column of full-width chips** (one chip per line because the chip + count is wider than half of 270 px); it scrolls inside its own box and is clipped at "YIELD POTENTIAL" in the screenshot. Filtering is the page's purpose, so the filters are the weakest part. **S1.**
- Cards show three scale bars each with 12 px grey labels; three cards in a 1,000 px area leave the rest empty (sample data has 3 varieties; the real catalogue has 70). **S2.**
- Uppercase tracked legends contradict the sentence-case rule. **S3.**
- Just shipped (rc54/rc55): pictogram grid in the entry dialog; the cards and the compare table still use the old segment bars.

## 4. Multi-device findings (desktop · iPad · iPhone)

Evidence: the code (`grep` over `web/`), `manifest.webmanifest`, `tests/test_phone_view.py`, `CLAUDE.md` target-device notes. Real-device behaviour (safe areas, Safari chrome, orientation) can only be confirmed on the devices and is marked *to confirm*.

| # | Finding | Evidence | Sev. | Devices |
|---|---|---|---|---|
| D1 | **The phone hides features** (`gm-wide-only`: Analysis, Gear, the Diagnose PID section, the Dashboard Machine view, the Info tab; 13 uses over 12 pages; enforced by `test_phone_view.py`). The brief asks for full access on iPhone; **the owner decided to keep the 1.4 rule** (2026-11-12), so this stays as designed and only the *shown* phone features are improved. | `grep gm-wide-only`; `tests/test_phone_view.py` | decided | iPhone |
| D2 | **Hover is not guarded.** 56 `:hover` rules, zero `(hover:hover)` guards: on iPad and iPhone a tapped control keeps its hover look. | `grep ':hover' / 'hover:hover'` | S2 | iPad, iPhone |
| D3 | **Breakpoints guess devices.** ~14 widths, orientation/height rules only in `index.html` (4 places) and `generator.html`; the tab bar switches at 760 px, so an iPhone in landscape (956×440) gets the full-height top bar. Components do not use container queries. | `grep @media` | S1 | iPad portrait, iPhone landscape |
| D4 | **Charts are touch-capable only in part.** Charts use pointer events with `touch-action: pan-y` (tap places the cursor in the Viewer, Analysis, Dashboard and Insights), but there is no pinch/two-finger zoom, no long-press lock, and the multi-lane layout is not adapted to a short landscape phone. | `grep pointerdown / touch-action` | S2 | iPad, iPhone |
| D5 | **Dialogs are not sheets on the phone.** Varieties' entry goes full-screen at ≤ 700 px, others stay centred dialogs; the fixed-header fix exists only for Varieties (rc55) and the Beans variety card. | `beans.html`, `varieties.html` | S2 | iPhone |
| D6 | **Safe areas are handled in `theme.css` and four pages, not as one layer.** `viewport-fit=cover` is on all 13 pages; `env(safe-area-inset-*)` is used ~11 times; `100dvh` 9 times but `100vh` twice. Landscape notch and keyboard behaviour: *to confirm* on the iPhone. | `grep safe-area / 100vh` | S2 | iPhone |
| D7 | **Machine controls on a phone are a row at the top of the Dashboard**, not in a thumb-reachable dock; Stop is reachable but its position changes with the layout. *To confirm* on the device. | `index.html` | S1 (safety ergonomics) | iPhone |
| D8 | **No PWA services in use.** `manifest.webmanifest` has `display: "browser"` (deliberate), icons, no service worker, no wake lock; the phone locks while waiting for a shot. See `04` §7 for options (evaluation only). | `manifest.webmanifest`, `grep serviceWorker/wakeLock` | S3 | iPhone, iPad |
| D9 | **Desktop gets no extra density.** Layouts are capped at `--gm-max` 1440 px but most pages are single-column cards at wide widths (Beans, Milk, Diagnose, Info), while the same page on an iPad is almost identical. No keyboard shortcuts except in the Viewer (`viewer/shortcuts.js`). | screenshots 06–10 | S2 | desktop |

Consequence for the plan: the three device experiences are designed explicitly (`04`, `05`) instead of as "desktop shrunk to a phone"; the 1.4 phone rule is kept (`07` §3, decision 2).

## 5. Priority matrix (the highest-impact improvements)

Score: severity (S1–S3) × how often the owner meets it × implementation complexity (L low, M medium, H high). Ordered by value for effort.

| Rank | Improvement | Fixes | Severity | Frequency | Complexity | Phase (`07`) |
|---|---|---|---|---|---|---|
| 1 | Shared shell + shared components + 4-step breakpoint ladder | X1, X2, X5, D3 | S1 | every change | M–H | 2 |
| 2 | Shots result sentence above the chart + one navigator | 3.2, 3.3 | S1 | every shot | M | 4 |
| 3 | Dashboard states (idle / heating / ready / brewing / post-shot) and a phone control dock | 3.1, D7, X9 | S1 | every shot | M | 3 |
| 4 | Phone counter features: control dock, sheets, adaptive charts (the 1.4 rule is kept) | D1, D5, D7 | S1 | weekly | M | 3–6 |
| 5 | Hover/touch hygiene (`(hover:hover)`, 44/48 px, sheets) | D2, D4, D5 | S2 | every touch | L | 2, 9 |
| 6 | Profiles studio: library reachable, three areas, provenance | 3.5 | S1 | per profile | H | 5 |
| 7 | Varieties filter redesign | 3.12 | S1 | research sessions | M | 8 |
| 8 | Diagnose verdict first (auto-run if approved) | 3.9 | S1 | weekly | L | 7 |
| 9 | Beans compact/collection views, milk compact tiles | 3.6, 3.7 | S1–S2 | daily | M | 6 |
| 10 | One chart kit for all time series | X6 | S1 | every chart change | H | 2–4 |
| 11 | Info as documentation, Lexicon detail panel | 3.10, 3.11 | S2 | occasional | L–M | 8 |
| 12 | Typography/uppercase cleanup, native controls | X7, X8 | S2–S3 | daily (subtle) | L | 2 |

Complexity is highest where logic and UI share a file (`index.html`, `generator.html`, `beans.html`); there the plan first extracts the logic unchanged (`06` §1.4, `07` §1).

## 6. Priorities by area (summary)

1. X1 + X2 + X5: shared shell, shared component CSS, content-driven breakpoints. Everything else is cheaper afterwards.
2. 3.1 and 3.2: Dashboard states and the Shots result presentation (the daily loop).
3. 3.5 and 3.12: Profiles studio layout and Varieties filtering (the two "engineering" pages).
4. 3.6 / 3.7 / 3.9 / 3.10: density and empty-state fixes (small, safe, visible).
5. D2–D9: hover/touch hygiene, content-driven breakpoints and the control dock are decided in `04` and built in phases 2–7 (D1 is decided: the 1.4 phone rule stays).
6. X10 accessibility items run through every phase and are re-checked at the end.
