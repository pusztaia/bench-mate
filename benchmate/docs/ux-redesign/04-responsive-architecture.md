# 04 — Responsive architecture

Status: proposal for review. Planning only. Replaces the four device-named breakpoints of the first draft of `03` with **content-driven** rules and adds the device, safe-area, orientation and PWA decisions.

## 1. The three experiences

The same app, three ways of holding it. What changes is arrangement, density and input. On the iPhone the 1.4 counter rule is kept (decision 2 of 2026-11-12): the features used at the machine are shown; the rest stays on iPad and desktop and remains reachable by address.

| | **Desktop — Engineering Workstation** | **iPad — Touch Engineering Studio** | **iPhone — Espresso Companion** |
|---|---|---|---|
| Target | laptop/desktop browser, mouse + keyboard, ≥ 1180 px wide | iPad 10th gen, Safari, 820×1180 and 1180×820, touch (no hover) | iPhone 16 Pro Max, Safari, 440×956 and 956×440, one hand, at the machine |
| Navigation | top bar, in-page tabs, keyboard shortcuts, persistent side panels | top bar (portrait and landscape), split views, drawers | bottom tab bar, sheets, one primary column |
| Density | compact (36 px controls, 36 px table rows) | comfortable (44 px) | comfortable (44 px), 48–56 px for machine controls |
| Charts | multi-lane, linked cursor, hover tooltips, drag-pan, wheel-zoom, table beside | same, tap to place the cursor, pinch/two-finger zoom, +/− buttons | one lane at a time or stacked with a lane switch, landscape = full chart; tap cursor; zoom buttons |
| Primary tasks | analyse, compare, build profiles, manage inventory | all of the desktop tasks with touch-first controls; also dial-in at the machine | live telemetry, start/stop, rate the shot, log milk, see stock |
| Advanced features | all, side by side | all, as split views and drawers | **kept off the phone as in 1.4** (Analysis, Gear, PID, Machine view); reachable by address (see §6) |

### Decision: the 1.4 phone rule stays
The master brief asked for full access to advanced features on iPhone. The owner decided (2026-11-12) to **keep the 1.4 rule**: on a phone only what is used at the counter shows (`gm-wide-only`: Analysis, Gear, the Diagnose PID section, the Dashboard Machine view; the Info tab becomes a button beside the gear). Those pages stay reachable by address, unchanged on iPad and desktop. `tests/test_phone_view.py` stays (adapted for the new Inventory tab, see `05`). The redesign therefore makes the *shown* phone features better (control dock, sheets, adaptive charts) instead of adding hidden ones. The decision can be revisited later without rework: the components are built to fit `compact` anyway.

## 2. Content-driven breakpoints

The 1.4 CSS contains ~14 breakpoint values chosen by device guesses (560, 600, 640, 700, 701, 760, 761, 900, 980, 1000, 1099 …) and some are only in one page. The proposal: **a short ladder of layout breakpoints in `ui.css`, and component-level container queries for everything else**.

### 2.1 Global ladder (the app shell and page frames)

| Token | Min width | What changes at this width (not "which device") |
|---|---|---|
| `--bp-compact` | < 600 | bottom tab bar, one column, sheets instead of side panels |
| `--bp-regular` | ≥ 600 | top bar replaces the tab bar when height allows (see 2.3), two columns possible |
| `--bp-wide` | ≥ 960 | main + persistent side panel (`.gm-split`), tables show all columns |
| `--bp-full` | ≥ 1280 | three panes (Profiles studio, Shots with navigator + chart + detail), compact density default for fine pointers |

**Mapping to the representative ranges of the brief** (these are *test and review* ranges; the CSS only switches at the four ladder values and by container width):

| Range | Class | Typical device | Notes |
|---|---|---|---|
| 320–374 | compact | small phones, iPad split-screen slice | single column, 16 px gutters, chips wrap, tables → key/value rows |
| 375–430 | compact | iPhone 375/390/430 portrait | the reference phone layout (440 px is the owner's iPhone 16 Pro Max) |
| 431–767 | compact → regular at 600 | large phones, landscape short window, narrow windows, iPad split-screen | two-column grids start at 600; bottom tab bar below 600 |
| 768–1023 | regular | iPad portrait (820) | top bar, drawers for side panels, two columns where content allows |
| 1024–1279 | wide (≥ 960) | iPad landscape (1180), small laptops | persistent side panel, full table columns |
| 1280–1919 | full | desktop 1280×800, 1440×900 | three panes, compact density default for fine pointers |
| ≥ 1920 | full | large desktop | content capped at `--gm-max` (1440 px) and centred; charts may use the width (cap 1920) |

Reference widths: iPhone portrait 440 → compact; iPhone landscape 956 → regular (but short, see 2.3); iPad portrait 820 → regular; iPad landscape 1180 → wide; laptop ≥ 1280 → full. 956 and 960 are deliberately close: the landscape phone gets the *regular* layout with *landscape-height* rules, not the iPad's.

Today the bottom tab bar applies at ≤ 760 px only, so an iPhone in landscape (956 px wide, 440 px high) gets the full 56 px top bar, and only the Dashboard compensates with its own `(max-height:500px) and (pointer:coarse)` rule. The proposal: bottom tab bar below 600 px; a landscape phone (`max-height: 520px`) gets a compact 44 px top bar so the chart keeps the height; the iPad keeps the regular top bar in both orientations (820 px portrait stays as today). How these look on the real devices is confirmed in phase 2.

### 2.2 Container queries (the component decides)

Components that are placed in panels of different widths (stat rows, cards, tables, charts, filters) use `@container` on their own wrapper, so a card in a 320 px drawer and in a 600 px column both look right regardless of the viewport.

- `.gm-card`, `.gm-stat-row`, `.gm-table`, `.gm-chart` declare `container-type: inline-size`.
- Rules like "chips in two columns below 360 px" and "table collapses to key/value rows below 480 px" live in the component, not in pages.
- Fallback: none required (Safari 16+ supports container queries; the owner's devices are current). Where the iPad/iPhone iOS version is older than 16, the layout degrades to the single column — to be confirmed in phase 2a.

### 2.3 Orientation, height and input modality

| Query | Used for |
|---|---|
| `(orientation: landscape) and (max-height: 520px)` | phone landscape: bar 44 px, chart full height, one pane at a time; replaces ad hoc rules in `index.html` (4 places) |
| `(pointer: coarse)` / `(pointer: fine)` | target sizes and density (existing, 18 uses) |
| `(hover: hover)` | **all `:hover` styles move under it** — there are 56 `:hover` rules and zero `(hover:hover)` guards, so on iPad/iPhone a tapped control keeps its hover look until the next tap |
| `(prefers-reduced-motion)`, `(prefers-color-scheme)`, `(prefers-contrast: more)` | motion, theme default, higher-contrast borders (new, cheap) |

## 3. Safe areas, dynamic viewport and keyboards

Current state (from the code): `viewport-fit=cover` on all 13 pages; `env(safe-area-inset-*)` appears in `theme.css` (6), `varieties.html` (3), `beans.html`, `generator.html` (1 each) — the page padding `--gm-pad-l/-r` and the phone tab bar's bottom are handled; `100dvh` is used 9 times and `100vh` twice.

Rules for the redesign:

1. **One safe-area layer.** `ui.css` defines `--gm-safe-t/-r/-b/-l` from `env()` once; pages never write `env()` themselves.
2. **Bars and sheets own their insets.** Top bar: `padding-top: var(--gm-safe-t)`; bottom tab bar and bottom sheets: `padding-bottom: var(--gm-safe-b)`; full-screen sheets add left/right insets (landscape notch).
3. **Never `100vh` for layout; `dvh`/`svh` only.** `100svh` for things that must always fit (sheets, the Dashboard in landscape), `100dvh` for full-height panes. The two remaining `100vh` are replaced; a lint forbids new ones.
4. **Keyboard-aware.** Inputs in sheets scroll into view (`scroll-margin-bottom`), and the sheet's action bar sticks above the keyboard using `visualViewport` height as a CSS variable only for iOS (small helper in `ui/dialog.js`).
5. **Sticky headers use `top: var(--gm-safe-t)`**, fixed footers `bottom: calc(var(--gm-bar-h) + var(--gm-safe-b))` when the tab bar is shown.
6. **Orientation changes** never lose state: layouts react to media queries only (no JS "mode" flags besides the existing view switch memory), so a rotation re-flows without re-fetching.
7. **Verification:** real safe-area insets can only be confirmed on the devices (existing note in `CLAUDE.md`); `capture_pages.py` approximates with the four viewport sizes; the owner checks each phase on the iPhone/iPad.

## 4. Adaptive patterns (one pattern, three renderings)

| Pattern | Desktop (`full`/`wide`) | iPad (`regular`/`wide`) | iPhone (`compact`, landscape) |
|---|---|---|---|
| **Master–detail** (shots, profiles, beans) | list left (320 px) + detail right, both visible | landscape: same; portrait: list as a drawer from the left edge (swipe or button), detail full width | list as a full-screen sheet; selecting returns to the detail; landscape: list drawer over the chart |
| **Side panel** (profile library drawer, filters, shot navigator) | persistent | persistent in landscape, drawer in portrait | bottom sheet, 85 % height, drag handle |
| **Tabs inside a page** | tab strip under the title | same | segmented control under the title; if > 4, horizontally scrollable with fade edge |
| **Multi-lane chart** (conventions from the real-time chart guidance: show the current value and status text, use line styles besides colour, Pause/Resume, +/− zoom, Reset, data-table fallback, buffer the last 60–300 s) | lanes stacked, linked cursor, legend chips on top | same, larger touch targets for chips, long-press = cursor lock | lane switch (Pressure/Flow · Weight · Temperature · All); landscape shows all lanes full width |
| **Table** | full columns, sortable, sticky header | full columns, horizontal scroll inside the table only | key/value rows per record or the 3 most important columns + "more" row expansion |
| **Dialog** | centred 560 px | centred 560 px | bottom sheet (rounded 12 px, handle, header fixed) — extends the rc55 "close stays on top" fix to every dialog |
| **Forms** | label above, 2 columns | 2 columns portrait/landscape | 1 column, number inputs with steppers and the numeric keyboard (`inputmode`) |
| **Machine controls** | in the status row | in the status row | **bottom-anchored control dock** above the tab bar (see §5) |

## 5. Safe machine controls on a touch device

Rules (they restate existing behaviour; none changes machine logic):
- Mode buttons, *Start shot*, *Stop*, *Run backflush* and every write keep the existing confirmation (`gmConfirm`) and server-side checks (refused during a shot, not ready).
- **No accidental taps:** controls that change machine state have a minimum 48 px target, 12 px spacing from neighbours, are not placed under the thumb's swipe-back edge (16 px inset from the left screen edge), and are not inside a scrolling region that can move under the finger. The dock is fixed; confirmations appear as a sheet with the action word as the button label ("Start shot", not "OK").
- **No queue, no replay.** A write is one request, made when the user confirms; if it fails or the connection drops, the UI shows the failure and **does not retry, queue or replay it later**. Offline or reconnecting means the controls are disabled with the reason shown (lamp "Offline"). The server's websocket reconnect (`MachineLink`) re-opens the link only; it does not resend anything — keep it that way. No service worker, background sync or `localStorage` outbox may ever hold a machine command (see §7).
- **Stop is always reachable** during a shot on every layout (filled, same place, never inside a collapsed section).
- Double-tap zoom is disabled on controls (`touch-action: manipulation`) to avoid accidental double-activation.

## 6. What the phone shows (1.4 rule kept)

| Area | On the phone | Hidden on the phone (iPad/desktop, or by address) |
|---|---|---|
| Dashboard | instruments, mode buttons, Start/Stop in the **control dock**, live chart, post-shot card | Machine view and its switch |
| Shots | Viewer (result card, chart, tabs), Insights | Analysis (compare, statistics) |
| Profiles | the studio as a step flow with the sticky save bar, library sheet | — |
| Inventory | Beans, Milk, **Library** (Lexicon · Varieties) | Gear |
| Diagnose | Health, Cleaning, Backflush | PID section |
| Info | button beside the gear; Info is one page with a contents sheet | — |

Acceptance: everything in the left column works fully at `compact` (no horizontal page scroll, same data as on desktop); the hidden items are not reachable from the phone's bars (as today) but open by address without breaking.

## 6a. iPad specifics: Pencil, split-screen, keyboards

- **Apple Pencil** behaves as a pointer (no hover on iPadOS Safari for a Pencil unless hover is reported by the OS; do not depend on it). Everything works with taps; charts use the same pointer events, so the Pencil can place the cursor and drag handles (radar points, 44 px hit areas around 16 px handles).
- **Split View / Slide Over:** layouts react to the *window* width through the ladder and container queries (never `screen.width` or user-agent checks); a 320–507 px slice behaves as `compact` (tab bar, sheets), a 694 px slice as `regular`.
- **External keyboard:** the same shortcuts as on desktop (`/` search, ↑/↓ list, ← → samples, `Esc`), visible focus ring, no focus traps outside dialogs. Shortcut help is a dialog opened with `?`.
- **Virtual keyboard:** forms in sheets keep the focused field and action bar visible using `visualViewport` (§3, rule 4).

## 6b. Web Bluetooth and browser APIs (verified for this app)

The app does **not** use Web Bluetooth (`grep navigator.bluetooth` finds nothing). The Bluetooth scale pairs with the GaggiMate firmware; Tools only reads its status from the machine (`bc`, `bw`, `scaleSource` on the Dashboard; a "Bluetooth scale available" setting in Profiles). iOS Safari does not offer Web Bluetooth, which is therefore irrelevant to the product as it is, and the redesign must not introduce it or promise a browser-side scale connection. Other APIs considered: Screen Wake Lock (needs a secure context in some browsers, see §7), Vibration (not on iOS Safari; never rely on haptics), Notifications/Push (not needed, Telegram exists), the Viewer's *Open files* / *Open folder* use plain `<input type="file">` (`webkitdirectory` for the folder); whether iOS Safari lets you pick a folder is to be confirmed in phase 4, otherwise *Open folder* is hidden there with the reason stated.

## 7. PWA and installability — evaluation only (nothing is implemented)

**Decision (owner, 2026-11-12): no PWA work; `display: browser` stays (option A).** The options below remain documented for a later review.

Current state: `manifest.webmanifest` exists (icons 192/512/maskable/SVG, `display: "browser"`, `start_url: "/"`, theme/background `#17110d`); `apple-touch-icon` and `apple-mobile-web-app-title` are set; **no service worker, no wake lock, no push**. `display: browser` was chosen on purpose ("a saved page still opens in the browser").

| Option | Gain | Cost / risk | Recommendation |
|---|---|---|---|
| **A. Keep as is** (browser tab, add to Home Screen as a shortcut) | zero risk, works today | Safari chrome uses ~110 px of height; screen locks during a shot | baseline |
| **B. `display: standalone`** | full-screen app feel, more vertical space for the chart, no Safari bars | no back button/URL bar (in-app navigation must be complete — it is); safe areas matter more (status bar); external links open in Safari; different storage partition than the Safari tab (theme/folds reset once) | worth a trial after phase 2, owner decides |
| **C. Screen Wake Lock on the Dashboard** (while a shot runs or the page is visible and the user opted in) | the phone does not lock mid-shot or while waiting for temperature | needs HTTPS or localhost in some browsers (the app is served over plain http on the LAN → **may be unavailable**); must release on hidden/pause; battery | verify availability on the iPhone over http first; implement only if it works |
| **D. Service worker for the app shell** | faster repeat loads, offline shell | the app is useless without the server; stale-code risk across deploys; **danger of caching or replaying POSTs**; secure-context requirement (service workers need HTTPS except localhost, so likely **not possible** on `http://192.168.x.x`) | **not recommended** |
| **E. Web push** | alerts without Telegram | requires HTTPS + installed app; Telegram already covers the use case | not recommended |

Also noted: iOS version-specific behaviour (wake lock, standalone quirks) must be confirmed on the owner's devices; this document does not assume it. Whatever is chosen, **no machine command, request or retry may be stored for later** (§5).

## 8. Performance on the owner's hardware

- Pages are static and served by a Pi 4 on the LAN; the redesign adds `ui.css` (cacheable, shared) and `charts/*.js`; target: total CSS per page < 60 KB, no layout shift when the shell renders (bar height reserved).
- Live chart on an iPhone: redraw only the changed lane, use `requestAnimationFrame`, cap at 60 s windows on `compact` (the server still keeps 5 minutes) — display only; data and polling unchanged.
- Fonts: keep the existing latin/latin-ext woff2 subsets, `font-display: swap`.

## 9. Testing

The test matrix, viewport list, checks per phase and acceptance criteria are in `08`.
