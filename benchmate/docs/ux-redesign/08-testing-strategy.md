# 08 — Testing strategy

Status: proposal for review. Planning only. What is tested, with which tools that already exist in the repository, and which acceptance criteria close a phase.

## 1. Acceptance criteria

### 1.1 All devices
1. `python tests/run_all.py` green; new shared code has tests.
2. Both themes: AA contrast (text 4.5:1, UI and chart lines 3:1), pairs in `test_theme_contrast.py`.
3. No horizontal page scroll, no clipped text, no console errors at every checked size.
4. Every interactive control reachable and operable by keyboard (desktop/iPad keyboard), with a visible focus ring not hidden by sticky bars.
5. No information by colour alone (lamp + word; series + line style + legend name).
6. Reduced motion respected; `(prefers-contrast: more)` strengthens borders.
7. Every machine write keeps its confirmation; no write is queued or replayed; offline disables controls with a reason.
8. Numbers, units and scores identical to 1.4 for the same data (verified on the sample set before/after).

### 1.2 Desktop — Engineering Workstation (≥ 1280 px; also 960–1279)
- Multi-pane layouts at `full` (Profiles three panes, Shots navigator + chart + detail, Varieties filters + table).
- Information density: Viewer shows result card, header, chart and the first tab without scrolling at 1440×900.
- Mouse: hover tooltips (only under `(hover:hover)`), wheel zoom and drag-pan on charts, cursor linked across lanes.
- Keyboard: `/` search, ↑/↓ or `J/K` through shots, ← → through samples, `Esc` clears; shortcuts listed in Info.
- Tables: sortable, sticky header, tabular numerals, no layout shift on update.

### 1.3 iPad — Touch Engineering Studio (820×1180, 1180×820)
- Portrait and landscape both first-class: landscape = wide layouts (two or three panes), portrait = master–detail with drawers.
- All targets ≥ 44 px; no hover-dependent function; chart cursor by tap, lock by long-press, zoom by pinch or ±.
- Split views and drawers open and close by button and edge swipe without losing state; rotation preserves selection and scroll.
- Safe areas respected (rounded corners, Home indicator); no content under the bottom bar.
- Pointer and keyboard (Magic Keyboard) still work as on desktop.

### 1.4 iPhone — Espresso Companion (440×956, 956×440)
- Live telemetry (temperature, pressure, flow, weight, time) readable at arm's length (display type), above the fold in portrait.
- Machine controls in a bottom dock: ≥ 48 px, 12 px apart, away from the left swipe-back edge, confirmation sheets labelled with the action; **Stop reachable in every layout during a shot**.
- Shot evaluation in ≤ 3 taps from a finished shot (post-shot card → rating → save).
- **Counter feature set (1.4 rule kept):** Dashboard instruments with the control dock, Viewer, Insights, the Profiles step flow, Beans, Milk, Library, Diagnose Health/Cleaning/Backflush and Info work fully at `compact`; Analysis, Gear, the PID section and the Machine view stay hidden on the phone and open by address without breaking (`test_phone_view.py`, adapted).
- Landscape (956×440): top bar compact (44 px), chart full height, no vertical scroll needed for the live view.
- Safe areas (notch, Dynamic Island, Home indicator) respected; dialogs are bottom sheets with a fixed header; on-screen keyboard never hides the focused input or the action bar.
- Works at 200 % text size and with the system's Larger Text without clipping.

### 1.5 Real-device sign-off
The owner checks each phase on the iPhone 16 Pro Max and iPad 10th gen (portrait and landscape): safe areas, touch, sheets, orientation change mid-shot (read-only checks first; no machine write during checks without the owner's say).

---


## 2. Viewport matrix

Emulated in a real browser with Playwright (already a dependency of `tests/capture_pages.py`), both themes, both densities where relevant, portrait and landscape where it applies:

| Size | Stands for |
|---|---|
| 320 × 568 | smallest phone / iPad split-screen slice (reflow check) |
| 375 × 812, 390 × 844, 430 × 932 | standard and large iPhones (briefed sizes) |
| **440 × 956** and **956 × 440** | the owner's iPhone 16 Pro Max, portrait and landscape |
| 768 × 1024, 820 × 1180, 1024 × 1366 | iPad portrait sizes (briefed), including the owner's iPad 10th gen |
| **1180 × 820** | the owner's iPad landscape |
| 1280 × 800, 1440 × 900, 1920 × 1080 | desktop (briefed) |

`capture_pages.py` covers the four owner device sizes today; phase 2a extends it to this matrix (a `--matrix` option) and adds the specimen page; `tests/capture_overview.py` makes the before/after pictures.

## 3. Test layers (what exists and what is added)

| Layer | Existing | Added by the redesign |
|---|---|---|
| **Pure engines (Node)** | `tests/run-*.mjs` (diagnosis, score, analysis, dash lanes, PID, flavour, varieties, picto …) | `run-ui-*.mjs` for the `ui/*` builders; `run-charts-*.mjs`: ticks, scales, path-from-samples **equals the input samples**, band geometry, nearest sample, text summary, table rows; provenance tags; scale component |
| **Python contract tests** | `test_page_consistency.py`, `test_phone_view.py`, `test_inventory_nav.py`, `test_fold_pages.py`, `test_theme_contrast.py`, `test_no_hardcoded_colours.py`, `test_viewer_chart_phone.py`, page tests | updated per page with the markup. **New:** `test_breakpoint_lint.py`, `test_ui_lints.py` (no raw `env()` or `100vh` outside `ui.css`, `:hover` only under `(hover:hover)`, type sizes and spacing from the scale, no component selectors in inline styles), `test_shell_markup.py`, `test_no_machine_queue.py` (no `serviceWorker`, background sync, retry or outbox around machine routes in `web/`) |
| **Browser checks** | `capture_pages.py` (overflow, console errors, 44 px targets), `check_folds.py`, `check_varieties.py`, `check_viewer_chart_phone.py` | `capture_pages.py --matrix` (adds 320 and 1920 widths and the landscape phone), a keyboard-path script (Tab through each page; focus never hidden behind sticky UI), `check_chart_touch.py` (tap places the cursor, ± zoom, lane switch); optionally an accessibility-engine run (dev-only, a local copy, never shipped in the app) |
| **Visual regression** | none | before/after screenshots per phase (`capture_overview.py`), compared by eye in review; no pixel-diff gate (fonts and data change) |
| **Performance** | none | `check_live_perf.py`: chart redraw time and long tasks on the live chart against the mock machine, at desktop speed and with a 4× slowed CPU; budgets in §5 |
| **Real devices** | the owner checks | per-phase checklist (§6); results recorded in the phase notes |

Tests never reach the real GaggiMate or the Pi: they run against the local mock machine and a temporary copy of the app, as `capture_pages.py` does.

## 4. Accessibility checklist (per phase, WCAG 2.2 AA where feasible)

- **Keyboard:** every control reachable and operable; tab order matches visual order; shortcuts do not clash with the browser or OS; `Esc` closes dialogs, sheets and drawers; focus returns to the opener.
- **Focus not obscured (2.4.11):** sticky bars, the control dock and sheets never cover the focused control (`scroll-padding`, tested by the keyboard-path script).
- **Visible focus:** 2 px ring at 3:1 contrast in both themes.
- **Dragging alternatives (2.5.7):** radar points have sliders, chart pan has ± and arrow keys, sheets close by a button and not only by swipe.
- **Target size (2.5.8):** at least 24 px everywhere, 44 px on coarse pointers, 48 px for machine controls; spacing of at least 8 px between targets and 12 px around machine controls.
- **Names and roles:** icon-only buttons have `aria-label`; state through `aria-pressed/expanded/selected/current`; `aria-sort` on sortable tables; sequential headings; landmarks (header, nav, main).
- **Charts:** `aria-label` summary, "Show as a table" fallback, keyboard stepping, tooltips reachable without hover.
- **Colour:** 4.5:1 for text, 3:1 for UI and chart lines, computed for both themes (`test_theme_contrast.py` extended); no colour-only meaning (lamp + word, line style + legend name, provenance tags).
- **Motion:** `prefers-reduced-motion` honoured, no animation on live telemetry, no auto-rotating content.
- **Forms:** visible labels, helper text, an inline error next to the field with `aria-describedby`, an error summary after a failed submit, `inputmode` and `autocomplete` set, no placeholder-only labels.
- **Zoom and reflow:** 200 % text and 320 px width without clipping or two-dimensional scrolling (tables scroll inside their own container only).
- **Status messages:** one `notice` component with `role=status|alert`.

## 5. Performance budgets

| Measure | Budget |
|---|---|
| Live chart redraw (Dashboard, 1 Hz data, 5 min window) | under 8 ms per update on desktop, under 16 ms with a 4× slowed CPU; no layout thrash (reads before writes) |
| Long tasks while a shot runs | none over 50 ms from Tools' own code |
| Page weight added by the redesign | `ui.css` + `charts/*` under 60 KB gzip in total per page, cached across pages |
| Cumulative layout shift | under 0.1 on every page (bar height reserved, async cards with reserved space) |
| Input latency | tap feedback under 100 ms; no animation blocks input |
| Memory | the live chart keeps the existing 5-minute window; no unbounded arrays; checked after 30 minutes idle against the mock |

## 6. Phase gate and real-device checklist

**Gate for closing a phase:** `python tests/run_all.py` green; `capture_pages.py --matrix` clean; keyboard-path script clean; contrast tests green; performance script within budget for the touched pages; screenshots retaken; findings in `01` updated; docs updated. A failing check is fixed before the phase closes, or deferred in the notes with the reason.

**Owner's real-device checklist** (iPhone 16 Pro Max, iPad 10th gen; recorded per phase, nothing claimed otherwise):
1. Portrait and landscape: nothing under the notch, Dynamic Island, rounded corners or Home indicator.
2. Rotate mid-view: state, scroll and selection preserved.
3. Safari toolbar showing and hiding: no jump in fixed UI.
4. Keyboard open in a sheet: the field and the action bar stay visible.
5. Dashboard: Start/Stop/mode controls reachable with the thumb; confirmation sheets readable; the offline state disables controls with a reason (read-only check first; no machine write without the owner's say).
6. Chart: tap cursor, pinch or ± zoom, lane switch, chip toggles.
7. Larger Text at the biggest setting: no clipping.
8. iPad split-screen (one third and one half) and Slide Over: the layout follows the window.
9. External keyboard on iPad: shortcuts and focus ring.

## 7. What these documents do not claim

No real-device validation has been performed for this redesign yet. Everything about iOS Safari is derived from the code and the specifications and is confirmed per phase in §6. Emulated viewports approximate size and touch, not Safari's chrome, safe-area values or keyboard behaviour.
