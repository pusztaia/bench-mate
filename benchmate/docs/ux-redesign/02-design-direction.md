# 02 — Design direction: "Bench"

Status: proposal for review. Planning only.

## 1. The idea

Tools for GaggiMate is a **bench instrument for one person's espresso machine**, not a SaaS dashboard and not a recipe app. The look should feel like a well-made piece of lab equipment sitting on a kitchen counter: calm, exact, a little warm. Name of the direction: **Bench**.

Three sources, each with a job:

| Source | What it contributes | What we do *not* take |
|---|---|---|
| **Specialty coffee** | warmth: crema copper, roasted-bean neutrals, serif headings (Newsreader), the cup and portafilter marks already in the logo | rustic textures, kraft paper, chalkboard |
| **Instrumentation** | hairline rules, tick scales, tabular figures, lamps for state, labelled axes, units always shown | skeuomorphic dials and bezels (the Machine view keeps its illustration, nothing else gets one) |
| **Modern product UI** | density control, keyboard reach, restraint, consistent states | gradients, glass, glow, card shadows everywhere |

The refinement of Linear and Vercel is reached by **fewer, more consistent parts** (one button, one card, one field, one tab control, one dialog), not by new decoration. The analytical precision of Grafana is reached by **one chart kit** used by every page. The usability of professional Apple apps is reached by **state-aware layouts** and by making the phone and iPad layouts first-class.

## 1a. Three experiences, one system

| | Desktop — **Engineering Workstation** | iPad — **Touch Engineering Studio** | iPhone — **Espresso Companion** |
|---|---|---|---|
| Feel | a bench with every instrument in view | the same bench, within reach of a finger | the counter display next to the machine |
| Layout | multi-pane, dense tables, linked charts | adaptive split views, drawers, big targets, both orientations | compact navigation, big live telemetry, control dock, sheets |
| Interaction | mouse, hover, keyboard shortcuts | touch first, optional keyboard/pointer | one hand, thumb zone, short flows |
| Promise | analyse and engineer | dial in at the machine *and* analyse | run the shot, rate it, check stock: the counter features, done well |

Details: `04` (breakpoints, safe areas, adaptive patterns, PWA evaluation) and `05` (per-page layouts for all three).

## 2. Principles (each one is testable)

1. **Numbers first.** Every measured figure is Newsreader, tabular, with its unit in a lighter weight next to it; a figure never appears without its unit and, when there is one, its target.
2. **State is a lamp, not a colour block.** Keep the existing lamp language (8 px dot with soft glow) for ready/warn/critical/idle and use it for every status in every page.
3. **One primary action per view and per state.** Already a rule (`test_page_consistency.py`); the redesign makes the *state* decide which action is primary (Dashboard: Start shot when ready, Stop when brewing, Save notes after a shot).
4. **The next useful thing is visible without opening anything.** The Viewer's "Next: try one small step finer" and Diagnose's health verdict are shown, not folded.
5. **Density is a setting of the layout, not a mood.** The phone shows fewer items at a time with big targets, the laptop shows more columns and denser tables; all from the same components (density modes in `03`). The 1.4 counter rule stays on the phone (Analysis, Gear, PID and the Machine view are iPad/desktop features); everything shown is rearranged to fit (sheets, drawers, tabs, lane switch), see `04` §6.
6. **Empty means one sentence and one action.** No empty charts, tiles or maps (extends the existing rule into cards).
7. **Never decorate data.** Series colours, scales and scores are never changed for looks; chart styling changes only chrome (grid, labels, chips, tooltips).
8. **Read-only is the default; writing is loud.** Everything that writes to the machine keeps the existing confirmation and gets a single visual treatment (see `03` → "Write action"). **A machine command is never queued, retried or replayed**: one request at the moment of confirmation; offline means disabled, with the reason shown.

## 3. Visual identity

**Keep (it is already good and contrast-tested):**
- Porcelain (light) and Espresso (dark) themes, with the gauge green as the action/selection accent.
- Newsreader for headings and figures, Figtree for text and controls, both served locally (`web/fonts/`, SIL OFL), no network fonts.
- Data colours: pressure blue, flow teal-green, weight violet, temperature red.
- The icon (portafilter over the shot curve) and the lamp.

**Evolve:**
- **Warm off-white light theme (direction from the brief; exact colours validated before use).** The brief asks for warm off-white backgrounds, subtle neutral surfaces, a deep specialty-coffee green for primary actions and restrained espresso-brown accents. Espresso is already warm (brown-black, cream text); Porcelain is a cool ceramic white (`#edf0ee`, `#fafbfa`). Proposal: keep the name and the green, move the neutrals a few degrees toward warm stone (e.g. page `#f2efe9`, surface `#fbfaf7`, sunken `#e8e4dc`, line `#d2cdc2`), and re-derive text/muted/faint so every pair still passes `test_theme_contrast.py`. The green accent becomes one step deeper and less saturated on light (target AA on the new surface for text-size use). This changes the look of every page, so it is an owner decision (`07` §3, item 11) and is shown in the specimen before any page uses it.
- **Crema copper gets a written role.** The tokens already exist (`--gm-crema`, `--gm-coffee`, `--gm-foam`; the icon's copper family) but are used ad hoc. Define: copper = *brand and machine context* (logo, the Start shot button's heat state, the "selected on the machine" mark, the Machine view, bean/roast marks); never a data series, never a generic link, never an error. Check both themes at AA.
- **Surfaces become a named ramp.** Today: `--gm-bg`, `--gm-surface`, `--gm-surface-2`, `--gm-sunken`, and per-page greys through legacy aliases. Fix the ramp to page → surface → raised (`surface-2`) → sunken (readout wells) → popover, and ban other greys in pages.
- **Hairline-first structure.** 1 px rules and 8 px/6 px radii as today; cards stay flat; shadows only for popovers and dialogs (existing rule). Add a 2 px inset "readout" treatment for measured figures (a darker well, like a display) used by the Dashboard, Viewer header and Insights headline.
- **Scale ticks as a motif.** The gauge ticks (0, 15, 30, …) are the app's most characteristic detail. Reuse the motif as the segmented-scale component for ratings, resistance and altitude (Varieties pictograms already use it), chart axes and range sliders.
- **Type scale tightened** to six steps (see `03`), with labels in sentence case 12–13 px and figures at display sizes; remove the remaining uppercase tracked labels (12 places) and the unbundled monospace stack in `generator.html`.

**Not changing:** the product name wordmark, the Machine view artwork, the flavour wheel colours (SCA hierarchy), the fonts.

## 4. Mood by area

| Area | Mood | Expression |
|---|---|---|
| Dashboard | cockpit, calm until something happens | large readouts, one chart, state banner; idle collapses the chart to a sparkline strip |
| Shots | workstation / lab notebook | one shot navigator, one chart kit, a "result sentence" above the chart, tables with tabular numerals |
| Profiles | studio | three panes (inputs · flavour/radar · result), the library as a side drawer |
| Inventory | pantry shelf | freshness lamps, stock bars, compact rows on phone, photo/logo where the user has one |
| Diagnose | service log | a verdict first, checklist rows with lamps and dates, history |
| Info / Lexicon / Varieties | reference library | documentation layout with a side contents list; the wheel and the catalogue as explorers |

## 5. What the redesign deliberately does not do

- No new framework, bundler or runtime dependency. The app stays "static files + ES modules" (a project constraint and a reason it is testable offline). Shared UI is plain CSS + small ES modules.
- No change to data formats, endpoints, scoring, PID, profile generation or machine writes (see `07` §1).
- No new network requests (fonts, icons, maps, analytics). The existing rule that nothing leaves the home network except explicit AI buttons stays.
- No light-only or dark-only look: both themes ship together at every phase and each is checked.

## 6. Success criteria (how we will know)

- A new page or card can be built from shared parts with **no new colour, radius, font size or breakpoint** (checked by extending `test_no_hardcoded_colours.py` and a new lint for off-scale sizes).
- Inline `<style>` per page shrinks from ~1,900 lines in total to what is truly page-specific (target: < 600).
- The twelve screenshots (`tests/capture_overview.py`) are retaken at each phase and compared side by side with the audit's findings; each finding in `01` ends as *fixed*, *accepted* or *deferred* in the roadmap.
- iPhone 16 Pro Max and iPad 10th gen, portrait and landscape: no horizontal overflow, 44 px targets, no clipped text (`capture_pages.py`).
- WCAG 2.2 AA for text and non-text contrast on both themes, visible focus on every control, no information by colour alone (see `03` → Accessibility).
