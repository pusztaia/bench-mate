// @ts-check
// The Shot Viewer's time charts as SVG markup: pressure and flow, and under them the weight, each in its own lane with its own scale (values at the line ends), the phase bands and the stop marks, the second
// (temperature) chart, the readout under a pointer, and the zoom maths. Pure functions: no DOM, no network (tests/run-viewer.mjs).
// Colours are CSS variables (--gm-*), so both themes work and nothing is hard-coded here.
import { finite, esc, r1, niceTicks, samplePath, nearestSample, summarize } from '../charts/core.js';   // the chart kit's pure core (shared with the Analysis charts)
import { reasonText } from './phases.js';

// every curve the viewer can draw; `axis` says which scale it uses ('flat' = bar and ml/s share one), `more` ones start hidden behind the "More" button
export const SERIES = [
  { key: 'pressure', group: 'pressure', label: 'Pressure (measured)', unit: 'bar', get: s => s.pressure_bar, color: 'var(--gm-pressure)', axis: 'flat', chart: 'main' },
  { key: 'pressure_target', group: 'pressure', label: 'Pressure (target)', unit: 'bar', get: s => s.target_pressure_bar, color: 'var(--gm-pressure)', axis: 'flat', chart: 'main', dashed: true },
  { key: 'flow', group: 'flow', label: 'Flow (measured)', unit: 'ml/s', get: s => s.pump_flow_ml_s, color: 'var(--gm-flow)', axis: 'flat', chart: 'main' },
  { key: 'flow_target', group: 'flow', label: 'Flow (target)', unit: 'ml/s', get: s => s.target_flow_ml_s, color: 'var(--gm-flow)', axis: 'flat', chart: 'main', dashed: true },
  { key: 'weight', group: 'weight', label: 'Weight', unit: 'g', get: s => s._w, color: 'var(--gm-weight)', axis: 'weight', chart: 'main' },
  { key: 'temperature', group: 'temp', label: 'Temperature (measured)', unit: '°C', get: s => s.temperature_c, color: 'var(--gm-temp)', axis: 'temp', chart: 'temp' },
  { key: 'temperature_target', group: 'temp', label: 'Temperature (target)', unit: '°C', get: s => s.target_temperature_c, color: 'var(--gm-temp)', axis: 'temp', chart: 'temp', dashed: true },
  { key: 'puck_flow', group: 'flow', label: 'Puck Flow', unit: 'ml/s', get: s => s.puck_flow_ml_s, color: 'var(--gm-good)', axis: 'flat', chart: 'main', more: true },
  { key: 'scale_flow', group: 'weight', label: 'Scale Flow', unit: 'ml/s', get: s => s.scale_flow_ml_s, color: 'var(--gm-muted)', axis: 'flat', chart: 'main', more: true },
  { key: 'water', group: 'water', label: 'Water pumped (cumulative, v7+)', unit: 'ml', get: s => s.water_pumped_ml, color: 'var(--gm-info)', axis: 'weight', chart: 'main', more: true },
];
/** The words in the pointer card, and the order of its groups. */
export const CARD_LABEL = { pressure: 'Pressure', pressure_target: 'Target pressure', flow: 'Pump flow', flow_target: 'Target pump flow', puck_flow: 'Puck flow',
  scale_flow: 'Scale flow', weight: 'Weight', water: 'Water pumped', temperature: 'Temperature', temperature_target: 'Target temperature' };
export const CARD_GROUPS = ['pressure', 'flow', 'weight', 'water', 'temp'];
export const DEFAULT_HIDDEN = SERIES.filter(s => s.more).map(s => s.key);

const M = { l: 34, r: 46, rWide: 118, t: 40, b: 24 };   // rWide: room for the curve's name beside its value
const WIDE = 520, LANE_GAP = 18, LANE_MAIN = 0.62;
const END_LABEL = { pressure: 'Pressure', flow: 'Flow', weight: 'Weight', temperature: 'Temp', puck_flow: 'Puck flow', scale_flow: 'Scale flow', water: 'Water' };
// the weight curve is the scale's when the shot has a scale reading anywhere, else the machine's estimate (one choice per shot: no jump between the two)
const usable = shot => {
  const samples = (shot?.samples ?? []).filter(s => finite(s.time_s));
  const scaled = samples.some(s => finite(s.scale_weight_g) && s.scale_weight_g > 0);
  return samples.map(s => ({ ...s, _w: scaled ? s.scale_weight_g : (finite(s.estimated_weight_g) ? s.estimated_weight_g : NaN) }));
};

function message(width, height, text) {
  return { svg: `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(text)}"><text x="${width / 2}" y="${height / 2}" text-anchor="middle" fill="var(--gm-faint)" font-size="13">${esc(text)}</text></svg>`, scales: null, bands: [], badges: [], plot: null };
}

/** The whole time range of a shot: [first, last] second. */
export function fullDomain(shot) {
  const s = usable(shot);
  return s.length ? [s[0].time_s, s[s.length - 1].time_s] : [0, 0];
}

/** The time range of phase i (its start to the next phase's start, the last one to the end of the shot). */
export function phaseDomain(shot, i) {
  const marks = (shot?.phase_transitions ?? []).filter(m => finite(m.time_s)).sort((a, b) => a.time_s - b.time_s);
  const full = fullDomain(shot);
  if (!marks.length || !marks[i]) return full;
  return [marks[i].time_s, marks[i + 1]?.time_s ?? full[1]];
}

/** Zoom a range by `factor` (>1 in, <1 out) around the time `anchor`; it stays inside `full` and keeps the anchor at the same place. */
export function zoomDomain(domain, full, factor, anchor) {
  const [a, b] = domain, span = b - a, fullSpan = full[1] - full[0];
  if (!(span > 0) || !(factor > 0)) return full.slice();
  const next = Math.min(fullSpan, Math.max(fullSpan / 200, span / factor));
  const frac = Math.min(1, Math.max(0, ((Number.isFinite(anchor) ? anchor : (a + b) / 2) - a) / span));
  let lo = (Number.isFinite(anchor) ? anchor : (a + b) / 2) - frac * next;
  lo = Math.min(full[1] - next, Math.max(full[0], lo));
  return [lo, lo + next];
}

function axisRange(samples, keys, floor = null) {
  const v = [];
  for (const key of keys) { const def = SERIES.find(s => s.key === key); for (const s of samples) { const x = def.get(s); if (finite(x)) v.push(x); } }
  if (!v.length) return [0, 1];
  const lo = floor ?? Math.floor(Math.min(...v) - 1), hi = Math.max(...v);
  return [lo, Math.max(lo + 1, hi)];
}

const pathOf = (samples, get, x, y) => samplePath(samples, get, x, y, 900);   // every point up to 900, then every k-th and the last (drawing only)

function draw(shot, opts, chart) {
  const width = opts.width || 900, height = opts.height || (chart === 'main' ? 340 : 200);
  const all = usable(shot);
  if (all.length < 2) return message(width, height, 'No data to draw');
  const full = fullDomain(shot);
  let [t0, t1] = opts.domain ?? full;
  if (!(t1 > t0)) [t0, t1] = full;
  const hidden = new Set(opts.hidden ?? DEFAULT_HIDDEN);
  const named = width >= WIDE;
  const plot = { l: M.l, r: width - (named ? M.rWide : M.r), t: chart !== 'main' ? 10 : opts.stops === false ? 22 : M.t, b: height - (opts.timeAxis === false ? 6 : M.b) };
  plot.w = plot.r - plot.l; plot.h = plot.b - plot.t;
  const x = t => plot.l + (t - t0) / (t1 - t0) * plot.w;
  const tOf = px => t0 + (px - plot.l) / plot.w * (t1 - t0);
  // a little outside the window on each side, so a curve reaches the edge
  const visible = all.filter(s => s.time_s >= t0 - (t1 - t0) * 0.02 && s.time_s <= t1 + (t1 - t0) * 0.02);
  const shown = SERIES.filter(s => s.chart === chart && !hidden.has(s.key));
  const rangeOf = axis => {
    const keys = shown.filter(s => s.axis === axis).map(s => s.key);
    if (axis === 'temp') return axisRange(visible, SERIES.filter(s => s.chart === 'temp').map(s => s.key));
    return keys.length ? axisRange(visible, keys, 0) : [0, 10];
  };
  const [fLo, fHi0] = rangeOf('flat'), fHi = Math.max(10, fHi0);
  const [wLo, wHi0] = rangeOf('weight'), wHi = Math.max(10, wHi0);
  const [tLo, tHi] = rangeOf('temp');
  // the weight (and the water) has a lane of its own under pressure and flow; without a curve in one of them the other takes the whole height
  const has = axis => shown.some(s => s.axis === axis);
  const split = chart === 'main' && has('weight') && has('flat');
  const lanes = { flat: [plot.t, split ? plot.t + (plot.h - LANE_GAP) * LANE_MAIN : plot.b], weight: [split ? plot.t + (plot.h - LANE_GAP) * LANE_MAIN + LANE_GAP : plot.t, plot.b], temp: [plot.t, plot.b] };
  const scale = (lo, hi, /** @type {number[]} */ [top, bottom]) => v => bottom - (v - lo) / ((hi - lo) || 1) * (bottom - top);
  const scales = { x, tOf, flat: scale(fLo, fHi, lanes.flat), weight: scale(wLo, wHi, lanes.weight), temp: scale(tLo, tHi, lanes.temp) };
  const parts = [], bands = [], badges = [];

  // phase bands, names and why each phase ended
  const marks = (shot.phase_transitions ?? []).filter(m => finite(m.time_s)).sort((a, b) => a.time_s - b.time_s);
  marks.forEach((m, i) => {
    const s0 = m.time_s, s1 = marks[i + 1]?.time_s ?? full[1];
    const x0 = Math.max(plot.l, x(s0)), x1 = Math.min(plot.r, x(s1));
    if (x1 <= x0) return;
    bands.push({ index: i, name: m.phase_name || `Phase ${i + 1}`, x0, x1, t0: s0, t1: s1 });
    if (i % 2 === 1) parts.push(`<rect class="band" x="${r1(x0)}" y="${plot.t}" width="${r1(x1 - x0)}" height="${r1(plot.h)}" fill="var(--gm-sunken)" opacity=".7"/>`);
    if (chart === 'main' && opts.phaseNames !== false && x1 - x0 > 26) {
      const room = Math.max(3, Math.floor((x1 - x0) / 6.8));
      const label = `${i + 1}. ${m.phase_name || ''}`;
      parts.push(`<text class="phase-name" x="${r1(x0 + 3)}" y="${plot.t - (opts.stops === false ? 8 : 23)}" font-size="12" font-weight="600" fill="var(--gm-text)">${esc(label.length > room ? label.slice(0, room - 1) + '…' : label)}</text>`);
      const why = reasonText(marks[i + 1]?.transition_reason_name ?? shot.shot?.final_exit_reason_name);
      if (why && opts.stops !== false) {
        const text = `→ ${why[0].toUpperCase()}${why.slice(1)}`;
        badges.push({ index: i, x: x0, text });
        parts.push(`<text class="stop-badge" x="${r1(x0 + 3)}" y="${plot.t - 7}" font-size="12" fill="var(--gm-muted)">${esc(text.length > room ? text.slice(0, room - 1) + '…' : text)}</text>`);
      }
    }
  });

  // the time axis, and per lane its grid and scale
  if (opts.timeAxis !== false) for (const v of niceTicks(t0, t1, Math.max(3, Math.round(plot.w / 90)))) parts.push(`<text x="${r1(x(v))}" y="${height - 6}" text-anchor="middle" font-size="12" fill="var(--gm-muted)">${v} s</text>`);
  const axes = chart === 'temp' ? [['temp', tLo, tHi]] : [['flat', fLo, fHi], ['weight', wLo, wHi]].filter(([axis]) => has(axis) || (axis === 'flat' && !has('weight')));
  for (const [axis, lo, hi] of axes) {
    const laneH = lanes[axis][1] - lanes[axis][0];
    for (const v of niceTicks(lo, hi, Math.max(2, Math.min(5, Math.round(laneH / 34))))) {
      parts.push(`<line x1="${plot.l}" y1="${r1(scales[axis](v))}" x2="${plot.r}" y2="${r1(scales[axis](v))}" stroke="var(--gm-line)" stroke-width=".8"/>`, `<text x="${plot.l - 6}" y="${r1(scales[axis](v)) + 4}" text-anchor="end" font-size="12" fill="var(--gm-muted)">${v}</text>`);
    }
  }

  // the curves
  for (const def of shown) {
    const d = pathOf(visible, def.get, x, scales[def.axis === 'temp' ? 'temp' : def.axis]);
    if (d && def.key === 'weight') parts.push(`<path d="${d}L${r1(x(visible.findLast(p => finite(def.get(p))).time_s))},${r1(scales.weight(wLo))}L${r1(x(visible.find(p => finite(def.get(p))).time_s))},${r1(scales.weight(wLo))}Z" fill="${def.color}" opacity=".15"/>`);
    if (d) parts.push(`<path data-series="${def.key}" d="${d}" fill="none" stroke="${def.color}" stroke-width="${def.dashed ? 1.4 : 2}" stroke-linejoin="round" stroke-linecap="round"${def.dashed ? ' stroke-dasharray="5 4"' : ''}><title>${esc(def.label)} (${def.unit})</title></path>`);
  }
  // the value of every measured curve at its end, or under the pointer: a dot on the line and the number beside the plot, moved apart where they would touch
  const at = finite(opts.cursorT) && opts.cursorT >= t0 && opts.cursorT <= t1 ? nearestSample(all, opts.cursorT) : null;
  for (const axis of new Set(shown.map(s => s.axis))) {
    const ends = [];
    for (const def of shown) {
      if (def.axis !== axis || def.dashed) continue;
      const s = at ?? all.findLast(p => p.time_s <= t1 && finite(def.get(p)));
      if (!s || !finite(def.get(s))) continue;
      const y = scales[axis](def.get(s));
      parts.push(`<circle cx="${r1(x(s.time_s))}" cy="${r1(y)}" r="3.5" fill="${def.color}"/>`);
      ends.push({ def, y, value: def.get(s) });
    }
    ends.sort((a, b) => a.y - b.y);
    ends.forEach((e, i) => { if (i) e.y = Math.max(e.y, ends[i - 1].y + 15); });
    const over = ends.length ? ends[ends.length - 1].y - lanes[axis][1] : 0;
    if (over > 0) ends.forEach((e, i) => { e.y = Math.min(e.y, lanes[axis][1] - (ends.length - 1 - i) * 15); });
    for (const e of ends) {
      parts.push(`<text class="end-label" x="${plot.r + 9}" y="${r1(e.y + 4)}" font-size="12" fill="var(--gm-muted)">`
        + (named ? `<tspan font-weight="700" fill="${e.def.color}">${END_LABEL[e.def.key]}</tspan> ${e.value.toFixed(1)}` : `<tspan font-weight="700" fill="${e.def.color}">${e.value.toFixed(1)}</tspan>`) + '</text>');
    }
  }
  if (finite(opts.cursorT) && opts.cursorT >= t0 && opts.cursorT <= t1) parts.push(`<line class="cursor" x1="${r1(x(opts.cursorT))}" y1="${plot.t}" x2="${r1(x(opts.cursorT))}" y2="${plot.b}" stroke="var(--gm-text)" stroke-width="1"/>`);
  const label = `${chart === 'main' ? 'Shot chart: pressure, flow and weight over time' : 'Temperature over time'}. ${summarize(all, shown.filter(d => !d.dashed))}`;   // the numbers in words for a screen reader
  return { svg: `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(label)}">${parts.join('')}</svg>`, scales, bands, badges, plot, domain: [t0, t1] };
}

/** The main chart: { svg, scales, bands, badges, plot, domain }; opts = { width, height, domain, hidden, cursorT, phaseNames, stops, timeAxis (false: the chart under it has the axis) }. */
export const drawChart = (shot, opts = {}) => draw(shot, opts, 'main');
/** The temperature chart, on the same time range as the main one. */
export const tempChart = (shot, opts = {}) => draw(shot, opts, 'temp');

/** What the shot says at time t (the sample nearest to it): { t, phase, phaseNumber, stop: { reason, weight_g } | null, rows: [{ key, label, unit, value }] }; null when there is nothing to read.
 *  `stop` says how the phase under the pointer ends (the next phase's transition reason, or the shot's own exit reason for the last one) and the weight at its end. */
const marksOf = shot => (shot?.phase_transitions ?? []).filter(m => finite(m.sample_index)).sort((a, b) => a.sample_index - b.sample_index);
function phaseIndex(shot, s) {
  const marks = marksOf(shot);
  let i = -1;
  marks.forEach((m, k) => { if (m.sample_index <= s.sample_index) i = k; });
  return { marks, i };
}
function phaseNumberOf(shot, s) {
  return phaseIndex(shot, s).i >= 0 ? phaseIndex(shot, s).i + 1 : null;   // the 1-based position, as in the phase table
}
function phaseEnd(shot, samples, s) {
  const { marks, i } = phaseIndex(shot, s);
  const reason = reasonText(i >= 0 && marks[i + 1] ? marks[i + 1].transition_reason_name : shot.shot?.final_exit_reason_name);
  if (!reason) return null;
  const endIndex = i >= 0 && marks[i + 1] ? marks[i + 1].sample_index - 1 : samples.length - 1;
  const end = samples[Math.max(0, Math.min(endIndex, samples.length - 1))];
  return { reason, key: i >= 0 && marks[i + 1] ? marks[i + 1].transition_reason_name : shot.shot?.final_exit_reason_name, weight_g: end && finite(end._w) ? r1(end._w) : null };
}

export function readoutAt(shot, t, { hidden = [] } = {}) {
  const samples = usable(shot);
  if (!samples.length || !finite(t)) return null;
  const s = nearestSample(samples, t);
  const hide = new Set(hidden);
  return {
    t: r1(s.time_s), phase: s.phase_name || '', phaseNumber: phaseNumberOf(shot, s), stop: phaseEnd(shot, samples, s),
    rows: SERIES.filter(d => !hide.has(d.key)).map(d => ({ key: d.key, label: d.label, unit: d.unit, value: finite(d.get(s)) ? r1(d.get(s)) : null })),
  };
}
