// @ts-check
const SUPPORTED_TARGETS = new Set(['volumetric', 'ratio', 'pumped', 'pressure', 'flow']);
// Weight-based stops: GaggiMate 1.9.0 treats a ratio target (yield / profile dose) like a volumetric one.
const WEIGHT_TARGETS = new Set(['volumetric', 'ratio']);
const profileDose = profile => { const d = Number(profile?.dose); return d > 0 ? d : null; };
const SUPPORTED_PUMP_TARGETS = new Set(['pressure', 'flow']);
// The firmware reads only these two; any other spelling (gt, GTE, ...) becomes lte, which turns the stop condition around.
const SUPPORTED_OPERATORS = new Set(['gte', 'lte']);
const PHASE_KINDS = new Set(['preinfusion', 'brew']);
const TRANSITION_TYPES = new Set(['instant', 'linear', 'ease-in', 'ease-out', 'ease-in-out']);
// Stop conditions the machine checks from the first moment of a phase: with lte the reading (still about 0 then) is already below the value.
const LIVE_TARGETS = new Set(['pressure', 'flow', 'pumped']);

export function validateProfile(profile) {
  const findings = [];
  const phases = Array.isArray(profile?.phases) ? profile.phases : [];
  const push = (severity, title, detail, phase = null) => findings.push({severity, title, detail, phase});

  if (!phases.length) {
    push('critical', 'No phases', 'The profile must contain at least one phase.');
    return {score: 0, findings, summary: {phases: 0, brewPhases: 0, volumetricTargets: 0, pumpedTargets: 0}};
  }
  if (!phases.some(p => p.phase === 'brew')) {
    push('critical', 'No brew phase', 'At least one phase should have phase="brew".');
  }

  let volumetricTargets = 0;
  let pumpedTargets = 0;
  let targetCount = 0;
  phases.forEach((phase, index) => {
    const name = phase.name || `Phase ${index + 1}`;
    const duration = Number(phase.duration);
    const transitionDuration = Number(phase.transition?.duration || 0);
    if (!(duration > 0)) push('critical', 'Invalid duration', 'Phase duration must be greater than zero.', name);
    if (transitionDuration > duration) push('critical', 'Transition exceeds phase', `Transition ${transitionDuration}s is longer than the ${duration}s phase.`, name);
    // A plain number is GaggiMate's "simple" pump (power %), which has no pressure/flow target.
    if (typeof phase.pump !== 'number' && !SUPPORTED_PUMP_TARGETS.has(phase.pump?.target)) {
      push('warning', 'Unknown pump target', `Pump target "${phase.pump?.target}" is not recognized by this V1 validator.`, name);
    }
    if (typeof phase.pump === 'number' && !(Number.isInteger(phase.pump) && phase.pump >= 0 && phase.pump <= 100)) {
      push('critical', 'Pump power out of range', 'A simple pump is a whole number 0-100 (percent).', name);
    } else if (phase.pump == null) {
      push('critical', 'No pump', 'Without a pump the machine runs the phase with no water at all.', name);
    }
    if (phase.pump && typeof phase.pump === 'object') {
      const setpoint = phase.pump.target === 'flow' ? 'flow' : 'pressure';
      // -1 is the firmware's "hold the value measured when the phase starts"; 0 is only meant for the side that is a limit.
      const pressure = Number(phase.pump.pressure);
      const flow = Number(phase.pump.flow);
      if (Number.isFinite(pressure) && pressure !== -1 && (pressure < 0 || pressure > 12)) push('warning', 'Unusual pressure', `${pressure} bar is outside 0-12 bar (-1 holds the pressure measured at the phase start).`, name);
      if (Number.isFinite(flow) && flow !== -1 && (flow < 0 || flow > 15)) push('warning', 'Unusual flow', `${flow} ml/s is outside 0-15 ml/s (-1 holds the flow measured at the phase start).`, name);
      if (Number(phase.pump[setpoint]) === 0) push('warning', 'Pump setpoint is zero', `The ${setpoint} is the pump's setpoint here and is 0, so the pump delivers nothing (0 only means "no limit" on the other side).`, name);
    }
    if (phase.valve !== 0 && phase.valve !== 1) push('warning', 'Valve not 0 or 1', 'The valve is 0 (closed) or 1 (open); a missing value is read as 0, a closed valve.', name);
    if (phase.phase && !PHASE_KINDS.has(phase.phase)) push('warning', 'Unknown phase kind', `"${phase.phase}" is read as "brew".`, name);
    if (duration > 300) push('warning', 'Phase longer than the firmware cap', `${duration}s: the machine ends every phase after 300s.`, name);
    else if (duration > 0 && duration < 0.5) push('warning', 'Very short phase', `${duration}s is below the 0.5s the machine's own editors allow.`, name);
    const phaseTemp = Number(phase.temperature);
    if (phase.temperature != null && (!Number.isFinite(phaseTemp) || phaseTemp < 0 || phaseTemp > 160)) push('warning', 'Phase temperature out of range', 'A phase temperature is 0 (the profile\'s) or up to 160 C.', name);
    if (phase.transition?.type && !TRANSITION_TYPES.has(phase.transition.type)) push('warning', 'Unknown transition type', `"${phase.transition.type}" is read as "instant".`, name);

    const targets = Array.isArray(phase.targets) ? phase.targets : [];
    if (targets.length > 1) {
      push('info', 'Multiple stop conditions', 'Stop conditions inside this phase are treated as OR: the first matching condition ends the phase.', name);
    }
    targetCount += targets.length;
    for (const t of targets) {
      if (!SUPPORTED_TARGETS.has(t.type)) push('critical', 'Unknown stop target', `Target type "${t.type}" is dropped by the machine without a message, so this stop condition never fires.`, name);
      if (t.operator && !SUPPORTED_OPERATORS.has(t.operator)) push('critical', 'Unknown target operator', `Operator "${t.operator}" is read by the machine as lte, which turns the stop condition around. Use gte or lte.`, name);
      if (t.operator === 'lte' && LIVE_TARGETS.has(t.type) && Number(t.value) > 0) {
        push('warning', 'lte stop fires at once', `The ${t.type} reading is near 0 when the phase starts, so an lte ${t.value} ends the phase immediately.`, name);
      }
      if (!(Number(t.value) >= 0)) push('warning', 'Stop value below 0', 'A stop condition value is 0 or more.', name);
      if (WEIGHT_TARGETS.has(t.type)) volumetricTargets++;
      if (t.type === 'pumped') pumpedTargets++;
      if (t.type === 'ratio' && !profileDose(profile)) {
        push('warning', 'Ratio stop without dose', 'GaggiMate ignores a ratio target unless the profile has a dose; set the profile dose or use a weight target.', name);
      }
    }
  });

  // Only a "standard" profile lets a weight stop hold off the duration cap; in a "pro" profile the duration always ends the phase.
  if (profile?.type != null && profile.type !== 'standard' && profile.type !== 'pro') {
    push('warning', 'Unknown profile type', `"${profile.type}" is neither "standard" nor "pro".`);
  }
  const dose = Number(profile?.dose);
  if (profile?.dose != null && dose !== 0 && !(dose >= 1 && dose <= 100)) push('warning', 'Dose out of range', 'The profile dose is 0 (none) or 1-100 g.');

  if (volumetricTargets && !pumpedTargets && profile?.type !== 'pro') {
    push('warning', 'Scale stop has no pumped fallback', 'A volumetric stop can fail if brew-by-weight does not activate. Consider a conservative pumped fallback for long weight-controlled phases.');
  }

  const maxDuration = phases.reduce((sum, p) => sum + (Number(p.duration) || 0), 0);
  if (maxDuration > 75) push('info', 'Long hard-cap envelope', `Maximum phase-duration sum is ${maxDuration.toFixed(0)}s. This is a safety envelope, not a target shot time.`);

  const penalty = findings.reduce((sum, f) => sum + ({critical: 35, warning: 10, info: 0}[f.severity] || 0), 0);
  return {
    score: Math.max(0, 100 - penalty),
    findings,
    summary: {
      phases: phases.length,
      brewPhases: phases.filter(p => p.phase === 'brew').length,
      targetCount,
      volumetricTargets,
      pumpedTargets,
      maxDuration,
    },
  };
}

export function getFinalVolumetricTarget(profile) {
  const values = [];
  for (const phase of profile?.phases || []) {
    for (const target of phase.targets || []) {
      if (target.type === 'volumetric' && Number.isFinite(Number(target.value))) values.push(Number(target.value));
      // ratio = yield / dose, so the weight it stops at is ratio × profile dose
      if (target.type === 'ratio' && Number(target.value) > 0 && profileDose(profile)) values.push(Number(target.value) * profileDose(profile));
    }
  }
  return values.length ? Math.max(...values) : null;
}

export function profilePhaseMap(profile) {
  return new Map((profile?.phases || []).map(p => [p.name, p]));
}
