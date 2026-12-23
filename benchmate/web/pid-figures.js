// @ts-check
// The figures of one shot that the PID advice reads: the water that flowed, and how the temperature held once the pump started.
// Pure functions on a normalised shot (shot-parser.js) and on the shot list rows; nothing here touches the page or the server.
// Every number is rounded to 0.1 and is null (never NaN) when the shot cannot give it.

const fin = v => typeof v === 'number' && Number.isFinite(v);
const round1 = v => (fin(v) ? Math.round(v * 10) / 10 : null);
const PUMP_ON_ML_S = 1;     // the main phase starts when the pump first reaches this flow
const RECOVERED_C = 1;      // back "on target": within this of it

const median = values => {
  const v = values.filter(fin).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = v.length >> 1;
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
};

const EMPTY_MAIN = { mean_error: null, sd: null, max_drop: null, recover_s: null };

/**
 * { target_c, flow_avg, water_ml, water_by_phase: [{ name, ml }], since_prev_s: null, main: { mean_error, sd, max_drop, recover_s } }
 * main = the samples from the moment the pump first reaches 1 ml/s to the end: the signed mean error (temperature - target), its spread,
 * the largest fall under the target (>= 0) and the seconds from that low point until the temperature is within 1 °C of the target again
 * (null if it never is). The water is the pump flow times the time between samples.
 */
export function shotFigures(shot) {
  const samples = Array.isArray(shot?.samples) ? shot.samples : [];
  const out = { target_c: round1(median(samples.map(s => s.target_temperature_c))), flow_avg: null, water_ml: null, water_by_phase: [], since_prev_s: null, main: { ...EMPTY_MAIN } };
  if (samples.length < 2) return out;

  let water = 0, flowSum = 0, flowTime = 0;
  const byPhase = new Map();
  for (let i = 1; i < samples.length; i++) {
    const dt = samples[i].time_s - samples[i - 1].time_s, flow = samples[i - 1].pump_flow_ml_s;
    if (!fin(dt) || dt <= 0 || !fin(flow) || flow < 0) continue;
    water += flow * dt;
    if (flow > 0) { flowSum += flow * dt; flowTime += dt; }
    const name = samples[i - 1].phase_name || 'Unknown';
    byPhase.set(name, (byPhase.get(name) ?? 0) + flow * dt);
  }
  out.water_ml = round1(water);
  out.flow_avg = flowTime > 0 ? round1(flowSum / flowTime) : null;
  out.water_by_phase = [...byPhase].map(([name, ml]) => ({ name, ml: round1(ml) }));

  const start = samples.findIndex(s => fin(s.pump_flow_ml_s) && s.pump_flow_ml_s >= PUMP_ON_ML_S);
  if (start < 0) return out;
  const main = samples.slice(start).filter(s => fin(s.temperature_c) && fin(s.target_temperature_c) && fin(s.time_s));
  if (!main.length) return out;
  const errors = main.map(s => s.temperature_c - s.target_temperature_c);
  const mean = errors.reduce((a, b) => a + b, 0) / errors.length;
  const sd = Math.sqrt(errors.reduce((a, b) => a + (b - mean) ** 2, 0) / errors.length);
  let low = 0;
  errors.forEach((e, i) => { if (e < errors[low]) low = i; });
  const drop = Math.max(0, -errors[low]);
  let recover = null;
  if (drop <= RECOVERED_C) recover = 0;
  else for (let i = low + 1; i < main.length; i++) if (Math.abs(errors[i]) <= RECOVERED_C) { recover = main[i].time_s - main[low].time_s; break; }
  out.main = { mean_error: round1(mean), sd: round1(sd), max_drop: round1(drop), recover_s: round1(recover) };
  return out;
}

/** Map(file -> seconds since the previous shot's end) for the rows of /api/shots or /api/pid/shots; null for the first shot and for a bad time. */
export function sinceShots(rows) {
  const timed = (Array.isArray(rows) ? rows : []).map(r => ({ file: r.file, start: Date.parse(r.timestamp_iso_utc), dur: Number(r.duration_s) || 0 }));
  const result = new Map(timed.map(r => [r.file, null]));
  const ok = timed.filter(r => Number.isFinite(r.start)).sort((a, b) => a.start - b.start);
  for (let i = 1; i < ok.length; i++) result.set(ok[i].file, Math.max(0, Math.round((ok[i].start - (ok[i - 1].start + ok[i - 1].dur * 1000)) / 1000)));
  return result;
}
