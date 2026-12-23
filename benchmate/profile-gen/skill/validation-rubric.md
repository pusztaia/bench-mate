# Validation rubric

## Table of contents
- Required software checks
- Barista plausibility checks
- Representative profile set
- Taste calibration acceptance
- Regression rules

## Required software checks

For every shared-engine change:

1. Parse/lint the edited files.
2. Run the full matrix audit script.
3. Verify no NaN/Infinity values.
4. Verify pressure, flow, temperature, durations, and transitions stay within supported bounds.
5. Verify transition duration never exceeds phase duration.
6. Verify Bluetooth-off profiles have no measured-weight stop assumption unless explicitly intended.
7. Verify Bluetooth-on final target equals the compensated stop target and intermediate targets remain ordered.
8. Verify no non-schema `water_pumped` target appears — the current GaggiMate profile schema only recognizes `pumped` as the cumulative-water-pumped target type (confirmed against `profile.h`'s target parser and the first-party web UI); `water_pumped` is never matched and is silently dropped.
9. Verify the JSON-derived graph ends at the sum of JSON phase durations.
10. Verify the standalone page and the app's generator consume the same shared engine behavior.

## Barista plausibility checks

Reject or review a change when it creates any of these patterns without explicit justification:

- darker roast hotter than lighter roast solely because of processing bias
- Turbo archetype behaving like a classic high-pressure 9-bar shot
- clarity archetype with very high peak pressure and low flow
- long-ratio dark-roast recommendation as the normal default
- short-ratio ultra-light recommendation as the normal default
- fresh-bean model making large global flavour or ratio shifts instead of saturation/repeatability adjustments
- a single intended-flavour slider causing extreme changes in temperature, pressure, flow, and time simultaneously
- a fixed scale coast presented as universal
- flavour prediction used as proof of real flavour rather than a model estimate

## Representative profile set

Always inspect at least these profiles after a significant model change:

1. Ultra Light + Washed + Rested + Nordic Clarity
2. Light + Natural + Rested + Modern Sweet
3. Medium-Light + Anaerobic + Rested + Adaptive Dynamic
4. Medium + Honey + Rested + Cafe Allrounder
5. Medium-Dark + Natural + Rested + Syrupy Body
6. Dark + Washed + Rested + Traditional Italian
7. Light + Washed + Fresh + Lever Style
8. Medium-Light + Carbonic maceration + Rested + Turbo Shot

For each, inspect ratio, temperature, preinfusion duration, peak pressure, main flow, total duration, transition shape, and final yield behavior.

## Taste calibration acceptance

Do not globalize a coefficient change from one shot.

Prefer:
- 2–3 repeatable shots for a machine-specific calibration
- multiple coffees before changing a roast/process family rule
- at least two roast levels before changing a global archetype rule

Record:
- dose
- grind/grinder RPM if relevant
- desired and actual yield
- pump-stop weight
- final weight after coast
- total time
- profile/archetype
- temperature
- visible flow/channeling behavior
- concise sensory outcome

## Regression rules

A model change passes when:
- all required software checks pass
- representative profiles remain hydraulically coherent
- the changed profiles move in the intended sensory/hydraulic direction
- unrelated roast/process/archetype combinations do not move materially without a rationale
- empirical improvement is repeatable when the change was motivated by shot data
