// @ts-check
// The Analysis page's figures (Shots -> Analysis): per-phase metrics of one shot, the column presets of the analysis table, the
// comparison of several shots and the statistics over the synced shots. Pure functions: no DOM, no network (tests/run-analysis-engine.mjs).

const finite = v => typeof v === 'number' && Number.isFinite(v);
const round = (v, d = 3) => Number.isFinite(v) ? Math.round(v * 10 ** d) / 10 ** d : null;

// The average of `get(sample)` over samples, each weighted by the time until the next sample (the last one by the step before it);
// readings that are not numbers are left out. null when no sample has a number.
function weightedAvg(samples, get) {
  let sum = 0, span = 0;
  for (let i = 0; i < samples.length; i++) {
    const v = get(samples[i]);
    if (!finite(v)) continue;
    const next = samples[i + 1] ?? null, prev = samples[i - 1] ?? null;
    let w = next ? next.time_s - samples[i].time_s : prev ? samples[i].time_s - prev.time_s : 1;
    if (!(w > 0)) w = 0;
    sum += v * w; span += w;
  }
  if (span > 0) return sum / span;
  const plain = samples.map(get).filter(finite);
  return plain.length ? plain.reduce((a, b) => a + b, 0) / plain.length : null;
}
const maxOf = (samples, get) => { const v = samples.map(get).filter(finite); return v.length ? Math.max(...v) : null; };
// the scale's weight; without a scale it is 0 on every sample, then the machine's estimate stands in
const weightOf = s => finite(s.scale_weight_g) && s.scale_weight_g > 0 ? s.scale_weight_g : (finite(s.estimated_weight_g) ? s.estimated_weight_g : (finite(s.scale_weight_g) ? s.scale_weight_g : null));
const gain = (samples, get) => { const v = samples.map(get).filter(finite); return v.length ? v[v.length - 1] - v[0] : null; };

function rowFor(name, number, start, end, samples) {
  return {
    phase_number: number, name, start_s: round(start), end_s: round(end), duration_s: round(Math.max(0, end - start)),
    pressure_avg: round(weightedAvg(samples, s => s.pressure_bar)),
    pressure_max: round(maxOf(samples, s => s.pressure_bar)),
    flow_avg: round(weightedAvg(samples, s => s.pump_flow_ml_s)),
    puck_flow_avg: round(weightedAvg(samples, s => s.puck_flow_ml_s)),
    temp_avg: round(weightedAvg(samples, s => s.temperature_c)),
    temp_dev: round(weightedAvg(samples, s => finite(s.temperature_c) && finite(s.target_temperature_c) ? Math.abs(s.temperature_c - s.target_temperature_c) : null)),
    weight_gain_g: round(gain(samples, weightOf)),
    water_ml: round(gain(samples, s => s.water_pumped_ml)),
    resistance_avg: round(weightedAvg(samples, s => s.puck_resistance)),
  };
}

/** One row per phase and one for the whole shot: { phases, total }; a shot with fewer than two samples has none: { phases: [], total: null }. */
export function phaseMetrics(shot) {
  const samples = (shot?.samples ?? []).filter(s => finite(s.time_s));
  if (samples.length < 2) return { phases: [], total: null };
  const endAll = samples[samples.length - 1].time_s;
  const marks = (shot.phase_transitions ?? []).filter(p => finite(p.time_s)).sort((a, b) => a.time_s - b.time_s);
  if (!marks.length) {
    const first = samples[0];
    const row = rowFor(first.phase_name || 'Shot', first.phase_number ?? null, first.time_s, endAll, samples);
    return { phases: [row], total: { ...row, name: 'Shot', phase_number: null } };
  }
  const phases = marks.map((mark, i) => {
    const start = mark.time_s, end = marks[i + 1]?.time_s ?? endAll;
    const inside = samples.filter(s => s.time_s >= start && (i === marks.length - 1 ? true : s.time_s < end));
    return rowFor(mark.phase_name || `Phase ${mark.phase_number ?? i + 1}`, mark.phase_number ?? null, start, end, inside);
  });
  const total = rowFor('Shot', null, marks[0].time_s, endAll, samples.filter(s => s.time_s >= marks[0].time_s));
  return { phases, total };
}

export const COLUMNS = {
  name: { label: 'Phase', unit: '', text: true },
  duration_s: { label: 'Time', unit: 's', digits: 1 },
  pressure_avg: { label: 'Pressure avg', unit: 'bar', digits: 1 },
  pressure_max: { label: 'Pressure peak', unit: 'bar', digits: 1 },
  flow_avg: { label: 'Pump flow avg', unit: 'ml/s', digits: 1 },
  puck_flow_avg: { label: 'Puck flow avg', unit: 'ml/s', digits: 1 },
  temp_avg: { label: 'Temperature avg', unit: '°C', digits: 1 },
  temp_dev: { label: 'Off target', unit: '°C', digits: 1 },
  weight_gain_g: { label: 'Weight gained', unit: 'g', digits: 1 },
  water_ml: { label: 'Water pumped', unit: 'ml', digits: 1 },
  resistance_avg: { label: 'Puck resistance', unit: '', digits: 1 },
};

export const PRESETS = {
  overview: ['name', 'duration_s', 'pressure_avg', 'flow_avg', 'temp_avg', 'weight_gain_g'],
  pressure: ['name', 'duration_s', 'pressure_avg', 'pressure_max', 'resistance_avg'],
  flow: ['name', 'duration_s', 'flow_avg', 'puck_flow_avg', 'water_ml', 'weight_gain_g'],
  temperature: ['name', 'duration_s', 'temp_avg', 'temp_dev'],
  all: Object.keys(COLUMNS),
};

/** A table cell as text: a number with the column's digits, '–' for a missing or invalid value. */
export function formatCell(key, row) {
  const col = COLUMNS[key], v = row?.[key];
  if (col?.text) return v == null || v === '' ? '–' : String(v);
  return finite(v) ? v.toFixed(col?.digits ?? 1) : '–';
}

const COMPARED = [
  ['duration_s', 'Time', 's'], ['final_weight_g', 'Final weight', 'g'], ['pressure_avg', 'Pressure avg', 'bar'], ['pressure_max', 'Pressure peak', 'bar'],
  ['flow_avg', 'Pump flow avg', 'ml/s'], ['puck_flow_avg', 'Puck flow avg', 'ml/s'], ['temp_avg', 'Temperature avg', '°C'], ['temp_dev', 'Off target', '°C'],
  ['water_ml', 'Water pumped', 'ml'], ['resistance_avg', 'Puck resistance', ''],
];

const noteNumber = v => { const n = Number.parseFloat(String(v ?? '').replace(',', '.')); return Number.isFinite(n) ? n : null; };

/** Whole-shot figures side by side: items = [{ file, shot, total, notes? }] (2 to 4, the first is the reference; notes = the shot's rating note, for the dose and the grind).
 *  The ground coffee and the grind come first when at least one shot has them; the grind may be text (shown as written), its difference only between numbers.
 *  Throws a plain message otherwise. */
export function compareShots(items) {
  if (!Array.isArray(items) || items.length < 2) throw new Error('Pick at least two shots to compare.');
  if (items.length > 4) throw new Error('Pick at most four shots to compare.');
  if (new Set(items.map(i => i.file)).size !== items.length) throw new Error('The same shot cannot be compared with itself.');
  const valueOf = (item, key) => key === 'final_weight_g' ? item.shot?.shot?.final_weight_g : item.total?.[key];
  const rows = COMPARED.map(([key, label, unit]) => {
    const values = items.map(item => { const v = valueOf(item, key); return finite(v) ? v : null; });
    const diffs = values.map((v, i) => i === 0 || v === null || values[0] === null ? null : round(v - values[0]));
    return { key, label, unit, values, diffs };
  });
  const noted = [['dose_in', 'Ground coffee', 'g', n => noteNumber(n?.doseIn), n => null], ['grind', 'Grind', '', n => noteNumber(n?.grindSetting), n => String(n?.grindSetting ?? '').trim() || null]]
    .map((/** @type {any} */ [key, label, unit, num, text]) => {
      const values = items.map(item => num(item.notes)), texts = items.map(item => text(item.notes));
      const diffs = values.map((v, i) => i === 0 || v === null || values[0] === null ? null : round(v - values[0]));
      return { key, label, unit, values, diffs, texts: key === 'grind' ? texts : null };
    }).filter(r => r.values.some(v => v !== null) || (r.texts && r.texts.some(t => t !== null)));
  return { reference: 0, rows: /** @type {any} */ ([...noted, ...rows]) };
}

function stat(values) {
  const v = values.filter(finite);
  if (!v.length) return { avg: null, sd: null, min: null, max: null, n: 0 };
  const avg = v.reduce((a, b) => a + b, 0) / v.length;
  const sd = Math.sqrt(v.reduce((a, b) => a + (b - avg) ** 2, 0) / v.length);   // the spread of these shots (population)
  return { avg: round(avg), sd: round(sd), min: Math.min(...v), max: Math.max(...v), n: v.length };
}

const FIGURES = {
  duration: r => r.duration_s,
  yield: r => finite(r.final_weight_g) && r.final_weight_g > 0 ? r.final_weight_g : null,
  ratio: r => { const dose = Number.parseFloat(String(r.notes?.doseIn ?? '').replace(',', '.')); return dose > 0 && r.final_weight_g > 0 ? r.final_weight_g / dose : null; },
  score: r => finite(r.tech_score) ? r.tech_score : null,
  rating: r => r.rating > 0 ? r.rating : null,   // 0 = not rated
};

/**
 * Statistics over /api/insights rows: { groups, trend(figure) }. groups: one per profile (by profile id, else by name), most shots first,
 * each { key, name, count, duration, yield, ratio, score, rating } with Stat = { avg, sd, min, max, n }. periodDays null = all time;
 * profileKey limits both groups and the trend to one profile; shots deleted on the machine are left out.
 */
export function aggregateStats(rows, { periodDays = null, profileKey = null, now = Date.now() } = {}) {
  const from = periodDays ? now - periodDays * 86400000 : -Infinity;
  const keyOf = r => String(r.profile_id || '') || String(r.profile_name || 'Unknown');
  const kept = (rows ?? []).filter(r => !r.deleted && (periodDays ? Date.parse(r.timestamp_iso_utc) >= from : true) && (!profileKey || keyOf(r) === profileKey))
    .map(r => ({ r, t: Date.parse(r.timestamp_iso_utc) })).sort((a, b) => (a.t || 0) - (b.t || 0));   // an unreadable date (NaN) sorts first, never scrambles the order
  const byKey = new Map();
  for (const { r } of kept) { const k = keyOf(r); (byKey.get(k) ?? byKey.set(k, []).get(k)).push(r); }
  const groups = [...byKey].map(([key, list]) => ({
    key, name: list[list.length - 1].profile_name || key, count: list.length,
    ...Object.fromEntries(Object.entries(FIGURES).map(([name, get]) => [name, stat(list.map(get))])),
  })).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
  const trend = figure => {
    const get = FIGURES[figure];
    if (!get) return [];
    return kept.map(({ r, t }) => ({ t, value: get(r) })).filter(p => finite(p.value) && Number.isFinite(p.t));
  };
  return { groups: /** @type {any} */ (groups), trend };
}
