// @ts-check
import { renderGauge, tempScale } from './gauges.js';
import { createTabs } from './viewer/tabs.js';
import { esc } from './util.js';
// Cleaning: GET /api/machine/cleaning (the machine's own schedule, or the synced shots of the backflush profile)
const $ = id => document.getElementById(id);
// the views are tabs (viewer/tabs.js); a view that was folded before keeps the small interface the other code uses (a summary line, open, isOpen), now as a tooltip on its tab
const wide = () => getComputedStyle($('tabBtnPid')).display !== 'none';   // no PID on a phone
const tabIds = ['health', 'pid', 'cleaning', 'backflush', 'backup', 'firmware'];
const tabs = createTabs({ list: $('dgTabs'), storageKey: 'gm-diagnose-tab', panels: { health: $('health'), pid: $('pidSection'), cleaning: $('cleaning'), backflush: $('backflush'), backup: $('backup'), firmware: $('firmware') },
  onSelect: id => { if (id === 'pid' && !wide()) { queueMicrotask(() => tabs.select('health')); return; }   // (a keyboard on a phone must not land on the hidden view)
    if (id === 'pid') document.dispatchEvent(new CustomEvent('gm-fold', { detail: { id: 'pid', open: true } }));
    document.dispatchEvent(new CustomEvent('gm-diagnose-tab', { detail: { id } })); } });   // a tab's module loads when it opens (firmware-page.js)
const viewApi = (id, tabEl) => ({ setSummary: text => { tabEl.title = text || ''; }, open: () => tabs.select(id), isOpen: () => tabs.current() === id });
const pidFold = window.gmPidFold = viewApi('pid', $('tabBtnPid'));   // (pid-page.js sets its summary)
const cleaningFold = viewApi('cleaning', $('tabBtnCleaning'));
const fromAddress = () => { const id = location.hash.slice(1); if (tabIds.includes(id) && (id !== 'pid' || wide())) tabs.select(id); };
if (!wide() && tabs.current() === 'pid') tabs.select('health');
fromAddress();
addEventListener('hashchange', fromAddress);
const fmtDay = iso => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
function ago(iso) {
  const days = Math.floor((Date.now() - Date.parse(iso)) / 86400000);
  return days <= 0 ? 'Today' : days === 1 ? 'Yesterday' : `${days} days ago`;
}
function plural(n, word) { return `${n} ${word}${n === 1 ? '' : 's'}`; }
function item(title, x, fromHistory, action = '') {
  if (!x) return '';
  const state = x.due == null ? 'unknown' : x.due ? 'due' : 'ok';
  const badge = x.due == null ? '' : `<span class="clean-badge ${x.due ? 'due' : 'ok'}">${x.due ? 'Due' : 'Not due'}</span>`;
  // one line: when (big), then the date, the shots since and the machine's interval
  const details = [
    x.last_utc ? esc(fmtDay(x.last_utc)) : (fromHistory ? 'run one here, or mark it done after a backflush at the machine' : 'the machine has no date for it yet'),
    x.last_utc || !fromHistory ? `<b>${esc(plural(x.shots_since, 'shot'))}</b> since` : `<b>${esc(plural(x.shots_since, 'shot'))}</b> synced, none of them a backflush`,
    x.interval_days || x.interval_shots ? `every ${[x.interval_days && plural(x.interval_days, 'day'), x.interval_shots && plural(x.interval_shots, 'shot')].filter(Boolean).join(' or ')}` : '',
  ].filter(Boolean).join(' · ');
  return `<div class="clean-item ${state === 'due' ? 'due' : state === 'unknown' ? 'unknown' : ''}"><div class="clean-sum">`
    + `<div class="clean-head"><span class="clean-title">${esc(title)}</span>${badge}</div>`
    + `<div class="clean-main"><span class="clean-when">${esc(x.last_utc ? ago(x.last_utc) : 'Not recorded')}</span><span class="clean-date">${details}</span></div></div>${action}</div>`;
}
async function loadCleaning() {
  const grid = $('cleaningGrid'), source = $('cleaningSource');
  try {
    const r = await fetch('/api/machine/cleaning', { cache: 'no-store' });
    const c = await r.json();
    if (!r.ok) throw new Error(c.error || r.status);
    bf.cleaning = c;
    const fromHistory = c.source === 'history';
    // Without the cleaning schedule the backflush is one of the machine's profiles named Backflush, chosen here
    bf.profiles = null;
    if (fromHistory && !c.machine_error) {
      try { bf.profiles = (await (await fetch('/api/machine/backflush/profiles', { cache: 'no-store' })).json()).profiles || []; } catch { bf.profiles = []; }
    }
    // Run backflush whenever the machine answers; without the cleaning schedule the server selects the chosen
    // profile and records a finished run here, and Mark as done records one made at the machine
    const none = bf.profiles && !bf.profiles.length;
    const pick = !bf.profiles ? ''
      : none ? '<span class="bf-none">No profile named “Backflush” on the GaggiMate: create one (or rename yours) to run it from here.</span>'
        : `<label class="bf-pick">Profile<select id="backflushProfile">${bf.profiles.map(x =>
          `<option value="${esc(x.id)}"${x.id === bf.choice ? ' selected' : ''}>${esc(x.label)}${x.utility ? '' : ' (runs as a shot)'}</option>`).join('')}</select></label>`;
    // Run needs the machine; Mark as done only records here, so it stays when the machine does not answer
    const runBtn = c.machine_error ? ''
      : `${pick}<button class="btn small" id="backflushBtn" type="button"${bf.running || none ? ' disabled' : ''}>Run backflush</button><span class="gm-tag dg-write" title="This sends a command to the GaggiMate, and it asks first">Writes to the machine · asks first</span>`;
    const doneBtn = fromHistory ? '<button class="btn small" id="backflushDone" type="button" title="Backflushed at the machine: record it here">Mark as done</button>' : '';
    const run = runBtn || doneBtn ? `<div class="clean-actions">${runBtn}${doneBtn}</div>` : '';
    grid.innerHTML = item('Backflush', c.backflush, fromHistory, run) + item('Descaling', c.descaling, fromHistory);
    cleaningFold.setSummary(`Backflush: ${c.backflush?.last_utc ? ago(c.backflush.last_utc) : 'not recorded'}`);
    $('backflushBtn')?.addEventListener('click', runBackflush);
    $('backflushProfile')?.addEventListener('change', e => { bf.choice = e.target.value; try { localStorage.setItem('gm-backflush-profile', bf.choice); } catch { /* not kept */ } });
    $('backflushDone')?.addEventListener('click', markBackflushDone);
    // the server's own unreachable message is already in words; any other failure in words, its details on hover
    const machineWords = !c.machine_error ? '' : /cannot be reached/.test(c.machine_error) ? c.machine_error
      : 'The machine’s settings could not be read, so Run backflush is not offered.';
    source.textContent = fromHistory
      ? `From backflushes run or marked done here and the synced shots${machineWords ? `. ${machineWords}` : ': this firmware does not report its cleaning schedule.'}`
      : 'From the machine’s cleaning schedule.';
    source.title = c.machine_error || '';
  } catch (err) {
    grid.innerHTML = `<div class="empty">Could not read it: ${esc(err.message)}</div>`;
    source.textContent = '';
  }
}

// Run backflush: the machine's own cleaning start (POST /api/machine/backflush, asked first), then its progress
// from the live status until it ends. The firmware records a finished backflush itself and leaves its
// backflush profile selected, so the profile selected before is offered again.
const bf = { running: false, previous: null, timer: null, cleaning: null, lastBefore: null, profiles: null, choice: null, seconds: null, trace: [] };
try { bf.choice = localStorage.getItem('gm-backflush-profile'); } catch { /* none */ }
const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  .then(async r => { const b = await r.json().catch(() => ({})); if (!r.ok) throw new Error(b.error || r.status); return b; });
function showRun(kind, html, buttons = '') {
  const box = $('backflushRun');
  box.hidden = !kind;
  box.className = `backflush-run ${kind || ''}`;
  $('backflushMsg').innerHTML = html;
  $('backflushBtns').innerHTML = buttons;
}
async function runBackflush() {
  const chosen = bf.profiles?.find(x => x.id === $('backflushProfile')?.value);
  if (!await gmConfirm({
    title: 'Run a backflush on the GaggiMate?', confirm: 'Run backflush',
    body: `Lock in the portafilter with the blind basket (and backflush detergent if you use it). ${chosen
      ? `The machine selects “${chosen.label}” and runs it. Run to the end, it is recorded here.`
      : 'The machine selects its backflush profile and runs it, pressurising and releasing in turn. Run to the end, it records the backflush.'}`,
    warning: 'Only with the blind basket in: without it, hot water sprays out of the group head.' })) return;
  const btn = $('backflushBtn');
  if (btn) btn.disabled = true;
  try {
    const res = await post('/api/machine/backflush', chosen ? { profile_id: chosen.id } : {});
    if (!res.ok) throw new Error('the machine did not start the backflush');
    bf.running = true;
    bf.stopError = ''; bf.failedPolls = 0;
    bf.previous = res.previous_profile;
    bf.lastBefore = bf.cleaning?.backflush?.last_utc ?? null;
    bf.seconds = Number(res.seconds) > 0 ? Number(res.seconds) : null;
    bf.trace = [];
    showLive(null);
    showRun('running', '<b>Backflush starting…</b>', '<button class="btn small" id="backflushStop" type="button">Stop</button>');
    $('backflushStop').addEventListener('click', stopBackflush);
    pollBackflush();
  } catch (err) {
    showRun('error', `Not started: ${esc(err.message)}`);
    if (btn) btn.disabled = false;
  }
}
// Live instruments while the backflush runs, from the same /api/live/status the poll reads every second:
// pressure and temperature dials, the phase with its time left (a time phase: pt/pp in ms), the run's
// elapsed / left time against the profile's length (`seconds` from the start; unknown: elapsed only) and
// the pressure of this run so far.
function showLive(st) {
  cleaningFold.open();   // a run in progress is never hidden behind another view
  $('bfLive').hidden = false;
  const proc = st?.process || null;
  renderGauge($('bfPressure'), { value: st?.pr ?? null, target: st?.pt ?? null, min: 0, max: 12, major: 2, minor: 0.5, unit: ' bar', color: 'var(--gm-pressure)' });
  renderGauge($('bfTemp'), { value: st?.ct ?? null, target: st?.tt ?? null, ...tempScale(st || {}), unit: '°C', color: 'var(--gm-temp)' });
  if (!proc) { $('bfPhase').textContent = 'Starting…'; return; }
  const elapsed = Number(proc.e) / 1000;
  $('bfPhase').textContent = proc.l || '–';
  const phaseLeft = proc.tt === 'time' && Number.isFinite(Number(proc.pt)) && Number.isFinite(Number(proc.pp))
    ? Math.max(0, (Number(proc.pt) - Number(proc.pp)) / 1000) : null;
  $('bfPhaseLeft').textContent = phaseLeft == null ? '–' : `${Math.ceil(phaseLeft)} s`;
  if (bf.seconds && Number.isFinite(elapsed)) {
    $('bfTotalLabel').textContent = 'Total left';
    $('bfTotal').textContent = `${Math.max(0, Math.ceil(bf.seconds - elapsed))} s`;
    $('bfProgress').style.width = `${Math.min(100, elapsed / bf.seconds * 100).toFixed(1)}%`;
  } else {
    $('bfTotalLabel').textContent = 'Elapsed';
    $('bfTotal').textContent = Number.isFinite(elapsed) ? `${Math.floor(elapsed)} s` : '–';
    $('bfProgress').style.width = '0';
  }
  if (Number.isFinite(elapsed) && Number.isFinite(Number(st.pr))) bf.trace.push([elapsed, Number(st.pr)]);
  drawTrace();
}
function drawTrace() {
  const host = $('bfTrace'), W = Math.max(240, Math.round(host.clientWidth || 320)), H = 96, L = 24, R = 6, T = 6, B = 16;
  const css = getComputedStyle(document.documentElement), c = n => css.getPropertyValue(n).trim();
  const last = bf.trace.length ? bf.trace[bf.trace.length - 1][0] : 0;
  const total = bf.seconds ? Math.max(bf.seconds, Math.ceil(last)) : Math.max(15, Math.ceil(last / 15) * 15);
  const maxP = Math.max(12, ...bf.trace.map(p => p[1]));
  const X = t => L + t / total * (W - L - R), Y = v => T + (1 - v / maxP) * (H - T - B);
  let out = '';
  [0, 6, 12].forEach(v => { out += `<line x1="${L}" y1="${Y(v)}" x2="${W - R}" y2="${Y(v)}" stroke="${c('--gm-line')}"/><text x="${L - 4}" y="${Y(v) + 4}" text-anchor="end" font-size="10" fill="${c('--gm-faint')}">${v}</text>`; });
  out += `<text x="${L}" y="${H - 3}" font-size="10" fill="${c('--gm-faint')}">0 s</text><text x="${W - R}" y="${H - 3}" text-anchor="end" font-size="10" fill="${c('--gm-faint')}">${total} s</text>`;
  if (bf.trace.length > 1) out += `<path d="${bf.trace.map(([t, v], i) => `${i ? 'L' : 'M'}${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(' ')}" fill="none" stroke="${c('--gm-pressure')}" stroke-width="2" stroke-linejoin="round"/>`;
  host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Pressure during this backflush">${out}</svg>`;
}
async function stopBackflush() {
  $('backflushStop').disabled = true;
  try { await post('/api/machine/shot', { action: 'stop' }); }
  catch (err) { bf.stopError = `Stop failed: ${err.message}`; $('backflushStop').disabled = false; }   // the button stays: the backflush may still run
}
async function pollBackflush() {
  clearTimeout(bf.timer);
  let st = null;
  try { st = (await post('/api/live/status', { sample_seconds: 0.6 })).status; } catch { /* try again */ }
  bf.failedPolls = st ? 0 : (bf.failedPolls || 0) + 1;
  const proc = st && st.process;
  if (!st || (proc && proc.a)) {
    const stopNote = bf.stopError ? ` · <span class="bad">${esc(bf.stopError)}</span>` : '';
    if (proc) {
      const secs = Number(proc.e) / 1000;
      $('backflushMsg').innerHTML = `<b>Backflush running</b> · ${esc(proc.l || '')}${Number.isFinite(secs) && secs > 0 ? ` · ${secs.toFixed(0)} s` : ''}${stopNote}`;
    } else if (bf.failedPolls >= 15) {
      $('backflushMsg').innerHTML = `<b>Lost contact with the machine</b> · the backflush may still be running; Stop stays here${stopNote}`;
    }
    if (st) showLive(st);
    bf.timer = setTimeout(pollBackflush, 1000);
    return;
  }
  bf.running = false;
  $('bfLive').hidden = true;
  await new Promise(r => setTimeout(r, 800));  // the server records a finished run on the same status message
  await loadCleaning();
  const recorded = (bf.cleaning?.backflush?.last_utc ?? null) !== bf.lastBefore;
  const prev = bf.previous;
  const here = bf.cleaning?.source === 'history';  // firmware without the cleaning schedule: recorded by BenchMate
  showRun('ok', `<b>Backflush finished.</b> ${recorded ? (here ? 'Recorded here.' : 'The machine recorded it.') : `Stopped before the end, so it was not recorded${here ? '' : ' by the machine'}.`}`
    + (prev ? ` The backflush profile is still selected.` : ''),
    prev ? `<button class="btn small" id="backflushReselect" type="button">Select ${esc(prev.label || prev.id)} again</button>` : '');
  $('backflushReselect')?.addEventListener('click', reselectPrevious);
}
async function markBackflushDone() {
  try {
    await post('/api/machine/backflush/done', {});
    await loadCleaning();
    showRun('ok', '<b>Recorded:</b> backflushed today. Nothing was sent to the machine.');
  } catch (err) {
    showRun('error', `Not recorded: ${esc(err.message)}`);
  }
}
async function reselectPrevious() {
  const prev = bf.previous;
  if (!prev || !await gmConfirm({ title: `Select "${prev.label || prev.id}" on the GaggiMate?`, confirm: 'Select it', cancel: 'Not now',
    body: 'It becomes the active profile again, ready for the next shot. Nothing is brewed.' })) return;
  try {
    await post('/api/profiles/select', { id: prev.id });
    bf.previous = null;
    showRun('ok', `<b>${esc(prev.label || prev.id)}</b> is selected again.`);
  } catch (err) {
    showRun('error', `Not selected: ${esc(err.message)}`, $('backflushBtns').innerHTML);
    $('backflushReselect')?.addEventListener('click', reselectPrevious);
  }
}
// Backflush guide: four values (GET/POST /api/backflush/guide, saved in data/backflush-profile.json, nothing sent),
// the profile they make drawn as the pump's on/off steps, and its explicit, confirmed Write to GaggiMate
// (POST /api/machine/backflush/profile: the server builds the profile from the saved values, under 'flush').
const bfg = { guide: null, profile: null };
const BFG_FIELDS = { pressurize_s: 'bfgPress', depressurize_s: 'bfgDepress', cycles: 'bfgCycles', temperature: 'bfgTemp' };
// the same profile as server.build_backflush_profile, for the preview while editing
function bfgBuild(v) {
  const phase = (name, valve, duration, pump) => ({ name, phase: 'brew', valve, duration, temperature: 0, transition: { type: 'instant', duration: 0, adaptive: false }, pump });
  const phases = [];
  for (let i = 0; i < v.cycles; i++) phases.push(phase('Pressurize', 1, v.pressurize_s, 100), phase('Depressurize', 0, v.depressurize_s, 0));
  return { label: '[Utility] Backflush', type: 'standard', description: '', temperature: v.temperature, utility: true, phases };
}
function bfgFormValues() {
  if (!bfg.guide) return null;
  const out = {};
  for (const [key, id] of Object.entries(BFG_FIELDS)) {
    const el = $(id), [lo, hi] = bfg.guide.limits[key], n = Number(el.value);
    const ok = el.value !== '' && Number.isFinite(n) && n >= lo && n <= hi && (key !== 'cycles' || Number.isInteger(n));
    el.setCustomValidity(ok ? '' : `${lo}–${hi}`);
    if (!ok) return null;
    out[key] = n;
  }
  return out;
}
const bfgSame = (a, b) => Object.keys(BFG_FIELDS).every(k => Number(a[k]) === Number(b[k]));
function bfgShow(values) {
  // the tiles, the steps and the chart follow the values in the form
  const total = values.cycles * (values.pressurize_s + values.depressurize_s);
  const text = { press: values.pressurize_s, depress: values.depressurize_s, cycles: values.cycles, total };
  document.querySelectorAll('[data-bfg]').forEach(el => {
    const k = el.dataset.bfg;
    el.textContent = k === 'edited' ? (bfgSame(values, bfg.guide.defaults) ? '' : ' (edited)') : String(text[k]);
  });
  bfg.profile = bfgBuild(values);
  drawBfgChart();
}
function bfgFormChanged() {
  if (!bfg.guide) return;
  const values = bfgFormValues(), saved = bfg.guide.params;
  $('bfgSave').disabled = !values || bfgSame(values, saved);
  $('bfgFormResult').className = 'bfg-result' + (values ? '' : ' error');
  $('bfgFormResult').textContent = !values ? 'Out of range: ' + Object.entries(BFG_FIELDS).filter(([, id]) => !$(id).checkValidity())
    .map(([key, id]) => `${$(id).closest('label').firstChild.textContent.trim()} ${bfg.guide.limits[key].join('–')}`).join(', ')
    : bfgSame(values, saved) ? '' : 'Not saved yet.';
  if (values) bfgShow(values);
}
function bfgFill(guide) {
  bfg.guide = guide;
  for (const [key, id] of Object.entries(BFG_FIELDS)) {
    const el = $(id), [lo, hi] = guide.limits[key];
    el.min = lo; el.max = hi; el.value = guide.params[key];
  }
  $('bfgReset').disabled = guide.is_default;
  $('bfgSave').disabled = true;
  bfgShow(guide.params);
}
function bfgChartSvg(profile, width) {
  const css = getComputedStyle(document.documentElement), v = n => css.getPropertyValue(n).trim();
  const line = v('--gm-line'), muted = v('--gm-muted'), faint = v('--gm-faint'), pump = v('--gm-pressure');
  const W = Math.max(300, Math.round(width)), H = W < 520 ? 200 : 230, L = 34, R = 12, T = 26, B = 24, PW = W - L - R, PH = H - T - B;
  const phases = profile.phases || [], total = phases.reduce((a, ph) => a + Math.max(0, Number(ph.duration) || 0), 0) || 1;
  const X = t => L + t / total * PW, Y = pct => T + (1 - pct / 100) * PH;
  const pumpPct = ph => typeof ph.pump === 'number' ? ph.pump : (Number(ph.pump?.pressure) > 0 ? 100 : 0);
  let out = '';
  [0, 25, 50, 75, 100].forEach(pct => {
    out += `<line x1="${L}" y1="${Y(pct)}" x2="${W - R}" y2="${Y(pct)}" stroke="${line}"/>`
      + `<text x="${L - 6}" y="${Y(pct) + 4}" text-anchor="end" fill="${faint}" font-size="11">${pct}</text>`;
  });
  const step = W < 520 ? 15 : 5;
  for (let t = 0; t <= total + 1e-9; t += step)
    out += `<text x="${X(t).toFixed(1)}" y="${H - 6}" text-anchor="${t === 0 ? 'start' : t >= total ? 'end' : 'middle'}" fill="${faint}" font-size="11">${t}s</text>`;
  let t = 0, d = '';
  phases.forEach((ph, i) => {
    const dur = Math.max(0, Number(ph.duration) || 0), x0 = X(t), x1 = X(t + dur), pct = pumpPct(ph);
    if (pct === 0) out += `<rect x="${x0.toFixed(1)}" y="${T}" width="${(x1 - x0).toFixed(1)}" height="${PH}" fill="${muted}" opacity=".07"/>`;
    if (i) out += `<line x1="${x0.toFixed(1)}" y1="${T - 4}" x2="${x0.toFixed(1)}" y2="${H - B}" stroke="${muted}" stroke-opacity=".35"/>`;
    const name = String(ph.name || ''), fit = (x1 - x0 - 6) / 6;
    if (fit >= name.length) out += `<text x="${(x0 + 4).toFixed(1)}" y="${T - 9}" fill="${muted}" font-size="11" font-weight="600">${esc(name)}</text>`;
    else if (fit >= 1) out += `<text x="${(x0 + 4).toFixed(1)}" y="${T - 9}" fill="${muted}" font-size="11" font-weight="600">${esc(name.slice(0, 1))}<title>${esc(name)}</title></text>`;
    d += `${d ? 'L' : 'M'}${x0.toFixed(1)},${Y(pct).toFixed(1)} L${x1.toFixed(1)},${Y(pct).toFixed(1)} `;
    t += dur;
  });
  out += `<path d="${d}L${X(total).toFixed(1)},${Y(0).toFixed(1)} L${X(0).toFixed(1)},${Y(0).toFixed(1)} Z" fill="${pump}" opacity=".10"/>`
    + `<path d="${d.trim()}" fill="none" stroke="${pump}" stroke-width="2.5" stroke-linejoin="round"/>`;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Pump steps of ${esc(profile.label || 'the backflush profile')}">${out}</svg>`;
}
function drawBfgChart() {
  const host = $('bfgChart');
  if (!bfg.profile || !host.clientWidth) return;
  host.innerHTML = bfgChartSvg(bfg.profile, host.clientWidth);
}
// the charts read the --gm-* colours when they are drawn: redraw them when the theme changes
document.addEventListener('gm-theme-changed', () => { drawBfgChart(); if ($('bfTrace').firstChild) drawTrace(); });
async function loadBfgProfile() {
  try {
    const r = await fetch('/api/backflush/guide', { cache: 'no-store' });
    const guide = await r.json();
    if (!r.ok) throw new Error(guide.error || r.status);
    bfgFill(guide);
    $('bfgLegend').innerHTML = '<span><i style="background:var(--gm-pressure)"></i>Pump (%)</span><span>Shaded: Depressurize, pump off and valve open</span>';
    if (typeof ResizeObserver === 'function') {
      let w = 0;
      new ResizeObserver(([e]) => { const nw = Math.round(e.contentRect.width); if (nw && nw !== w) { w = nw; requestAnimationFrame(drawBfgChart); } }).observe($('bfgChart'));
    }
  } catch (err) {
    $('bfgChart').innerHTML = `<div class="empty">Could not load the profile: ${esc(err.message)}</div>`;
  }
}
async function saveBfg(body, message) {
  const out = $('bfgFormResult');
  $('bfgSave').disabled = $('bfgReset').disabled = true;
  try {
    bfgFill(await post('/api/backflush/guide', body));
    out.className = 'bfg-result ok';
    out.textContent = message;
    return true;
  } catch (err) {
    out.className = 'bfg-result error';
    out.textContent = `Not saved: ${err.message}`;
    bfgFormChanged();
    return false;
  }
}
$('bfgForm').addEventListener('input', bfgFormChanged);
$('bfgForm').addEventListener('submit', e => {
  e.preventDefault();
  const values = bfgFormValues();
  if (values) saveBfg({ params: values }, 'Saved here. Write to GaggiMate puts it on the machine.');
});
$('bfgReset').addEventListener('click', () => saveBfg({ reset: true }, 'Back to 5 × 5 s / 10 s, saved here.'));
$('bfgDownload').addEventListener('click', () => {
  const v = bfgFormValues() || bfg.guide.params, a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(bfgBuild(v), null, 2) + '\n'], { type: 'application/json' }));
  a.download = `backflush-${v.cycles}x${v.pressurize_s}s-${v.depressurize_s}s.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
async function writeBfgProfile() {
  const out = $('bfgResult');
  const values = bfgFormValues();
  if (!values) { out.className = 'bfg-result error'; out.textContent = 'Fix the values first.'; return; }
  const unsaved = !bfgSame(values, bfg.guide.params);
  const total = values.cycles * (values.pressurize_s + values.depressurize_s);
  if (!await gmConfirm({
    title: 'Write this backflush profile to the GaggiMate?', confirm: 'Write to GaggiMate',
    body: `It replaces the machine’s built-in “[Utility] Backflush” (id flush) with ${values.cycles} × (${values.pressurize_s} s Pressurize + ${values.depressurize_s} s Depressurize), ${total} s in all, at ${values.temperature} °C. The machine’s own backflush start, its cleaning reminder and Run backflush then run this cycle.${unsaved ? '\n\nThe values are saved here first.' : ''}\n\nNothing is started.`,
    warning: 'The firmware does not let the built-in profile be deleted: to go back, write the default values (Reset to 5 × 5 s / 10 s) again.',
    danger: true })) return;  // it overwrites a system profile: the red confirm, Cancel focused
  if (unsaved && !await saveBfg({ params: values }, 'Saved here.')) return;
  const btn = $('bfgWrite');
  btn.disabled = true;
  out.className = 'bfg-result';
  out.textContent = 'Writing…';
  try {
    const res = await post('/api/machine/backflush/profile', {});
    const v = bfg.guide.params;
    out.className = 'bfg-result ok';
    out.textContent = res.replaced
      ? `Written: “${res.replaced}” on the GaggiMate is now ${v.cycles} × ${v.pressurize_s} s / ${v.depressurize_s} s.`
      : 'Written: the GaggiMate had no built-in backflush profile; it now has this one.';
    loadCleaning();
  } catch (err) {
    out.className = 'bfg-result error';
    out.textContent = `Not written: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}
$('bfgWrite').addEventListener('click', writeBfgProfile);
loadBfgProfile();

$('cleaningReload').addEventListener('click', loadCleaning);
document.addEventListener('gm-host-saved', loadCleaning);
loadCleaning();

// the original interface through BenchMate (Settings -> GaggiMate): a link only while the second port is on
function showOwnUi(st) {
  for (const a of [$('gmOwnUi'), $('fwOwnUi')]) {   // the page head's link and the Firmware card's GaggiMate icon
    a.hidden = !(st && st.running);
    if (st && st.running) a.href = `${location.protocol}//${location.hostname}:${st.port}/`;
  }
}
fetch('/api/proxy', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(showOwnUi).catch(() => {});
document.addEventListener('gm-proxy-changed', e => showOwnUi(e.detail));
