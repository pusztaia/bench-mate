// @ts-check
// The Analysis page's drawings, as SVG markup (pure functions: no DOM, no network; tests/run-analysis-engine.mjs).
//   frameSvg    one curve of up to four shots on one time axis, the middle half of their group as a band behind them
//   stripSvg    one figure: a dot per shot of the group, the picked ones as letters
//   trendSvg    one figure shot by shot, oldest at the left
//   dotsSvg     the execution scores of a profile's shots
//   sparkSvg    the small pressure curve of a list row
// Colours are classes (shot-analysis.css, --gm-* tokens), so both themes work and nothing is hard-coded here.
import { finite, esc, r1, niceTicks } from './charts/core.js';
import { quantile, FIGURES } from './analysis-engine.js';

export const LETTERS = ['A', 'B', 'C', 'D'];
export const CURVES = [{ key: 'p', name: 'Pressure', short: 'Pressure', unit: 'bar' }, { key: 'f', name: 'Pump flow', short: 'Flow', unit: 'ml/s' }, { key: 'w', name: 'In the cup', short: 'Cup', unit: 'g' }, { key: 't', name: 'Temperature', short: 'Temp.', unit: '°C' }];
export const BAND_FROM = 5;   // shots of a group before its middle half is drawn; fewer are thin lines of their own
const L = 32, R = 14, T = 12, B = 22;   // the frame's margins

const day = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }); };
const mark = (i, x, y) => `<g class="an-mark an-${LETTERS[i]}"><circle cx="${r1(x)}" cy="${r1(y)}" r="9"/><text x="${r1(x)}" y="${r1(y + 4.2)}">${LETTERS[i]}</text></g>`;
/** A half-second curve as a path; a missing reading is a gap. */
function linePath(values, X, Y) {
  let out = '', on = false;
  values.forEach((v, i) => { if (!finite(v)) { on = false; return; } out += `${on ? 'L' : 'M'}${r1(X(i / 2))},${r1(Y(v))}`; on = true; });
  return out;
}
/** Dots side by side when they would lie on each other: above and below the line in turn. */
function pile(xs, y, step, room, cls = 'an-dot') {
  const seen = new Map();
  return xs.map(x => { const k = Math.round(x / 5), n = (seen.get(k) || 0) + 1; seen.set(k, n); return `<circle class="${cls}" cx="${r1(x)}" cy="${r1(y + (n % 2 ? -1 : 1) * Math.min(room, Math.floor(n / 2) * step))}" r="3.4"/>`; }).join('');
}

/** The end of the time axis: the longest picked shot, or a usual one of the group when that is longer. */
export const timeEnd = (picks, group) => Math.max(10, ...picks.map(d => d.c.p.length / 2), (group.length >= BAND_FROM ? quantile(group.map(d => d.c.p.length / 2), 0.5) : Math.max(0, ...group.map(d => d.c.p.length / 2))) ?? 0) + 1;
/** The second under the pixel x of a frame of this width, to the half second. */
export const secondAt = (x, width, tMax) => Math.max(0, Math.min(tMax, Math.round((x - L) / (width - L - R) * tMax * 2) / 2));
export const xOf = (t, width, tMax) => L + t / tMax * (width - L - R);

/** picks and group: compactShot() of the picked shots and of the others (group without the picked ones is fine: it is only the background). */
export function frameSvg(curve, picks, group, { width, height, tMax }) {
  const k = curve.key, wide = group.length >= BAND_FROM, band = [];
  if (wide) for (let i = 0; i <= tMax * 2; i++) { const at = group.map(d => d.c[k][i]).filter(finite); if (at.length >= group.length / 2) band.push([i / 2, quantile(at, 0.25), quantile(at, 0.75)]); }
  const seen = [...picks, ...(wide ? [] : group)].flatMap(d => d.c[k]).filter(finite).concat(band.flatMap(b => [b[1], b[2]]));
  if (!seen.length) return `<p class="an-none">No ${esc(curve.name.toLowerCase())} was recorded.</p>`;
  const warm = k === 't', lo = warm ? Math.floor(Math.min(...seen)) - 0.5 : 0, hi = warm ? Math.ceil(Math.max(...seen)) + 0.5 : Math.max(...seen, 1) * 1.08;
  const X = t => xOf(t, width, tMax), Y = v => height - B - (v - lo) / (hi - lo) * (height - T - B);
  let out = niceTicks(lo, hi, 4).filter(v => v <= hi).map(v => `<line class="an-grid" x1="${L}" x2="${width - R}" y1="${r1(Y(v))}" y2="${r1(Y(v))}"/><text x="${L - 7}" y="${r1(Y(v) + 4)}" text-anchor="end">${v}</text>`).join('');
  const every = tMax > 90 ? 30 : tMax > 60 ? 20 : 10;
  for (let t = 0; t <= tMax; t += every) out += `<text x="${r1(X(t))}" y="${height - 4}" text-anchor="${t ? 'middle' : 'start'}">${t} s</text>`;
  if (band.length) out += `<path class="an-band" d="M${band.map(b => `${r1(X(b[0]))},${r1(Y(b[2]))}`).join('L')}L${band.reverse().map(b => `${r1(X(b[0]))},${r1(Y(b[1]))}`).join('L')}Z"/>`;
  else out += group.map(d => `<path class="an-other" d="${linePath(d.c[k], X, Y)}"/>`).join('');
  out += picks.map((d, i) => `<path class="an-line an-${LETTERS[i]}" d="${linePath(d.c[k], X, Y)}"/>`).reverse().join('');   // A on top
  // the letters at the ends of the lines, moved apart where the ends meet
  const ends = picks.flatMap((d, i) => { const at = d.c[k].findLastIndex(finite); return at < 0 ? [] : [{ i, x: Math.min(X(at / 2) + 4, width - 10), y: Y(d.c[k][at]) }]; }).sort((a, b) => a.y - b.y);
  ends.forEach((e, j) => { for (const o of ends.slice(0, j)) if (Math.abs(o.x - e.x) < 20 && Math.abs(o.y - e.y) < 20) e.y = o.y + 20; });
  const over = Math.max(0, ...ends.map(e => e.y - (height - B - 2)));
  out += ends.map(e => mark(e.i, e.x, e.y - over)).join('');
  return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(curve.name)} of the picked shots over time">${out}<line class="an-cursor" y1="${T}" y2="${height - B}"/></svg>`;
}

/** One figure on a line: values = the picked shots', all = the group's (the picked ones among them). */
export function stripSvg(f, values, all, width, height = 36) {
  const seen = [...values, ...all].filter(finite), y = height / 2;
  if (!seen.length) return '<svg aria-hidden="true"></svg>';
  const span = Math.max(...seen) - Math.min(...seen), pad = Math.max(span * 0.04, f.min / 2), lo = Math.min(...seen) - pad, hi = Math.max(...seen) + pad, X = v => 12 + (v - lo) / (hi - lo) * (width - 24);
  let out = `<line class="an-axis" x1="4" x2="${width - 4}" y1="${y}" y2="${y}"/>`;
  if (all.filter(finite).length >= BAND_FROM) { const a = X(quantile(all, 0.25)), b = X(quantile(all, 0.75)); out += `<rect class="an-band" x="${r1(a - 4)}" width="${r1(b - a + 8)}" y="3" height="${height - 6}" rx="8"/>`; }
  out += pile(all.filter(finite).map(X), y, 5, 12);
  const marks = values.map((v, i) => ({ i, x: finite(v) ? X(v) : null })).filter(m => m.x !== null).sort((a, b) => a.x - b.x);
  marks.forEach((m, j) => { if (j && m.x - marks[j - 1].x < 19) m.x = marks[j - 1].x + 19; });
  const over = Math.max(0, ...marks.map(m => m.x - (width - 10)));
  return `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">${out}${marks.map(m => mark(m.i, m.x - over, y)).join('')}</svg>`;
}

/** points = [{ at (ISO time), v, pick (0 to 3, or -1) }], oldest first; fewer than two numbers: ''. */
export function trendSvg(f, points, width, height = 170) {
  const list = points.filter(p => finite(p.v)), v = list.map(p => p.v);
  if (list.length < 2) return '';
  const top = Math.max(...v), low = Math.min(...v), pad = Math.max((top - low) * 0.12, f.min / 2), X = i => 38 + i / (list.length - 1) * (width - 56), Y = n => height - 26 - (n - low + pad) / (top - low + 2 * pad) * (height - 40);
  const a = Y(quantile(v, 0.25)), b = Y(quantile(v, 0.75)), said = [low, quantile(v, 0.5), top].filter((n, i, s) => !i || Y(s[i - 1]) - Y(n) > 14);
  return `<svg height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(f.name)} shot by shot, oldest at the left"><rect class="an-band" x="32" width="${width - 44}" y="${r1(b - 2)}" height="${r1(a - b + 4)}" rx="6"/>`
    + said.map(n => `<text x="26" y="${r1(Y(n) + 4)}" text-anchor="end">${n.toFixed(f.d)}</text>`).join('') + `<path class="an-join" d="M${list.map((p, i) => `${r1(X(i))},${r1(Y(p.v))}`).join('L')}"/>`
    + list.map((p, i) => (p.pick >= 0 ? '' : `<circle class="an-dot strong" cx="${r1(X(i))}" cy="${r1(Y(p.v))}" r="4"/>`)).join('') + list.map((p, i) => (p.pick >= 0 ? mark(p.pick, X(i), Y(p.v)) : '')).join('')
    + `<text x="38" y="${height - 4}">${esc(day(list[0].at))}</text><text x="${width - 18}" y="${height - 4}" text-anchor="end">${esc(day(list[list.length - 1].at))}</text></svg>`;
}

/** Scores on a line from `low` to 100, and their average as a stroke from three shots on. */
export function dotsSvg(scores, avg, low, width) {
  const X = v => 6 + (v - low) / (100 - low) * (width - 12), known = scores.filter(finite);
  return `<svg viewBox="0 0 ${width} 36" aria-hidden="true"><line class="an-axis" x1="2" x2="${width - 2}" y1="18" y2="18"/>${pile(known.map(X), 18, 4, 14, 'an-dot strong')}${known.length > 2 ? `<line class="an-avg" x1="${r1(X(avg))}" x2="${r1(X(avg))}" y1="4" y2="32"/>` : ''}</svg>`;
}

/** The row's own small pressure curve (row.curve.p, shot_list.py), on the scale of the list (top = its highest pressure). */
export function sparkSvg(row, top) {
  const p = row.curve?.p ?? [];
  return `<svg viewBox="0 0 64 34" preserveAspectRatio="none" aria-hidden="true">${p.length > 1 ? `<path class="an-spark" d="M${p.map((v, i) => `${r1(i / (p.length - 1) * 64)},${r1(32 - Math.min(v / top, 1) * 30)}`).join('L')}"/>` : ''}</svg>`;
}

/** A figure's value in words: [number, unit]; '–' when it is not known. */
export const sayFigure = (f, v) => (!finite(v) ? ['–', ''] : f.key === 'ratio' ? [`1:${v.toFixed(2)}`, ''] : [f.key === 'grind' ? String(r1(v)) : v.toFixed(f.d), f.unit]);
export const figureOf = key => FIGURES.find(f => f.key === key);
