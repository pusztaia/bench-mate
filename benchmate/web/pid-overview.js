// @ts-check
// Diagnose -> PID, the top of the view: the last heat-up under the machine's PID drawn against one of another PID, and a short row per PID (overshoot, settle).
// Pure functions (pid-page.js draws them, tests/run-pid-overview.mjs checks them). Read only: nothing here is written to the machine.
import { canonPid, isCoolDown } from './pid-advice.js';
import { esc } from './util.js';

export const ROWS = 4;            // the PIDs with a row of their own; every figure of every PID is in the table under them
const FROM_BELOW_C = 12;          // the curves are laid over each other from here under the target: a cold and a warm start meet there
const DRAWN_S = 420;
const fin = v => typeof v === 'number' && Number.isFinite(v);
const median = values => { const v = values.filter(fin).sort((a, b) => a - b); if (!v.length) return null; const m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
const short = n => String(+(+n).toPrecision(3));
export const pidName = pid => (canonPid(pid) || '').split(',').map(short).join(' / ');
const day = iso => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

/** A kept heat-up curve as [[seconds, °C from the target], ...] from FROM_BELOW_C under the target on; null when it started warmer or is too short. */
export function alignCurve(rec) {
  const cols = rec?.columns || [], t = cols.indexOf('t_s'), c = cols.indexOf('ct'), target = rec?.target_c;
  if (t < 0 || c < 0 || !fin(target)) return null;
  const pts = (rec.samples || []).filter(r => fin(r[t]) && fin(r[c])), from = pts.findIndex(r => r[c] >= target - FROM_BELOW_C);
  if (from < 1) return null;
  const out = pts.slice(from).map(r => [r[t] - pts[from][t], r[c] - target]).filter(p => p[0] <= DRAWN_S);
  return out.length > 1 ? out : null;
}

/** One entry per PID, the machine's own first, then the newest: { pid, now, n, overshoot, settle, last: { heatup, curve } | null }. curves: Map started_at_utc -> curve record. */
export function pidEntries(heatups, curves, nowPid) {
  const by = new Map(), now = canonPid(nowPid);
  for (const h of heatups || []) { const k = canonPid(h.pid); if (k && !isCoolDown(h)) (by.get(k) ?? by.set(k, []).get(k)).push(h); }
  const entries = [...by].reverse().map(([pid, list]) => {
    let last = null;
    for (const h of list) { const curve = alignCurve(curves?.get(h.started_at_utc)); if (curve) last = { heatup: h, curve }; }   // oldest first: the newest stays
    return { pid, now: pid === now, n: list.length, overshoot: median(list.map(h => h.overshoot_c)), settle: median(list.map(h => h.settle_s)), last };
  });
  return entries.sort((a, b) => Number(b.now) - Number(a.now));
}

/** The PID drawn beside the machine's own: the chosen one, else the one with the most heat-ups among the rows; null when none has a curve. */
export function comparedWith(entries, chosen) {
  const can = entries.slice(0, ROWS).filter(e => !e.now && e.last);
  return can.find(e => e.pid === chosen) || can.reduce((a, b) => (!a || b.n > a.n ? b : a), /** @type {any} */ (null));
}

/** The two curves on one chart, in °C from their own target; '' without a curve. */
export function heatSvg(now, other, width = 720) {
  const lines = [[other, 'other'], [now, 'now']].filter(([e]) => e?.last);
  if (!lines.length) return '';
  const all = lines.flatMap(([e]) => e.last.curve), W = Math.max(280, Math.round(width)), H = W < 500 ? 230 : 280, L = 44, T = 14, B = 28;
  const top = Math.max(2, ...all.map(p => p[1])) + 1, low = -FROM_BELOW_C, end = Math.max(60, ...all.map(p => p[0]));
  const x = t => L + t / end * (W - L), y = c => T + (top - c) / (top - low) * (H - T - B);
  const minutes = Array.from({ length: Math.floor(end / 60) }, (_, i) => i + 1);
  return `<svg class="dg-plot pid-over" viewBox="0 0 ${W} ${H}" role="img" aria-label="${lines.map(([e, k]) => `${k === 'now' ? 'The last heat-up under the PID now' : `A heat-up under ${esc(pidName(e.pid))}`}: ${fin(e.last.heatup.overshoot_c) ? e.last.heatup.overshoot_c.toFixed(1) : 'unknown'} °C over the target`).reverse().join('. ')}">`
    + [5, -5, -10].filter(c => c < top).map(c => `<line class="grid" x1="${L}" x2="${W}" y1="${y(c).toFixed(1)}" y2="${y(c).toFixed(1)}"/><text x="0" y="${(y(c) + 4).toFixed(1)}">${c > 0 ? '+' : '−'}${Math.abs(c)} °C</text>`).join('')
    + `<rect class="band" x="${L}" width="${W - L}" y="${y(1).toFixed(1)}" height="${(y(-1) - y(1)).toFixed(1)}"/><line class="target" x1="${L}" x2="${W}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/><text x="0" y="${(y(0) + 4).toFixed(1)}">Target</text>`
    + lines.map(([e, k]) => `<path class="${k}" d="${e.last.curve.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join('')}"/>`).join('')
    + minutes.map(m => `<text x="${x(m * 60).toFixed(1)}" y="${H - 6}" text-anchor="${x(m * 60) > W - 20 ? 'end' : 'middle'}">${m} min</text>`).join('') + '</svg>';
}

const over = e => `${day(e.last.heatup.started_at_utc)}: ${fin(e.last.heatup.overshoot_c) ? `${e.last.heatup.overshoot_c.toFixed(1)} °C over the target` : 'overshoot not known'}`;
export function heatKeyHtml(now, other) {
  return (now?.last ? `<span class="now">Now, ${esc(over(now))}</span>` : '<span class="now">Now: no curve from a colder start is kept under this PID yet</span>')
    + (other ? `<span class="other">${esc(pidName(other.pid))}, ${esc(over(other))}</span>` : '');
}

/** The rows; one whose curve is kept is a button that lays it on the chart. */
export function pidRowsHtml(entries, compared) {
  const rows = entries.slice(0, ROWS), most = k => Math.max(1, ...rows.map(e => e[k] || 0));
  const bar = (v, max, text, cls) => (fin(v) ? `<span class="pid-bar ${cls}">${text}<i style="width:${Math.round(v / max * 100)}%"></i></span>` : '<span>–</span>');
  return `<div class="pid-rows"><div class="pid-row head"><span>Kp / Ki / Kd / Kff</span><span>Heat-ups</span><span>Over the target</span><span>Time to settle</span></div>${rows.map(e => {
    const pick = !e.now && e.last, tag = pick ? 'button' : 'div';
    return `<${tag} class="pid-row${e.now ? ' now' : ''}"${pick ? ` type="button" data-pid="${esc(e.pid)}" aria-pressed="${e.pid === compared?.pid}"` : ''}><span><b>${esc(pidName(e.pid))}</b>${e.now ? '<small>On the machine now</small>' : pick ? '' : '<small>no curve kept</small>'}</span><span>${e.n}</span>`
      + `${bar(e.overshoot, most('overshoot'), `${e.overshoot?.toFixed(1)} °C`, 'temp')}${bar(e.settle, most('settle'), `${Math.round(e.settle ?? 0)} s`, '')}</${tag}>`;
  }).join('')}</div>`;
}
