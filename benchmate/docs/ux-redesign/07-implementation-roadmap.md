# 07 — Implementation roadmap

Status (2026-11-14): **built as `1.5.0-rc44` on `v1.5`, awaiting the real-machine, iPhone and iPad trial** (phases 2–10 below, the status lines under *Phase 2a*; the app is named BenchMate from rc31, logo G5, final files in `logo-final/`; the sketches and the two other finals were removed after rc44 (in git history at a212a9d, `docs/ux-redesign/logo-concepts/`); the warm light palette is on for every page since rc30). Built since the first status: the Machine view beside its graphs (rc40), the Profiles studio in three panes from 1180 px (rc41), the chart kit's lane chart `charts/timeseries.js` with the Dashboard on it (rc42–rc43), the Beans List layout (rc38). **Decided not to do:** the Viewer chart and the Insights charts do not move onto the chart kit (a different kind of chart: zoom, phase bands, replay, a readout card; measured data, strict oracle tests, no gain: they already share `charts/core.js`), and the Milk Cartons–Stock merge, the Lexicon AA wedge ink, the 600 px tab-bar switch and the PID stat tiles stay as they are. Guardrails, phased roadmap, risk assessment and the decisions needed from the owner. Work follows the project rules: ask before building, build only the agreed scope, commit and push only when asked. Each phase ships as `1.5.0-rc<N>` on `v1.5`. Acceptance criteria and the test plan are in `08`.

## 1. Guardrails (every phase)

**Never changed without explicit approval:** GaggiMate communication and every write (`MachineLink`, mode buttons, Start/Stop, profile send/select/edit/delete, Run backflush, the backflush guide's write, the Viewer's write-back, delete with "also delete on the GaggiMate"); the confirmations (`gmConfirm`) and the "read, replace own fields, write the whole note" rule; shot sync, `.slog` parsing, note merge, bean usage counting; scoring, diagnosis, PID model and advice, profile generation, flavour prediction, spend and stock maths; the Varieties and Lexicon datasets (shown unchanged; licences kept); Telegram bot; backup; endpoints and `data/` formats; the network rules in `CLAUDE.md`.

**Never queued or replayed:** a machine command is one request made at the moment the user confirms. No retry after failure, no outbox, no service-worker/background-sync/`localStorage` queue, no replay after reconnect. (Verified in the code: `MachineLink` only reconnects the websocket; the only outbox in the app is the Telegram bot's *message* outbox, which is not a machine command.) A test greps the new UI code for `serviceWorker`, `sync`/`retry` helpers around machine routes and fails on them.

**Enforced by:** redesign phases touch `web/`, tests and docs only (review checklist: the diff contains no `backend/` file); where a page mixes logic and UI (`index.html`, `generator.html`, `beans.html` inline modules), the logic is first moved **unchanged** into a module with its test; existing tests stay in the gate (`tests/run_all.py` — 121 files today — `test_theme_contrast.py`, `test_no_hardcoded_colours.py`, `test_page_consistency.py`, `test_inventory_nav.py`, `test_fold_pages.py`, `test_viewer_chart_phone.py`, `capture_pages.py`). A test is changed only when the behaviour it guards is intentionally redesigned (for example the shell and inventory-navigation tests when the Library tab is added), with the reason in the phase notes. Tests never reach the real machine or the Pi.

---


## 2. Phased roadmap

Phase numbers follow the master brief. Effort: S ≈ 1 session, M ≈ 2–3, L ≈ 4+. **Definition of done for every phase:** acceptance criteria of `08` §1 met for the touched pages; `capture_pages.py` clean on the device sizes of `08` §2 in both themes; `tests/capture_overview.py` retaken with before/after pictures in `docs/ux-redesign/phase-N/`; findings in `01` marked fixed/accepted/deferred; Info text and `docs/claude/*.md` updated; `APP_VERSION` bumped; owner review on the real devices before the next phase. Every phase is responsive for all three device classes from the start; Phase 9 is the cross-page device pass, not the first time mobile is considered.

### Phase 1 — Audit and design proposal (this document set, done for review)
`01`–`08`, the screenshots (`screenshots/`, removed from the working tree after rc44; in git history (`git show a212a9d:tools-for-gaggimate-v1.5/screenshots/<file>`), and `tests/capture_overview.py` makes them again; `tests/capture_overview.py`, `tests/sample_data.py`). No application code changed.

### Phase 2 — Shared design foundations (L) → rc2–rc6
- **2a Tokens and components (rc2–rc4):** tokens in `theme.css` (`--gm-neutral`, `--gm-popover`, `--gm-line-focus`, `-soft` statuses, provenance tokens, safe-area, type and spacing scales, density, warm light palette if approved); `ui.css` with button, field, card, chip, table, list, dialog/sheet/drawer, notice, empty, stat, scale, tabs, control dock; breakpoint ladder, container queries, shared focus ring, reduced-motion, `(hover:hover)`; `ui-specimen.html`. No existing page touched. Exit: specimen reviewed on all three devices, both themes, both densities.
- **Status 5 (Profiles), rc11–rc14:** the page's inline logic moved unchanged to `profile-page.js` (rc11); *Your profiles* is a drawer from the right on wide screens (rc12); every archetype card has a pressure / flow thumbnail from the engine's own `buildProfile` (rc13); provenance tags *Calculated*, *Recommended*, *Reference* (rc14). `profile-engine.js` untouched.
- **Status 6 (Inventory), rc15–rc19:** Beans card v2 (the rating folds into one line, the three folds sit in one row, 44 px controls), the phone's one-sentence summary, the world map a fold, the iPad search row (rc15–rc17); Milk: light stock tiles with small bottles instead of the dark crate scene, the latest ten drinks with the rest folded, one consumption chart with a day / week switch (rc18–rc19). Stock and cost maths untouched.
- **Status 7 (Diagnose), rc20–rc22:** the read-only health check runs on opening when the machine answers (owner decision 6), with *Measured* / *Observed* tags and the time of the check; Health · PID · Cleaning · Backflush are tabs (PID not on a phone). Write actions and their confirmations unchanged.
- **Status 8 (Info, Lexicon, Varieties), rc23–rc26:** Varieties filters fold on narrow screens and a Cards / Table layout; Lexicon lists a search's matches first and scrolls to the card on narrow screens; Info has a contents rail on wide screens. Datasets untouched.
- **Status 9 (touch pass), rc27–rc29:** `tests/audit_touch.py` lists small targets and text; fold lines, small icon buttons and tiny labels were fixed (a few are deliberate: the 10-dot rating row, hit areas drawn by pseudo-elements). rc29: QA pass, the developer browser scripts (`tests/check_*.py`) brought up to date.
- **Status 4 (Shots), rc10:** the Insights score trend follows its data and the coach card is one line until a coffee is picked; the Viewer chart on the kit (`charts/timeseries.js`) remains. **rc9:** the Viewer's details are tabs (Phases · Diagnosis · PID), no folds, no anchor bar; the Notes stay in the shot's card. **rc7 and rc8:** the shared navigator bar (rc8) is in; the list rows stay per page. **First step, rc7:** the Viewer's result card (score, parts, next change, tags, Details) above the chart, from the strip shared with Analysis. The shared shot navigator, the Viewer tabs and the chart on the kit are next.
- **Status 3 (Dashboard), rc5 and rc6:** state banner, the idle lane emphasis, the *Shot finished* card, the phone control dock and the readouts' reorder while a shot runs (pressure, flow, weight, time first; the temperature steps back) are in; the Machine view and the chart on the kit (`charts/timeseries.js`) are next. See `docs/claude/ui-system.md`.
- **Status:** 2a done (rc2, specimen + tokens + `ui.css`). 2b done as rc3: `ui/shell-bar.js` renders the bar and the Shots/Inventory switches on all 12 pages, Library is the fourth Inventory tab, skip link and `id="main"` everywhere. Deferred to the page phases: the 600 px tab-bar switch and the compact landscape bar (they touch every page's 760 px rules and `test_phone_view.py`), moving the switches onto `.gm-tabs`, `ui/nav.js`.
- **Status 2c:** done as rc4 in part: `charts/core.js` (shared pure core, sample-equality tests, accessible summary) is used by the Viewer and Analysis charts. `charts/timeseries.js` (lanes, cursor, zoom) and `charts/svg.js` move to phase 3 with the Dashboard, because they should be shaped by two real charts.
- **2b Shell and navigation (rc3):** `ui/shell.js` renders bar and tab bar from one list; `[data-area]` headers; page-tab and view-tab components; skip link; landscape-phone bar; Library as the fourth Inventory tab; migrate the 12 headers and their 7 tests one by one. Fixes X1, X3, X4, D3.
- **2c Chart kit core (rc7–rc8):** `charts/core.js`, `svg.js`, `timeseries.js` with sample-equality tests, first used by the Viewer chart (the page that already has the most chart tests). Fixes X6 start, D4.
- Risk: medium (shell touches every page; mitigated by one-by-one migration and a static fallback).

### Phase 3 — Dashboard (M) → rc9–rc11
State model (standby, heating, ready, brewing, post-shot) from the existing polled status; readouts; idle strip; post-shot result card; machine details row; **bottom control dock on the phone** (the Machine view stays iPad/desktop); chart via the kit (`dash-lanes.js` data unchanged). Machine writes untouched (`test_machine_mode.py`, `test_live_status.py`, `run-dash-lanes.mjs`). Real-machine check read-only first. Fixes 3.1, X9, D7.

### Phase 4 — Shots (L) → rc12–rc16
Shots shell and navigator; Viewer (result card, header, tabs, kit chart); Analysis merged into the shell (iPad and desktop; hidden on the phone as in 1.4); Insights adjustments (`bars.js`, `heat.js`, null-as-gap rule). Editor logic moved unchanged first (`test_shot_notes.py`, `test_history_sync.py`, `run-viewer.mjs`, `test_viewer_chart_phone.py`). Fixes 3.2–3.4.

### Phase 5 — Profiles (L) → rc17–rc20
Three-area studio (Coffee inputs · Flavour engineering · Extraction engineering), provenance cues, archetype thumbnails, sticky result summary, library drawer/sheet. Inline module logic extracted unchanged into `profile-page.js` first; `profile-engine.js` not edited (`run-profile-engine.mjs`, `test_send_profile.py`, `test_select_profile.py`, `test_profile_groups_page.py`). Fixes 3.5.

### Phase 6 — Inventory (M) → rc21–rc24
Beans collection and compact views; Milk compact stock tiles and one-tap logging; Gear active-setup strip (Gear stays hidden on the phone). Stock and cost maths untouched (`test_inventory_cases.py`, `test_bean_*`, `test_milk*.py`). Fixes 3.6–3.8, X9.

### Phase 7 — Diagnose (S–M) → rc25–rc26
Verdict header, auto-run read-only check when the machine is reachable (approved), checklist rows with provenance tags, tabs (PID tab iPad/desktop), cleaning stat tiles, operational controls separated from read-only analysis. Fixes 3.9.

### Phase 8 — Info, Lexicon, Varieties (M) → rc27–rc30
Info documentation layout; Lexicon wheel/search/detail coordination with a search-first phone mode and AA wedge ink; Varieties filters, table mode, filter sheet, bottom-sheet entry. Datasets untouched (`run-varieties-*.mjs`, `test_varieties_*.py`, `run-lexicon-text.mjs`, `test_flavour_contrast.py`). Fixes 3.10–3.12, X4, X7.

### Phase 9 — Mobile and tablet optimisation pass (M) → rc31–rc33
The cross-page pass on iPhone and iPad: landscape, split-screen widths (e.g. 320–507 px and 694 px slices of an iPad), virtual keyboard, Dynamic Type/Larger Text, orientation change mid-shot, one-hand reach of controls, gesture alternatives; fixes from the owner's real-device sessions. The 1.4 phone rule and `test_phone_view.py` stay (adapted for the Library tab).

### Phase 10 — Quality assurance and release candidate (M) → rc34–rc36
WCAG 2.2 AA audit with the checklist of `08` §4, performance on the Pi-served build, cleanup (legacy aliases, dead CSS, lints to error), documentation, release candidate 1.5.0.

**Ordering:** foundations first (everything needs them); the daily loop (Dashboard, Shots) before occasional pages; Info/Lexicon/Varieties are lowest risk and can move earlier for a quick visible win.

### Risk assessment (with limitations and unresolved dependencies)
| Risk | Containment |
|---|---|
| Visual rewrite breaks a safety-relevant control | machine writes untouched; confirmations tested; real-machine checks read-only |
| Phone rule kept, so advanced features stay off the phone | decided by the owner (2026-11-12); components fit `compact` anyway, so revisiting later costs little |
| Big-bang CSS migration | cascade layers, per-page migration, lints that ratchet down |
| Chart regressions | sample-equality tests, old/new screenshots, engine tests untouched |
| iOS-specific behaviour (safe areas, sheets, wake lock) | real-device checks each phase; nothing assumed about iOS versions |
| Scope creep | each phase has a scope and "not touched" list; extras are offered, not built |

---


## 3. Decisions (answered by the owner on 2026-11-12)

| # | Question | Decision |
|---|---|---|
| 1 | Where do Lexicon and Varieties live? | **Inventory, as a fourth tab *Library*** (Beans · Milk · Gear · Library; on the phone Beans · Milk · Library); a link stays on Info |
| 2 | Reverse the 1.4 phone rule (full access on iPhone)? | **No, the 1.4 rule stays** (Analysis, Gear, PID section, Machine view hidden on the phone, reachable by address) |
| 3 | Density default | **Compact on desktop (fine pointer, ≥ 1280 px), comfortable elsewhere**; Settings can override |
| 4 | Order | **Daily use first**: Dashboard → Shots → Profiles → Inventory → Diagnose → Info/Lexicon/Varieties (after the foundations) |
| 5 | Milk bottle scene | **Small icon inside compact stock tiles**; no dark crate |
| 6 | Diagnose auto-run | (dropped in 1.5.18, owner: only on the button) **Yes**, the read-only health check runs on open when the machine is reachable (one request, no pump or heater command) |
| 7 | Health history (backend change) | **No**, skipped; Diagnose shows the current result only |
| 8 | Bilingual UI beyond Lexicon and Varieties | **No**, a separate task later; components stay translation-ready |
| 9 | PWA | **No**, `display: browser` stays; PWA options remain documented in `04` §7 |
| 10 | Third typeface | **No**, Newsreader + Figtree only; the unbundled monospace stack in `generator.html` goes |
| 11 | Warm light theme | **Yes**, warm off-white; shown beside the current Porcelain in the specimen first and applied only after the owner approves the swatches (AA checked by `test_theme_contrast.py`) |

Consequences already folded into `02`–`08`: no phone-parity test or phone entry points for hidden features; Phase 10 has no PWA work; no backend change anywhere in the plan.

## 4. Next step
All eleven decisions are made. The first build step is **Phase 2a**: tokens (including the warm light palette next to the current one) and the specimen page, so the system can be judged on the three devices before any page is migrated. Say when to start.

## 5. Limitations and unresolved dependencies

- **Real iOS behaviour is unverified.** Safe areas, Safari toolbar changes, the virtual keyboard and orientation changes are described from the code and the specifications, not measured. They are confirmed on the owner's iPhone and iPad in each phase; no real-device validation is claimed in these documents.
- **Plain `http://` on the LAN** limits browser APIs that need a secure context (service workers, possibly Screen Wake Lock). PWA options depend on this (`04` §7); HTTPS on the Pi is a separate infrastructure decision.
- **The app uses no browser Bluetooth.** The scale connects to the machine's firmware; Tools only reads its status (`bc`, `bw`, `scaleSource`). iOS Safari's lack of Web Bluetooth therefore does not affect the product, and the redesign must not introduce Web Bluetooth.
- **Container queries** need Safari 16+; the owner's devices are current, older browsers would get the single-column layout.
- **Health history** (Diagnose) and any new stored UI preference beyond `localStorage` need backend changes and are out of the "UI only" scope until approved.
- **Licences:** the WCR Lexicon and Varieties data and the SCA wheel colours are shown unchanged with their credits; the redesign adds no copy of the data to the repository.
