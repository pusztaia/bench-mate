// @ts-check
// The "PID simulator" card of Diagnose -> PID (1.5.5): four sliders (Kp, Ki, Kd, Kff), three scenarios (a heat-up from cold, a shot's water, a target step) and
// the picture of what the heater and the temperature do, beside the run with the machine's own values. A teaching model (pid-sim.js): nothing here reads from or
// writes to the machine; the values are only moved on the screen, the machine is set by hand on its own page.
import { simulate, perK, describe, DEFAULTS, recordedFrom, fitRecorded, optimizeK } from './pid-sim.js';
import { simcPid } from './pid-model.js';
import { canonPid } from './pid-advice.js';
import { fullFlow, limitNote } from './pump-model.js';
import { esc } from './util.js';

const fin = v => typeof v === 'number' && Number.isFinite(v);
const num = (v, d = 1) => (fin(v) ? v.toFixed(d) : '–');

const K = [
  { key: 'kp', name: 'Kp', title: 'Proportional: the push by the error now', min: 0, max: 300, step: 1, d: 0 },
  { key: 'ki', name: 'Ki', title: 'Integral: removes a lasting offset, slowly', min: 0, max: 3, step: 0.01, d: 2 },
  { key: 'kd', name: 'Kd', title: 'Derivative: brakes by how fast it changes', min: 0, max: 1000, step: 5, d: 0 },
  { key: 'kff', name: 'Kff', title: 'Feed-forward: heat for the water, before the fall', min: 0, max: 1.5, step: 0.01, d: 2 },
];
const SCEN = [
  { id: 'heatup', label: 'Heat-up from cold', hint: 'Cold boiler to the target: the heater at full power, then the controller takes over (Kp, Ki and Kd decide the overshoot and the settling).' },
  { id: 'shot', label: 'A shot', hint: 'Steady on the target, then cold water flows through: the temperature falls and the heater answers (this is where Kff matters).' },
  { id: 'recorded', label: 'A recorded shot', hint: 'One of your own shots, as the machine recorded it: its water, its target and (dotted) its measured temperature and heater. The sliders run on the model fitted to that shot, so you can try other values on the same shot.' },
  { id: 'step', label: 'A new target', hint: 'Steady on the target, then the target moves: the pure step response of Kp, Ki and Kd.' },
];
const DEFAULT_PID = { kp: 30, ki: 0.21, kd: 340, kff: 0.2 };

// what is kept while the card is drawn again (the page redraws the section when data arrives)
const S = { pins: [], pinId: 0, last: null, rec: null, fit: null, recFile: '', shots: null, recMsg: '', name: 'shot', bar: 9, pid: null, moved: null, flow: DEFAULTS.flow, flowS: DEFAULTS.flowS, stepC: DEFAULTS.stepC, share: DEFAULTS.waterShare, shown: { p: true, i: true, d: true, ff: true } };

const parsePid = text => { const c = canonPid(text); if (!c) return null; const v = c.split(',').map(Number); return v.length >= 3 && v.slice(0, 3).every(fin) ? { kp: v[0], ki: v[1], kd: v[2], kff: fin(v[3]) ? v[3] : 0 } : null; };

function plantOf(summary) {
  if (summary && ['ok', 'noisy', 'few'].includes(summary.status) && [summary.L, summary.k, summary.tau].every(fin)) {
    return { L: summary.L, k: summary.k, tau: summary.tau, kind: 'fit', status: summary.status, used: summary.used };
  }
  return { ...DEFAULTS.plant, kind: 'example' };
}

const COLORS = { p: 'var(--gm-cat-1)', i: 'var(--gm-cat-2)', d: 'var(--gm-cat-3)', ff: 'var(--gm-cat-4)' };

function chartSvg(now, base, name, meas, pins = []) {
  const W = 640, H = 352, L = 52, R = 10, T1 = 24, B1 = 172, T2 = 214, B2 = 314;
  const tEnd = now.end;
  const x = t => L + (t / tEnd) * (W - L - R);
  const path = (xs, ys, y) => xs.map((t, i) => `${i ? 'L' : 'M'}${x(t).toFixed(1)},${y(ys[i]).toFixed(1)}`).join('');
  // temperature panel
  const series = [now.temp, now.sp, ...(base ? [base.temp] : []), ...(meas ? [meas.temp] : []), ...pins.map(p => p.temp)].flat();
  let lo = Math.min(...series), hi = Math.max(...series);
  const pad = Math.max(0.5, (hi - lo) * 0.08); lo -= pad; hi += pad;
  const yT = v => B1 - ((v - lo) / (hi - lo || 1)) * (B1 - T1);
  // the output panel, in % of full power; the parts are cut to -100..100 so one noisy Kd does not flatten the rest
  const cut = v => Math.max(-100, Math.min(100, v));
  const parts = ['p', 'i', 'd', 'ff'].filter(k => S.shown[k]);
  const all = [now.out.map(v => v / 10), ...(meas ? [meas.hp] : []), ...parts.map(k => now[k].map(v => cut(v / 10)))].flat();
  let lo2 = Math.min(0, ...all), hi2 = Math.max(100, ...all);
  const yO = v => B2 - ((v - lo2) / (hi2 - lo2 || 1)) * (B2 - T2);
  const tickT = (v) => `<text x="${L - 6}" y="${(yT(v) + 3).toFixed(1)}" text-anchor="end">${v.toFixed(0)}</text>`;
  const step = [1, 2, 5, 10, 20, 50].find(s => (hi - lo) / s <= 6) ?? 50;
  const ticks = []; for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(v);
  const secStep = tEnd > 400 ? 100 : tEnd > 200 ? 50 : tEnd > 90 ? 20 : 10;
  const secs = []; for (let s = 0; s <= tEnd; s += secStep) secs.push(s);
  const flowBand = name === 'shot' || name === 'recorded' ? (() => { const on = now.flow.map((f, i) => (f > 0 ? i : -1)).filter(i => i >= 0); return on.length ? `<rect class="flow" x="${x(now.t[on[0]]).toFixed(1)}" y="${T1}" width="${(x(now.t[on[on.length - 1]]) - x(now.t[on[0]])).toFixed(1)}" height="${B1 - T1}"/><text class="flowlab" x="${(x(now.t[on[0]]) + 4).toFixed(1)}" y="${T1 + 11}">water ${num(Math.max(...now.flow))} ml/s</text>` : ''; })() : '';
  const grid = ticks.map(v => `<path class="grid" d="M${L},${yT(v).toFixed(1)}H${W - R}"/>${tickT(v)}`).join('')
    + [0, 50, 100].map(v => `<path class="grid" d="M${L},${yO(v).toFixed(1)}H${W - R}"/><text x="${L - 6}" y="${(yO(v) + 3).toFixed(1)}" text-anchor="end">${v}</text>`).join('')
    + secs.map(s => `<text x="${x(s).toFixed(1)}" y="${B2 + 15}" text-anchor="middle">${s}</text>`).join('') + `<text x="${W - R}" y="${B2 + 28}" text-anchor="end">seconds</text>`;
  const spLine = `<path class="sp" d="${path(now.t, now.sp, yT)}"/>`;
  const ghost = (base ? `<path class="base" d="${path(base.t, base.temp, yT)}"/>` : '') + (meas ? `<path class="meas" d="${path(meas.t, meas.temp, yT)}"/>` : '');
  const pinned = pins.map(p => `<path class="pin pin${p.slot}" d="${path(p.t, p.temp, yT)}"/>`).join('');
  const measOut = meas ? `<path class="measout" d="${path(meas.t, meas.hp, yO)}"/>` : '';
  const lines = parts.map(k => `<path class="part ${k}" d="${path(now.t, now[k].map(v => cut(v / 10)), yO)}"/>`).join('');
  return `<svg class="pid-sim-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(SCEN.find(s => s.id === name)?.label || 'Scenario')}: the simulated temperature (above) and the heater's output with its four parts (below) over ${Math.round(tEnd)} seconds. The figures and a sentence on what it shows are under the picture." aria-describedby="pidSimRead">`
    + `${flowBand}${grid}${spLine}${ghost}${pinned}<path class="temp" d="${path(now.t, now.temp, yT)}"/>`
    + `<path class="zero" d="M${L},${yO(0).toFixed(1)}H${W - R}"/>${lines}${measOut}<path class="out" d="${path(now.t, now.out.map(v => v / 10), yO)}"/>`
    + `<text class="ax" x="${L - 6}" y="${T1 - 10}" text-anchor="end">°C</text><text class="ax" x="${L - 6}" y="${T2 - 12}" text-anchor="end">heater %</text></svg>`;
}

const pidText = p => `Kp ${p.kp} · Ki ${p.ki} · Kd ${p.kd} · Kff ${p.kff}`;
function legendHtml(hasBase, hasMeas, pins = []) {
  const chip = (k, label, cls) => `<label class="pid-sim-chip ${cls}" title="Show or hide this part of the heater's output"><input type="checkbox" data-part="${k}"${S.shown[k] ? ' checked' : ''}><i aria-hidden="true"></i>${label}</label>`;
  return `<div class="pid-sim-legend"><span class="pid-sim-key temp"><i aria-hidden="true"></i>temperature</span><span class="pid-sim-key sp"><i aria-hidden="true"></i>target</span>${hasBase ? '<span class="pid-sim-key base"><i aria-hidden="true"></i>with the values on the machine</span>' : ''}${hasMeas ? '<span class="pid-sim-key meas"><i aria-hidden="true"></i>measured in the shot (temperature and heater)</span>' : ''}${pins.map(p => `<span class="pid-sim-key pin${p.slot}"><i aria-hidden="true"></i>pin ${p.slot + 1}: ${esc(pidText(p.pid))}</span>`).join('')}`
    + `<span class="pid-sim-key out"><i aria-hidden="true"></i>heater (total)</span>${chip('p', 'Kp part', 'p')}${chip('i', 'Ki part', 'i')}${chip('d', 'Kd part', 'd')}${chip('ff', 'Kff part', 'ff')}</div>`;
}

function figuresHtml(now, name) {
  const m = now.metrics;
  const f = (label, v, unit, d = 1) => `<div class="pid-sim-fig"><span>${label}</span><b>${fin(v) ? `${num(v, d)} ${unit}` : '–'}</b></div>`;
  if (name === 'shot' || name === 'recorded') return f('Largest drop', m.maxDrop, '°C') + `<div class="pid-sim-fig"><span>When the water stops</span><b>${fin(m.dropAtEnd) ? (Math.abs(m.dropAtEnd) < 0.05 ? 'on the target' : `${num(Math.abs(m.dropAtEnd))} °C ${m.dropAtEnd > 0 ? 'below' : 'above'}`) : '–'}</b></div>` + f('Rise above the target', m.maxRise, '°C') + f('Back within 0.5 °C after', m.recoverS, 's', 0) + f('Heater, at most', m.maxOut, '%', 0);
  return f('Overshoot', m.overshoot, '°C') + f('Within 1 °C after', m.riseS, 's', 0) + f('Settled (±0.5 °C) after', m.settleS, 's', 0) + f('Heater at full power', m.satS, 's', 0) + f('Heater, at most', m.maxOut, '%', 0);
}

// the pinned runs beside the one on the sliders: the four values and the figures the scenario is judged by
function pinsHtml(now, name, pins) {
  if (!pins.length) return '<p class="pid-note">Pin this run to keep its temperature curve while you move the sliders (up to three), and compare the figures here.</p>';
  const shot = name === 'shot' || name === 'recorded';
  const heads = shot ? ['Largest drop', 'Rise above the target'] : ['Overshoot', 'Settled after'];
  const cells = m => (shot ? [`${num(m.maxDrop)} °C`, `${num(m.maxRise)} °C`] : [`${num(m.overshoot)} °C`, fin(m.settleS) ? `${num(m.settleS, 0)} s` : '–']);
  const row = (label, pid, m, tail) => `<tr><th scope="row">${label}</th><td class="pid-sim-vals">${pid.kp} · ${pid.ki} · ${pid.kd} · ${pid.kff}</td>${cells(m).map(c => `<td>${c}</td>`).join('')}<td class="pid-sim-pinact">${tail}</td></tr>`;
  const rows = row('<b>On the sliders</b>', S.pid, now.metrics, '')
    + pins.map(p => row(`<span class="pid-sim-key pin${p.slot}"><i aria-hidden="true"></i>Pin ${p.slot + 1}</span>`, p.pid, p.metrics, `<button class="btn small" type="button" data-pin-use="${p.id}">Use</button><button class="btn small" type="button" data-pin-del="${p.id}" aria-label="Remove pin ${p.slot + 1}">✕</button>`)).join('');
  return `<div class="pid-table-wrap"><table class="pid-table pid-sim-pintable"><thead><tr><th></th><th>Kp · Ki · Kd · Kff</th>${heads.map(h => `<th>${h}</th>`).join('')}<th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

/** The card's HTML (inside the PID section). ctx: { summary (pid-model summarize()), nowPid, heaterW } */
export function simCardHtml(ctx) {
  const plant = plantOf(ctx.summary);
  const tag = plant.kind === 'fit'
    ? '<span class="gm-tag" data-kind="model" title="The boiler\'s dead time, heating rate and lag fitted to your recorded heat-ups; the rest is a teaching model, not a measurement">Model estimate</span>'
    : '<span class="gm-tag" data-kind="reference" title="No usable heat-up fit yet: an example boiler that behaves roughly like yours, to show what each K does">Example boiler</span>';
  const plantLine = plant.kind === 'fit'
    ? `Your boiler as the heat-ups show it: dead time ${num(plant.L)} s · heating ${num(plant.k, 2)} °C/s at full power · lag ${num(plant.tau)} s${plant.status === 'ok' ? '' : ' (few or scattered heat-ups: take it loosely)'}.`
    : `No usable heat-up fit yet, so an example boiler is used (dead time ${num(plant.L)} s · heating ${num(plant.k, 2)} °C/s · lag ${num(plant.tau)} s). Its heat-up under your values is close to a real one; the fit replaces it when your heat-ups allow.`;
  const sl = K.map(k => `<div class="pid-sim-k" data-k="${k.key}"><div class="pid-sim-khead"><label for="pidSim-${k.key}"><b>${k.name}</b> <span>${esc(k.title)}</span></label><output id="pidSimOut-${k.key}"></output></div>`
    + `<input type="range" id="pidSim-${k.key}" data-k="${k.key}" min="${k.min}" max="${k.max}" step="${k.step}"><p class="pid-sim-says" id="pidSimSays-${k.key}"></p></div>`).join('');
  const scen = SCEN.map(s => `<button type="button" role="radio" tabindex="${S.name === s.id ? 0 : -1}" aria-checked="${S.name === s.id}" data-scen="${s.id}" class="${S.name === s.id ? 'on' : ''}">${s.label}</button>`).join('');
  return `<div class="pid-sim" id="pidSim"><div class="pid-sim-top"><b>PID simulator</b> ${tag}</div>`
    + `<p class="pid-note">Move a slider and see what that K does to the heater and the temperature. Only on this screen: nothing is sent to the machine; set its PID by hand where you set it now.</p>`
    + `<p class="pid-note">${esc(plantLine)}</p>`
    + `<div class="pid-sim-scen" role="radiogroup" aria-label="Scenario">${scen}</div><p class="pid-note" id="pidSimHint"></p>`
    + `<div class="pid-sim-grid"><div class="pid-sim-sliders">${sl}<div class="pid-sim-actions"><div class="pid-sim-best"><button class="btn" type="button" data-act="pin" title="Keeps this run's temperature curve on the picture while you move the sliders (up to three), with its figures in the table">Pin this run</button><button class="btn primary" type="button" data-act="best" title="Searches the four values that put the temperature best on the target in the scenario shown (least shortfall, overshoot and drop) and sets the sliders to them; nothing is sent to the machine">Find the best values</button></div>`
    + `<div class="pid-sim-presets" role="group" aria-labelledby="pidSimStartLab"><span class="pid-sim-startlab" id="pidSimStartLab">Start the sliders from</span><div class="pid-sim-preset-grid">`
    + `<button class="btn small" type="button" data-preset="now"${ctx.nowPid && parsePid(ctx.nowPid) ? '' : ' disabled'}>The machine now</button>`
    + `<button class="btn small" type="button" data-preset="model"${ctx.summary?.status === 'ok' ? '' : ' disabled'} title="${ctx.summary?.status === 'ok' ? 'The PID the fitted model implies (SIMC), with Kff off' : 'Needs a usable heat-up fit'}">The model's suggestion</button>`
    + `<button class="btn small" type="button" data-preset="advice"${ctx.advice?.status === 'ok' && ctx.nowPid && parsePid(ctx.nowPid) ? '' : ' disabled'} title="${ctx.advice?.status === 'ok' ? 'The one change the rules of this page suggest from your heat-ups and shots, on the values the machine has' : 'The rules have no change to suggest (see above)'}">The rules' suggestion</button>`
    + `<button class="btn small" type="button" data-preset="p">Kp only</button></div></div><p class="pid-note" id="pidSimAdvice"></p></div></div>`
    + `<div class="pid-sim-out"><div class="pid-sim-params" id="pidSimParams"></div><div id="pidSimChart"></div><div id="pidSimLegend"></div><div class="pid-sim-figs" id="pidSimFigs"></div><p class="pid-sim-read" id="pidSimRead" role="status"></p><div id="pidSimPins"></div></div></div>`
    + `<details class="pid-sim-more"><summary>What the model assumes</summary><p class="pid-note">A boiler with a dead time, a lag and a heating rate (above), the room taking ${Math.round(DEFAULTS.holdFrac * 100)} % of full power at the target, and the cold water taking heat as <i>share × 4.18 × (target − ${DEFAULTS.inletC}) × flow</i>. `
    + `The controller runs once a second: output = Kp·error + the integral (held back while the heater is at its limit) + Kd·(change of error) + Kff·(4.18·(target − ${DEFAULTS.inletC})·flow + 5)/0.95 while water flows, kept between 0 and 100 %; the temperature reading has 0.1 °C steps. `
    + `The water's share is a free setting: a real boiler's own heat covers most of a shot's cold water, so the share is set so the drop looks like your shots (the default is about two degrees at Kff 0.2).</p>`
    + `<div class="pid-sim-assume"><label for="pidSimShare">Heat the heater has to replace for the water</label><input type="range" id="pidSimShare" min="0.05" max="1" step="0.01"><output id="pidSimShareOut"></output></div></details></div>`;
}

/** Wire the card (after simCardHtml was put in the page) and draw it. ctx as above. */
export function mountSim(host, ctx) {
  const card = host.querySelector('#pidSim');
  if (!card) return;
  const plant = plantOf(ctx.summary);
  const nowPid = parsePid(ctx.nowPid);
  const model = ctx.summary?.status === 'ok' ? (() => { const s = simcPid(ctx.summary); return { kp: s.kp, ki: s.ki, kd: s.kd, kff: 0 }; })() : null;
  if (!S.pid) S.pid = { ...(nowPid || DEFAULT_PID) };
  const heaterW = fin(ctx.heaterW) && ctx.heaterW > 0 ? ctx.heaterW : DEFAULTS.heaterW;
  const opts = () => ({ flow: S.flow, flowS: S.flowS, stepC: S.stepC, waterShare: S.share, heaterW });
  const q = sel => card.querySelector(sel);
  const advice = ctx.advice;
  const clampK = (key, v) => { const k = K.find(x => x.key === key); return Math.round(Math.min(k.max, Math.max(k.min, v)) / k.step) * k.step; };
  // the rules' one suggested change, on the values the machine has
  const adviceApplied = () => {
    if (!nowPid || advice?.status !== 'ok' || !K.some(k => k.key === advice.coefficient)) return null;
    const key = advice.coefficient, q2 = { ...nowPid };
    if (advice.direction === 'set' && fin(advice.value)) q2[key] = advice.value;
    else if (fin(advice.step_pct)) q2[key] = nowPid[key] * (1 + (advice.direction === 'up' ? 1 : -1) * advice.step_pct / 100);
    else return null;
    q2[key] = clampK(key, q2[key]);
    return { pid: q2, key };
  };
  const api = async path => { const r = await fetch(path); if (!r.ok) throw new Error(`${r.status} ${r.statusText}`); return r.json(); };
  const shotLabel = r => { const d = new Date(r.started_at_utc); const when = Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }); return `${when} · ${String(r.pid || '').split(',').map((v, i) => `${['Kp', 'Ki', 'Kd', 'Kff'][i]} ${v}`).join(' ')}`; };
  const loadShots = async () => {
    if (S.shots) return;
    S.recMsg = 'Reading the recorded shots…';
    q('#pidSimParams').innerHTML = paramsHtml();
    try { S.shots = await api('/api/pid/curves?kind=shot&limit=30'); S.recMsg = ''; } catch (err) { S.shots = []; S.recMsg = `The recorded shots could not be read: ${err.message}`; }
    if (S.name !== 'recorded') return;
    if (S.shots.length && !S.recFile) await useShot(S.shots[0].file);
    else { q('#pidSimParams').innerHTML = paramsHtml(); draw(); }
  };
  const useShot = async file => {
    S.recFile = file; S.rec = null; S.fit = null;
    S.recMsg = 'Reading the shot…';
    q('#pidSimParams').innerHTML = paramsHtml(); draw();
    try {
      const rec = recordedFrom(await api(`/api/pid/curves/${encodeURIComponent(file)}`));
      if (!rec) throw new Error('this recording has too few samples');
      S.rec = rec;
      S.fit = fitRecorded(rec, plant, { heaterW });
      const own = parsePid(rec.pid);
      if (own) S.pid = { ...own };
      S.moved = null; S.recMsg = '';
      setSliders();
    } catch (err) { S.recMsg = `This shot could not be used: ${err.message}`; }
    if (S.name === 'recorded') { q('#pidSimParams').innerHTML = paramsHtml(); draw(); }
  };
  const fitText = () => {
    if (!S.rec || !S.fit) return '';
    const ratio = S.fit.rmsFlat > 0 ? S.fit.rms / S.fit.rmsFlat : 1;
    const quality = ratio <= 0.6 ? 'follows it well' : ratio <= 1 ? 'follows it roughly' : 'does not follow it better than a flat line';
    const calm = Math.max(...S.rec.temp) - Math.min(...S.rec.temp) < 1.2;
    return `The model ${quality} (${num(S.fit.rms, 2)} °C off, a flat line ${num(S.fit.rmsFlat, 2)} °C)${calm ? '; the temperature hardly moved in this shot, so the fit says little: pick one that dropped or rose more' : ''}. Fitted to this shot: the water's share ${Math.round(S.fit.waterShare * 100)} %, the room's loss ${num(S.fit.holdFrac * 100, 0)} % of full power.`;
  };

  // the machine's pump model: the most the pump gives at the chosen pressure, and a word when the water asked for is more than that
  const pumpLine = () => (ctx.pump ? (limitNote(ctx.pump.poly, S.bar, S.flow) || `The machine's pump model gives up to ${num(fullFlow(ctx.pump.poly, S.bar))} ml/s at ${S.bar} bar: this water fits.`) : '');
  const paramsHtml = () => {
    if (S.name === 'shot') return `<label>Water <input type="range" id="pidSimFlow" min="0.5" max="6" step="0.1" value="${S.flow}"><output>${num(S.flow)} ml/s</output></label><label>for <input type="range" id="pidSimFlowS" min="10" max="40" step="1" value="${S.flowS}"><output>${S.flowS} s</output></label>`
      + (ctx.pump ? `<label>at <input type="range" id="pidSimBar" min="1" max="12" step="1" value="${S.bar}"><output>${S.bar} bar</output></label><p class="pid-note" id="pidSimPump">${esc(pumpLine())}</p>` : '');
    if (S.name === 'recorded') {
      if (S.recMsg && !S.shots?.length) return `<p class="pid-note">${esc(S.recMsg)}</p>`;
      if (S.shots && !S.shots.length) return '<p class="pid-note">No recorded shots yet: the machine\'s temperature, target, heater and water are kept for each shot while BenchMate is running.</p>';
      const opts2 = (S.shots || []).map(r => `<option value="${esc(r.file)}"${r.file === S.recFile ? ' selected' : ''}>${esc(shotLabel(r))}</option>`).join('');
      return `<label>Shot <select id="pidSimShot">${opts2}</select></label>${S.recMsg ? `<span class="pid-note">${esc(S.recMsg)}</span>` : ''}<p class="pid-note pid-sim-fit">${esc(fitText())}</p>`;
    }
    if (S.name === 'step') return `<label>The target moves by <input type="range" id="pidSimStep" min="-10" max="10" step="1" value="${S.stepC}"><output>${S.stepC > 0 ? '+' : ''}${S.stepC} °C</output></label>`;
    return '';
  };

  // what makes two runs comparable: the scenario and its settings (a recorded shot is the file)
  const pinKey = () => (S.name === 'recorded' ? `recorded|${S.recFile}` : S.name === 'shot' ? `shot|${S.flow}|${S.flowS}|${S.share}` : S.name === 'step' ? `step|${S.stepC}` : S.name);
  const draw = () => {
    if (S.name === 'recorded' && !(S.rec && S.fit)) {
      q('#pidSimChart').innerHTML = `<p class="pid-note">${esc(S.recMsg || 'Pick a recorded shot.')}</p>`;
      q('#pidSimLegend').innerHTML = ''; q('#pidSimFigs').innerHTML = ''; q('#pidSimRead').textContent = ''; q('#pidSimPins').innerHTML = ''; S.last = null;
      q('#pidSimHint').textContent = SCEN.find(s => s.id === S.name).hint;
      for (const k of K) { q(`#pidSimOut-${k.key}`).textContent = num(S.pid[k.key], k.d); q(`#pidSimSays-${k.key}`).textContent = perK(S.pid, { flow: S.flow })[k.key].text; }
      return;
    }
    const recOpts = S.name === 'recorded' ? { rec: S.rec, waterShare: S.fit.waterShare, holdFrac: S.fit.holdFrac } : {};
    const now = simulate({ pid: S.pid, plant, name: S.name, ...opts(), ...recOpts });
    const meas = S.name === 'recorded' ? { t: S.rec.t, temp: S.rec.temp, hp: S.rec.hp } : null;
    const base = S.name !== 'recorded' && nowPid && (nowPid.kp !== S.pid.kp || nowPid.ki !== S.pid.ki || nowPid.kd !== S.pid.kd || nowPid.kff !== S.pid.kff) ? simulate({ pid: nowPid, plant, name: S.name, ...opts() }) : null;
    const key = pinKey(), pins = S.pins.filter(p => p.key === key).sort((a, b) => a.slot - b.slot);   // a pin belongs to the scenario and settings it was made in
    S.last = { now, key };
    q('#pidSimChart').innerHTML = chartSvg(now, base, S.name, meas, pins);
    q('#pidSimLegend').innerHTML = legendHtml(!!base, !!meas, pins);
    q('#pidSimPins').innerHTML = pinsHtml(now, S.name, pins);
    q('#pidSimFigs').innerHTML = figuresHtml(now, S.name);
    const baseRun = S.name === 'recorded' && S.rec && parsePid(S.rec.pid) ? simulate({ pid: parsePid(S.rec.pid), plant, name: 'recorded', ...opts(), ...recOpts }) : base;
    if (S.name === 'recorded' && baseRun) {
      // how far the model, run with the shot's own values, is from what was measured: the honest measure of how much the numbers can be trusted
      let sq = 0; for (let i = 0; i < S.rec.temp.length; i++) { const j = Math.min(baseRun.temp.length - 1, Math.round(S.rec.t[i] / 0.25)); sq += (baseRun.temp[j] - S.rec.temp[i]) ** 2; }
      const off = Math.sqrt(sq / S.rec.temp.length), el = q('.pid-sim-fit');
      S.off = off;
      if (el) el.textContent = `${fitText()} Run with this shot's own values the model is ${num(off, 2)} °C off the measured temperature${off > 1 ? ': take what the sliders show as a direction, not as a number' : ''}.`;
    }
    const d = describe({ name: S.name, now, base: baseRun, moved: S.moved });
    q('#pidSimRead').textContent = `${d.text}${d.why ? ` ${d.why}` : ''}`;
    q('#pidSimHint').textContent = SCEN.find(s => s.id === S.name).hint;
    const says = perK(S.pid, { flow: S.name === 'recorded' && S.rec ? Math.max(...S.rec.flow) : S.flow });
    for (const k of K) {
      q(`#pidSimOut-${k.key}`).textContent = num(S.pid[k.key], k.d);
      q(`#pidSimSays-${k.key}`).textContent = says[k.key].text;
    }
    q('#pidSimShareOut').textContent = `${Math.round(S.share * 100)} %`;
    const pn = q('#pidSimPump'); if (pn) pn.textContent = pumpLine();
  };
  const setSliders = () => { for (const k of K) q(`#pidSim-${k.key}`).value = S.pid[k.key]; q('#pidSimShare').value = S.share; };

  q('#pidSimParams').innerHTML = paramsHtml();
  setSliders();
  draw();

  card.addEventListener('input', e => {
    const t = e.target;
    if (t.dataset.k) { S.pid[t.dataset.k] = Number(t.value); S.moved = t.dataset.k; draw(); }
    else if (t.id === 'pidSimShot') { useShot(t.value); }
    else if (t.id === 'pidSimShare') { S.share = Number(t.value); draw(); }
    else if (t.id === 'pidSimBar') { S.bar = Number(t.value); const o = t.parentNode.querySelector('output'); if (o) o.textContent = `${S.bar} bar`; draw(); }
    else if (t.id === 'pidSimFlow' || t.id === 'pidSimFlowS' || t.id === 'pidSimStep') {
      if (t.id === 'pidSimFlow') S.flow = Number(t.value); else if (t.id === 'pidSimFlowS') S.flowS = Number(t.value); else S.stepC = Number(t.value) || 1;
      const o = t.parentNode.querySelector('output');
      if (o) o.textContent = t.id === 'pidSimFlow' ? `${num(S.flow)} ml/s` : t.id === 'pidSimFlowS' ? `${S.flowS} s` : `${S.stepC > 0 ? '+' : ''}${S.stepC} °C`;
      draw();
    } else if (t.dataset.part) { S.shown[t.dataset.part] = t.checked; draw(); }
  });
  // the scenario switch is a radio group: the arrows (and Home / End) move the choice, one tab stop for the group
  card.addEventListener('keydown', e => {
    const cur = e.target.closest?.('[data-scen]');
    if (!cur || !['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const all = [...card.querySelectorAll('[data-scen]')], at = all.indexOf(cur);
    const to = e.key === 'Home' ? 0 : e.key === 'End' ? all.length - 1 : (at + (e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : -1) + all.length) % all.length;
    e.preventDefault(); all[to].focus(); all[to].click();
  });
  card.addEventListener('click', e => {
    const pinBtn = e.target.closest('[data-act="pin"]');
    if (pinBtn) {
      if (!S.last) return;
      const same = S.pins.filter(p => p.key === S.last.key);
      if (same.length >= 3) S.pins.splice(S.pins.indexOf(same[0]), 1);   // the oldest of this scenario goes
      const used = new Set(S.pins.filter(p => p.key === S.last.key).map(p => p.slot));
      const slot = [0, 1, 2].find(i => !used.has(i)) ?? 0;
      S.pins.push({ id: ++S.pinId, key: S.last.key, slot, pid: { ...S.pid }, t: S.last.now.t, temp: S.last.now.temp, metrics: S.last.now.metrics });
      draw(); return;
    }
    const pinUse = e.target.closest('[data-pin-use]'), pinDel = e.target.closest('[data-pin-del]');
    if (pinUse || pinDel) {
      const id = Number((pinUse || pinDel).dataset.pinUse ?? (pinUse || pinDel).dataset.pinDel), at = S.pins.findIndex(p => p.id === id);
      if (at < 0) return;
      if (pinDel) S.pins.splice(at, 1);
      else { S.pid = { ...S.pins[at].pid }; S.moved = null; setSliders(); }
      draw(); return;
    }
    const best = e.target.closest('[data-act="best"]');
    if (best) {
      if (best.disabled) return;
      if (S.name === 'recorded' && !(S.rec && S.fit)) { q('#pidSimAdvice').textContent = 'Pick a recorded shot first.'; return; }
      const label = best.textContent;
      best.disabled = true; best.textContent = 'Searching…';
      setTimeout(() => {
        const recOpts = S.name === 'recorded' ? { rec: S.rec, waterShare: S.fit.waterShare, holdFrac: S.fit.holdFrac } : {};
        const starts = [model ? { ...model, kff: 0.3 } : null, { kp: 60, ki: 0.3, kd: 400, kff: 0.4 }].filter(Boolean);
        const res = optimizeK({ plant, name: S.name, from: S.pid, starts, ...opts(), ...recOpts });
        const was = { ...S.pid }, name = n => `Kp ${n.kp} · Ki ${n.ki} · Kd ${n.kd} · Kff ${n.kff}`;
        const a = res.startRun.metrics, b = res.run.metrics, arrow = (x, y, u, d = 1) => `${num(x, d)} → ${num(y, d)} ${u}`;
        const gain = S.name === 'shot' || S.name === 'recorded'
          ? `largest drop ${arrow(a.maxDrop, b.maxDrop, '°C')}, rise above the target ${arrow(a.maxRise, b.maxRise, '°C')}`
          : `overshoot ${arrow(a.overshoot, b.overshoot, '°C')}${fin(a.settleS) || fin(b.settleS) ? `, settled after ${fin(a.settleS) ? num(a.settleS, 0) : 'not within the run'} → ${fin(b.settleS) ? num(b.settleS, 0) : 'not within the run'} s` : ''}`;
        const caution = S.name === 'recorded' && S.off > 1 ? ' This shot is not followed closely by the model, so take the values as a direction.' : '';
        if (res.cost >= res.costFrom - 1e-6) q('#pidSimAdvice').textContent = `The values on the sliders are already about the best the model finds for this scenario (${name(was)}).`;
        else {
          S.pid = { ...res.pid }; S.moved = null; setSliders(); draw();
          q('#pidSimAdvice').textContent = `Best values found for this scenario: ${name(res.pid)} (before: ${name(was)}): ${gain}. They are the best the model can do, not proven on the machine: change one value at a time on the machine and check it with a shot.${caution}`;
        }
        best.disabled = false; best.textContent = label;
      }, 30);
      return;
    }
    const sc = e.target.closest('[data-scen]');
    if (sc) {
      S.name = sc.dataset.scen; S.moved = null;
      card.querySelectorAll('[data-scen]').forEach(b => { const on = b === sc; b.classList.toggle('on', on); b.setAttribute('aria-checked', String(on)); b.tabIndex = on ? 0 : -1; });
      q('#pidSimParams').innerHTML = paramsHtml(); draw();
      if (S.name === 'recorded') { if (!S.shots) loadShots(); else if (!S.rec && S.shots.length) useShot(S.recFile || S.shots[0].file); }
      return;
    }
    const pr = e.target.closest('[data-preset]');
    if (pr && !pr.disabled) {
      const pre = pr.dataset.preset;
      const adv = pre === 'advice' ? adviceApplied() : null;
      S.pid = pre === 'now' ? { ...nowPid } : pre === 'model' ? { ...model } : pre === 'advice' && adv ? adv.pid : { kp: S.pid.kp || 30, ki: 0, kd: 0, kff: 0 };
      S.moved = adv ? adv.key : null; setSliders(); draw();
      q('#pidSimAdvice').textContent = adv ? `The rules suggest: ${advice.reason}` : '';
    }
  });
}
