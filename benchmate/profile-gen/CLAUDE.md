# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A GaggiMate espresso profile generator: given bean/roast characteristics and a desired flavour, it computes machine extraction phases (pressure/flow/temperature curves over time) and exports them as GaggiMate-compatible JSON profiles. This directory lives inside `benchmate/`, BenchMate's app folder (it came along from Tools for GaggiMate 1.2 / 1.3, which had folded it in from the formerly standalone `gaggimate-profile-gen` repository, folded into `gaggimate-diagnostics-v1.3.7` first; that repository, with the Preact `gaggimate-generator.jsx` front end for the machine's own web interface, was archived on 2026-11-29: `_Gaggimate/archive/gaggimate-profile-gen-archive-2026-11-29.zip`) and shares the app's single canonical `../web/profile-engine.js` rather than carrying its own copy. There is one front end here over that engine (the app's own is `web/generator.html`):

- `index.html` — standalone, buildless browser tool. Loads `../web/profile-engine.js` via a plain `<script>` tag and reads the exported global `globalThis.GaggiMateProfileEngine`. Open `index.html` directly in a browser to run/verify changes.

`npm test` (Vitest, see `tests/profile-engine.test.js`) and `npm run lint` (ESLint) are available — run `npm install` once first. Also verify UI changes by opening `index.html` in a browser and exercising it (drag radar points, change roast/process/archetype, check the generated JSON/curve/phases update correctly).

## Architecture

### `profile-engine.js` — single source of truth

Pure, dependency-free model code (no DOM/Preact/React/network/storage), living at `../web/profile-engine.js`. Exposed as `GaggiMateProfileEngine` via UMD-style wrapper (`globalThis` in browser, `module.exports` in Node/CJS). `index.html` here and the app's `web/generator.html` load *this exact file* — never duplicate model logic into a front end, and never add a second copy under this directory.

`../web/generator.html` (the app's own third front end) loads the same `../web/profile-engine.js` — there is exactly one copy of the engine in the whole `tools-for-gaggimate-v1.2` tree, so a model/heuristic change here is automatically picked up by all three front ends. Key exports and how they compose:

1. **Bean flavour model** — `beanFlavourDefaults(rl, ra, baseProcess, fermentation)` computes a 10-axis flavour baseline (`AXES`) by layering `PROCESS_FLAVOUR_DEFAULTS` + `FERMENTATION_FLAVOUR_BIASES` + `ROAST_FLAVOUR_BIASES` + `AGE_FLAVOUR_BIASES`. This baseline is called "Bean Flavour" in the UI.

2. **Recommendation heuristics** — `recommendedRatio`/`ratioRecommendationReason` (roast-driven brew ratio) and `rankedArchetypes`/`recommendedArchetype` (scores all 8 `ARCHETYPES` via `archetypeScores`, combining `ROAST_ARCHETYPE_SCORES` + `PROCESS_ARCHETYPE_SCORES` + `FERMENTATION_ARCHETYPE_SCORES`). These re-run automatically whenever roast/age/process/fermentation change, in both front ends.

3. **`buildProfile(state)`** — the core generator. Given roast/age/process/fermentation, `ratioTarget`, `arch`, `beanBp` (bean flavour), `cupBp` (intended cup), dose, and bluetooth-scale flag, it:
   - Derives base temperature `T0` from roast, then nudges it based on gaps between intended cup and bean flavour (`gap(axis) = (cupBp[axis] - beanBp[axis]) / 10`).
   - Blends `predictedBp` as a fixed weighted average: bean 50% + archetype tendency 30% + intended cup 20% (weights intentionally sum to 1.0 so a neutral 5/5/5 input predicts 5, not drift).
   - Computes `peakP` (peak pressure) and `mainF` (main flow) from roast + the same axis gaps.
   - Dispatches to one of 9 **archetype builders** (`Traditional Italian`, `Modern Sweet`, `Lever Style`, `Nordic Clarity`, `Turbo Shot`, `Syrupy Body`, `Cafe Allrounder`, `Adaptive Dynamic`, `Bloom & Decline`) — each is a distinct, hand-designed phase sequence (fill/soak/ramp/hold/taper etc.) with durations and pump values derived from `peakP`/`mainF`/flavour gaps. When adding a new archetype, follow this same pattern: build `jsonPhases` (final GaggiMate JSON) — the curve for preview rendering is derived from it afterward by `buildCurveFromJsonPhases`, see below; don't hand-build a separate preview-phases array.
   - Calls `applyHolisticTransitions(jsonPhases, predictedBp)` *after* all phases are built, so the transition classifier sees full before/after context — never set final transition types inline while building phases.
   - Applies bluetooth-scale coast compensation: only the *last* volumetric target is shifted by `scaleCoastCompensation` (1.5 g); without a scale, all volumetric targets are stripped and duration is the fallback stop condition.
   - Returns `{ baseTemp, total, curve, peakP, mainF, yv, scaleStopYield, archTend, predictedBp, json }`.

4. **Holistic transition engine** (`classifyPhaseRole`, `deriveTransitionForPhase`, `applyHolisticTransitions`) — classifies every phase into a role (`FILL`/`COMPRESS`/`SOAK`/`PEAK`/`DECLINE`/`TAIL`) from its pump target/pressure trajectory relative to neighbours, then picks a transition shape/duration/adaptive flag from a **rule table keyed on (prevRole → currRole)** pairs, further shaped by flavour axes (clarity, sweetness, body, acidity, floral, roastiness). This runs as a final pass over a complete phases array — any code that mutates phases after construction (e.g. `applyParams` in the JSX) must re-run `applyHolisticTransitions` afterward if transitions should stay consistent.

5. **`buildCurveFromJsonPhases(jsonPhases)`** — converts final JSON phases into a sampled `{t, p, fl}` point array for chart rendering, honoring each phase's `transition.type`/`duration` with easing functions (linear/ease-in/ease-out/ease-in-out/instant). This is the single source for the standalone SVG curve here and the curves of the app (`web/generator.html`, the Dashboard's profile card).

When changing sensory/extraction heuristics, prefer editing the bias tables and gap-weighted formulas over adding new branching logic — the model is deliberately table-driven so both UIs stay in sync automatically.

### `index.html`

Self-contained: inline `<style>`, inline `<script>` at the bottom driving a single mutable `state` object (roast/age/process/fermentation/ratio/archetype/dose/bean+cup flavour/profile metadata). `renderAll()` is the one function that recomputes `currentProfile = buildProfile(state)` and re-renders every dependent view (metrics, radar SVG, flavour table, curve SVG, phase table, raw JSON, archetype comparison cards, ratio/process notes). Any state mutation should be followed by `renderAll()`, not a piecemeal re-render. The radar chart is hand-drawn SVG with pointer-based drag handling (`drag` global + `updateDrag`), not a charting library.

## Working on the engine

The standalone `index.html` here and the app's `generator.html` consume the same `../web/profile-engine.js`: change coffee-domain logic in the engine, never in a page, and run `npm test` (and the app's `python tests/run_all.py`) afterwards.
