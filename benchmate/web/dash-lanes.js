// @ts-check
// The Dashboard chart in three lanes on one time axis: pressure and flow, temperature, weight. Every lane has its own scale and its own header: the live number
// of each curve, a button that hides it. A target is the dashed line of its curve in the same lane. Pure: strings in, strings out (index.html draws with these;
// tests/run-dash-lanes.mjs tests them).
import { niceRange, niceTicks, historyPath, runSpans } from './live-view.js';

export const LANES = [
  { id: 'pf', tick: 'var(--gm-muted)', series: [
    { key: 'pr', target: 'pt', label: 'Pressure', unit: 'bar', color: 'var(--gm-pressure)' },
    { key: 'fl', target: 'tf', label: 'Flow', unit: 'ml/s', color: 'var(--gm-flow)' }] },
  { id: 'temp', tick: 'var(--gm-temp)', noteDigits: 1, series: [{ key: 'ct', target: 'tt', label: 'Temperature', unit: '°C', color: 'var(--gm-temp)' }] },
  { id: 'w', tick: 'var(--gm-weight)', noteDigits: 0, series: [{ key: 'cw', target: 'wt', label: 'Weight', unit: 'g', color: 'var(--gm-weight)' }] },
];

const finite = Number.isFinite;
const STABLE_BAND_C = 0.5;   // the temperature counts as stable within this of the target (live_watch.py HeatupWatch.BAND_C)
export const fmtVal = v => (finite(v) ? v.toFixed(1) : '–');
const shownKeys = (lane, shown) => lane.series.filter(s => shown.has(s.key)).flatMap(s => [s.key, s.target]);

/** One scale per lane, following the data: {lo, hi, ticks}. Round numbers; bar, ml/s and grams start at 0 and reach the next round value above the curves and their targets
 *  (an idle machine: 0-2 bar, 0-10 g; a shot: 0-12 bar, 0-50 g); the temperature takes its range from the data; a short lane gets fewer labels. */
export function laneScale(lane, points, shown, plotH) {
  const vals = keys => points.flatMap(p => keys.map(k => p[k])).filter(finite);
  const v = vals(shownKeys(lane, shown));
  let lo, hi, ticks;
  if (lane.id === 'w') {
    const need = Math.max(10, ...v) * (v.length && Math.max(...v) > 10 ? 1.05 : 1);
    lo = 0; hi = [10, 25, 50, 75, 100, 150, 200, 300].find(n => n >= need) ?? Math.ceil(need / 100) * 100;
    return { lo, hi, ticks: plotH < 44 ? [0, hi] : [0, hi / 2, hi] };
  }
  if (lane.id === 'pf') {
    const need = Math.max(2, ...v) * (v.length && Math.max(...v) > 2 ? 1.05 : 1);
    lo = 0; hi = [2, 4, 6, 8, 12, 16, 20].find(n => n >= need) ?? Math.ceil(need / 4) * 4;
    ticks = plotH < 44 ? [0, hi] : plotH < 70 ? [0, hi / 2, hi] : [0, 1, 2, 3, 4].map(i => hi * i / 4);
    return { lo, hi, ticks };
  }
  [lo, hi] = niceTicks(...niceRange(v, 4), 0);
  ticks = [0, 1, 2, 3, 4].map(i => lo + (hi - lo) * i / 4);
  if (plotH < 70) ticks = plotH < 44 ? [ticks[0], ticks[4]] : [ticks[0], ticks[2], ticks[4]];
  return { lo, hi, ticks };
}

const tickText = (v, scale) => { const step = scale.ticks.length > 1 ? scale.ticks[1] - scale.ticks[0] : 1; return v.toFixed(Number.isInteger(Math.round(step * 1000) / 1000) ? 0 : Number.isInteger(Math.round(step * 10000) / 1000) ? 1 : 2); };

export function nearestIndex(points, t) {
  let best = -1, gap = Infinity;
  points.forEach((p, i) => { const d = Math.abs(p.t - t); if (d < gap) { gap = d; best = i; } });
  return best;
}
export function valuesAt(points, t) { const i = nearestIndex(points, t); return i < 0 ? {} : points[i]; }

/** One lane's plot: the spans a shot ran, grid and labels, the dashed targets, the curves with a dot at their end, and a crosshair (cursor = a time) when one is wanted. */
export function laneSvg({ lane, points, shown, scale, x, W, H, L, R, T, B, cursor = null, lw = 3 }) {
  const PH = H - T - B, y = v => T + (1 - (v - scale.lo) / (scale.hi - scale.lo)) * PH;
  let out = '';
  for (const [from, to] of runSpans(points)) out += `<rect x="${x(from).toFixed(1)}" y="${T}" width="${Math.max(2, x(to) - x(from)).toFixed(1)}" height="${PH}" fill="var(--gm-accent-soft)"/>`;
  for (const v of scale.ticks) {
    out += `<line x1="${L}" y1="${y(v).toFixed(1)}" x2="${W - R}" y2="${y(v).toFixed(1)}" stroke="var(--border)" stroke-width="1"/>`
      + `<text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" fill="${lane.tick}" font-size="12" font-weight="600" text-anchor="end">${tickText(v, scale)}</text>`;
  }
  const on = lane.series.filter(s => shown.has(s.key));
  if (lane.id === 'temp' && on.length) {   // the stable band: the target's line drawn as wide as ±STABLE_BAND_C, so it follows the target and has its gaps
    const d = historyPath(points, x, y, 'tt');
    if (d) out += `<path class="stable-band" d="${d}" fill="none" stroke="var(--gm-text)" stroke-width="${(2 * STABLE_BAND_C / (scale.hi - scale.lo) * PH).toFixed(1)}" opacity=".09"/>`;
  }
  for (const s of on) {
    const target = historyPath(points, x, y, s.target);
    if (target) out += `<path d="${target}" fill="none" stroke="${s.color}" stroke-width="1.6" stroke-dasharray="7 5" opacity=".8" stroke-linejoin="round"/>`;
  }
  for (const s of on) {
    const d = historyPath(points, x, y, s.key);
    if (d) out += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${lw}" stroke-linejoin="round" stroke-linecap="round"/>`;
    const last = points[points.length - 1];
    if (last && finite(last[s.key])) out += `<circle cx="${x(last.t).toFixed(1)}" cy="${y(last[s.key]).toFixed(1)}" r="${lw + 1.5}" fill="${s.color}" stroke="var(--gm-sunken)" stroke-width="2"/>`;
  }
  if (cursor != null && points.length) {
    const p = valuesAt(points, cursor), cx = x(p.t).toFixed(1);
    out += `<line class="cursor" x1="${cx}" y1="${T}" x2="${cx}" y2="${H - B}" stroke="var(--gm-text)" stroke-width="1.2" opacity=".7"/>`;
    for (const s of on) if (finite(p[s.key])) out += `<circle cx="${cx}" cy="${y(p[s.key]).toFixed(1)}" r="${lw + 1.5}" fill="${s.color}" stroke="var(--gm-surface)" stroke-width="2"/>`;
  }
  return out;
}

/** The labels of the time axis (in the last lane): seconds since the shot started while it runs, else how long ago. */
export function timeAxisSvg({ t0, t1, x, H, focus }) {
  const spanS = (t1 - t0) / 1000, step = spanS > 120 ? 60 : spanS > 40 ? 15 : 5;
  const text = (xx, anchor, s) => `<text x="${xx.toFixed(1)}" y="${H - 6}" fill="var(--gm-muted)" font-size="12" text-anchor="${anchor}">${s}</text>`;
  let out = '';
  if (focus) {
    for (let sec = 0; sec <= spanS; sec += step) {
      if (t1 - (t0 + sec * 1000) < step * 400) continue;  // room for "now"
      out += text(x(t0 + sec * 1000), sec === 0 ? 'start' : 'middle', `${sec} s`);
    }
    return out + text(x(t1), 'end', 'now');
  }
  for (let ago = 0; ago <= spanS; ago += step) out += text(x(t1 - ago * 1000), ago === 0 ? 'end' : 'middle', ago === 0 ? 'now' : ago % 60 === 0 ? `−${ago / 60} min` : `−${ago} s`);
  return out;
}

/** The header of a lane: one button per curve (its live number; a press hides or shows the curve) and the target of the curve shown. */
export function headHtml(lane, values, shown) {
  let out = lane.series.map(s => `<button type="button" class="lane-chip" data-series="${s.key}" aria-pressed="${shown.has(s.key)}" style="--c:${s.color}">`
    + `<span class="lab">${s.label}</span><b>${fmtVal(values[s.key])}</b><i>${s.unit}</i></button>`).join('');
  const s = lane.series.find(q => shown.has(q.key));
  if (lane.noteDigits != null && s && finite(values[s.target])) out += `<span class="lane-note"><i>target </i>${values[s.target].toFixed(lane.noteDigits)}</span>`;
  return out;
}
