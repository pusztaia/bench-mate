# 05 — Page redesign (desktop · iPad · iPhone)

Status: proposal for review. Planning only. Wireframes are schematic. Layout classes follow `04`: `compact` (< 600), `regular` (≥ 600), `wide` (≥ 960), `full` (≥ 1280). Devices: **D** desktop workstation, **P** iPad (portrait 820 / landscape 1180), **M** iPhone (portrait 440 / landscape 956×440). "Keep" = existing behaviour that must not change. Finding ids (X…, 3.x) refer to `01`.

**Every page gets** (from `03`/`04`): the one shell (top bar or tab bar from one list), shared components, the shared focus ring, safe-area handling, a page head with title + page tabs; the 1.4 phone rule (`gm-wide-only`) stays (see `04` §6).

**Machine-control rule on every page** (from `04` §5): one request per confirmed action, never queued or replayed; controls are disabled with a reason while offline; Stop always reachable.

---

## 1. Dashboard (`index.html`) — state-aware cockpit

**Goal:** show what matters *now*: machine state, then the shot.

**States** (derived from the status the page already polls: mode, process, shot running):

| State | Trigger | Layout |
|---|---|---|
| **Standby / idle** | Standby, or Brew with no shot and stable temperature | readouts + 60 s strip + profile card; no tall empty chart |
| **Heating** | target above current by > 2 °C | temperature readout enlarged, others dimmed; ETA only if derivable from data already on the page (never invented) |
| **Ready** | Brew mode, temperature within tolerance | lamp "Ready"; *Start shot* is the single filled action |
| **Brewing** | shot running | full chart (pressure/flow, weight, temperature lanes) with target overlay and phase bands; *Stop* filled; mode buttons locked (existing behaviour) |
| **Post-shot** | shot just ended | result card (yield, time, ratio, stop reason, technical score, "next change" sentence from the existing diagnosis) with *Rate shot* and *Open in Viewer*, until dismissed |

| D (full/wide) | P | M |
|---|---|---|
| Readouts left, chart right; during a shot the chart takes the width and readouts become a slim column; Machine view as the second view in the head | Landscape = desktop layout; portrait = readouts row (4 across), chart below filling the height (existing portrait rule kept); big touch targets | Portrait: 2×2 readouts, lane chart below, **control dock** (mode + Start/Stop) above the tab bar. Landscape: chart full-bleed, readouts overlay on the left edge, Stop always visible. no Machine view on the phone (1.4 rule), the instruments are the view |

```
D · brewing                                         M · portrait, ready
┌ ● Brewing · phase 3 Gentle Ramp          0:14 ┐   ┌ ● Ready · Brew          ┐
├──────────────────────────────────┬────────────┤   │ 93.0 °C    0.2 bar      │
│ pressure/flow lane               │ 7.4 bar    │   │ 0.0 ml/s   0.0 g        │
│ weight lane                      │ 2.1 ml/s   │   │ ▁▁▁▁▁▁▁▁▁ 60 s          │
│ temperature lane                 │ 18.4 g     │   ├─────────────────────────┤
└──────────────────────────────────┴────────────┘   │ Standby Brew Steam Water│
                                                    │ [ Start shot ]          │
                                                    └ tab bar ────────────────┘
```
Secondary figures (pump, heater duty, puck flow, water) become a collapsible "Machine details" row. **Keep:** polling loop, pause, history window and server merge, mode buttons and confirmations, Bluetooth scale display, Telegram hook. **Not changed:** any value, scale, target. **Fixes:** 3.1, X9.

---

## 2. Shots — one workstation, three views

The three pages stay three URLs (`shot-viewer`, `shot-analysis`, `shot-insights`) and share a **Shots shell**: page head with tabs **Viewer · Analysis · Insights**, *Sync with GaggiMate*, a ⋯ menu (*Open files*, *Open folder*), and the **shot navigator** (search, profile/coffee filters, sort, Unrated; rows with `#id`, profile, coffee, date, duration, yield, technical lamp + number, stars; unrated rows not dimmed).

Navigator rendering: D persistent left column (320 px); P landscape persistent, portrait drawer; M full-screen sheet (landscape: drawer over the chart).

### 2.1 Viewer
| D | P | M |
|---|---|---|
| navigator · result card + chart + tabs; hover cursor, wheel zoom, ← → steps samples | same; tap = cursor, long-press = lock, pinch or +/− = zoom; chips 44 px | result card, chart (lane switch; landscape = all lanes), tabs as a segmented control; swipe left/right = previous/next shot |

```
D
┌ navigator ┬──────────────────────────────────────────────────────────────┐
│ search    │ #257 Huila lever 9 bar · Kirinyaga PB    12 Nov 01:46  ★★★★★ ✎│
│ filters   │ 31.4 s · 38.6 g · 18 g · 1:2.14 · grind 8.5 · stop: weight    │
│ list      │ Result: Technical 100 · Machine 70/70 · Puck 29.7/30          │
│           │ Next: try one small step finer                    [Details]   │
│           │ chart kit: lanes + phase bands + cursor; chips; transport      │
│           │ tabs: Phases · Notes · Diagnosis · PID                         │
└───────────┴──────────────────────────────────────────────────────────────┘
```
- **Result card above the chart** (diagnosis summary: score, machine/puck sub-scores, the one "Next" sentence; unchanged wording and calculation). *Details* opens the Diagnosis tab.
- **Header:** key figures as tabular inline readouts with units; rating stars and the notes pencil right; bean/milk/gear icon buttons grouped in one "Tags" popover.
- **Chart:** chips grouped (Pressure · Flow · Weight · Temperature · Targets · Phases · Events); phase names live in the phase list below the plot, not clipped above it; temperature is a lane in the same chart with a shared cursor.
- **Tabs** (view tabs, one open): Phases, Notes (rating editor), Diagnosis (findings, trends), PID.
- **Keep:** write-back to GaggiMate with confirmation, file open, replay, shortcuts, PID card, trend filter, the note merge rule.

### 2.2 Analysis (iPad and desktop; hidden on the phone as in 1.4)
`Shot · Compare · Statistics` as view tabs on iPad and desktop. **Measured, calculated and recommended are visually distinct** (`03` §15): curves and samples are measured (solid), scores and phase metrics carry a "calculated" chip, the "Next:" suggestion carries the ✦ "recommendation" mark and is never styled like a measurement. *Shot* = the Viewer's chart + phase table (no second wording of the diagnosis; it shows the shared result card). **Compare:** the shots the page already lets you pick, overlaid on one chart kit (colour/line style per shot) plus a delta table (time, yield, pressure avg, flow avg, temperature avg per phase; best/worst marked by lamp + arrow). **Statistics:** the existing tables, sortable, tabular numerals.

| D | P | M |
|---|---|---|
| chart left, delta table right | stacked; table scrolls inside itself | not shown (1.4 phone rule); the Viewer remains |

### 2.3 Insights
Structure kept (headline, coach, trend, map, spend, recipe, year). Changes: score trend autoscales to its data range with a faint 0–100 reference (3.4); coach collapses to one line until a coffee is chosen; the world map is a folded card; cards in a two-column `.gm-grid` on `wide+`; filters in the head (M: filter sheet). Not changed: scoring, averages, spend maths, the coach request and what leaves the network.

---

## 3. Profiles (`generator.html`) — the studio

**Goal:** connect *coffee inputs → intended taste → generated profile*, and keep the library one tap away.

```
D (full)
┌──────────────┬───────────────────────────────────────┬──────────────────────┐
│ 1 Coffee     │ Flavour radar (drag)  [Bean][Intended]│ Result               │
│  process     │   legend + "Predicted"                │ Archetype  [change]  │
│  roast, age  │ Flavour sliders (10 axes, compact)    │ Curve (pressure/flow)│
│  dose, ratio │ Archetype strip: 3 cards with mini    │ Phases table         │
│  scale       │  radar thumbnails + "6 more"          │ Name · description   │
│  [AI suggest]│                                       │ [Save] [Send to GM] │
└──────────────┴───────────────────────────────────────┴──────────────────────┘
 Library drawer (head button "Profiles ▸"): Saved here · On GaggiMate
```
| D | P | M |
|---|---|---|
| three panes (inputs · flavour · result), sticky result summary, library as a right drawer | landscape: two panes (inputs+flavour · result, sticky); portrait: step flow with the radar sized for touch (handles 44 px; slider alternative kept) and the library as a drawer | step flow (accordion kept), **sticky save bar** above the tab bar (exists), radar full width with a "adjust with sliders" toggle, library as a bottom sheet |

- **Provenance is visible** (language in `03` §15): *your parameters* (inputs and the intended-cup points you set) are plain controls; the *recommended archetype* carries the "Recommended" chip and a ✦ mark; *reference archetypes* are dotted outlines; the *model prediction* is the dashed line/column labelled "Predicted (model)"; the *generated output* (curve, phases, name) sits in the Result pane under "Generated from your inputs". Never mix them in one unlabelled list.
- **Archetype choice:** thumbnail radars and "vs selected" deltas as chips (+2 Acidity …) instead of paragraphs. **Predicted vs Bean vs Intended:** one legend with three line styles; the explanation in an `ⓘ` popover.
- **Library drawer:** *Your profiles* (saved here, on GaggiMate) reachable at any time with *Select*, *Edit*, *Send* as write actions (confirmations unchanged); opening it never loses an unsaved profile.
- **Keep:** the whole profile engine (`profile-engine.js`), archetypes, flavour prediction, bean-age/process rules, AI suggestion and its network rules, JSON upload/download, send/select/delete with confirmations, Bluetooth scale step, naming rules. Fields use `.gm-field`; the monospace eyebrows go.

---

## 4. Inventory → Beans (`beans.html`) — collection view and compact view

**Goal:** daily use = stock, freshness, dose, create profile; rare use = rating, tasting, editing.
- **Collection view** = card v2, **Compact view** = table (the two views are a segmented control in the page head, remembered per device). Field priority on both: coffee name → roaster → origin → freshness → remaining stock → rating → preferred recipe; everything else is behind the card's drawer.
- **Card v2** (~220 px): name, roaster, origin flags, **freshness chip + stock bar**, *Use 18 g*, *Create profile*, one recipe line; rating as a compact 10-step `.gm-scale` (one 40 px row) or a "★ 8" button that opens the rating popover; tasting notes, water and details open in a drawer from the card instead of three inline `<details>`.
- Summary tiles become one slim row; zero values become a sentence ("No open bag"). World map is a folded card at the end. Coffee advice stays collapsed until used.

| D | P | M |
|---|---|---|
| grid 3 columns **or list mode** (sortable table: roast date, stock, rating, cost per shot) | grid 2 columns; filters inline | 1 column cards; filter/sort sheet; the *Use 18 g* button is the card's primary action; list mode as compact rows |

**Keep:** bean data model, import (URL, AI read), merge, rating and taste marks, advice, the variety dialog (pictogram grid), usage counting per shot, cost per shot.

## 5. Inventory → Milk (`milk.html`)
**Goal:** log a drink in one tap; know what is left and what it costs.
- **Carton states are distinct in form and word:** *Sealed* (full bar, lamp neutral), *Open* (bar of what is left, lamp green, "opened N days ago" only if the data has it), *Empty* (greyed row, struck-through name, "Empty"), *Past best-before* (warn lamp + "Expired 12 Nov", derived from the existing best-before date, display only). No decorative bottles.
- Drink buttons (with *Other ml*) stay first. Stock tiles keep a **small bottle icon** (decision 5): the current drawing reduced to tile size, no dark crate scene. **Stock** as a row of carton tiles (name, ml-left bar, best-before lamp); the dark bottle scene becomes a small artwork inside the tile or goes (decision in `07` §3, item 5), but follows the page surface tokens. **Consumption:** one chart with a day/week toggle, hidden until more than one data point; cost as one stat row. **Cartons** merged with Stock (one list: status, left, price, expiry, actions); **Drinks** log as a compact table with Undo.
- D: two columns (log + stock · consumption + cost); P: same in landscape, one column in portrait; M: drink buttons as a bottom-anchored grid, stock tiles scroll horizontally, log as rows.

## 6. Inventory → Gear (`gear.html`) — iPad and desktop
- **Gear states:** *In use* (filled toggle + lamp), *Available* (outlined *Use this*), and an *Unavailable* state only if the data model already has one (to be checked in phase 6; otherwise not invented). The "In use" set is a persistent strip, also shown read-only (chips linking back) in the Viewer header and the Profiles scale step. Cards: name, facts line, *Use this / In use* as a segmented toggle, overflow menu for Edit/Delete; *Import JSON* in the page menu. No data change.
- D/P: four panels in a grid; M: hidden as in 1.4 (the Inventory switch on the phone is Beans · Milk · Library).

## 7. Diagnose (`diagnose.html`)

**Goal:** a verdict first, then the evidence, then maintenance.
```
┌ Verdict ───────────────────────────────────────────────────────────────┐
│ ● Healthy · checked 2 min ago                         [Check again]     │
│ Pressure 8.9 bar ok · Flow ok · Heater ok · Scale ok                    │
└────────────────────────────────────────────────────────────────────────┘
 Tabs: Health · PID · Cleaning · Backflush          (view tabs, one open)
```
- **(Dropped in 1.5.18: the health check runs only on the button.) Auto-run the read-only health check on open** if the machine is reachable (it sends no pump or heater command; one request) — owner decision (`07` §3, item 6); otherwise the button stays. Unreachable: one sentence + link to Settings.
- **Provenance tags on every figure:** *Measured* (read from the machine now), *Observed* (from synced shots, with the date range), *Calculated* (by Tools from measured values), *Model estimate* (PID model fit) and *AI opinion* (only when the user pressed the AI button) — a small text chip + glyph, not colour alone (`03` §15). Operational controls (*Run backflush*, *Write to GaggiMate*) live in their own "Actions" block, visually separate from read-only analysis.
- **Checklist rows:** lamp + name + value + threshold + what to do. **PID:** figures as stat tiles, model-fit chart in the chart kit, AI opinion expandable (iPad and desktop; the phone keeps Health, Cleaning and Backflush as in 1.4). **Cleaning:** next backflush due as a stat tile; *Mark as done* and *Run backflush* are write actions. **Backflush guide:** stepper unchanged; *Write to GaggiMate* is the single write action.
- D: verdict + tab content in two columns; P: one column, tabs; M: verdict card, tabs as a segmented control, write actions in a bottom action bar with confirmation sheets.
- **Keep:** `machine-health-engine.js`, PID model/advice, cleaning data rules, all confirmations. **Not changed:** thresholds, scoring.

## 8. Info (`info.html`)
Documentation layout: contents list (D/P landscape: left rail; M and P portrait: "Contents" sheet) and one content column (max 70 ch). Sections: *This installation* (six fact tiles + version), *What writes to the GaggiMate* (promoted, as a table: action, where, confirmation), *Pages* (one table with expandable rows, replacing 13 "More" cards), *Water*, *How it works*, *Privacy and data*, *Backup*, *Licences and sources*. A search box filters headings and rows. **Keep:** the meaning of every safety and privacy statement, the live facts from `/api/status`, the full backup card, the water recipes. M: Info stays an icon button beside the gear.

## 9. Inventory → Library → Lexicon (`lexicon.html`)
Navigation (decision 1): the Inventory switch becomes **Beans · Milk · Gear · Library** (on the phone: Beans · Milk · Library). *Library* opens the Lexicon, and a `Lexicon · Varieties` switch inside it reaches Varieties; the Info page keeps a link. The top-bar tab *Inventory* stays current on both. `test_inventory_nav.py`, `test_lexicon_page.py`, `test_varieties_page.py` and `test_phone_view.py` are updated in the same commit.
Explorer: search and language on top; the wheel (kept) and a **detail panel that is never empty** (default: how to read the wheel + recently picked descriptors; selected: definition, reference standards, path, Hungarian name, and "Your coffees with this note" from Beans tasting notes, read-only with links). Wedge ink computed per wedge for AA (3.11).
- D/P landscape: wheel left, detail right; P portrait: wheel above, detail below; M: wheel full width, detail as a bottom sheet, search with keyboard-safe results list. **Keep:** the WCR data, English/Hungarian texts, wheel geometry and SCA colours.

## 10. Inventory → Library → Varieties (`varieties.html`)
**Goal:** narrow 70 varieties by traits and compare.
```
D (full)
┌ search · language · view ─────────────────────────────────────────┐
│ Active: [Tall ×] [Rust: intermediate+ ×]            Sort ▾  70 → 12│
├────────────┬──────────────────────────────────────────────────────┤
│ Filters    │ Table mode (default on wide+): name · yield · quality │
│ accordion  │ · rust · nematode · CBD · altitude · stature          │
│ per trait  │ [pictogram cells]  ☐ compare                          │
│ ranges     │ Card mode: pictogram cards    Tray: compare (3)       │
└────────────┴──────────────────────────────────────────────────────┘
```
- **Filters:** one accordion per trait with two-column chips; scale traits (yield, quality) as a range slider on the scale; "Active filters" row with removable chips and a result count; the sidebar no longer scrolls inside itself (sticky only on `wide+`).
- D: sidebar + table/cards; P landscape same, portrait: filters in a left drawer; M: filter sheet with a "Show 12 results" button, cards one column with pictograms, compare tray above the tab bar.
- The entry dialog (pictogram grid, fixed header) stays and becomes a bottom sheet on M. **Keep:** the data (never edited), EN/HU, upload of data files, Guide, deep links `varieties.html#v=<slug>`, the unofficial-translation note and licence credit.

---

## Cross-page interactions

| Interaction | Today | Proposal |
|---|---|---|
| Move between shots | list on 2 pages, drawer button | one navigator; D: ↑/↓ or `J/K`, `/` to search; M: swipe |
| Rate a shot | Viewer pencil, Telegram questionnaire | one editor (Notes tab) + the post-shot card on the Dashboard |
| Find the gear in use | Gear page only | read-only chips in the Viewer header and Profiles scale step |
| Note → meaning | none | Beans tasting note → Lexicon descriptor; variety name → Varieties dialog (exists) |
| Confirm a machine write | `gmConfirm` | unchanged logic; same "write" look; sheet on M |

---

## Cross-page journeys (A–H)

Rule for every link below: it **navigates or pre-fills a form; it never writes data or sends a machine command**. Existing deep links are reused (`generator.html?bean=<id>`, `generator.html?proposal=1`, `shot-viewer.html?shot=<id>`, Analysis hash parameters, `varieties.html#v=<slug>`); new ones are plain URL parameters read by the page and shown to the user before anything is saved.

| Journey | Today | Redesign (what is added or changed) |
|---|---|---|
| **A. Coffee → Profile** | Beans card *Create profile* → `generator.html?bean=` (exists) | the Profiles head shows the loaded coffee as a chip (name, roast date, freshness) with *Change coffee*; after *Save* the result pane offers *Send to GaggiMate* as the next (confirmed) action and *Open in library* |
| **B. Brewing** | Dashboard: profile list on the page, mode buttons, Start/Stop | the selected profile card shows name, base temperature, duration and a mini curve; *Select* stays a confirmed write; Ready state makes *Start shot* primary; the post-shot card links *Rate shot* / *Open in Viewer* (`?shot=<id>`) |
| **C. Improvement** | Viewer diagnosis → `generator.html?proposal=1` (exists); Analysis for comparison | Viewer result card's *Next* action links to the proposal in Profiles (pre-fill only) and to *Compare with previous shot of this coffee* (Analysis, pre-selected pair) |
| **D. Coffee management** | Beans cards, stats in Insights | the Beans drawer shows the coffee's recent shots (last 5 with score and stars, links to the Viewer) and its recipe; Insights coffee filter links back to the Beans card |
| **E. Milk** | one page | drink log → stock → consumption on one page in that order; the Dashboard post-shot card may offer a *Log a drink* shortcut that only opens Milk with the drink pre-selected (no auto-logging) |
| **F. Maintenance** | Diagnose tabs | Health items link to the relevant tab (PID, Cleaning); the Dashboard shows a quiet "Backflush due" notice linking to Diagnose (read-only text, no action) |
| **G. Sensory research** | Lexicon wheel/search | Beans tasting notes link to the Lexicon descriptor; the Lexicon detail lists "Your coffees with this note" (read-only) |
| **H. Variety research** | Varieties filters, compare tray | the Beans variety link opens the pictogram dialog (exists); *Compare* from the dialog adds to the tray; Varieties entries show "Your coffees of this variety" (read-only) |
