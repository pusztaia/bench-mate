// @ts-check
// A proposed profile (Explain this shot): the AI's numeric changes (shot_explain.parse_profile_changes) applied to a COPY of
// the shot's profile. Numbers only: nothing is added, removed or reordered, the pump target is never switched and a stop
// target the phase does not have is never created. Pure (no DOM); the generator opens the result in its editor: as a copy (the
// default), or, with keepIdentity, as an update of the profile itself (it keeps its id and its name).

export const CHANGE_FIELDS = {
  pressure_bar: { label: 'pressure', unit: 'bar', min: 0, max: 12 },
  flow_ml_s: { label: 'flow', unit: 'ml/s', min: 0, max: 10 },
  duration_s: { label: 'duration', unit: 's', min: 1, max: 120 },
  temperature_c: { label: 'temperature', unit: '°C', min: 80, max: 100 },
  stop_weight_g: { label: 'stop at weight', unit: 'g', min: 1, max: 200 },
  stop_volume_ml: { label: 'stop at volume', unit: 'ml', min: 1, max: 200 },
};
const STOP_TYPE = { stop_weight_g: 'volumetric', stop_volume_ml: 'pumped' };
const finite = v => typeof v === 'number' && Number.isFinite(v);

// where a field lives in a phase: { get(), set(v) }, or { why } when this phase cannot take it
function slot(ph, field) {
  if (field === 'pressure_bar' || field === 'flow_ml_s') {
    const want = field === 'pressure_bar' ? 'pressure' : 'flow';
    if (!ph.pump || typeof ph.pump !== 'object') return { why: 'the phase has a simple pump setting, not a pressure or flow target' };
    if (ph.pump.target !== want) return { why: `the phase is not ${want}-controlled` };
    return { get: () => ph.pump[want], set: v => { ph.pump[want] = v; } };
  }
  if (field === 'duration_s') return { get: () => ph.duration, set: v => { ph.duration = v; } };
  if (field === 'temperature_c') {
    if (!finite(ph.temperature) || ph.temperature <= 0) return { why: 'the phase has no temperature of its own' };
    return { get: () => ph.temperature, set: v => { ph.temperature = v; } };
  }
  const t = (Array.isArray(ph.targets) ? ph.targets : []).find(x => x && x.type === STOP_TYPE[field]);
  if (!t) return { why: `the phase has no ${STOP_TYPE[field]} stop target` };
  return { get: () => t.value, set: v => { t.value = v; } };
}

/** The changes applied to a deep copy of `profile`: { profile, applied: [{phase, name, field, from, to, why}], skipped: [{change, reason}] }.
 *  `keepIdentity`: an update of that profile, not a copy: its id and its name stay (selected / favorite are the machine's to say). */
export function applyProposal(profile, changes, { keepIdentity = false } = {}) {
  const copy = JSON.parse(JSON.stringify(profile || {}));
  if (!keepIdentity) copy.label = `${copy.label || 'Profile'} (AI proposal)`;
  for (const k of keepIdentity ? ['selected', 'favorite'] : ['id', 'selected', 'favorite']) delete copy[k];
  const applied = [], skipped = [];
  for (const c of Array.isArray(changes) ? changes : []) {
    const skip = reason => skipped.push({ change: c, reason });
    const spec = c && CHANGE_FIELDS[c.field], ph = Array.isArray(copy.phases) && Number.isInteger(c?.phase) ? copy.phases[c.phase - 1] : null;
    if (!spec) { skip('not a field that can be changed'); continue; }
    if (!ph || c.phase < 1) { skip('the profile has no such phase'); continue; }
    if (!finite(c.to)) { skip('the new value is not a number'); continue; }
    const s = slot(ph, c.field);
    if (s.why) { skip(s.why); continue; }
    const from = s.get(), to = Math.min(Math.max(c.to, spec.min), spec.max);
    if (!finite(from)) { skip('the phase has no current value to change'); continue; }
    if (to === from) { skip('already that value'); continue; }
    s.set(to);
    applied.push({ phase: c.phase, name: String(ph.name || ''), field: c.field, from, to, why: String(c.why || '') });
  }
  return { profile: copy, applied, skipped };
}

const num = v => String(+Number(v).toFixed(2));
/** "Phase 2 (Infusion) · pressure 6 → 7 bar" */
export function describeChange(a) {
  const f = CHANGE_FIELDS[a.field] || { label: a.field, unit: '' };
  return `Phase ${a.phase}${a.name ? ` (${a.name})` : ''} · ${f.label} ${num(a.from)} → ${num(a.to)} ${f.unit}`.trim();
}
