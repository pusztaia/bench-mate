// @ts-check
export const numberOr = (value, fallback = 0) => {
  if (value === null || value === undefined || value === '') return fallback;   // Number(null) and Number('') are 0: a missing field is not a zero
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
};

export function normalizeShot(raw) {
  if (!raw || typeof raw !== 'object') throw new Error('Invalid shot JSON.');
  const shot = raw.shot || {};
  const samples = Array.isArray(raw.samples) ? raw.samples.map((sample, index) => ({
    ...sample,
    sample_index: numberOr(sample.sample_index, index),
    time_s: numberOr(sample.time_s, numberOr(sample.time_ms) / 1000),
    target_temperature_c: numberOr(sample.target_temperature_c, NaN),
    temperature_c: numberOr(sample.temperature_c, NaN),
    target_pressure_bar: numberOr(sample.target_pressure_bar, NaN),
    pressure_bar: numberOr(sample.pressure_bar, NaN),
    pump_flow_ml_s: numberOr(sample.pump_flow_ml_s, NaN),
    target_flow_ml_s: numberOr(sample.target_flow_ml_s, NaN),
    puck_flow_ml_s: numberOr(sample.puck_flow_ml_s, NaN),
    scale_flow_ml_s: numberOr(sample.scale_flow_ml_s, NaN),
    scale_weight_g: numberOr(sample.scale_weight_g, NaN),
    estimated_weight_g: numberOr(sample.estimated_weight_g, NaN),
    puck_resistance: numberOr(sample.puck_resistance, NaN),
    phase_number: sample.phase_number ?? null,
    phase_name: sample.phase_name || 'Unknown',
    system_info: sample.system_info || {},
  })) : [];

  if (!samples.length) throw new Error('The shot JSON has no samples array.');

  const notes = raw.notes && typeof raw.notes === 'object' ? raw.notes : {};
  const finalWeight = numberOr(shot.final_weight_g,
    numberOr(notes.doseOut, samples.at(-1)?.scale_weight_g));

  return {
    raw,
    format: raw.format || {},
    shot: {
      ...shot,
      id: shot.id ?? raw.index_entry?.id ?? '?',
      profile_name: shot.profile_name || raw.index_entry?.profile_name || 'Unknown profile',
      duration_s: numberOr(shot.duration_s, samples.at(-1)?.time_s || 0),
      final_weight_g: finalWeight,
    },
    notes,
    phase_transitions: Array.isArray(raw.phase_transitions) ? raw.phase_transitions : [],
    samples,
  };
}

export function groupSamplesByPhase(shot) {
  const map = new Map();
  for (const s of shot.samples) {
    const key = s.phase_name || `Phase ${s.phase_number ?? '?'}`;
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(s);
  }
  return map;
}

export function identifyBrewSamples(shot, profile = null) {
  const brewNames = new Set(
    (profile?.phases || []).filter(p => p.phase === 'brew').map(p => p.name)
  );
  if (brewNames.size) {
    const matched = shot.samples.filter(s => brewNames.has(s.phase_name));
    if (matched.length) return matched;
  }

  const heuristic = shot.samples.filter(s => {
    const name = String(s.phase_name || '').toLowerCase();
    const pre = /wet|satur|bloom|preinf|soak/.test(name);
    return !pre && Number.isFinite(s.target_flow_ml_s) && s.target_flow_ml_s > 0;
  });
  return heuristic.length ? heuristic : shot.samples;
}

export function identifyMainExtractionSamples(shot, profile = null) {
  const phases = profile?.phases || [];
  // The phase that ends the shot by volume is the extraction; a ramp with only a pressure/pumped exit is not (its flow
  // and puck resistance change by design, which read as channeling).
  const targetPhase = phases.find(p => p.phase === 'brew' && Array.isArray(p.targets) && p.targets.some(t => t?.type === 'volumetric'))
    || phases.find(p => p.phase === 'brew' && Array.isArray(p.targets) && p.targets.length)
    || phases.find(p => p.phase === 'brew' && /extract|brew|hold|main/i.test(p.name || ''));
  if (targetPhase) {
    const samples = shot.samples.filter(s => s.phase_name === targetPhase.name);
    if (samples.length) return samples;
  }

  const named = shot.samples.filter(s => /extract|brew|hold|main/i.test(String(s.phase_name || '')));
  if (named.length) return named;
  const brew = identifyBrewSamples(shot, profile);
  const start = Math.floor(brew.length * 0.25);
  const end = Math.max(start + 1, Math.floor(brew.length * 0.82));
  return brew.slice(start, end);
}

export function findPumpStop(shot) {
  const samples = shot.samples;
  if (samples.length < 2) return null;

  // Strong signals first: brew-by-weight turned off or extended recording began.
  // This avoids mistaking intentional zero-flow bloom phases for the final pump stop.
  for (let i = 1; i < samples.length; i++) {
    const prev = samples[i - 1];
    const cur = samples[i];
    const prevVol = prev.system_info?.currently_volumetric;
    const curVol = cur.system_info?.currently_volumetric;
    const extendedStarted = !prev.system_info?.extended_recording && cur.system_info?.extended_recording;
    const volumetricStopped = prevVol === true && curVol === false;
    if (extendedStarted || volumetricStopped) {
      return {
        index: i - 1,
        time_s: prev.time_s,
        weight_g: numberOr(prev.scale_weight_g, NaN),
        reason: volumetricStopped ? 'volumetric-stop' : 'extended-recording',
      };
    }
  }

  // Fallback for logs without those flags: only accept a late target-flow drop.
  const finalWeight = numberOr(shot.shot.final_weight_g, numberOr(samples.at(-1)?.scale_weight_g, NaN));
  for (let i = samples.length - 1; i >= 1; i--) {
    const prev = samples[i - 1];
    const cur = samples[i];
    const targetDropped = numberOr(prev.target_flow_ml_s, 0) > 0.1 && numberOr(cur.target_flow_ml_s, 0) <= 0.1;
    const weight = numberOr(prev.scale_weight_g, NaN);
    const lateEnough = Number.isFinite(finalWeight) && Number.isFinite(weight) ? weight >= finalWeight * 0.65 : i >= samples.length * 0.7;
    if (targetDropped && lateEnough) {
      return {index: i - 1, time_s: prev.time_s, weight_g: weight, reason: 'late-target-flow-zero'};
    }
  }
  return null;
}
