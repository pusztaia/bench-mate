// @ts-check
// The Analysis page's drawings, as SVG markup (pure functions: no DOM, no network; tests/run-analysis-engine.mjs).
//   chartSvg(series, opts)   one shot: pressure, flow, temperature and weight over time with the phase bands; several shots: one
//                            figure of each overlaid on one time axis
//   chartPoint(series, opts, x)  what is under the pointer at pixel x (the readout)
//   trendSvg(points, opts)   one figure over time for the Statistics view
// Colours are CSS variables (--gm-*), so both themes work and nothing is hard-coded here.

export const SERIES = {
  pressure: { label: 'Pressure', unit: 'bar', get: s => s.pressure_bar, color: 'var(--gm-pressure)' },
  flow: { label: 'Pump flow', unit: 'ml/s', get: s => s.pump_flow_ml_s, color: 'var(--gm-flow)' },
  temperature: { label: 'Temperature', unit: '°C', get: s => s.temperature_c, color: 'var(--gm-temp)' },
  weight: { label: 'Weight', unit: 'g', get: s => Number.isFinite(s.scale_weight_g) && s.scale_weight_g > 0 ? s.scale_weight_g : (Number.isFinite(s.estimated_weight_g) ? s.estimated_weight_g : s.scale_weight_g), color: 'var(--gm-weight)' },
};
// the figures that can be overlaid when several shots are compared
export const METRICS = { pressure_bar: 'pressure', pump_flow_ml_s: 'flow', temperature_c: 'temperature', weight: 'weight' };
export const COMPARE_COLORS = ['var(--gm-pressure)', 'var(--gm-flow)', 'var(--gm-temp)', 'var(--gm-weight)'];
const M = { l: 44, r: 46, t: 24, b: 26 };   // the plot's margins in px
import { finite, esc, r1, niceTicks, samplePath, nearestSample } from './charts/core.js';   // the chart kit's pure core (shared with the Viewer charts)
export { niceTicks };   // (kept for the callers and the tests that import it from here)


function empty(width, height, message) {
  return `<svg class="an-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(message)}"><text x="${width / 2}" y="${height / 2}" text-anchor="middle" fill="var(--gm-faint)" font-size="14">${esc(message)}</text></svg>`;
}

const usable = shot => (shot?.samples ?? []).filter(s => finite(s.time_s));
const pathOf = (samples, get, x, y) => samplePath(samples, get, x, y, 700);   // every point up to 700, then every k-th and the last (drawing only)

function frame(series, opts) {
  const width = opts.width || 900, height = opts.height || 340;
  const all = series.map(s => usable(s.shot));
  const tMax = Math.max(0, ...all.map(a => a.length ? a[a.length - 1].time_s : 0));
  const px = t => M.l + (tMax > 0 ? t / tMax : 0) * (width - M.l - M.r);
  return { width, height, all, tMax, px, plotW: width - M.l - M.r, plotH: height - M.t - M.b };
}

function bandsAndAxis(f, series) {
  const shot = series[0].shot, out = [];
  const marks = (shot.phase_transitions ?? []).filter(p => finite(p.time_s));
  marks.forEach((m, i) => {
    const x0 = f.px(m.time_s), x1 = f.px(marks[i + 1]?.time_s ?? f.tMax);
    if (i % 2 === 0) out.push(`<rect class="band" x="${r1(x0)}" y="${M.t}" width="${r1(Math.max(0, x1 - x0))}" height="${f.plotH}" fill="var(--gm-sunken)" opacity=".55"/>`);
    else out.push(`<rect class="band" x="${r1(x0)}" y="${M.t}" width="${r1(Math.max(0, x1 - x0))}" height="${f.plotH}" fill="none"/>`);
    if (x1 - x0 > 38) out.push(`<text x="${r1(x0 + 3)}" y="${M.t - 8}" font-size="10.5" fill="var(--gm-muted)">${esc(String(m.phase_name || '').slice(0, Math.max(3, Math.floor((x1 - x0) / 6))))}</text>`);
  });
  return out.join('');
}

function xAxis(f) {
  const ticks = niceTicks(0, f.tMax, Math.max(3, Math.round(f.plotW / 90)));
  return ticks.map(t => `<line x1="${r1(f.px(t))}" y1="${M.t}" x2="${r1(f.px(t))}" y2="${M.t + f.plotH}" stroke="var(--gm-line)" stroke-width=".6"/><text x="${r1(f.px(t))}" y="${f.height - 8}" text-anchor="middle" font-size="10.5" fill="var(--gm-faint)">${t}s</text>`).join('');
}

/**
 * series = [{ label, shot }] (a normalized shot each). One shot: the four curves, the phase bands and the stop mark; several: opts.metric
 * (pressure_bar | pump_flow_ml_s | temperature_c | weight) of each, the first shot is the reference. opts = { width, height, metric, hidden: [] }.
 */
export function chartSvg(series, opts = {}) {
  const width = opts.width || 900, height = opts.height || 340;
  if (!Array.isArray(series) || !series.length || series.some(s => usable(s.shot).length < 2)) return empty(width, height, 'No data to draw');
  const f = frame(series, opts), hidden = new Set(opts.hidden ?? []);
  const parts = [];
  if (series.length === 1) {
    const samples = f.all[0];
    parts.push(bandsAndAxis(f, series), xAxis(f));
    const range = key => { const v = samples.map(SERIES[key].get).filter(finite); return v.length ? [Math.min(...v), Math.max(...v)] : [0, 1]; };
    const [pLo, pHi] = [0, Math.max(10, ...['pressure', 'flow'].map(k => range(k)[1]))], [tLo, tHi] = range('temperature'), [wLo, wHi] = [0, Math.max(10, range('weight')[1])];
    const yOf = (lo, hi) => v => M.t + f.plotH - ((v - lo) / (hi - lo || 1)) * f.plotH;
    for (const t of niceTicks(pLo, pHi, 5)) parts.push(`<line x1="${M.l}" y1="${r1(yOf(pLo, pHi)(t))}" x2="${M.l + f.plotW}" y2="${r1(yOf(pLo, pHi)(t))}" stroke="var(--gm-line)" stroke-width=".6"/><text x="${M.l - 6}" y="${r1(yOf(pLo, pHi)(t)) + 3.5}" text-anchor="end" font-size="10.5" fill="var(--gm-faint)">${t}</text>`);
    const tLoPad = Math.floor(tLo - 1), tHiPad = Math.ceil(tHi + 1);
    for (const t of niceTicks(tLoPad, tHiPad, 4)) parts.push(`<text x="${M.l + f.plotW + 6}" y="${r1(yOf(tLoPad, tHiPad)(t)) + 3.5}" font-size="10.5" fill="var(--gm-temp)">${t}°</text>`);
    const scales = { pressure: yOf(pLo, pHi), flow: yOf(pLo, pHi), temperature: yOf(tLoPad, tHiPad), weight: yOf(wLo, wHi) };
    for (const key of ['temperature', 'weight', 'flow', 'pressure']) {
      if (hidden.has(key)) continue;
      const d = pathOf(samples, SERIES[key].get, f.px, scales[key]);
      if (d) parts.push(`<path data-series="${key}" d="${d}" fill="none" stroke="${SERIES[key].color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><title>${SERIES[key].label} (${SERIES[key].unit})${key === 'weight' ? `, up to ${r1(wHi)} g on its own scale` : ''}</title></path>`);
    }
    const reason = series[0].shot.shot?.final_exit_reason_name;
    if (reason && reason !== 'none') parts.push(`<line class="stop" x1="${r1(f.px(f.tMax))}" y1="${M.t}" x2="${r1(f.px(f.tMax))}" y2="${M.t + f.plotH}" stroke="var(--gm-muted)" stroke-width="1.2" stroke-dasharray="4 3"><title>Stopped: ${esc(reason.replace(/_/g, ' '))}</title></line>`);
  } else {
    const key = METRICS[opts.metric] || 'pressure', get = SERIES[key].get;
    const values = f.all.flat().map(get).filter(finite);
    if (!values.length) return empty(width, height, 'No ' + key + ' data in these shots');   // Math.min() of nothing is Infinity
    const lo = key === 'temperature' ? Math.floor(Math.min(...values) - 1) : 0, hi = Math.max(lo + 1, Math.ceil(Math.max(...values, lo + 1)));
    const y = v => M.t + f.plotH - ((v - lo) / (hi - lo || 1)) * f.plotH;
    parts.push(xAxis(f));
    for (const t of niceTicks(lo, hi, 5)) parts.push(`<line x1="${M.l}" y1="${r1(y(t))}" x2="${M.l + f.plotW}" y2="${r1(y(t))}" stroke="var(--gm-line)" stroke-width=".6"/><text x="${M.l - 6}" y="${r1(y(t)) + 3.5}" text-anchor="end" font-size="10.5" fill="var(--gm-faint)">${t}</text>`);
    series.forEach((s, i) => {
      const d = pathOf(f.all[i], get, f.px, y);
      if (d) parts.push(`<path data-series="${i}" d="${d}" fill="none" stroke="${s.color || COMPARE_COLORS[i % COMPARE_COLORS.length]}" stroke-width="${i === 0 ? 2.4 : 1.8}"${i === 0 ? '' : ' stroke-dasharray="6 3"'} stroke-linejoin="round"><title>${esc(s.label)}: ${SERIES[key].label} (${SERIES[key].unit})</title></path>`);
    });
  }
  const label = series.length === 1 ? `Shot curves: ${series[0].label}` : `${SERIES[METRICS[opts.metric] || 'pressure'].label} of ${series.length} shots`;
  return `<svg class="an-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(label)}">${parts.join('')}</svg>`;
}

/** The values under pixel x of a chart drawn with the same series and opts: { t, values: [{ key|index, label, value, unit }] }; null for no data. */
export function chartPoint(series, opts, x) {
  if (!Array.isArray(series) || !series.length || series.some(s => usable(s.shot).length < 2)) return null;
  const f = frame(series, opts);
  const t = Math.max(0, Math.min(f.tMax, ((x - M.l) / f.plotW) * f.tMax));
  const nearest = samples => nearestSample(samples, t);
  if (series.length === 1) {
    const s = nearest(f.all[0]);
    return { t: r1(s.time_s), values: Object.entries(SERIES).filter(([k]) => !(opts.hidden ?? []).includes(k)).map(([key, d]) => ({ key, label: d.label, unit: d.unit, value: finite(d.get(s)) ? r1(d.get(s)) : null })) };
  }
  const key = METRICS[opts.metric] || 'pressure', d = SERIES[key];
  return { t: r1(t), values: series.map((s, i) => { const v = d.get(nearest(f.all[i])); return { index: i, label: s.label, unit: d.unit, value: finite(v) ? r1(v) : null }; }) };
}

/** One figure over time: points = [{ t (ms), value }] oldest first; opts = { width, height, unit }. One point is a dot, none says so. */
export function trendSvg(points, opts = {}) {
  const width = opts.width || 700, height = opts.height || 220;
  const pts = (points ?? []).filter(p => finite(p.t) && finite(p.value));
  if (!pts.length) return empty(width, height, 'No shots in this period');
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const lo = Math.min(...pts.map(p => p.value)), hi = Math.max(...pts.map(p => p.value));
  const pad = (hi - lo) * 0.15 || Math.max(1, Math.abs(hi) * 0.1), yLo = lo - pad, yHi = hi + pad;
  const x = t => M.l + (t1 > t0 ? (t - t0) / (t1 - t0) : 0.5) * (width - M.l - M.r);
  const y = v => M.t + (height - M.t - M.b) - ((v - yLo) / (yHi - yLo)) * (height - M.t - M.b);
  const parts = niceTicks(yLo, yHi, 4).map(v => `<line x1="${M.l}" y1="${r1(y(v))}" x2="${width - M.r}" y2="${r1(y(v))}" stroke="var(--gm-line)" stroke-width=".6"/><text x="${M.l - 6}" y="${r1(y(v)) + 3.5}" text-anchor="end" font-size="10.5" fill="var(--gm-faint)">${Math.round(v * 10) / 10}</text>`);
  const date = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  parts.push(`<text x="${M.l}" y="${height - 8}" font-size="10.5" fill="var(--gm-faint)">${date(t0)}</text>`, `<text x="${width - M.r}" y="${height - 8}" text-anchor="end" font-size="10.5" fill="var(--gm-faint)">${date(t1)}</text>`);
  if (pts.length > 1) parts.push(`<path d="${pts.map((p, i) => `${i ? 'L' : 'M'}${r1(x(p.t))},${r1(y(p.value))}`).join(' ')}" fill="none" stroke="var(--gm-accent)" stroke-width="2" stroke-linejoin="round"/>`);
  for (const p of pts) parts.push(`<circle cx="${r1(x(p.t))}" cy="${r1(y(p.value))}" r="3" fill="var(--gm-accent)"><title>${date(p.t)}: ${Math.round(p.value * 10) / 10}${opts.unit ? ' ' + esc(opts.unit) : ''}</title></circle>`);
  return `<svg class="an-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(opts.label || 'Trend')}">${parts.join('')}</svg>`;
}
