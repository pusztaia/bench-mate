// @ts-check
// Diagnose -> PID: the PID the machine has, how the heat-ups and shots went under each value, a rule-based suggestion (local, always shown)
// and an AI opinion on request. Read only: nothing here is written to the GaggiMate; the one POST is the question to the AI.
import { normalizeShot } from './shot-parser.js';
import { shotFigures, sinceShots } from './pid-figures.js';
import { adviseFrom, canonPid, coefficientName, isCoolDown, THRESHOLDS } from './pid-advice.js';
import { pidContext, contextKey } from './pid-context.js';
import { summarize } from './pid-model.js';
import { modelCardHtml } from './pid-model-card.js';
import { heatupsCardHtml, COMPARE_MAX } from './pid-heatups-card.js';
import { pidEntries, comparedWith, heatSvg, heatKeyHtml, pidRowsHtml } from './pid-overview.js';
import { flushesCardHtml } from './pid-flushes-card.js';
import { simCardHtml, mountSim } from './pid-sim-card.js';
import { pumpCardHtml } from './pump-model-card.js';
import { parseCoeffs } from './pump-model.js';
import { esc, api } from './util.js';
const PUMP_SHOTS = 50;   // the shots the pump history counts (read when its details are opened)

const root = document.getElementById('pidSection');
const fin = v => typeof v === 'number' && Number.isFinite(v);
const median = values => { const v = values.filter(fin).sort((a, b) => a - b); if (!v.length) return null; const m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
const fmt = (v, digits = 1, unit = '') => (fin(v) ? `${v.toFixed(digits)}${unit}` : '–');
const day = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); };
// the day and the time (24 h, the browser's own time zone): when the AI gave its opinion
const when = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }); };


const state = { overview: null, shots: [], norm: [], pump: { phase: 'idle', pump: null, error: '' }, normBy: new Map(), pumpHist: { open: false, phase: 'idle', rows: [], entries: null, loaded: 0, total: 0, error: '' }, advice: null, context: null, key: '', kept: null, asking: false, askError: '', settings: { heater_w: null }, wattsNote: '', model: { phase: 'idle', summary: null, error: '' }, heat: { open: false, selected: null, curves: new Map(), compare: /** @type {string[]} */ ([]), comparing: false }, flush: { open: false }, versus: '', folds: new Set() };   // versus: the PID chosen to stand beside the machine's own

const pidLabel = pid => {
  const v = String(pid ?? '').split(',');
  return v.length >= 3 ? `Kp ${v[0]} · Ki ${v[1]} · Kd ${v[2]} · Kff ${v[3] ?? 0}` : String(pid ?? '');
};

async function load() {
  const [overview, list] = await Promise.all([api('/api/pid'), api('/api/pid/shots?limit=10').catch(() => [])]);
  const gaps = sinceShots(list);
  const shots = [], norm = [], normBy = new Map();
  for (const row of list) {
    try {
      // the file as stored (?raw=1): reading it never asks the machine for its note
      const raw = await api(`/api/shots/${encodeURIComponent(row.file)}?raw=1`);
      const shot = normalizeShot(raw);
      const figures = shotFigures(shot);
      figures.since_prev_s = gaps.get(row.file) ?? null;
      shots.push({ ...row, figures, since_prev_s: figures.since_prev_s });
      norm.push(shot); normBy.set(row.file, shot);
    } catch { /* an unreadable shot is left out */ }
  }
  try { state.settings = await api('/api/pid/settings'); } catch { state.settings = { heater_w: null }; }
  state.overview = overview;
  state.pumpHist = { ...state.pumpHist, phase: 'idle', entries: null };   // a refresh counts the shots again when the details are open
  state.shots = shots;
  state.norm = norm; state.normBy = normBy;
  try { state.pump = { phase: 'done', pump: await api('/api/machine/pump-model'), error: '' }; } catch (err) { state.pump = { phase: 'done', pump: null, error: err.message }; }   // the machine's pump flow model (read only)
  try { state.pumpHist.rows = (await api('/api/pump/history')).rows || []; } catch { state.pumpHist.rows = []; }   // ... and its history (the read above notes a new value)
  const current = overview.history.length ? overview.history[overview.history.length - 1] : null;
  state.current = current;
  state.advice = adviseFrom({ pid: current?.pid, heatups: overview.heatups, flushes: overview.flushes, shots, heaterW: state.settings.heater_w });
  state.context = pidContext({ pid: current?.pid, since: current?.seen_at_utc, now: Date.now(), heatups: overview.heatups, flushes: overview.flushes, shots, observations: state.advice.observations, advice: state.advice, heaterW: state.settings.heater_w });
  state.key = contextKey(state.context);
  try { state.kept = await api('/api/pid/advice'); } catch { state.kept = null; }
}

const COLD_BELOW_C = 50;   // the table's cold start (the advice has its own, relative to the target)

function tableRows() {
  const groups = new Map();
  for (const h of state.overview.heatups) { const k = canonPid(h.pid); if (k) (groups.get(k) ?? groups.set(k, { heat: [], shots: [] }).get(k)).heat.push(h); }
  for (const s of state.shots) { const k = canonPid(s.pid); if (k && !s.pid_changed) (groups.get(k) ?? groups.set(k, { heat: [], shots: [] }).get(k)).shots.push(s); }
  const now = canonPid(state.current?.pid);
  return [...groups].reverse().map(([pid, g]) => {
    const up = g.heat.filter(h => !isCoolDown(h)), cool = g.heat.length - up.length;   // cool-downs (steam back to brew) have no overshoot to read
    const cold = up.filter(h => h.start_c < COLD_BELOW_C);   // alone comparable between PID values: a warm start hardly overshoots whatever the PID
    return `<tr${pid === now ? ' class="now"' : ''}><th scope="row">${esc(pidLabel(pid))}${pid === now ? ' <span class="pid-tag">now</span>' : ''}</th>
    <td>${up.length}${cool ? ` <span class="pid-note" title="Cool-downs from a higher temperature: not counted in Step, Overshoot, Settle and Full power; the rest ripple uses them">+${cool} cool</span>` : ''}</td><td>${fmt(median(up.map(h => Math.abs(h.target_c - h.start_c))), 0, ' °C')}</td><td>${fmt(median(up.map(h => h.overshoot_c)), 1, ' °C')}</td><td>${fmt(median(up.map(h => h.settle_s)), 0, ' s')}</td>
    <td>${cold.length}</td><td>${fmt(median(cold.map(h => h.overshoot_c)), 1, ' °C')}</td><td>${fmt(median(cold.map(h => h.settle_s)), 0, ' s')}</td>
    <td>${fmt(median(g.heat.map(h => h.rest?.p2p)), 1, ' °C')}</td><td>${fmt(median(up.map(h => h.hp_saturated_s)), 0, ' s')}</td>
    <td>${g.shots.length}</td><td>${fmt(median(g.shots.map(s => s.figures.main.mean_error)), 1, ' °C')}</td></tr>`;
  }).join('');
}

function adviceCard() {
  const a = state.advice;
  if (a.status === 'no_data') {
    const need = THRESHOLDS.minHeatups, have = Math.min(need, state.overview.heatups.filter(h => canonPid(h.pid) === canonPid(state.current?.pid) && !isCoolDown(h)).length);
    return `<div class="pid-advice"><b>Not enough data yet</b><div class="pid-prog" role="img" aria-label="${have} of ${need} heat-ups">${Array.from({ length: need }, (_, n) => `<i${n < have ? ' class="on"' : ''}></i>`).join('')}</div><p>${esc(a.reason)}</p><ul>${a.missing.map(m => `<li>${esc(m)}</li>`).join('')}</ul>
      <p class="pid-note">Heat-ups and shots are collected while BenchMate is running; one heat-up is counted each time the boiler settles on a target.</p></div>`;
  }
  const name = esc(coefficientName(a.coefficient));
  const head = a.status === 'ok' && a.direction === 'set' ? (a.value !== null ? `Set ${name} to ${a.value}` : `Switch ${name} on`)
    : a.status === 'ok' ? `${a.direction === 'up' ? 'Raise' : 'Lower'} ${name} by about ${a.step_pct} %`
    : a.status === 'saturated' ? 'The heater is at its limit' : 'No change suggested';
  return `<div class="pid-advice ${esc(a.status)}"><b>${head}</b> <span class="gm-tag" data-kind="recommended" title="Worked out by rules from the figures above; you set the value on the machine yourself">Recommended</span><p>${esc(a.reason)}</p>${a.check ? `<p class="pid-note"><b>Next:</b> ${esc(a.check)}</p>` : ''}
    <ul class="pid-obs">${a.observations.map(o => `<li>${esc(o)}</li>`).join('')}</ul></div>`;
}

function heaterRow() {
  const w = state.settings.heater_w;
  return `<div class="pid-heater"><label for="pidWatts">Heater</label><input id="pidWatts" type="number" inputmode="numeric" min="300" max="1500" step="10" placeholder="e.g. 1200" value="${w ?? ''}"> <span>W</span>
    <button class="btn small" id="pidWattsSave" type="button">Save</button><span class="pid-note" id="pidWattsNote">${esc(state.wattsNote) || 'Kff = 1000 / watts. The nameplate gives the whole machine (1200 W on a Classic E24); the heater itself is a little less.'}</span></div>`;
}

async function saveWatts() {
  const raw = root.querySelector('#pidWatts').value.trim();
  try {
    state.settings = await api('/api/pid/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ heater_w: raw === '' ? null : raw }) });
    state.wattsNote = raw === '' ? 'Cleared.' : 'Saved.';
    await refresh();
  } catch (err) {
    state.wattsNote = err.message;
    render();
  }
}

function aiBlock() {
  const kept = state.kept?.answer;
  const old = !!state.kept && state.kept.context_key !== state.key;
  const stale = old ? '<p class="pid-note">The figures have changed since this answer; ask again for a fresh one.</p>' : '';
  const answer = kept ? `<div class="pid-ai"><b>${esc(kept.headline)}</b> <span class="gm-tag" data-kind="ai" title="An AI's reading of the figures; check it before you change anything">AI opinion</span><p>${esc(kept.assessment)}</p><p>${esc(kept.suggestion)}</p>${kept.caution ? `<p class="pid-note">${esc(kept.caution)}</p>` : ''}
    <p class="pid-note">AI opinion, check before you change anything · ${esc(state.kept.model || '')} · ${esc(when(state.kept.created_at))}</p>${stale}</div>` : '';
  return `<div class="pid-ask"><button class="btn ai-btn" id="pidAsk" type="button"${state.asking ? ' disabled' : ''}>${state.asking ? 'Asking…' : 'Ask AI'}</button>
    <span class="pid-note">Sends the PID figures (heat-ups, rest ripple, shot holding, heater power; no names, notes, coffee or dates) to the AI set in Settings → AI.</span></div>
    ${state.askError ? `<p class="pid-error" role="alert">${esc(state.askError)} The suggestion above is unaffected.</p>` : ''}${old && answer ? fold('ai', 'The last answer', esc(when(state.kept.created_at)), answer) : answer}`;
}

// a fold that stays open when the view is drawn again
const fold = (id, title, note, html) => `<details class="dg-fold" data-fold="${id}"${state.folds.has(id) ? ' open' : ''}><summary>${title}<small>${note}</small></summary><div>${html}</div></details>`;

function overview() {
  const entries = pidEntries(state.overview.heatups, state.heat.curves, state.current?.pid), other = comparedWith(entries, state.versus);
  return { entries, now: entries.find(e => e.now), other };
}
/** The chart, its key and the rows: drawn again alone when another PID is chosen or the width changes. */
function drawOverview() {
  const { entries, now, other } = overview(), chart = root.querySelector('#pidOverChart');
  if (!chart) return;
  const reading = state.model.phase === 'loading' || state.model.phase === 'idle';
  chart.innerHTML = heatSvg(now, other, chart.clientWidth || 720) || `<p class="pid-note">${reading ? 'Reading the heat-up curves…' : 'No heat-up curve from a colder start is kept yet.'}</p>`;
  root.querySelector('#pidOverKey').innerHTML = reading ? '' : heatKeyHtml(now, other);
  root.querySelector('#pidOverRows').innerHTML = pidRowsHtml(entries, other);
}

function render() {
  const plain = html => `<section class="panel wide"><h2 id="pidTitle">PID</h2>${html}</section>`;
  if (!state.overview) { root.innerHTML = plain('<p class="pid-note">Reading…</p>'); return; }
  const cur = state.current;
  const rows = tableRows();
  root.innerHTML = `<section class="panel" aria-labelledby="pidTitle"><div class="dg-head"><div><h2 id="pidTitle">How the boiler heats up</h2><p class="pid-note">${cur ? `This PID seen since ${esc(day(cur.seen_at_utc))}` : 'No PID value has been seen yet.'}</p></div><button class="btn" id="pidReload" type="button">Refresh</button></div>
      ${cur ? `<dl class="pid-ks" aria-label="${esc(pidLabel(cur.pid))}">${['Kp', 'Ki', 'Kd', 'Kff'].map((k, n) => `<div><dt>${k}</dt><dd>${esc(String(cur.pid).split(',')[n] ?? 0)}</dd></div>`).join('')}</dl>` : ''}
      <div class="pid-over-key" id="pidOverKey"></div><div id="pidOverChart"></div>
      <p class="pid-note">Both start 12 °C under their target; the green band is within 1 °C of it.</p></section>
    <section class="panel" aria-labelledby="pidAdviceTitle"><h2 id="pidAdviceTitle">Advice</h2>
      ${cur ? adviceCard() : '<p class="pid-note">The advice needs a PID value from the machine.</p>'}
      ${cur ? heaterRow() : ''}
      ${cur ? aiBlock() : ''}</section>
    <section class="panel wide" aria-labelledby="pidAllTitle"><div class="dg-head"><h2 id="pidAllTitle">Every PID so far</h2><p class="pid-note">Press one to lay its last heat-up on the chart.</p></div>
      ${rows ? `<div id="pidOverRows"></div>${fold('all', 'All figures', 'every PID, cold starts, rest ripple, shots', `<div class="pid-table-wrap"><table class="pid-table"><thead><tr><th>PID</th><th>Heat-ups</th><th title="The median distance from the temperature a heat-up started at to its target: a small step settles quickly whatever the PID">Step</th><th>Overshoot</th><th>Settle</th><th title="Heat-ups that started below 50 °C">Cold starts</th><th>Cold overshoot</th><th>Cold settle</th><th>Rest ripple</th><th>Full power</th><th>Shots</th><th>Hold error</th></tr></thead><tbody>${rows}</tbody></table></div><p class="pid-note">Medians per PID value (the advice reads them the same way: a few odd heat-ups do not move them).</p>`)}`
        : '<div id="pidOverRows" hidden></div><p class="pid-note">Nothing collected yet. Heat-ups, rest ripple and shot figures are kept while BenchMate is running.</p>'}</section>
    <section class="panel wide" aria-label="More about the boiler and the pump">
      ${heatupsBlock()}
      ${flushesCardHtml({ flushes: state.overview.flushes, open: state.flush.open, when })}
      ${cur ? fold('model', 'Model from your heat-ups', 'the delay, climb rate and lag of the boiler', modelBlock()) : ''}
      ${fold('pump', 'Pump flow', 'what the pump gives at 1 and 9 bar', pumpCardHtml({ ...state.pump, shots: state.norm, history: state.pumpHist }))}
      ${fold('sim', 'PID simulator', 'try a PID on the screen', simCardHtml(simCtx()))}</section>`;
  window.gmPidFold?.setSummary('BenchMate only suggests: you set the PID on the machine.');
  drawOverview();
  root.querySelector('#pidReload')?.addEventListener('click', refresh);
  root.querySelectorAll('[data-fold]').forEach(d => d.addEventListener('toggle', () => { const id = /** @type {HTMLElement} */ (d).dataset.fold; if (/** @type {HTMLDetailsElement} */ (d).open) state.folds.add(id); else state.folds.delete(id); }));
  mountSim(root, simCtx());
  bindPumpHistory();
  bindHeatups();
  root.querySelector('#pidFlushes')?.addEventListener('toggle', e => { state.flush.open = /** @type {HTMLDetailsElement} */ (e.target).open; });
  root.querySelector('#pidAsk')?.addEventListener('click', ask);
  root.querySelector('#pidWattsSave')?.addEventListener('click', saveWatts);
}

// what the simulator needs: the boiler's fitted model (when the heat-up curves were read), the PID the machine has, the heater's watts
function simCtx() { return { summary: state.model.summary, nowPid: state.current?.pid, heaterW: state.settings.heater_w, advice: state.advice, pump: parseCoeffs(state.pump.pump?.coeffs) }; }

function modelBlock() {
  return modelCardHtml({ ...state.model, nowPid: state.current?.pid });
}

// the last 20 heat-ups (the numbers are in the overview already; a row opens its curve, read with the model's curves when the section is opened)
function heatupsBlock() {
  return heatupsCardHtml({ heatups: state.overview.heatups, curves: state.heat.curves, phase: state.model.phase, error: state.model.error, open: state.heat.open, selected: state.heat.selected, compare: state.heat.compare, comparing: state.heat.comparing, when });
}
function redrawHeatups() {
  const el = root.querySelector('#pidHeatups');
  if (el) { el.outerHTML = heatupsBlock(); bindHeatups(); }
}
function bindHeatups() {
  const card = root.querySelector('#pidHeatups');
  card?.addEventListener('toggle', e => { state.heat.open = e.target.open; });
  card?.querySelectorAll('[data-cmp]').forEach(box => box.addEventListener('change', () => {
    const id = /** @type {HTMLInputElement} */ (box).dataset.cmp ?? '', on = /** @type {HTMLInputElement} */ (box).checked, now = state.heat.compare;
    state.heat.compare = on ? [...now.filter(x => x !== id), id].slice(0, COMPARE_MAX) : now.filter(x => x !== id);
    if (state.heat.compare.length < 2) state.heat.comparing = false;
    redrawHeatups();
  }));
  card?.querySelector('[data-cmp-open]')?.addEventListener('click', () => { state.heat.comparing = !state.heat.comparing; redrawHeatups(); });
  card?.querySelector('[data-cmp-clear]')?.addEventListener('click', () => { state.heat.compare = []; state.heat.comparing = false; redrawHeatups(); });
  card?.querySelectorAll('[data-heat]').forEach(b => b.addEventListener('click', () => { state.heat.selected = state.heat.selected === b.dataset.heat ? null : b.dataset.heat; redrawHeatups(); }));
}

// The heat-up curves are read when the PID section is opened (it is folded at first), the newest 20, four files at a time, once per page.
async function loadModel() {
  if (state.model.phase === 'loading' || state.model.phase === 'done') return;
  state.model = { phase: 'loading', summary: null, error: '' };
  if (state.overview) render();   // (a PID section that failed to load keeps its own message)
  try {
    const list = await api('/api/pid/curves?kind=heatup&limit=20');
    const records = [];
    for (let i = 0; i < list.length; i += 4) {
      const batch = await Promise.all(list.slice(i, i + 4).map(row => api(`/api/pid/curves/${encodeURIComponent(row.file)}`).catch(() => null)));
      records.push(...batch.filter(Boolean));
    }
    state.heat.curves = new Map(records.filter(r => r.started_at_utc).map(r => [r.started_at_utc, r]));
    state.model = { phase: 'done', summary: summarize(records.reverse()), error: '' };   // the list is newest first: the fit wants the oldest first, so `latest` is the newest
  } catch (err) {
    state.model = { phase: 'error', summary: null, error: err.message };
  }
  if (state.overview) render();
}

async function ask() {
  state.asking = true;
  state.askError = '';
  render();
  try {
    state.kept = await api('/api/pid/advice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ context: state.context, context_key: state.key }) });
  } catch (err) {
    state.askError = err.status === 503 ? 'No AI is set up (Settings → AI).' : `The AI could not answer: ${err.message}`;
  }
  state.asking = false;
  render();
}

// the pump value's history: the shots under each value are read (four at a time) when its details are opened, and only that card is redrawn
function bindPumpHistory() {
  root.querySelector('#pidPumpHistory')?.addEventListener('toggle', e => { state.pumpHist.open = e.target.open; if (e.target.open) loadPumpShots(); });
}
function redrawPump() {
  const el = root.querySelector('#pidPump');
  if (el) { el.outerHTML = pumpCardHtml({ ...state.pump, shots: state.norm, history: state.pumpHist }); bindPumpHistory(); }
}
async function loadPumpShots() {
  const h = state.pumpHist;
  if (h.phase !== 'idle') return;
  h.phase = 'loading'; h.loaded = 0; h.entries = []; redrawPump();
  try {
    const list = await api(`/api/pid/shots?limit=${PUMP_SHOTS}`);
    h.total = list.length;
    for (let i = 0; i < list.length; i += 4) {
      const batch = await Promise.all(list.slice(i, i + 4).map(async row => {
        let shot = state.normBy.get(row.file) || null;
        if (!shot) { try { shot = normalizeShot(await api(`/api/shots/${encodeURIComponent(row.file)}?raw=1`)); } catch { shot = null; } }
        return { timestamp_iso_utc: row.timestamp_iso_utc, shot };
      }));
      h.entries.push(...batch); h.loaded = h.entries.length; redrawPump();
    }
    h.phase = 'done';
  } catch (err) { h.phase = 'done'; h.error = err.message; }
  redrawPump();
}

async function refresh() {
  try { await load(); } catch (err) { state.overview = null; root.innerHTML = `<section class="panel wide"><h2 id="pidTitle">PID</h2><p class="pid-note">The PID data could not be read: ${esc(err.message)}</p></section>`; return; }
  render();
}

if (root) {
  root.addEventListener('click', e => {   // a row of Every PID so far
    const b = /** @type {HTMLElement} */ (e.target).closest('[data-pid]');
    if (!b) return;
    state.versus = b.dataset.pid ?? '';
    drawOverview();
    root.querySelector(`[data-pid="${CSS.escape(state.versus)}"]`)?.focus();   // the rows were drawn again
  });
  let resized = 0;
  addEventListener('resize', () => { clearTimeout(resized); resized = setTimeout(() => { if (state.overview && !root.hidden) drawOverview(); }, 150); });
  render();
  refresh();
  // the card asks for the curves when its section is opened, or at once when it was left open
  document.addEventListener('gm-fold', e => { if (e.detail?.id === 'pid' && e.detail.open) loadModel(); });
  if (window.gmPidFold?.isOpen()) loadModel();
}
