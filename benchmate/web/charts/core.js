// @ts-check
// The chart kit's pure core (1.5, phase 2c; docs/ux-redesign/06-component-architecture.md §1.6): what every time-series drawing needs and what used to be written twice
// (viewer/chart.js and analysis-chart.js): number and text helpers, round ticks, a linear scale, the polyline of measured samples, the nearest sample, the phase spans and a
// plain-words summary of a curve for screen readers. Pure functions: no DOM, no network (tests/run-charts-core.mjs).
//
// The rule of the kit: it draws the numbers it is given. A path point is the sample's own (time, value) through the scale, rounded to 0.1 px; nothing is smoothed,
// interpolated or invented, a missing value is a gap and never a zero, and a very long series is thinned only for DRAWING (every k-th point and always the last one;
// no figure is ever computed from the thinned points).

import { esc } from '../util.js';
export { esc };
export const finite = v => typeof v === 'number' && Number.isFinite(v);
export const r1 = v => Math.round(v * 10) / 10;

/** Round tick values from min to max (about `count` of them). */
export function niceTicks(min, max, count = 5) {
  if (!finite(min) || !finite(max)) return [];
  if (max <= min) max = min + 1;
  const raw = (max - min) / Math.max(1, count - 1), pow = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * pow).find(s => s >= raw) ?? 10 * pow;
  const out = [];
  for (let v = Math.ceil(min / step - 1e-9) * step; v <= max + 1e-9; v += step) out.push(Math.round(v / step) * step + 0);   // + 0: no -0
  return out;
}

/** A linear scale: the domain [d0, d1] onto [r0, r1] (a flat domain maps by 1, never divides by zero). */
export const linearScale = (d0, d1, r0, r1) => v => r0 + ((v - d0) / ((d1 - d0) || 1)) * (r1 - r0);

/**
 * The polyline of [t, value] points through the scales x and y: { d, kept, total, decimated }. Points whose value is not a finite number are left out (a gap, never a zero).
 * Up to `maxPoints` points every one is drawn; beyond that every k-th and always the last (k = ceil(n / maxPoints)), for drawing only. Fewer than two points: no path.
 */
export function linePath(points, x, y, { maxPoints = 900 } = {}) {
  const pts = points.filter(p => finite(p[1]));
  if (pts.length < 2) return { d: '', kept: [], total: pts.length, decimated: false };
  const k = Math.ceil(pts.length / maxPoints), kept = pts.filter((_, i) => i % k === 0 || i === pts.length - 1);
  return { d: kept.map((p, i) => `${i ? 'L' : 'M'}${r1(x(p[0]))},${r1(y(p[1]))}`).join(' '), kept, total: pts.length, decimated: kept.length < pts.length };
}

/** The path string of one curve of a sample list: get(sample) is the value, the time is sample.time_s. */
export const samplePath = (samples, get, x, y, maxPoints = 900) => linePath(samples.map(s => [s.time_s, get(s)]), x, y, { maxPoints }).d;

/** The sample nearest to time t (the first of two equally near ones). */
export const nearestSample = (samples, t) => samples.reduce((best, s) => Math.abs(s.time_s - t) < Math.abs(best.time_s - t) ? s : best, samples[0]);

/** The phase spans from the transition marks ({ time_s, phase_name }): [{ index, name, t0, t1 }]; the last one ends at tEnd. Marks without a finite time are ignored. */
export function phaseSpans(marks, tEnd) {
  const list = (marks ?? []).filter(m => finite(m.time_s)).sort((a, b) => a.time_s - b.time_s);
  return list.map((m, i) => ({ index: i, name: m.phase_name || `Phase ${i + 1}`, t0: m.time_s, t1: list[i + 1]?.time_s ?? tEnd }));
}

/**
 * A summary of curves in plain words, for a chart's aria-label: "160 samples over 39.9 s. Pressure (measured): max 9.1 bar, last 5.2 bar. ..."
 * defs = [{ label, unit, get }]; a curve without a single finite value is left out (not reported as zero).
 */
export function summarize(samples, defs) {
  const list = (samples ?? []).filter(s => finite(s.time_s));
  if (!list.length) return 'No data.';
  const parts = [`${list.length} samples over ${r1(list[list.length - 1].time_s - list[0].time_s)} s.`];
  for (const d of defs) {
    const v = list.map(d.get).filter(finite);
    if (v.length) parts.push(`${d.label}: max ${r1(Math.max(...v))} ${d.unit}, last ${r1(v[v.length - 1])} ${d.unit}.`);
  }
  return parts.join(' ');
}
