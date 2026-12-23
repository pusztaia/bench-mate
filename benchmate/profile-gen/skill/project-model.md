# Project model and GaggiMate semantics

## Table of contents
- Architecture
- Current engine contract
- GaggiMate phase semantics
- High-value audit checkpoints
- Project-specific calibration priorities

## Architecture

Treat `profile-engine.js` as the single source of truth for coffee-domain logic. The standalone `index.html` and the app's `generator.html` should consume the same engine rather than maintaining independent formulas.

The current engine exposes roast, bean age, base process, fermentation, flavour defaults, ratio recommendation, archetype ranking, profile generation, transition classification, and JSON-derived curve generation.

## Current engine contract

Primary inputs:
- roast level 0..5
- bean age 0..2
- base process: Washed / Natural / Honey
- fermentation: None / Anaerobic / Carbonic maceration
- dose
- selected ratio
- selected archetype
- bean flavour vector
- intended cup vector
- Bluetooth scale availability

Primary outputs:
- base temperature
- desired beverage yield
- optional compensated scale stop yield
- peak pressure and main flow
- predicted flavour vector
- GaggiMate `pro` phases
- JSON-derived chart curve

## GaggiMate phase semantics

Use current GaggiMate documentation as the authority when schema details conflict with project assumptions.

Important semantics:
- A phase has a maximum duration.
- Stop conditions can end the phase before maximum duration.
- Multiple stop conditions are alternative/OR exits.
- `volumetric` corresponds to beverage-weight-style target behavior in the current project/GaggiMate profile format.
- `pumped` (JSON target type `"pumped"`, **not** `"water_pumped"` — that string is never matched by the firmware parser) is phase water volume pumped, not beverage mass.
- Pressure or flow target modes can use the other quantity as a limit; do not interpret the unused numeric field as a second simultaneous target without checking GaggiMate behavior.
- Transition `adaptive` affects where the ramp begins; verify current firmware semantics before rewriting it.

Reference authority: current GaggiMate profile docs in the upstream `gaggimate-docs` repository and current profile schema in the GaggiMate repository.

## High-value audit checkpoints

1. **Temperature sign audit**
   - Compare each comment with the arithmetic sign.
   - Check that positive Floral/Fruitiness/Acidity target gaps move temperature in the intended direction.
   - Avoid stacking process + flavour corrections that double-count the same sensory assumption.

2. **Ratio prior audit**
   - Roast should dominate.
   - Keep process/fermentation/age corrections small.
   - Validate light-roast ratios against actual basket/dose capability rather than only sensory theory.

3. **Archetype identity audit**
   - Ensure Turbo is actually fast/high-flow and generally lower-pressure than classic 9-bar espresso.
   - Ensure Lever has a credible peak then decline.
   - Ensure Nordic/clarity profiles do not accidentally become high-pressure body profiles through global `peakP` shifts.
   - Ensure Traditional Italian remains compatible with darker roasts and shorter ratios.

4. **Double-counting audit**
   - Processing/fermentation already influence `beanBp`.
   - Intended cup influences `gap()`.
   - Do not add the same effect again in temperature, pressure, flow, duration, archetype ranking, and predicted flavour unless intentionally weighted and documented.

5. **Scale audit**
   - A fixed 1.5 g coast is a project calibration, not a universal constant.
   - Prefer observed coast = final beverage mass minus pump-stop mass from repeatable shots.
   - Consider a flow-aware coast model only after enough measurements exist.

6. **Stop-condition audit**
   - Inspect every target in every phase.
   - Verify that a pressure/flow target cannot accidentally end a phase before useful saturation.
   - Treat `pumped: 100` as a safety ceiling only if that is intentional.

7. **Import-profile audit**
   - Preserve imported hydraulic shape unless overwrite flags explicitly change it.
   - Scale intermediate weight targets proportionally only when that relationship is meaningful.
   - Do not let flavour scores multiply beverage yield or phase duration.

## Project-specific calibration priorities

Prefer calibrating these from real GaggiMate data before refining flavour-vector coefficients:

1. Bluetooth scale coast behavior.
2. Saturation/preinfusion repeatability by roast and freshness.
3. Peak pressure and flow limits that avoid channeling with the target basket/dose.
4. Ratio and temperature by roast family.
5. Archetype ranking.
6. Predicted flavour visualization.

Treat the predicted flavour radar as lower-confidence than measured shot behavior.
