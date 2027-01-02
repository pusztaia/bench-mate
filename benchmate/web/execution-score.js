// @ts-check
// The execution score: how well the machine and the puck did what the profile asked. A Machine part (max −70: G1
// tracking, G2 temperature stability, G5 temperature offset, G3 final weight, G4 scale) and a Puck part (max −30: P1
// channeling, P2 evenness). Every component is a deduction `max × ramp(measure, low, high)`; one without data deducts 0
// and says why, and the total is taken over the components that could be measured: 100 × (1 − deducted / their maximum),
// so a shot with fewer measurable parts is not scored higher for it (1.5.32). diagnostic-engine.js calls scoreExecution; the Viewer and the Analysis strip show the
// breakdown. The numbers are starting tolerances, set on real shots (docs/superpowers/specs/2026-10-24-execution-score-design.md).
import { identifyBrewSamples, identifyMainExtractionSamples, findPumpStop, numberOr } from './shot-parser.js';

const deepFreeze = o => { Object.values(o).forEach(v => { if (v && typeof v === 'object') deepFreeze(v); }); return Object.freeze(o); };

export const EXECUTION_CALIBRATION = deepFreeze({
  machineMax: 70,
  puckMax: 30,
  g1: { max: 25, reachedBar: 1.0, reachedMlS: 0.3, setpointMin: 0.05, skipS: 1.5, stepBar: 0.5, stepMlS: 0.3, minSamples: 5, fullMiss: 0.2, low: 0.02, high: 0.3 },
  g2: { max: 14, bandC: 1.0, skipS: 2, minSamples: 5, low: 0.05, high: 0.5 },   // stability: the share of samples more than bandC from the shot's own median offset
  g5: { max: 6, lowC: 1.0, highC: 3.0 },                                         // offset: the median of (temperature − target) over the brew
  g3: { max: 15, lowG: 0.5, highG: 3.0 },
  g4: { max: 10, connectedHigh: 0.98, connectedLow: 0.90 },
  p1: { max: 18, minSamples: 8, minFlow: 0.15, settled: 0.8, share: 1 / 3, heldMlS: 0.3, flowLow: 1.10, flowHigh: 1.50, resistLow: 0.90, resistHigh: 0.60, ratioCap: 3 },
  p2: { max: 12, minSamples: 10, minFlow: 0.15, windowS: 2, settled: 0.8, low: 0.04, high: 0.12 },
});

const finite = a => a.filter(Number.isFinite);
const mean = a => { const x = finite(a); return x.length ? x.reduce((s, v) => s + v, 0) / x.length : NaN; };
const median = a => { const x = finite(a).sort((p, q) => p - q); if (!x.length) return NaN; const i = x.length >> 1; return x.length % 2 ? x[i] : (x[i - 1] + x[i]) / 2; };
const round1 = v => Math.round(v * 10) / 10;

// 0 up to `low`, 1 from `high`, linear between; `high < low` reverses it; a non-number is 0.
export const ramp = (value, low, high) => Number.isFinite(value) ? Math.max(0, Math.min(1, (value - low) / (high - low))) : 0;

// A shot on a utility profile (backflush, the pump-flow calibration) is not an espresso: not scored.
export const isUtilityProfile = label => /^\s*\[(utility|calibration)\]/i.test(String(label ?? ''));

// A utility run: the label says so, the firmware marks the profile `utility: true`, or it is the built-in backflush (id `flush`).
export const isUtilityRun = (profile, profileName) => profile?.utility === true || profile?.id === 'flush' || isUtilityProfile(profile?.label) || isUtilityProfile(profileName);

const done = (id, group, label, max, fraction, metric) => ({ id, group, label, max, deducted: max * fraction, evaluable: true, reason: null, metric });
const skipped = (id, group, label, max, reason) => ({ id, group, label, max, deducted: 0, evaluable: false, reason, metric: null });

// G3: the final weight against the profile's final volumetric target.
function finalWeightComponent(ctx, cal) {
  const label = 'Final weight vs target';
  if (ctx.finalTarget == null) return skipped('G3', 'machine', label, cal.max, 'the profile has no final weight target');
  if (!Number.isFinite(ctx.finalWeight)) return skipped('G3', 'machine', label, cal.max, 'no final weight recorded');
  const delta = ctx.finalWeight - ctx.finalTarget;
  return done('G3', 'machine', label, cal.max, ramp(Math.abs(delta), cal.lowG, cal.highG), `${delta >= 0 ? '+' : ''}${delta.toFixed(1)} g against ${ctx.finalTarget.toFixed(1)} g`);
}

// G4: brew-by-weight started when the profile needs it; the scale connected.
function scaleComponent(ctx, cal) {
  const label = 'Scale / brew by weight';
  if (ctx.requiresVolumetric && !ctx.shotStartedVolumetric) return done('G4', 'machine', label, cal.max, 1, 'brew-by-weight did not start');
  if (ctx.noScale) return skipped('G4', 'machine', label, cal.max, 'no scale was connected and nothing depends on weight');
  return done('G4', 'machine', label, cal.max, ramp(ctx.connectedFraction, cal.connectedHigh, cal.connectedLow), `scale connected in ${(ctx.connectedFraction * 100).toFixed(0)} % of the samples`);
}

// G2 and G5: the boiler temperature against its target after the first skipS of the brew, in two parts. G5 is the shot's
// steady offset (the median of temperature − target: a setting of the machine, a small deduction); G2 is how steady the
// temperature is around that offset (the share of samples more than bandC from it: what the machine did in this shot).
// A steady 1.5 °C under the target is a G5 matter only, it is not an unstable shot.
function temperatureComponents(shot, profile, cal, calOffset) {
  const labels = ['Temperature stability', 'Temperature offset'];
  const none = reason => [skipped('G2', 'machine', labels[0], cal.max, reason), skipped('G5', 'machine', labels[1], calOffset.max, reason)];
  const brew = identifyBrewSamples(shot, profile);
  if (!brew.length) return none('no brew samples');
  const t0 = brew[0].time_s;
  const judged = brew.filter(s => s.time_s - t0 >= cal.skipS && Number.isFinite(s.temperature_c) && Number.isFinite(s.target_temperature_c) && s.target_temperature_c > 0);
  if (judged.length < cal.minSamples) return none(`fewer than ${cal.minSamples} brew samples with a temperature target`);
  const diffs = judged.map(s => s.temperature_c - s.target_temperature_c);
  const offset = median(diffs);
  const out = diffs.filter(d => Math.abs(d - offset) > cal.bandC).length;
  const share = out / judged.length;
  return [
    done('G2', 'machine', labels[0], cal.max, ramp(share, cal.low, cal.high), `${(share * 100).toFixed(0)} % of ${judged.length} samples more than ${cal.bandC} °C from the shot's own level`),
    done('G5', 'machine', labels[1], calOffset.max, ramp(Math.abs(offset), calOffset.lowC, calOffset.highC), `${offset >= 0 ? '+' : '−'}${Math.abs(offset).toFixed(1)} °C from the target (median)`),
  ];
}

// G1: the pump against its targets. A sample is in band when a target is reached (pressure ≥ target − reachedBar, or
// flow ≥ target − reachedMlS) and neither is exceeded beyond the tolerance, so a flow ceiling that holds while the
// pressure stays low counts as right. A sample out of band counts by how far out it is (1.5.34): its miss beyond the
// tolerance as a share of the target (the shortfall of the channel that came closest, or the excess of the one that went
// furthest over), and `fullMiss` (20 %) or more counts as a whole sample; the deduction follows the weighted share. The
// first skipS after the start, a phase change or a target step is not judged; samples with no pump target (bloom, rest)
// and without readings are left out.
function trackingComponent(shot, cal) {
  const label = 'Pump tracking';
  const setpoint = v => (Number.isFinite(v) && v > cal.setpointMin ? v : 0);
  const samples = shot.samples;
  let lastChange = samples.length ? samples[0].time_s : 0, judged = 0, missed = 0, out = 0;
  samples.forEach((s, i) => {
    const prev = samples[i - 1];
    if (prev && (s.phase_name !== prev.phase_name
      || Math.abs(setpoint(s.target_pressure_bar) - setpoint(prev.target_pressure_bar)) >= cal.stepBar
      || Math.abs(setpoint(s.target_flow_ml_s) - setpoint(prev.target_flow_ml_s)) >= cal.stepMlS)) lastChange = s.time_s;
    const tp = setpoint(s.target_pressure_bar), tf = setpoint(s.target_flow_ml_s);
    if (tp === 0 && tf === 0) return;
    if (s.time_s - lastChange < cal.skipS) return;
    const p = s.pressure_bar, f = s.pump_flow_ml_s;
    // only a target with a reading is judged: a missing reading is not a tracking failure
    const hasP = tp > 0 && Number.isFinite(p), hasF = tf > 0 && Number.isFinite(f);
    if (!hasP && !hasF) return;
    const reached = (hasP && p >= tp - cal.reachedBar) || (hasF && f >= tf - cal.reachedMlS);
    const exceeded = (hasP && p > tp + cal.reachedBar) || (hasF && f > tf + cal.reachedMlS);
    judged++;
    if (!reached || exceeded) {
      // how far out: relative to the target, beyond the tolerance
      const shorts = [], overs = [];
      if (hasP) { shorts.push((tp - cal.reachedBar - p) / tp); overs.push((p - tp - cal.reachedBar) / tp); }
      if (hasF) { shorts.push((tf - cal.reachedMlS - f) / tf); overs.push((f - tf - cal.reachedMlS) / tf); }
      const miss = Math.max(0, reached ? 0 : Math.min(...shorts), exceeded ? Math.max(...overs) : 0);
      out++;
      missed += Math.min(1, miss / cal.fullMiss);
    }
  });
  if (judged < cal.minSamples) return skipped('G1', 'machine', label, cal.max, `fewer than ${cal.minSamples} samples with a pump target`);
  const share = missed / judged;
  return done('G1', 'machine', label, cal.max, ramp(share, cal.low, cal.high), `${out} of ${judged} samples out of band, ${(share * 100).toFixed(1)} % when weighted by how far`);
}

const KNOCK_G = 0.5, KNOCK_S = 2.5;   // a fall of the weight between two samples, and the time around it that its flow reading needs to calm down
// The times the scale or the cup was knocked: the weight falls, which coffee in the cup cannot do. shortcut: something put on the scale that stays there only
// raises the weight and is not seen, look at the size of the rise too when a real shot has one
const knocks = samples => samples.filter((s, i) => i && samples[i - 1].scale_weight_g - s.scale_weight_g >= KNOCK_G).map(s => s.time_s);

// The main extraction's samples with scale flow that can be judged: from the first one that reaches `settled` of the usual flow (the
// median of its first `share`), so the first drips still climbing from nothing are left out, up to the pump stop: the scale's flow falls
// away after it (a 1-2 s tail), which is the end of the shot, not the puck.
// The seconds around a knock on the scale are left out.
// (a stop found before the weight is two thirds of the final one is a flag flipping early, as on filter profiles: not the end)
function settledFlow(shot, profile, { minFlow, settled, share = 1 }) {
  const found = findPumpStop(shot), lastW = numberOr(shot.shot.final_weight_g, shot.samples.at(-1)?.scale_weight_g);
  const stop = found && found.weight_g >= 0.65 * lastW ? found.time_s : Infinity, knocked = knocks(shot.samples);
  const flowing = identifyMainExtractionSamples(shot, profile).filter(s => Number.isFinite(s.scale_flow_ml_s) && s.scale_flow_ml_s > minFlow && s.time_s <= stop && !knocked.some(t => Math.abs(s.time_s - t) <= KNOCK_S));
  const usual = median(flowing.slice(0, Math.ceil(flowing.length * share)).map(s => s.scale_flow_ml_s));
  return flowing.slice(Math.max(0, flowing.findIndex(s => s.scale_flow_ml_s >= settled * usual)));
}

// The late third of the settled extraction against its early third: {flowRatio, resistRatio, flowHeld (the pump held a flow target)}, or {reason} when it cannot be told.
// The start is measured on the first third: a median of the whole shot would start after a jump in its first half and hide it.
export function puckChange(shot, profile, cal = EXECUTION_CALIBRATION.p1) {
  const main = settledFlow(shot, profile, cal);
  if (main.length < cal.minSamples) return { reason: `fewer than ${cal.minSamples} main-extraction samples with scale flow` };
  const cut = Math.max(2, Math.floor(main.length / 3));
  const early = main.slice(0, cut), late = main.slice(-cut);
  const earlyR = median(early.map(s => s.puck_resistance)), lateR = median(late.map(s => s.puck_resistance));
  if (!(earlyR > 0) || !Number.isFinite(lateR)) return { reason: 'no puck resistance in the early or late part of the extraction' };
  const flowHeld = median(main.map(s => (s.target_flow_ml_s > 0 ? Math.abs(s.pump_flow_ml_s - s.target_flow_ml_s) : Infinity))) <= cal.heldMlS;
  return { flowHeld, flowRatio: mean(late.map(s => s.scale_flow_ml_s)) / mean(early.map(s => s.scale_flow_ml_s)), resistRatio: Math.min(cal.ratioCap, lateR / earlyR) };
}

// P1: channeling signs in the settled extraction: the scale flow rises and the puck resistance falls. Two continuous signals,
// averaged: one alone can take at most half. While the pump holds its flow target the water in is constant, and a cup flow that
// rises alone is the puck filling up: there the rise counts only as far as the resistance falls too.
function channelingComponent(shot, profile, cal) {
  const label = 'Channeling';
  const { flowRatio, resistRatio, flowHeld, reason } = puckChange(shot, profile, cal);
  if (reason) return skipped('P1', 'puck', label, cal.max, reason);
  const rise = ramp(flowRatio, cal.flowLow, cal.flowHigh), fall = ramp(resistRatio, cal.resistLow, cal.resistHigh);
  const fraction = ((flowHeld ? Math.min(rise, fall) : rise) + fall) / 2;
  return done('P1', 'puck', label, cal.max, fraction, `late/early flow ×${flowRatio.toFixed(2)}, resistance ×${resistRatio.toFixed(2)}`);
}

// P2: short-term evenness of the scale flow: each sample's relative deviation from the median of its ±windowS/2
// neighbours; the RMS of those. A slow intended change (the profile's own flow rise) does not count. Two pointers
// keep the window moving, so a long shot is not quadratic. (A median follows a strict high-low alternation, so only
// irregular jitter shows, as real scale noise is.) The first drips, while the flow is still climbing from nothing, are
// not judged: it starts at the first sample that reaches `settled` of the extraction's median flow.
function evennessComponent(shot, profile, cal) {
  const label = 'Flow evenness';
  const main = settledFlow(shot, profile, cal);
  if (main.length < cal.minSamples) return skipped('P2', 'puck', label, cal.max, `fewer than ${cal.minSamples} main-extraction samples with scale flow`);
  const half = cal.windowS / 2;
  let lo = 0, hi = 0, sum = 0, n = 0;
  for (let i = 0; i < main.length; i++) {
    const t = main[i].time_s;
    while (main[lo].time_s < t - half) lo++;
    while (hi < main.length && main[hi].time_s <= t + half) hi++;
    const m = median(main.slice(lo, hi).map(s => s.scale_flow_ml_s));
    if (m > 0) { sum += ((main[i].scale_flow_ml_s - m) / m) ** 2; n++; }
  }
  if (!n) return skipped('P2', 'puck', label, cal.max, 'no usable scale flow');
  const rms = Math.sqrt(sum / n);
  return done('P2', 'puck', label, cal.max, ramp(rms, cal.low, cal.high), `flow jitter ${(rms * 100).toFixed(1)} % (RMS of ${n} samples)`);
}

export function scoreExecution(shot, profile, ctx, cal = EXECUTION_CALIBRATION) {
  const components = [trackingComponent(shot, cal.g1), ...temperatureComponents(shot, profile, cal.g2, cal.g5), finalWeightComponent(ctx, cal.g3), scaleComponent(ctx, cal.g4),
    channelingComponent(shot, profile, cal.p1), evennessComponent(shot, profile, cal.p2)];
  const lost = group => components.filter(c => c.group === group).reduce((a, c) => a + c.deducted, 0);
  const machine = Math.max(0, cal.machineMax - lost('machine')), puck = Math.max(0, cal.puckMax - lost('puck'));
  // the total over what could be measured; the two parts stay in points of their full maximum
  const measured = components.filter(c => c.evaluable);
  const measuredMax = measured.reduce((a, c) => a + c.max, 0);
  const total = measuredMax > 0 ? 100 * (1 - measured.reduce((a, c) => a + c.deducted, 0) / measuredMax) : 100;
  return { total: Math.round(total), machine: round1(machine), puck: round1(puck), measured: measured.length, checks: components.length, components };
}

const trim1 = v => String(Number(v.toFixed(1)));

// "Machine 60/70 · Puck 22/30": the Analysis strip's words; when a check could not be measured, " · 5 of 7 checks".
export const scoreSummary = b => b ? `Machine ${trim1(b.machine)}/${EXECUTION_CALIBRATION.machineMax} · Puck ${trim1(b.puck)}/${EXECUTION_CALIBRATION.puckMax}${b.measured < b.checks ? ` · ${b.measured} of ${b.checks} checks` : ''}` : '';

// One row per component for the Viewer's breakdown: points lost of its max, what was measured (or why not), a level.
export const breakdownRows = b => (b?.components || []).map(c => {
  const lost = round1(c.deducted);
  return { id: c.id, group: c.group, label: c.label, lost, max: c.max, evaluable: c.evaluable, text: c.evaluable ? c.metric : `not evaluable: ${c.reason}`,
    level: !c.evaluable ? 'info' : lost === 0 ? 'good' : c.deducted >= c.max / 2 ? 'warning' : 'info' };
});
