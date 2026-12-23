# 03 — Design system

Status: proposal for review. Planning only. Everything below **extends** `web/theme.css` (643 lines, ~200 `--gm-*` tokens, 2 themes). Existing token names stay valid; nothing is renamed in one step. New tokens are added, old per-page aliases (`--surface`, `--border`, `--pressure` …) are removed page by page as each page moves to shared components.

## 1. What exists and what is missing

Exists in `theme.css`: colour tokens (surfaces, text, line, accent, data series, status, crema/coffee/foam, the SCA flavour wheel `--gm-fn-*`, machine-view fixed dark tokens), fonts, two radii (`--gm-radius-panel` 8 px, `-item`/`-control` 6 px), page padding and gutter, bar height, a segmented control `.gm-seg`, `.gm-lamp`, `.gm-readout`, `.gm-fold`, `.gm-anchors`, `.gm-icon-btn`, `.gm-switch`, `.gm-confirm`, `.gm-subnav`, `.gm-page-head`, the settings dialog.

Missing (each page re-implements it): button, field/select/textarea, card/panel, chip, tab/anchor navigation, table, generic dialog, stat tile, empty state, tooltip, toast/inline notice, spacing and type scales, breakpoints, elevation, density.

## 2. Themes

Keep **Porcelain** (light) and **Espresso** (dark); keep the stored values `light` / `dark` / absent (System). Both themes are specified together for every new token, with the contrast pair added to `tests/test_theme_contrast.py`.

## 3. Semantic colour tokens

Principle: pages use **roles**, never hues. A role is added to `theme.css` once; a hex literal in a page is a test failure (already enforced).

| Role | Existing tokens | Added / clarified |
|---|---|---|
| Page, surfaces | `--gm-bg`, `--gm-surface`, `--gm-surface-2`, `--gm-sunken` | `--gm-popover` (surface for menus, dialogs, tooltips; = `surface-2` + `--gm-shadow`) |
| Text | `--gm-text`, `--gm-muted`, `--gm-faint` | `--gm-text-strong` only if a heading needs more than `--gm-text` (decide in phase 2a; default: not needed) |
| Lines | `--gm-line`, `--gm-line-strong` | `--gm-line-focus` = accent at 3:1 (focus ring, see §10) |
| Action / selection | `--gm-accent`, `-strong`, `-soft`, `--gm-on-accent` | unchanged; "accent is never a data series" stays |
| Data series (fixed) | `--gm-pressure`, `--gm-flow`, `--gm-weight`, `--gm-temp` | unchanged. Add `--gm-series-target-dash` (a documented dash pattern, not a colour) so targets are drawn the same everywhere |
| Status | `--gm-good`, `--gm-warn`, `--gm-crit`, `--gm-info` | add `--gm-neutral` (idle, unknown) so "nothing to report" is not drawn in a status hue; each has a `-soft` (12–14 % alpha) for chips and rows |
| Brand / context | `--gm-crema`, `--gm-coffee`, `--gm-foam` | roles written down (see `02`): machine context, not data, not links, not errors |
| Machine view | `--gm-machine-*` | unchanged (fixed dark frame, intended) |
| Flavour | `--gm-fn-*`, `--gm-flavor-*` | unchanged (SCA colours); add a computed `--ink` per wedge so labels pass AA (fix for audit 3.11) |
| Danger / write | `--gm-danger-line`, `--gm-danger-text` | used for the single "writes to the machine" treatment (§9) |

Rule: status and series colours are never the only signal. Every status has a lamp **and** a word; every series has a line style (solid / dashed target) **and** a legend chip with the name.

## 4. Typography

Keep Newsreader (display, figures) and Figtree (text, controls). `--gm-font-mono` exists as a system stack; do not ship a third family unless the owner asks (offline, licence, weight). Tabular numerals everywhere numbers align (already on `.gm-readout`).

Six-step scale (rem on a 16 px root; `clamp` only for the display step):

| Token | Size / line | Face, weight | Use |
|---|---|---|---|
| `--gm-fs-display` | clamp(34, 6vw, 60) / 1.0 | Newsreader 500, tabular | Dashboard readouts, Insights headline score |
| `--gm-fs-title` | 26 / 1.15 | Newsreader 600 | page title |
| `--gm-fs-heading` | 20 / 1.3 | Newsreader 600 | card title, figure in a tile |
| `--gm-fs-body` | 15 / 1.5 | Figtree 400 | text, controls |
| `--gm-fs-small` | 13 / 1.45 | Figtree 400–600 | labels, helper text, table body |
| `--gm-fs-micro` | 12 / 1.4 | Figtree 500 | units, axis labels, footnotes |

Rules: sentence case for every label (remove the 12 `text-transform:uppercase` rules); minimum 12 px on any text; units are `--gm-fs-micro` + `--gm-muted` next to a figure; long text max 70 ch.

## 5. Spacing, grid, layout

- **Spacing scale (4 px base):** 4 · 8 · 12 · 16 · 24 · 32 · 48 (`--gm-space-1…7`). No other pixel values in new CSS (lint).
- **Page:** `--gm-max` 1440 px, side padding `--gm-pad-l/-r` (gutter + safe area), unchanged.
- **Layout primitives** (CSS only, in `ui.css`): `.gm-stack` (vertical rhythm), `.gm-cluster` (wrapping row), `.gm-split` (main + side, side 320–360 px, stacks below `wide`), `.gm-grid` (auto-fit columns, `minmax(0,1fr)` tracks so charts never force horizontal scroll — an existing hard rule).
- **Columns:** 12 on `full`, 8 on `wide`, 4 on `compact` as a mental model; in practice pages use `.gm-split` and `.gm-grid`.

## 6. Breakpoints (content-driven; details in `04`)

The first draft named four device breakpoints. They are replaced by a short **layout ladder** that is described by what changes, plus **container queries** for components:

| Token | Min width | What changes |
|---|---|---|
| `--bp-compact` | < 600 | bottom tab bar, one column, sheets instead of side panels |
| `--bp-regular` | ≥ 600 | top bar, two columns possible |
| `--bp-wide` | ≥ 960 | main + persistent side panel, full table columns |
| `--bp-full` | ≥ 1280 | three panes, compact density default for fine pointers |

Height and input rules (`(max-height:520px) and (orientation:landscape)`, `(pointer:coarse)`, `(hover:hover)`) cover landscape phones, touch targets and hover. Existing 560/600/640/700/701/760/761/900/980/1000/1099 rules migrate per page in the phase that touches the page; a lint forbids new widths outside the ladder.

## 7. Elevation and shape

- Radii: 8 px panels, 6 px controls (keep). Add 12 px only for dialogs and the phone sheet.
- Elevation levels: **E0** page, **E1** card (1 px `--gm-line`, no shadow — existing rule), **E2** popover/menu (`--gm-shadow-soft`), **E3** dialog/sheet (`--gm-shadow`). Nothing else gets a shadow.
- Motion: 120 ms ease for hover/press, 200 ms for fold/drawer, none under `prefers-reduced-motion` (already honoured; make it a shared rule in `theme.css` rather than per page).

## 8. Density

Two modes set by `data-density` on `<html>` (default chosen by input and layout: coarse pointer → `comfortable`; fine pointer → `compact` at `full` only; the owner can override in Settings):

| Token | comfortable | compact |
|---|---|---|
| control height | 44 px | 36 px |
| table row | 48 px | 36 px |
| card padding | 16 px | 12 px |
| list item gap | 12 px | 8 px |

44 px targets are never reduced on a coarse pointer, whatever the mode (existing tested rule). Machine-state controls on a touch device are 48 px with 12 px spacing (see `04` §5).

## 9. Components (shared, in `web/ui.css`, class prefix `gm-`)

Each component has: anatomy, variants, states (default, hover, focus-visible, active, disabled, loading, error), tokens used, and the page code it replaces.

| Component | Variants / notes | Replaces |
|---|---|---|
| **Button** `.gm-btn` | `primary` (filled accent, one per view/state), `secondary` (outlined), `quiet` (text), `danger`, `write` (see below); sizes by density; icon-only = `.gm-icon-btn` (exists) | `.btn` in styles.css and 7 pages |
| **Write action** | any button that writes to the GaggiMate or deletes data carries the `write` variant: a small "→ machine" glyph and the existing `gmConfirm` dialog; one look everywhere (Profiles send/select/delete, Viewer write-back, Run backflush, backflush guide, mode buttons, Start/Stop) | per-page styling of write buttons |
| **Field** `.gm-field` | label above, helper below, error text with icon; text, number-with-unit, textarea; **custom select** (styled native `<select>`, keeping the native picker on touch) and a segmented option group for ≤ 4 choices | native controls in Profiles, Shots, Beans |
| **Segmented / tabs** `.gm-seg` (exists) | extended with `role="tablist"` mode: *page tabs* (navigate: link semantics, `aria-current`) and *view tabs* (switch a panel: `role="tab"`) are two classes with two behaviours, one look | `.gm-subnav`, Viewer pills, Diagnose/Info/Profiles pills |
| **Anchor rail** `.gm-anchors` (exists) | for long documents only (Info, Diagnose, Profiles on phone); on `wide+` becomes a left contents list | pill rows |
| **Card / panel** `.gm-card` | head (title, optional summary, actions), body, foot; `foldable` (exists as `gm-fold`); `sunken` inner block | card rules in every page |
| **Stat tile** `.gm-stat` | label, figure (display or heading), unit, delta/target, lamp; used for summary rows | Beans, Milk, Insights, Info tiles |
| **Readout** `.gm-readout` (exists) | big figure with unit and target; the Dashboard gauge uses it | — |
| **Chip** `.gm-chip` | filter chip (toggle, count), status chip (lamp + word), tag chip (tasting note) | Varieties/Beans/Insights chips |
| **Table** `.gm-table` | sticky header, tabular numerals, right-aligned numbers, unit row, row selection, zebra off, compact/comfortable | Analysis phase table, Profiles phases, generator `.editTable` |
| **List** `.gm-list` | selectable rows with a trailing meta and lamp: shot list, profile list, carton list | Viewer list, profiles list |
| **Dialog / sheet** `.gm-dialog` | native `<dialog>`; centred on `regular+`, bottom sheet on `compact` (rounded 12 px, handle, safe-area padding, fixed header); the header (title, close) never scrolls (rc55 fix generalised) | 6 page-specific dialog stylesheets |
| **Drawer** `.gm-drawer` | side panel that is persistent at `wide+` and slides in below it (navigator, library, filters); focus-trapped when modal | per-page drawers (Viewer "Shots" button) |
| **Control dock** `.gm-dock` | phone only: fixed above the tab bar (+ safe area), holds mode group and Start/Stop; 48 px targets, 12 px gaps, left swipe-back edge kept clear; Stop never hidden | the Dashboard's top control row on a phone |
| **Popover / tooltip** `.gm-tip` | on hover/focus and tap; for chart points and `ⓘ` help; never the only place for essential info | ad hoc `title` attributes |
| **Notice / toast** `.gm-notice` | inline (`role=status`), banner (page-level), confirmation (exists as `gmConfirm`) | per-page message divs |
| **Empty state** `.gm-empty` | one sentence + one action, no illustration unless it is the page's first run | tall empty cards |
| **Scale** `.gm-scale` | n-step segmented scale (rating 1–10, resistance, quality) with optional pictogram; built on the gauge tick motif; used by Beans rating, Varieties, Flavour sliders | Varieties bars/pictograms, rating rows |
| **Provenance tag** `.gm-tag` | glyph + word (`ƒ calculated`, `model`, `reference`, `✦ recommended`); AA text on a soft neutral; see §15 | ad hoc captions and colour hints |
| **Lamp** `.gm-lamp` (exists) | the only way a state is shown | — |

## 10. Navigation system

- **Top bar** (≥ 600 px; a compact 44 px version on a landscape phone) and **bottom tab bar** (< 600 px): same six areas, rendered from **one list** in `shell.js` (see `06` §1.3), so the 12 hand-copied headers go away. Area order unchanged: Dashboard · Shots · Profiles · Inventory · Diagnose · Info. Library (Lexicon and Varieties) is the **fourth tab of Inventory** (decision 1), so the bar keeps six areas.
- **Page tabs** (inside an area): one control, placed in the page head on the right at `wide+`, full-width segmented under the title on `compact`.
- **View tabs** (inside a page): `role="tablist"`, never mixed with page tabs on the same row.
- **Anchor rail**: only for long single-document pages.
- Breadcrumb text in page titles stays as the project's naming rule (`Shots → Viewer`).

## 11. Charts (the chart kit)

One kit in `web/charts/` (see `06` §1.6), used by Dashboard lanes, Viewer, Analysis, Insights, Profiles curve, Milk bars. Rules:

- **Colours:** series colours are the four fixed data tokens; targets are the same colour, dashed (`--gm-series-target-dash`); phase bands use `--gm-sunken` at 60 %; all chart text uses `--gm-muted` and `--gm-fs-micro`.
- **Chrome:** 1 px grid at 40 % `--gm-line`; axis labels with units; a left axis per lane with its unit in the lane title; no chart border; legend = toggle chips (name, swatch, solid/dashed), keyboard operable.
- **Interaction:** a shared cursor (vertical line) across lanes with a tooltip listing every visible series at that time and the phase name; zoom with +/−, drag-pan, reset; pinch on touch; `Esc` clears the cursor.
- **Accessibility:** every chart has an `aria-label` summary and a "Show as a table" disclosure (exists on Insights; extend), plus keyboard stepping through samples (← → by sample, Shift by phase).
- **Real-time conventions** (Dashboard): current value and status text beside the chart, line styles besides colour, Pause/Resume, +/− zoom, Reset, a data-table fallback, a 60–300 s display buffer on small screens (the server still keeps 5 minutes), no flashing, no entrance animation on live charts.
- **Touch and keyboard:** chart hit areas ≥ 44 px (expand around points), tooltips reachable by keyboard and by tap, legend chips are toggles with `aria-pressed`, tables inside charts use `aria-sort`.
- **Missing data is never zero:** a missing measurement is a gap in the line and a dash (–) in text, with "no data" in the tooltip; averages and scores exclude it and say so (Insights already must not plot unrated or missing values as 0).
- **Scaling:** y-axes never auto-hide data; score charts autoscale to the data range with the 0–100 range shown as context (fix for the flat 100 line); empty charts are replaced by `.gm-empty`.

## 12. Status indicators

Lamp + word + (optional) time: *Ready*, *Heating*, *Brewing*, *Offline*, *Idle* (neutral), *Warning*, *Critical*. Freshness chips on beans (Resting · Peak · Fading) reuse the same chip. A status is a component with a `status` prop, not a colour class.

## 13. Accessibility (WCAG 2.2 AA, where feasible)

| Criterion | How |
|---|---|
| 1.4.3 / 1.4.11 contrast | token pairs in `test_theme_contrast.py`; add text-on-wedge check for the wheel (`test_flavour_contrast.py` extended to the rendered ink) and series-vs-surface 3:1 for chart lines |
| 1.4.1 colour alone | lamp + word; series + line style + legend name; resistance bars + text label (done in pictograms) |
| 1.4.10 reflow, 1.4.12 text spacing | no fixed heights on text containers; layouts tested at 320 CSS px and 200 % text |
| 2.4.7 / 2.4.11 / 2.4.13 focus | one shared `:focus-visible` ring (2 px `--gm-line-focus`, 2 px offset), never obscured by the sticky bar (`scroll-padding-top`) |
| 2.5.8 target size | 44 px on coarse pointers (exists), 48 px for machine controls; 24 px minimum on fine pointers even in compact |
| 2.5.7 dragging | the radar drag has a slider alternative (exists in Profiles); the chart pan has +/− and ← → |
| 3.3.x forms | label + helper + error text association (`aria-describedby`), error summary on dialogs |
| 4.1.3 status messages | `.gm-notice` uses `role=status`/`alert` consistently (34 uses today, ad hoc) |
| motion | one shared `prefers-reduced-motion` block; `(prefers-contrast: more)` strengthens lines |
| hover | every `:hover` style under `(hover:hover)` so touch devices never show a stuck hover (56 unguarded rules today) |

## 14. Governance

- `web/ui.css` is loaded by every page after `theme.css`; **a page's inline CSS may contain layout of that page only**, no colours, no component rules (new test: forbidden selectors `.btn`, `.card`, `.chip`, `dialog.` in inline `<style>`).
- A component gets a **specimen page** (`web/ui-specimen.html`, not linked from the bar; served like any page, used by `capture_pages.py`) listing every variant in both themes and densities; it is the review surface for the design and a regression picture.
- Tests added with the system: spacing and breakpoint lints, contrast pairs for new tokens, a markup contract for the shell and each component.

## 15. Provenance language (measured · calculated · predicted · recommended)

The brief requires that measured data, calculated results, model estimates, reference data and recommendations are told apart everywhere (Analysis, Diagnose, Profiles, Insights). One visual language, never colour alone:

| Kind | Meaning | Treatment |
|---|---|---|
| **Measured** | read from the machine or a parsed shot | solid line / plain figure, no chip (the default) |
| **Observed** | aggregated from stored shots (history) | plain figure + the range in the label ("last 30 days"); chip *Observed* only where it could be mistaken for live data |
| **Calculated** | computed by Tools from measured values (scores, phase metrics, ratios) | small chip `ƒ calculated` (glyph + word); tabular numerals as usual |
| **Predicted / model estimate** | output of a model (flavour prediction, PID fit) | dashed line or hatched bar + chip `model`; never the same colour weight as measured |
| **Reference** | archetype or catalogue value | dotted outline, muted ink, chip `reference` |
| **Recommended / AI** | algorithm suggestion or AI opinion | ✦ glyph + soft accent background + the source ("Tools rule" or "AI, Gemini"); AI only when the user pressed the AI button |
| **User-defined** | what the user typed or dragged | plain input/handle with the accent focus colour |

Implementation: one `.gm-tag` component (glyph + word, `--gm-neutral-soft` background, AA text) and a `data-provenance` attribute on figures and chart series so the legend can show the same tags; the `aria-label` of a figure includes the kind ("calculated, 94.5 degrees"). No calculation or value changes: this is labelling only.
