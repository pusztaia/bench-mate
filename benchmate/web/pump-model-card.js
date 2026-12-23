// @ts-check
// The "Pump flow" card of Diagnose -> PID: the machine's pump flow model (Settings -> Machine on the GaggiMate) read back, drawn as the most the pump
// gives at each pressure, and set against what the scale saw in your recent shots. Pure HTML builder; the page decides when to load.
// Colours are tokens (styles in diagnose.html, .pid-pump*). Nothing here writes to the machine.
import { parseCoeffs, curve, compareShots, periods } from './pump-model.js';
import { esc } from './util.js';

const num = (v, d = 1) => (Number.isFinite(v) ? v.toFixed(d) : '–');

function chartSvg(m) {
  const pts = curve(m.poly, 12, 0.5), W = 320, H = 130, PX = 34, PY = 12;
  const hi = Math.max(...pts.map(p => p.flow), 1) * 1.05;
  const x = bar => PX + (bar / 12) * (W - PX - 8), y = f => H - PY - (f / hi) * (H - 2 * PY);
  const path = pts.map((p, i) => `${i ? 'L' : 'M'}${x(p.bar).toFixed(1)},${y(p.flow).toFixed(1)}`).join(' ');
  const mark = bar => { const f = pts.find(p => p.bar === bar)?.flow ?? 0; return `<circle cx="${x(bar).toFixed(1)}" cy="${y(f).toFixed(1)}" r="3.5"/><text class="lab" x="${x(bar).toFixed(1)}" y="${(y(f) - 7 < PY + 9 ? y(f) + 15 : y(f) - 7).toFixed(1)}" text-anchor="middle">${num(f)}</text>`; };
  return `<svg class="pid-pump-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="The most the pump gives against the pressure, from ${num(pts[0].flow)} ml/s at 0 bar to ${num(pts[pts.length - 1].flow)} ml/s at 12 bar; ${num(m.oneBar)} ml/s at 1 bar and ${num(m.nineBar)} ml/s at 9 bar">`
    + `<path class="grid" d="M${PX},${H - PY}H${W - 8}M${PX},${PY}H${W - 8}"/><path class="curve" d="${path}"/>${mark(1)}${mark(9)}`
    + `<text x="2" y="${PY + 4}">${num(hi, 0)}</text><text x="2" y="${H - PY + 4}">0</text><text x="${PX}" y="${H - 1}">0 bar</text><text x="${W - 8}" y="${H - 1}" text-anchor="end">12 bar</text></svg>`;
}

const day = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); };
const ratioText = p => (p.status === 'ok' ? `agrees (${Math.max(1, Math.round(Math.abs(1 - p.ratio) * 100))} % off)`
  : p.status === 'low' || p.status === 'high' ? `${Math.round(Math.abs(1 - p.ratio) * 100)} % ${p.status === 'low' ? 'less' : 'more'} water than the model`
    : p.shots ? `too few with a scale (${p.withScale} of ${p.shots})` : 'no shots');

/**
 * The value history of the machine: one row per value (newest first), with the shots made under it and how the scale compared. history { open, phase: 'idle'|'loading'|'done', rows,
 * entries, loaded, total, error }. The shots are read when the details are opened (the page does it), so the table says what is still being read.
 */
export function historyHtml(h) {
  const rows = h?.rows || [];
  if (!rows.length) return '<details class="pid-pump-hist" id="pidPumpHistory"><summary>History of this value</summary><p class="pid-note">Nothing recorded yet: BenchMate notes the value each time it reads the machine and keeps a new line when it changes.</p></details>';
  const per = periods(rows, h.entries || []);
  const body = per.map(p => `<tr${p.current ? ' class="now"' : ''}><th scope="row">${esc(day(p.since))}${p.first ? ' <span class="pid-note">first seen</span>' : ''}${p.current ? ' <span class="pid-tag">now</span>' : ''}</th>`
    + `<td>${num(p.model.oneBar)}</td><td>${num(p.model.nineBar)}</td><td>${p.shots}</td><td>${h.phase === 'loading' && !p.shots ? '…' : esc(ratioText(p))}</td></tr>`).join('');
  const state = h.phase === 'loading' ? `<p class="pid-note" role="status">Reading the recent shots (${h.loaded} of ${h.total})…</p>`
    : h.error ? `<p class="pid-note">The shots could not be read: ${esc(h.error)}</p>`
      : h.phase === 'done' ? `<p class="pid-note">The newest ${h.total === 1 ? 'shot is' : `${h.total} shots are`} counted. A change is dated from when BenchMate saw it, so a value changed on the machine counts from the next look.</p>` : '';
  return `<details class="pid-pump-hist" id="pidPumpHistory"${h.open ? ' open' : ''}><summary>History of this value (${per.length})</summary>`
    + `<div class="pid-table-wrap"><table class="pid-table"><thead><tr><th>Seen since</th><th>1 bar (ml/s)</th><th>9 bar (ml/s)</th><th>Shots</th><th>Scale against the model</th></tr></thead><tbody>${body}</tbody></table></div>${state}</details>`;
}

const FORM = { two: 'flow at 1 bar and at 9 bar', four: 'a cubic of the pressure (a, b, c, d)' };

/**
 * { phase: 'idle'|'loading'|'done', pump: {coeffs, reported, machine_error} | null, error, shots: normalised shots } -> the card's HTML.
 * The comparison needs the recent shots with a scale; the card says so when there are not enough.
 */
export function pumpCardHtml({ phase = 'idle', pump = null, error = '', shots = [], history = null } = {}) {
  const head = '<b>Pump flow</b> <span class="gm-tag" data-kind="reference" title="Read from the machine\'s settings; nothing is written to it">From the machine</span>';
  if (phase === 'idle') return '';
  if (phase === 'loading') return `<div class="pid-model pid-pump" id="pidPump">${head}<p class="pid-note">Reading the machine…</p></div>`;
  if (error || pump?.machine_error) return `<div class="pid-model pid-pump" id="pidPump">${head}<p class="pid-note">The pump flow setting could not be read: ${esc(error || pump.machine_error)}. The rest of this section is unaffected.</p></div>`;
  if (!pump?.reported) return `<div class="pid-model pid-pump" id="pidPump">${head}<p class="pid-note">This firmware does not report its pump flow model.</p></div>`;
  const m = parseCoeffs(pump.coeffs);
  if (!m) return `<div class="pid-model pid-pump" id="pidPump">${head}<p class="pid-note">The machine sent a pump flow value BenchMate cannot read.</p></div>`;
  const cmp = compareShots(shots);
  return `<div class="pid-model pid-pump ${cmp.status === 'ok' ? 'ok' : ''}" id="pidPump">${head}`
    + `<p class="pid-model-nums">1 bar <b>${num(m.oneBar)} ml/s</b> · 9 bar <b>${num(m.nineBar)} ml/s</b> <span class="pid-note">at full drive; set as ${FORM[m.form]}: ${esc(pump.coeffs)}</span></p>`
    + `${chartSvg(m)}`
    + `<p class="pid-note">The machine takes the flow you ask for as a share of this curve: at 9 bar it can give at most ${num(m.nineBar)} ml/s, so a flow target above that is out of reach there.</p>`
    + `<p id="pidPumpCmp" data-status="${esc(cmp.status)}"><span class="gm-tag" data-kind="observed" title="The scale's flow in your recent shots against the machine's own pump flow figure">Seen in your shots</span> ${esc(cmp.text)}</p>`
    + historyHtml(history)
    + `<p class="pid-note">Read only: set the value on the machine yourself (Settings → Machine, or Settings → Calibration → Pump flow, which measures it).</p></div>`;
}
