# Barista model for espresso profile generation

## Table of contents
- Model philosophy
- Ratio
- Temperature
- Bean age
- Processing and fermentation
- Pressure and flow
- Preinfusion and bloom
- Archetype guidance
- Sensory diagnosis
- Scale stop calibration

## Model philosophy

Use these rules as priors, not guarantees. Espresso is highly dependent on grinder distribution, particle-size distribution, basket geometry, puck preparation, water chemistry, dose/headspace, machine hydraulics, and roast development.

Prefer repeatability before intensity. A profile that produces slightly lower theoretical extraction but avoids channeling can taste better and be more consistent.

Published espresso work has shown that very fine grinding can reduce extraction and reproducibility through inhomogeneous flow. Do not encode “finer is always more extracted” into dial-in logic.

## Ratio

Use roast as the main prior:
- Ultra-light/light: usually support longer ratios when seeking clarity and sufficient extraction.
- Medium-light: balanced modern espresso range.
- Medium: often near classic 1:2 territory.
- Medium-dark/dark: usually shorter ratios to control roast bitterness and maintain body.

Keep process and fermentation ratio offsets small. Natural/anaerobic coffees can taste intense at long ratios, but some still benefit from longer ratios if the roast is light and extraction is low.

Do not use bean age as a large ratio correction without empirical evidence.

## Temperature

Use roast development and solubility as the main prior:
- Lighter/less developed coffee generally needs more thermal/extraction energy.
- Darker/more developed coffee generally needs less to avoid harsh roast character.

Apply temperature in small steps, usually around 0.5–1.0 °C during dial-in. Avoid pretending that processing method alone determines an exact temperature.

When fruit/floral is muted in a light roast, first check extraction and uniformity. Lowering temperature can preserve aromatics in some cases but can also worsen underextraction.

When roasty/bitter/dry dominates, lower temperature is often more defensible, especially for darker roasts.

## Bean age

Fresh coffee contains more gas and can resist stable saturation. Useful responses may include:
- longer or gentler preinfusion
- lower initial pressure
- careful flow onset
- slightly coarser/finer grind depending on actual flow response, not age alone

Rested coffee is the most stable default for model calibration.

Older coffee often loses aroma and crema and can run differently, but avoid large global ratio or temperature corrections from age alone.

## Processing and fermentation

Use processing mainly to initialize sensory expectations:
- Washed: higher clarity/transparency prior.
- Natural: higher fruit/sweetness/body prior.
- Honey/pulped natural: intermediate prior.
- Anaerobic/carbonic: stronger aromatic/intensity prior with high lot-to-lot variability.

Do not infer exact acidity, body, or solubility solely from processing label. Roast development and green-coffee structure can dominate.

## Pressure and flow

Pressure is not a direct flavour knob independent of puck hydraulics.

Use these broad patterns:
- Classic espresso: approximately 8–9 bar peak/hold can be reasonable when puck prep and grind support it.
- Lever-style: moderate/high peak followed by a meaningful pressure decline.
- Clarity-oriented: often lower pressure and/or flow-led extraction to reduce puck damage and improve transparency.
- Turbo-style: faster flow, coarser grind, shorter contact time, and commonly lower pressure than traditional 9-bar espresso. Do not define Turbo as “high pressure”.
- Body-oriented: slower flow and more sustained pressure can increase texture, but high pressure plus overly fine grind can worsen channeling.

When targeting flow, interpret the pressure value as the machine's pressure limit/ceiling if that matches current GaggiMate semantics.

## Preinfusion and bloom

Use preinfusion to wet the puck evenly and reduce the hydraulic shock of full pressure.

Useful dimensions:
- fill rate
- saturation endpoint
- soak/bloom duration
- pressure at soak
- transition into brew

Fresh and light coffees often tolerate or benefit from longer/gentler saturation, but do not make long bloom mandatory.

A true soak/drip phase should be hydraulically distinct from a fill phase. Near-zero flow/pressure should not be classified as FILL.

## Archetype guidance

### Traditional Italian
- Shorter ratio
- High body/crema
- classic pressure hold
- dark to medium roast bias

### Modern Sweet
- Smooth saturation
- moderate peak pressure
- sweetness-first extraction
- medium-light to medium bias

### Lever Style
- Gentle fill/preinfusion
- pressure peak
- clear declining-pressure phase
- broad roast compatibility

### Nordic Clarity
- light roast bias
- lower pressure and/or flow-led extraction
- longer ratio
- prioritize uniformity and clarity over body

### Bloom & Decline
- light roast bias (first for light washed / carbonic coffees)
- flow wetting, low-pressure saturation, then a pump-off bloom (no flow, pressure falls by itself)
- main extraction about a bar under the peak, then a declining-pressure finish
- the finish has a generous time cap so the weight target ends the shot

### Turbo Shot
- coarser grind assumption
- short overall brew
- high flow
- lower pressure than classic espresso as a typical starting point
- low body / high clarity trade-off

### Syrupy Body
- slower flow
- sustained pressure
- shorter/balanced ratio
- texture and chocolate/body emphasis

### Cafe Allrounder
- conservative middle ground
- avoid extreme temperature/pressure/ratio

### Adaptive Dynamic
- use multi-stage logic only when each stage responds to a real hydraulic purpose
- avoid complexity that cannot be validated from measurements

## Sensory diagnosis

Distinguish extraction level from roast character and channeling:

- Sour + thin + fast: likely low extraction; consider finer grind, longer ratio, higher temperature, or slower/gentler flow.
- Sour + dry + uneven/spraying: likely channeling; fix puck and pressure onset before chasing extraction.
- Bitter + dry + slow: likely excessive extraction and/or channeling; consider coarser grind, lower temperature, shorter ratio, or less pressure.
- Chocolate/roast dominates when fruit is expected: check roast level first, then consider lower body bias, lower peak pressure, smoother decline, or longer ratio while maintaining adequate extraction.
- Watery but clean: ratio may be too long or flow too fast for the coffee.

## Scale stop calibration

Define:

`coast = final_beverage_mass - pump_stop_mass`

Measure coast across multiple shots. Record final flow rate near stop.

Start with a fixed median coast only when data is sparse. If coast correlates strongly with final flow, consider a bounded model such as:

`coast = clamp(base + k * final_flow, min, max)`

Do not introduce a flow-aware model without measured evidence. Keep 0.1 g target precision when the scale supports it.
