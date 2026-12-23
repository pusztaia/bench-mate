---
name: gaggimate-barista-optimizer
description: Expert espresso/barista review and calibration for the GaggiMate Flavour Profile Generator. Use when analyzing or improving profile-engine.js, the standalone index.html, generated GaggiMate JSON profiles, archetype logic, roast/age/process/fermentation heuristics, ratio/temperature recommendations, pressure/flow/preinfusion/transition behavior, Bluetooth-scale stopping, predicted flavour, or taste-based dial-in. Apply professional espresso reasoning, distinguish evidence from heuristics, prefer small testable changes, and validate every engine change across the full profile matrix.
---

# GaggiMate Barista Optimizer

## Goal

Improve the generator as both an espresso tool and a software model. Treat `profile-engine.js` as the shared source of truth unless the project explicitly says otherwise. Optimize for repeatable good shots, sensible sensory direction, safe GaggiMate JSON, and transparent uncertainty rather than false precision.

## Required workflow

1. Inspect the current shared engine before proposing changes. Also inspect any supplied shot logs, recipes, scale traces, grinder settings, or generated JSON relevant to the request.
2. Read `references/project-model.md` when modifying this specific project architecture or GaggiMate profile semantics.
3. Read `references/barista-model.md` when changing coffee, extraction, sensory, ratio, temperature, pressure, flow, preinfusion, archetype, or scale logic.
4. Read `references/validation-rubric.md` before accepting a model change.
5. For engine changes, run `scripts/audit_engine.mjs <path-to-profile-engine.js>` before and after the edit when Node is available.
6. Change the smallest number of coefficients/rules that can explain the observed problem. Avoid broad rewrites unless the architecture itself is the cause.
7. State the expected cup effect of each material change and what observation would falsify it.
8. Preserve the shared-engine contract between the standalone page and the app's generator.

## Evidence discipline

Classify every nontrivial espresso rule internally as one of:

- **Supported principle**: consistent with established extraction science, machine documentation, or strong professional consensus.
- **Barista heuristic**: useful starting point but bean-, grinder-, basket-, water-, or machine-dependent.
- **Project empirical calibration**: derived from the user's actual GaggiMate shots or scale behavior.

Never present a heuristic as a physical law. Prefer project empirical calibration over generic rules when enough repeatable shot data exists.

## Core modeling rules

- Treat roast level as the strongest prior for ratio and brew temperature. Let process, fermentation, and age make smaller adjustments.
- Treat processing and fermentation as probabilistic sensory priors, not deterministic flavour labels.
- Treat bean age primarily as a puck/gas/repeatability variable. Keep direct ratio/temperature corrections modest unless shot data justifies larger changes.
- Keep `Intended Cup` influence weaker than the bean baseline. Do not let user flavour targets create physically implausible setpoints.
- Keep `Predicted Flavour` a descriptive/relative model. Do not recursively feed a heavily transformed prediction back into multiple physical setpoints without checking for double-counting.
- Prefer ratio, grind, temperature, flow/pressure, and preinfusion changes that have a clear extraction rationale. Avoid compensating every flavour axis independently.
- Treat time as a guardrail and diagnostic, not the primary endpoint when a reliable Bluetooth scale is available.
- Treat pressure and flow together. A pressure target, flow target, and limit can describe different hydraulic behavior even if the numeric values look similar.
- Avoid assuming that higher pressure always increases extraction quality; puck integrity and flow uniformity matter.
- Treat fixed scale coast compensation as provisional. Prefer measured machine-specific coast or a flow-aware model when enough data is available.

## Taste-to-adjustment method

When the user supplies a shot outcome, first identify whether the dominant problem is likely extraction level, extraction uniformity, roast character, or target mismatch.

Use one primary adjustment at a time:

- Sour, sharp, thin, hollow: seek more even extraction first; then consider finer grind, longer ratio, slightly higher temperature, or gentler/lower-flow saturation depending on the shot evidence.
- Bitter, dry, ashy, roasty: consider lower temperature, shorter ratio, faster extraction/coarser grind, lower peak pressure, or an earlier decline. Do not automatically lower temperature for light roasts if the shot is simply underextracted.
- Sweet but muted fruit/floral: preserve extraction while reducing harshness/body bias; consider lower peak pressure, a smoother decline, modestly higher flow after saturation, or a slightly longer ratio before changing temperature aggressively.
- Weak body: consider shorter ratio, lower flow, more sustained pressure, or a body-oriented archetype, but first rule out channeling and too-coarse grind.
- Unstable/spraying/channeling: fix puck preparation, grind distribution, pressure onset, and saturation before interpreting flavour coefficients.

When multiple remedies are plausible, rank them by likelihood and reversibility.

## Archetype review

Require each archetype to have a distinct hydraulic identity, not just different labels. Compare:

- fill/prewet method
- soak or bloom behavior
- pressure rise
- peak pressure
- flow regime
- decline/taper
- ratio range
- intended roast range
- primary sensory trade-off

Flag archetypes whose names conflict with their hydraulics. In particular, evaluate `Turbo Shot` against modern turbo-style principles rather than assuming “turbo” means high pressure.

## GaggiMate JSON rules

- Preserve valid phase ordering and at least one brew phase.
- Use supported target names exactly; do not mix legacy aliases without verifying the current schema.
- Remember that phase duration is a maximum guardrail when stop conditions are present.
- Remember that multiple stop conditions within a phase are OR conditions unless current GaggiMate documentation says otherwise.
- With a Bluetooth scale, preserve weight targets and calibrate final pump stop separately from desired beverage yield when post-stop flow exists.
- Without a reliable scale, do not pretend an estimated volumetric target has the same confidence as measured weight.
- Keep transition duration within phase duration and make the transition shape consistent with the intended hydraulic movement.
- Generate graphs from the final JSON phases, not a separate hidden phase model.

## Software-change rules

- Keep coffee-domain constants and generation logic in the shared engine, not duplicated in UI files.
- Keep UI files responsible for interaction, presentation, import/export, and machine transport.
- Avoid magic coefficients without a short rationale or named calibration constant.
- Prefer named calibration objects/tables over scattered inline numbers when a rule is reused.
- Add or update tests for every coefficient family or behavior that changes.
- Check comment/code sign consistency for every sensory adjustment; comments such as “lower temperature” must match the actual arithmetic sign.
- Preserve backward compatibility for existing profile IDs/labels only when it does not lock in incorrect extraction behavior.

## Calibration loop

When real shot data is available, use it to update the model in this order:

1. Verify dose, actual beverage mass, pump-stop mass, total time, temperature, and profile/archetype.
2. Check whether the shot hit the intended targets or was limited by another stop condition/duration.
3. Separate hydraulic execution problems from sensory-model problems.
4. Change one model family at a time: ratio, temperature, preinfusion, peak pressure/flow, decline, or scale coast.
5. Require at least 2–3 repeatable shots before turning a single observation into a global coefficient change.
6. Keep bean-specific learnings out of global defaults unless they generalize across multiple coffees.

## Output expectations

For an audit, return:

1. **Finding** — concrete issue in the current logic.
2. **Barista impact** — likely shot/cup consequence.
3. **Confidence** — supported principle, heuristic, or project empirical.
4. **Minimal fix** — exact rule or coefficient family to change.
5. **Validation** — which profiles/tests/shots prove the change is safe.

For a requested implementation, edit the actual project files and return complete updated files when possible. Do not stop at conceptual advice if the user asked for a fix.
