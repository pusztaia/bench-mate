// @ts-check
// What an AI-proposed profile changes, as a picture (Explain this shot): the profile as it is now (dashed) and as proposed (solid) on one
// chart, pressure and flow over time, the phases the proposal touches marked, and the figures that move. Pure (no DOM, no colours of its
// own: the SVG takes the page's --gm-* tokens through inline styles, so it follows the theme without a redraw); tested in tests/run-tests.mjs.
// A curve is what profile-engine.js buildCurveFromJsonPhases gives: [{ t, p, fl }].

import { esc } from './util.js';
const W = 760, H = 250, L = 40, R = 16, T = 26, B = 30;
const MAX_P = 12, MAX_F = 9;
const num = v => String(+Number(v).toFixed(1));

/** The figures of a curve: how long it runs and its highest pressure and flow. */
export function curveFacts(curve) {
  const pts = Array.isArray(curve) ? curve : [];
  return {
    total_s: pts.length ? Math.max(...pts.map(p => p.t)) : 0,
    peak_pressure: pts.length ? Math.max(...pts.map(p => p.p)) : 0,
    peak_flow: pts.length ? Math.max(...pts.map(p => p.fl)) : 0,
  };
}

/** The figures that move between two curves: [{ label, from, to, unit, changed }] (all three, so what stays is visible too). */
export function diffFacts(before, after) {
  const a = curveFacts(before), b = curveFacts(after);
  return [
    { label: 'Total time', from: num(a.total_s), to: num(b.total_s), unit: 's', changed: num(a.total_s) !== num(b.total_s) },
    { label: 'Peak pressure', from: num(a.peak_pressure), to: num(b.peak_pressure), unit: 'bar', changed: num(a.peak_pressure) !== num(b.peak_pressure) },
    { label: 'Peak flow', from: num(a.peak_flow), to: num(b.peak_flow), unit: 'ml/s', changed: num(a.peak_flow) !== num(b.peak_flow) },
  ];
}

/** The chart as an SVG string. `phases`: the proposed profile's phases (their widths on the time axis);
 *  `applied`: what applyProposal changed ([{ phase }], counted from 1). '' when there is nothing to draw. */
export function compareSvg({ before, after, phases = [], applied = [] }) {
  if (!Array.isArray(before) || !before.length || !Array.isArray(after) || !after.length) return '';
  const maxT = Math.max(1, ...before.map(p => p.t), ...after.map(p => p.t));
  const PW = W - L - R, PH = H - T - B;
  const X = t => L + t / maxT * PW, YP = p => T + (1 - Math.min(Math.max(p, 0), MAX_P) / MAX_P) * PH, YF = f => T + (1 - Math.min(Math.max(f, 0), MAX_F) / MAX_F) * PH;
  const touched = new Set((applied || []).map(a => a.phase));
  const line = 'stroke:var(--gm-line)', faint = 'fill:var(--gm-faint);font-size:10px';
  let out = `<svg class="dx-diff-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="The profile now (dashed) and as proposed (solid): pressure and flow over time">`;
  for (const v of [0, 3, 6, 9, 12]) out += `<line x1="${L}" y1="${YP(v).toFixed(1)}" x2="${W - R}" y2="${YP(v).toFixed(1)}" style="${line}"/><text x="${L - 6}" y="${(YP(v) + 3).toFixed(1)}" text-anchor="end" style="${faint}">${v}</text>`;
  for (const f of [0, .25, .5, .75, 1]) out += `<text x="${(L + f * PW).toFixed(1)}" y="${H - 10}" text-anchor="middle" style="${faint}">${Math.round(maxT * f)}s</text>`;
  let t = 0;
  (phases || []).forEach((ph, i) => {
    const d = Math.max(0, Number(ph.duration) || 0), x = X(t), w = Math.max(0, X(t + d) - x), n = i + 1;
    if (touched.has(n)) out += `<rect class="dx-diff-band" data-phase="${n}" x="${x.toFixed(1)}" y="${T}" width="${w.toFixed(1)}" height="${PH}" style="fill:var(--gm-accent);opacity:.16"><title>${esc(`${n}. ${ph.name || ''}`)}: changed</title></rect>`;
    if (i) out += `<line x1="${x.toFixed(1)}" y1="${T - 4}" x2="${x.toFixed(1)}" y2="${H - B}" style="stroke:var(--gm-faint);stroke-opacity:.45"/>`;
    out += `<text x="${(x + 4).toFixed(1)}" y="${T - 9}" style="fill:${touched.has(n) ? 'var(--gm-accent)' : 'var(--gm-faint)'};font-size:10px;font-weight:600">${n}<title>${esc(`${n}. ${ph.name || ''}`)}</title></text>`;
    t += d;
  });
  const path = (curve, fn) => curve.map((p, i) => `${i ? 'L' : 'M'}${X(p.t).toFixed(1)},${fn(p).toFixed(1)}`).join(' ');
  const draw = (curve, cls, extra, width) => ['p', 'fl'].map(k =>
    `<path class="${cls}" d="${path(curve, k === 'p' ? p => YP(p.p) : p => YF(p.fl))}" fill="none" style="stroke:var(--gm-${k === 'p' ? 'pressure' : 'flow'});stroke-width:${width};${extra}"/>`).join('');
  out += draw(before, 'dx-diff-now', 'stroke-opacity:.55;stroke-dasharray:5 4', 2);
  out += draw(after, 'dx-diff-new', 'stroke-linejoin:round;stroke-linecap:round', 3);
  return out + '</svg>';
}
