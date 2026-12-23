// @ts-check
// The "Model from your heat-ups" card of Diagnose -> PID: the fitted L, k', tau2, how well they hold, and the PID they imply beside the one in use.
// Pure HTML builder; the page decides when to load. Colours are tokens (styles in diagnose.html, .pid-model*). Nothing here writes to the machine.
import { modelAt, simcPid, LIMITS } from './pid-model.js';
import { canonPid } from './pid-advice.js';
import { esc } from './util.js';

const fin = v => typeof v === 'number' && Number.isFinite(v);
const num = (v, d = 1) => (fin(v) ? v.toFixed(d) : '–');
const pv = (v, d) => (!fin(v) ? '–' : v === 0 ? '0' : num(v, v >= 100 ? 0 : d));   // a PID value: whole from 100 up, 0 as 0
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

function chartSvg(fit) {
  const pts = fit.points, tMax = pts[pts.length - 1].t || 1;
  const ys = pts.map(p => p.y), lo = Math.min(...ys), hi = Math.max(...ys);
  const W = 320, H = 120, PX = 34, PY = 10;
  const x = t => PX + (t / tMax) * (W - PX - 6), y = v => H - PY - ((v - lo) / ((hi - lo) || 1)) * (H - 2 * PY);
  const path = f => pts.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(f(p)).toFixed(1)}`).join(' ');
  return `<svg class="pid-model-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="The measured temperature of the latest heat-up and the model, ${Math.round(lo)} to ${Math.round(hi)} °C over ${Math.round(tMax)} s">`
    + `<path class="grid" d="M${PX},${H - PY}H${W - 6}M${PX},${PY}H${W - 6}"/><path class="meas" d="${path(p => p.y)}"/><path class="model" d="${path(p => modelAt(fit, p.t))}"/>`
    + `<text x="2" y="${PY + 4}">${hi.toFixed(0)}</text><text x="2" y="${H - PY + 4}">${lo.toFixed(0)}</text><text x="${W - 6}" y="${H - 1}" text-anchor="end">${Math.round(tMax)} s</text></svg>`;
}

function pidTable(summary, nowPid) {
  const model = simcPid(summary);
  const canon = canonPid(nowPid), now = canon ? canon.split(',').map(Number) : [];   // no PID in use: nothing to compare with
  const row = (name, key, d, i) => {
    const was = now[i], is = model[key];
    const pct = fin(was) && was !== 0 ? `${is >= was ? '+' : '−'}${Math.abs(Math.round((is - was) / was * 100))} %` : '–';
    return `<tr><th scope="row">${name}</th><td>${pv(was, d)}</td><td>${pv(is, d)}${model.clamped.includes(key) ? ' (limit)' : ''}</td><td>${pct}</td></tr>`;
  };
  return `<div class="pid-table-wrap"><table class="pid-table"><thead><tr><th>PID</th><th>In use</th><th>Model</th><th>Change</th></tr></thead><tbody>`
    + row('Kp', 'kp', 1, 0) + row('Ki', 'ki', 2, 1) + row('Kd', 'kd', 1, 2) + `</tbody></table></div>`;
}

const reasons = skipped => skipped.map(s => `${s.n} × ${esc(s.reason)}`).join(', ');

/** { phase: 'idle'|'loading'|'error'|'done', error, summary (summarize()), nowPid } -> the card's HTML ('' while nothing was asked). */
export function modelCardHtml({ phase, error = '', summary = null, nowPid = '' }) {
  if (phase === 'idle') return '';
  const head = '<b>Model from your heat-ups</b> <span class="gm-tag" data-kind="model" title="Fitted by BenchMate to your recorded heat-ups; an estimate, not a measurement">Model estimate</span>';
  if (phase === 'loading') return `<div class="pid-model" id="pidModel">${head}<p class="pid-note">Reading the heat-up curves…</p></div>`;
  if (phase === 'error') return `<div class="pid-model" id="pidModel">${head}<p class="pid-note">The heat-up curves could not be read: ${esc(error)}. The rest of this section is unaffected.</p></div>`;
  const s = summary;
  if (s.status === 'none') {
    return `<div class="pid-model" id="pidModel">${head}<p>${s.skipped.length ? 'No heat-up from a cold start could be used yet.' : 'No heat-up curves are kept yet.'}</p>`
      + `${s.skipped.length ? `<p class="pid-note">${reasons(s.skipped)}.</p>` : '<p class="pid-note">A curve is kept each time the boiler heats to a target while BenchMate is running.</p>'}</div>`;
  }
  const used = `${plural(s.used, 'heat-up')} used${s.skipped.length ? `, ${s.skipped.reduce((a, b) => a + b.n, 0)} skipped: ${reasons(s.skipped)}` : ''}`;
  const numbers = `<p class="pid-model-nums">L <b>${num(s.L, 1)} s</b> <span class="pid-note">± ${num(s.spread.L, 1)}</span> · k′ <b>${num(s.k, 2)} °C/s</b> <span class="pid-note">± ${num(s.spread.k, 2)}</span> · τ₂ <b>${num(s.tau, 1)} s</b> <span class="pid-note">± ${num(s.spread.tau, 1)}</span></p>`
    + `<p class="pid-note">${used}; the curves follow the model to within ${num(s.rms, 2)} °C (RMS).</p>`;
  if (s.status === 'few') {
    const need = LIMITS.minWindows - s.used;
    return `<div class="pid-model" id="pidModel">${head}${numbers}<p>Not enough yet for a PID: needs ${plural(need, 'more heat-up')} from a cold start.</p></div>`;
  }
  if (s.status === 'noisy') {
    return `<div class="pid-model" id="pidModel">${head}${numbers}<p>No PID suggested: the heat-ups disagree (k′ varies by ${Math.round(s.relK * 100)} %). Check the water level, the heater and scale deposits.</p></div>`;
  }
  return `<div class="pid-model ok" id="pidModel">${head}${numbers}${chartSvg(s.latest)}${pidTable(s, nowPid)}`
    + `<p class="pid-note">Worked out from heat-ups under the controller, not from an open-loop test: compare it with the PID the machine's autotune sets before you change anything. Nothing is written to the machine.</p></div>`;
}
