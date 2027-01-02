// @ts-check
// The Analysis page's figures (Shots -> Analysis): per-phase metrics of one shot, the shot made small for a comparison, what differed between the picked shots (and in words)
// and the averages per profile. Pure functions: no DOM, no network (tests/run-analysis-engine.mjs).

import { weightIn, firmwareText } from './util.js';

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
const gain = (samples, get) => { const v = samples.map(get).filter(finite); return v.length ? v[v.length - 1] - v[0] : null; };

function rowFor(name, number, start, end, samples, weightOf) {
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
  const endAll = samples[samples.length - 1].time_s, weightOf = weightIn(samples);
  const marks = (shot.phase_transitions ?? []).filter(p => finite(p.time_s)).sort((a, b) => a.time_s - b.time_s);
  if (!marks.length) {
    const first = samples[0];
    const row = rowFor(first.phase_name || 'Shot', first.phase_number ?? null, first.time_s, endAll, samples, weightOf);
    return { phases: [row], total: { ...row, name: 'Shot', phase_number: null } };
  }
  const phases = marks.map((mark, i) => {
    const start = mark.time_s, end = marks[i + 1]?.time_s ?? endAll;
    const inside = samples.filter(s => s.time_s >= start && (i === marks.length - 1 ? true : s.time_s < end));
    return rowFor(mark.phase_name || `Phase ${mark.phase_number ?? i + 1}`, mark.phase_number ?? null, start, end, inside, weightOf);
  });
  const total = rowFor('Shot', null, marks[0].time_s, endAll, samples.filter(s => s.time_s >= marks[0].time_s), weightOf);
  return { phases, total };
}

const WEIGHT_FROM_G = 1;   // the first gram in the cup

/** One shot made small for the comparison: { c: { p, f, w, t } (pressure, pump flow, cup, temperature every half second from 0 s, null = no reading), total, phases (phaseMetrics), drop_s (the first gram) }.
 *  The weight never falls: lifting the cup at the end is not coffee going back. */
export function compactShot(shot) {
  const samples = (shot?.samples ?? []).filter(s => finite(s.time_s)), { phases, total } = phaseMetrics(shot);
  const steps = samples.length ? Math.floor(samples[samples.length - 1].time_s * 2) + 1 : 0;
  const curve = (get, d) => {
    let at = -1;
    return Array.from({ length: steps }, (_, i) => {
      while (samples[at + 1] && samples[at + 1].time_s <= i / 2 + 0.13) at++;
      return at < 0 ? null : round(get(samples[at]) ?? NaN, d);
    });
  };
  const weightOf = weightIn(samples);
  let most = 0;
  const w = curve(weightOf, 1).map(v => (v === null ? null : (most = Math.max(most, v))));
  return { c: { p: curve(s => s.pressure_bar, 1), f: curve(s => s.pump_flow_ml_s, 1), w, t: curve(s => s.temperature_c, 1) }, total: total ?? {}, phases, drop_s: samples.find(s => weightOf(s) >= WEIGHT_FROM_G)?.time_s ?? null };
}

const numberIn = v => { const n = Number.parseFloat(String(v ?? '').replace(',', '.')); return finite(n) ? n : null; };
const positive = v => (finite(v) && v > 0 ? v : null);

/** What Compare shows of a shot, get(row, data): row = an /api/insights row, data = compactShot() (undefined until it is read). d = digits, min = a smaller difference is "about the same". */
export const FIGURES = /** @type {any[]} */ ([
  ['time', 'Time', 's', 1, 1, r => positive(r.duration_s)],
  ['cup', 'In the cup', 'g', 1, 1, r => positive(r.final_weight_g)],
  ['ratio', 'Ratio', '', 2, 0.08, r => (positive(r.dose_g) && positive(r.final_weight_g) ? r.final_weight_g / r.dose_g : null)],
  ['dose', 'Ground coffee', 'g', 1, 0.3, r => positive(r.dose_g)],
  ['grind', 'Grind setting', '', 1, 0.5, r => numberIn(r.grind)],
  ['drop', 'First gram in the cup', 's', 1, 1, (r, d) => d?.drop_s],
  ['peak', 'Peak pressure', 'bar', 1, 0.3, (r, d) => d?.total.pressure_max],
  ['pressure', 'Average pressure', 'bar', 1, 0.3, (r, d) => d?.total.pressure_avg],
  ['flow', 'Average pump flow', 'ml/s', 1, 0.15, (r, d) => d?.total.flow_avg],
  ['temp', 'Average temperature', '°C', 1, 0.4, (r, d) => d?.total.temp_avg],
  ['off', 'Off its target', '°C', 1, 0.3, (r, d) => d?.total.temp_dev],
  ['water', 'Water pumped', 'ml', 0, 2, (r, d) => d?.total.water_ml],
  ['resistance', 'Puck resistance', '', 1, 0.4, (r, d) => d?.total.resistance_avg],
  ['score', 'Execution score', '', 0, 3, r => r.tech_score],
  ['rating', 'Your rating', '★', 0, 1, r => positive(r.rating)],
].map(([key, name, unit, d, min, get]) => ({ key, name, unit, d, min, get: (...a) => { const v = /** @type {any} */ (get)(...a); return finite(v) ? v : null; } })));

/** The p-th part (0 to 1) of the numbers among the values, between two of them in proportion; null without a number. */
export function quantile(values, p) {
  const v = values.filter(finite).sort((a, b) => a - b), at = (v.length - 1) * p, i = Math.floor(at);
  return v.length ? v[i] + (v[Math.min(i + 1, v.length - 1)] - v[i]) * (at - i) : null;
}

/** The figures of the picked shots, the most different first (a difference counts against the spread of the middle half of the group): [{ f, values, all (the group's), usual (its median), size }].
 *  One picked shot is held against the usual. picks and group are [{ row, data }]; a figure that no picked shot has is left out. */
export function differences(picks, group) {
  return FIGURES.map(f => {
    const of = s => f.get(s.row, s.data), values = picks.map(of), known = values.filter(finite), all = group.map(of), usual = quantile(all, 0.5);
    const spread = Math.max((quantile(all, 0.75) ?? 0) - (quantile(all, 0.25) ?? 0), f.min);
    const gap = picks.length > 1 ? Math.max(...known) - Math.min(...known) : Math.abs(known[0] - (usual ?? known[0]));
    return { f, values, all, usual, size: known.length ? gap / spread : -1 };
  }).filter(o => o.size >= 0).sort((a, b) => b.size - a.size);
}

const SAID = { time: ['ran', 's', 'longer', 'shorter'], cup: ['gave', 'g', 'more in the cup', 'less in the cup'], drop: ['dripped', 's', 'later', 'earlier'], peak: ['peaked', 'bar', 'higher', 'lower'],
  flow: ['had', 'ml/s', 'more pump flow', 'less pump flow'], temp: ['ran', '°C', 'warmer', 'cooler'], water: ['took', 'ml', 'more water', 'less water'] };
const ALIKE = ['time', 'cup', 'grind', 'temp', 'peak'];
export const ENOUGH = 3;   // shots of a group before anything is called usual

/** 'Different firmware: A v1.10.0, B v1.10.1.' when the picked shots were pulled with more than one version; '' when they were not, or when it is not known. */
function firmwareNote(picks) {
  const known = picks.map((p, i) => ['ABCD'[i], firmwareText(p.row.firmware)]).filter(([, v]) => v);
  return new Set(known.map(([, v]) => v)).size > 1 ? `Different firmware: ${known.map(k => k.join(' ')).join('; ')}.` : '';
}

/** The comparison in a sentence or two, { title, note }: the two biggest differences of the first shot from the second, or from the usual of the group when it stands alone. */
export function headline(picks, group) {
  if (!picks.length) return { title: 'Pick a shot', note: 'Choose one to see it against the others of its profile or coffee, or up to four side by side.' };
  const alone = picks.length === 1;
  if (alone && group.length < ENOUGH) return { title: 'Shot A', note: 'There are not enough other shots here to say what is usual.' };
  const rest = alone ? group.filter(s => s.row.file !== picks[0].row.file) : [];
  const found = FIGURES.map(f => {
    const a = f.get(picks[0].row, picks[0].data), b = alone ? quantile(rest.map(s => f.get(s.row, s.data)), 0.5) : f.get(picks[1].row, picks[1].data), all = group.map(s => f.get(s.row, s.data));
    return { f, by: finite(a) && finite(b) ? a - b : null, spread: Math.max((quantile(all, 0.75) ?? 0) - (quantile(all, 0.25) ?? 0), f.min) };
  }).filter(o => o.by !== null);
  const far = found.filter(o => SAID[o.f.key] && Math.abs(o.by) >= o.f.min).sort((x, y) => Math.abs(y.by) / y.spread - Math.abs(x.by) / x.spread).slice(0, 2);
  const words = far.map(({ f, by }) => { const [verb, unit, more, less] = SAID[f.key]; return `${verb} ${Math.abs(by).toFixed(f.d)}\u00a0${unit} ${by > 0 ? more : less}`; });
  const same = found.filter(o => ALIKE.includes(o.f.key) && Math.abs(o.by) < o.f.min).map(o => o.f.name.toLowerCase()), other = alone ? 'the usual shot here' : 'shot B';
  return {
    title: words.length ? `Shot A ${words.join(' and ')} than ${other}.` : `Shot A was almost the same as ${other}.`,
    note: [firmwareNote(picks), same.length ? `About the same: ${same.join(', ')}.` : '', picks.length > 2 ? 'The sentence is about A and B; the charts show all of them.' : ''].filter(Boolean).join(' '),
  };
}

function stat(values) {
  const v = values.filter(finite);
  if (!v.length) return { avg: null, sd: null, min: null, max: null, n: 0 };
  const avg = v.reduce((a, b) => a + b, 0) / v.length;
  const sd = Math.sqrt(v.reduce((a, b) => a + (b - avg) ** 2, 0) / v.length);   // the spread of these shots (population)
  return { avg: round(avg), sd: round(sd), min: Math.min(...v), max: Math.max(...v), n: v.length };
}

/**
 * Shots -> Analysis -> Profiles, over /api/insights rows: one group per profile name, most shots first, each { name, rows (oldest first), duration, yield, score, rating } with
 * Stat = { avg, sd, min, max, n }. periodDays null = all time; shots deleted on the machine are left out.
 */
export function aggregateStats(rows, { periodDays = null, now = Date.now() } = {}) {
  const byName = new Map();
  for (const r of rows ?? []) {
    if (r.deleted || (periodDays && !(Date.parse(r.timestamp_iso_utc) >= now - periodDays * 86400000))) continue;
    const name = r.profile_name || 'Unknown profile';
    (byName.get(name) ?? byName.set(name, []).get(name)).push(r);
  }
  return [...byName].map(([name, list]) => ({
    name, rows: list.sort((a, b) => String(a.timestamp_iso_utc || '').localeCompare(String(b.timestamp_iso_utc || ''))),
    duration: stat(list.map(r => positive(r.duration_s))), yield: stat(list.map(r => positive(r.final_weight_g))), score: stat(list.map(r => r.tech_score)), rating: stat(list.map(r => positive(r.rating))),
  })).sort((a, b) => b.rows.length - a.rows.length || a.name.localeCompare(b.name));
}
