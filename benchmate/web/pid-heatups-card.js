// @ts-check
// The "Last 20 heat-ups" card of Diagnose -> PID: one row per settled heat-up (newest first) with the PID in effect and how it went; a row opens the
// temperature curve of that heat-up (target line, heater power below). Pure HTML builder; the page decides when to load and keeps the state.
// Colours are tokens (styles in diagnose.css, .pid-heat*). Read only: nothing here is written to the machine.
import { canonPid, isCoolDown } from './pid-advice.js';
import { esc } from './util.js';

export const HEATUPS_SHOWN = 20;
export const COMPARE_MAX = 4;   // heat-ups drawn together (the categorical colours --gm-cat-1..4)
const fin = v => typeof v === 'number' && Number.isFinite(v);
const num = (v, d = 1, unit = '') => (fin(v) ? `${v.toFixed(d)}${unit}` : '–');
const COLS = ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr'];

/** "58.397,1.027,249.055,0.83" -> { short: "58.4 · 1.03 · 249", full: "Kp 58.4 · Ki 1.03 · Kd 249 · Kff 0.83" }; null when it is no PID. */
export function pidShort(pid) {
  const c = canonPid(pid);
  if (!c) return null;
  const [kp, ki, kd, kff] = c.split(',').map(Number);
  const a = [num(kp, 1), num(ki, 2), num(kd, kd >= 100 ? 0 : 1)];
  return { short: a.join(' · '), full: `Kp ${a[0]} · Ki ${a[1]} · Kd ${a[2]} · Kff ${num(kff, 2)}` };
}

/** The curve record ({ columns, samples: [[t_s, ct, tt, hp, ...]], target_c }) as an SVG: the temperature and its target above, the heater % below; null without 2 usable rows. */
export function curveSvg(rec) {
  const cols = Array.isArray(rec?.columns) && rec.columns.length ? rec.columns : COLS;
  const [it, ic, ig, ih] = ['t_s', 'ct', 'tt', 'hp'].map(k => cols.indexOf(k));
  if (it < 0 || ic < 0) return null;
  const pts = (rec?.samples || []).filter(r => Array.isArray(r) && fin(r[it]) && fin(r[ic]));
  if (pts.length < 2) return null;
  const tMax = Math.max(pts[pts.length - 1][it], 1);
  const temps = pts.map(r => r[ic]).concat(pts.map(r => r[ig]).filter(fin));
  const lo = Math.min(...temps), hi = Math.max(...temps);
  const W = 340, H = 170, PX = 34, PR = 6, TOP = 8, TEMP_H = 110, HP_TOP = 130, HP_H = 28;
  const x = t => PX + (t / tMax) * (W - PX - PR);
  const yT = v => TOP + TEMP_H - ((v - lo) / ((hi - lo) || 1)) * TEMP_H;
  const yH = v => HP_TOP + HP_H - (Math.max(0, Math.min(100, v)) / 100) * HP_H;
  const path = (f, get) => pts.filter(r => fin(get(r))).map((r, i) => `${i ? 'L' : 'M'}${x(r[it]).toFixed(1)},${f(get(r)).toFixed(1)}`).join(' ');
  const target = ig >= 0 && pts.some(r => fin(r[ig])) ? `<path class="target" d="${path(yT, r => r[ig])}"/>` : '';
  const heater = ih >= 0 && pts.some(r => fin(r[ih])) ? `<path class="heater" d="${path(yH, r => r[ih])}"/><text x="2" y="${HP_TOP + 10}">hp</text><text x="2" y="${HP_TOP + HP_H}">%</text>` : '';
  return `<svg class="pid-heat-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Temperature of the heat-up, ${Math.round(lo)} to ${Math.round(hi)} °C over ${Math.round(tMax)} s, with the target and the heater power">`
    + `<path class="grid" d="M${PX},${TOP}H${W - PR}M${PX},${TOP + TEMP_H}H${W - PR}M${PX},${HP_TOP}H${W - PR}M${PX},${HP_TOP + HP_H}H${W - PR}"/>`
    + `${target}<path class="meas" d="${path(yT, r => r[ic])}"/>${heater}`
    + `<text x="2" y="${TOP + 4}">${hi.toFixed(0)}</text><text x="2" y="${TOP + TEMP_H + 4}">${lo.toFixed(0)}</text><text x="${W - PR}" y="${H - 1}" text-anchor="end">${Math.round(tMax)} s</text></svg>`;
}

/**
 * Several heat-up curves on one chart, from the start of each (seconds on the shared axis): the temperature above (each with its target, dashed, in its
 * colour), the heater power below. items: [{ rec (curve record or undefined), n (1-4: the colour) }]; null when no curve is drawable.
 */
export function compareSvg(items) {
  const lines = [];
  for (const { rec, n } of items) {
    const cols = Array.isArray(rec?.columns) && rec.columns.length ? rec.columns : COLS;
    const [it, ic, ig, ih] = ['t_s', 'ct', 'tt', 'hp'].map(k => cols.indexOf(k));
    const pts = it < 0 || ic < 0 ? [] : (rec?.samples || []).filter(r => Array.isArray(r) && fin(r[it]) && fin(r[ic]));
    if (pts.length >= 2) lines.push({ n, pts, it, ic, ig, ih });
  }
  if (!lines.length) return null;
  const tMax = Math.max(1, ...lines.map(l => l.pts[l.pts.length - 1][l.it]));
  const temps = lines.flatMap(l => l.pts.map(r => r[l.ic]).concat(l.ig >= 0 ? l.pts.map(r => r[l.ig]).filter(fin) : []));
  const lo = Math.min(...temps), hi = Math.max(...temps);
  const W = 460, H = 250, PX = 34, PR = 6, TOP = 8, TEMP_H = 160, HP_TOP = 190, HP_H = 44;
  const x = t => PX + (t / tMax) * (W - PX - PR);
  const yT = v => TOP + TEMP_H - ((v - lo) / ((hi - lo) || 1)) * TEMP_H;
  const yH = v => HP_TOP + HP_H - (Math.max(0, Math.min(100, v)) / 100) * HP_H;
  const path = (l, f, get) => l.pts.filter(r => fin(get(r))).map((r, i) => `${i ? 'L' : 'M'}${x(r[l.it]).toFixed(1)},${f(get(r)).toFixed(1)}`).join(' ');
  const paths = lines.map(l => `<path class="c${l.n} meas" d="${path(l, yT, r => r[l.ic])}"/>`
    + (l.ig >= 0 && l.pts.some(r => fin(r[l.ig])) ? `<path class="c${l.n} target" d="${path(l, yT, r => r[l.ig])}"/>` : '')).join('');
  const heaters = lines.filter(l => l.ih >= 0 && l.pts.some(r => fin(r[l.ih]))).map(l => `<path class="c${l.n} heater" d="${path(l, yH, r => r[l.ih])}"/>`).join('');
  return `<svg class="pid-cmp-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${lines.length} heat-ups compared: temperature ${Math.round(lo)} to ${Math.round(hi)} °C and heater power over ${Math.round(tMax)} s from each start">`
    + `<path class="grid" d="M${PX},${TOP}H${W - PR}M${PX},${TOP + TEMP_H}H${W - PR}M${PX},${HP_TOP}H${W - PR}M${PX},${HP_TOP + HP_H}H${W - PR}"/>`
    + `${paths}${heaters}<text x="2" y="${TOP + 4}">${hi.toFixed(0)}</text><text x="2" y="${TOP + TEMP_H + 4}">${lo.toFixed(0)}</text>`
    + `<text x="2" y="${HP_TOP + 10}">hp %</text><text x="${W - PR}" y="${H - 1}" text-anchor="end">${Math.round(tMax)} s</text></svg>`;
}

/** The compare panel: the chart and a legend (colour, time, PID, step, overshoot). `chosen`: the ticked heat-ups, oldest tick first. */
function comparePanel(chosen, ctx) {
  const items = chosen.map((h, i) => ({ h, n: i + 1, rec: ctx.curves?.get(h.started_at_utc) }));
  const svg = ctx.phase === 'done' || items.some(i => i.rec) ? compareSvg(items) : null;
  const note = ctx.phase === 'loading' || ctx.phase === 'idle' ? 'Reading the heat-up curves…' : 'None of the ticked heat-ups has a curve (only the newest are kept).';
  const legend = items.map(({ h, n, rec }) => {
    const pid = pidShort(h.pid);
    return `<li><i class="pid-cmp-sw c${n}" aria-hidden="true"></i><b>${esc(ctx.when ? ctx.when(h.started_at_utc) : h.started_at_utc)}</b> `
      + `<span>${pid ? esc(pid.short) : '–'} · ${num(h.start_c, 0)} → ${num(h.target_c, 0)} °C · overshoot ${isCoolDown(h) ? '–' : num(h.overshoot_c, 1, ' °C')} · settle ${isCoolDown(h) ? '–' : num(h.settle_s, 0, ' s')}${rec ? '' : ' · no curve kept'}</span></li>`;
  }).join('');
  return `<div class="pid-cmp-panel" id="pidCompare">${svg || `<p class="pid-note">${note}</p>`}<ul class="pid-cmp-legend">${legend}</ul>`
    + '<p class="pid-note">Each curve starts at its own start (the axis is seconds from there); the dashed line of a colour is its target, the lines below are the heater power.</p></div>';
}

function curveRow(h, ctx) {
  const rec = ctx.curves?.get(h.started_at_utc);
  let body;
  if (rec) body = curveSvg(rec) || '<p class="pid-note">The curve of this heat-up is too short to draw.</p>';
  else if (ctx.phase === 'loading' || ctx.phase === 'idle') body = '<p class="pid-note">Reading the heat-up curves…</p>';
  else if (ctx.phase === 'error') body = `<p class="pid-note">The heat-up curves could not be read: ${esc(ctx.error || '')}.</p>`;
  else body = '<p class="pid-note">No curve is kept for this heat-up (only the newest are).</p>';
  return `<tr class="pid-heat-curve"><td colspan="9">${body}</td></tr>`;
}

function row(h, ctx) {
  const open = ctx.selected && ctx.selected === h.started_at_utc;
  const cool = isCoolDown(h), pid = pidShort(h.pid);
  const when = esc(ctx.when ? ctx.when(h.started_at_utc) : h.started_at_utc);
  const ticked = (ctx.compare || []).includes(h.started_at_utc), full = (ctx.compare || []).length >= COMPARE_MAX;
  const main = `<tr${open ? ' class="open"' : ''}><td class="pid-cmp-cell"><label class="pid-cmp-box" title="Tick to compare (up to ${COMPARE_MAX})"><input type="checkbox" data-cmp="${esc(h.started_at_utc)}"${ticked ? ' checked' : ''}${!ticked && full ? ' disabled' : ''} aria-label="Compare the heat-up of ${when}"></label></td><th scope="row"><span class="pid-when"><button class="pid-heat-btn" type="button" data-heat="${esc(h.started_at_utc)}" aria-expanded="${open ? 'true' : 'false'}">${when}</button>${cool ? '<span class="pid-note" title="Cooled down from a higher temperature: no overshoot to read">cool-down</span>' : ''}</span></th>`
    + `<td${pid ? ` title="${esc(pid.full)}"` : ''}>${esc(pid?.short || '–')}</td>`
    + `<td>${num(h.start_c, 0)} → ${num(h.target_c, 0)} °C</td>`
    + `<td>${cool ? '–' : num(h.overshoot_c, 1, ' °C')}</td><td>${cool ? '–' : num(h.settle_s, 0, ' s')}</td><td>${num(h.total_s, 0, ' s')}</td>`
    + `<td>${cool ? '–' : num(h.hp_saturated_s, 0, ' s')}</td><td>${num(h.rest?.p2p, 1, ' °C')}</td></tr>`;
  return open ? main + curveRow(h, ctx) : main;
}

/** { heatups (oldest first, as heatups.json), curves (Map started_at_utc -> curve record), phase ('idle'|'loading'|'error'|'done'), error, open, selected, compare (ticked started_at_utc, in tick order), comparing, when(iso) } -> the card's HTML. */
export function heatupsCardHtml(ctx) {
  const rows = (ctx.heatups || []).slice(-HEATUPS_SHOWN).reverse();
  const head = `<details class="pid-heat" id="pidHeatups"${ctx.open ? ' open' : ''}><summary>${rows.length === 1 ? 'Last heat-up' : `Last ${rows.length ? `${rows.length} ` : ''}heat-ups`}</summary>`;
  if (!rows.length) return `${head}<p class="pid-note">No heat-up is kept yet: one is counted each time the boiler settles on a target while BenchMate is running.</p></details>`;
  const ticked = (ctx.compare || []).map(id => rows.find(h => h.started_at_utc === id)).filter(Boolean);   // in the order they were ticked
  const showing = ctx.comparing && ticked.length >= 2;
  const bar = `<div class="pid-cmp-bar"><button class="btn small" type="button" data-cmp-open aria-expanded="${showing ? 'true' : 'false'}"${ticked.length < 2 ? ' disabled' : ''}>${showing ? 'Hide comparison' : `Compare${ticked.length ? ` (${ticked.length})` : ''}`}</button>`
    + `${ticked.length ? '<button class="btn small" type="button" data-cmp-clear>Clear</button>' : ''}`
    + `<span class="pid-note">${ticked.length < 2 ? `Tick 2 to ${COMPARE_MAX} heat-ups to draw their temperature and heater power together.` : `${ticked.length} ticked (up to ${COMPARE_MAX}).`}</span></div>`;
  return `${head}${bar}${showing ? comparePanel(ticked, ctx) : ''}<div class="pid-table-wrap"><table class="pid-table"><thead><tr><th aria-label="Compare"></th><th>Started</th><th title="Kp · Ki · Kd in effect">PID</th><th>Step</th><th title="Above the target at the peak">Overshoot</th><th title="From the peak to stable">Settle</th><th title="From the start to stable">Total</th><th title="Seconds at full heater power">Full power</th><th title="Peak to peak after it settled">Rest ripple</th></tr></thead><tbody>`
    + `${rows.map(h => row(h, ctx)).join('')}</tbody></table></div>`
    + '<p class="pid-note">Newest first. Press a time to see the curve of that heat-up, or tick several to compare them; the curves are kept for the newest ones only. Nothing here is written to the machine.</p></details>';
}
