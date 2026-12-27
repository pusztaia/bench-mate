// @ts-check
import { renderRing, renderBar, tempScale } from './gauges.js';
import { createLastShot } from './dash-last.js';  // the last recorded shot and the recent ones: tested in tests/run-dash-last.mjs, tests/check_dashboard.py
import { num, shotRunning, historySample, trimHistory, mergeServerHistory, focusWindow, runSpans, niceRange, niceTicks, historyPath,
  shotFigures, waterParts, profileSeconds, activeWeight, heaterDuty } from './live-view.js';  // the live view's rules, tested in tests/run-tests.mjs
import { LANES } from './dash-lanes.js';  // the chart's three lanes, tested in tests/run-dash-lanes.mjs
import { createTimeSeries } from './charts/timeseries.js';  // the chart kit's lane chart (1.5): state, the crosshair, the hidden curves, the redraw on a new size; tested in tests/run-timeseries.mjs
import { validateProfile } from './profile-analyzer.js';
import { esc, api, machineWarning } from './util.js';
import { dashState, trackShot, postShotModel, matchShotRow } from './dash-state.js';  // the state in one word, the last shot: tested in tests/run-dash-state.mjs

// a reload starts at the top: the mode bar moves into the machine's panel while the page loads, and the browser, keeping its place, left the header over the cards (100 px further at every reload)
history.scrollRestoration = 'manual';
const $ = id => document.getElementById(id);
const fmt = (v, d=1, unit='') => Number.isFinite(Number(v)) ? `${Number(v).toFixed(d)}${unit}` : '–';

const state = { stableAt: 0, track: null, postRow: null, polling: true, profiles: new Map(), profileDetails: new Map(), lastPuid: null, history: [],
  livePuid: null, previewId: null };


// The line is a live region: its text changes only when the state does (Live / an error), so a
// screen reader is not read every poll; the per-poll details go to its tooltip.
function setStatus(msg, cls = '', detail = '') {
  const el = $('statusLine');
  if (el.textContent !== msg || el.querySelector('.gm-offline')) el.textContent = msg;
  el.className = `status-line ${cls}`;
  el.title = detail;
}

// the machine is away: only the unplugged icon, the message in its tooltip (kept while it stays the same)
function setOffline(tip) {
  const el = $('statusLine');
  const icon = el.querySelector('.gm-offline');
  if (!icon || icon.dataset.tip !== tip) el.replaceChildren(window.gmOfflineIcon(tip));
  el.className = 'status-line offline';
  el.title = '';
}

// --- Machine state -------------------------------------------------------

const MODE_LABELS = { 0: 'Standby', 1: 'Brew', 2: 'Steam', 3: 'Water', 4: 'Grind' };

const SYSTEM_STATE_LABELS = { starting: 'Starting', waiting: 'Waiting', ready: 'Ready', updating: 'Updating', autotuning: 'Autotuning', mismatch: 'Mismatch', error: 'Error' };
const WARNING_SEVERITY_LABELS = { 0: 'ignored', 1: 'warning', 2: 'error' };
// the pictograms of the machine warnings: all clear (green check), a warning (yellow triangle), an error (red octagon)
const WARN_ICONS = {
  good: '<svg class="gm-icon gm-icon-s" aria-hidden="true"><use href="icons/ui.svg#select"/></svg>',
  warn: '<svg class="gm-icon gm-icon-s" aria-hidden="true"><use href="icons/ui.svg#warn"/></svg>',
  bad: '<svg class="gm-icon gm-icon-s" aria-hidden="true"><use href="icons/ui.svg#octagon"/></svg>',
};

// Firmware 1.9.0 reports the active scale source (`scaleSource`: hardware / bluetooth / estimation /
// inactive) and the active weight `cw`; older firmware only has the Bluetooth fields `bc` / `bw`.
const SCALE_SOURCE_LABELS = { hardware: 'Hardware scale', bluetooth: 'Bluetooth scale', estimation: 'Flow estimate (no scale)', inactive: 'No scale' };
function scaleItem(s) {
  const weight = v => Number.isFinite(Number(v)) ? ' · ' + fmt(v, 1, ' g') : '';
  if (typeof s.scaleSource === 'string') {
    const src = s.scaleSource;
    if (src === 'bluetooth' && !s.bc) return { k: 'Bluetooth scale', v: 'Not connected', cls: '' };
    const connected = src === 'hardware' || src === 'bluetooth';
    return { k: 'Scale', v: `${SCALE_SOURCE_LABELS[src] || src}${connected ? weight(s.cw) : ''}`, cls: connected ? 'good' : (src === 'estimation' ? 'warn' : '') };
  }
  return { k: 'Bluetooth scale', v: s.bc ? `Connected${weight(s.bw ?? s.cw)}` : 'Not connected', cls: s.bc ? 'good' : '' };
}

// The last heat-up to a new target, measured on the server while it watches the machine (HeatupWatch):
// how far the temperature went past the target, and when it was stable there (±band for hold s).
const duration = sec => sec < 60 ? `${Math.round(sec)} s` : `${Math.floor(sec / 60)} min ${String(Math.round(sec % 60)).padStart(2, '0')} s`;
function heatupItems(h) {
  if (!h) return [];
  const m = h.current || h.last;
  if (!m) return [{ k: 'Heat-up', v: 'Not measured yet', title: 'Measured when the machine heats to a new target (switching on, out of standby, from steam, or a profile with another temperature) while BenchMate watches it.' }];
  const when = m.started_at_utc ? new Date(m.started_at_utc).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
  const title = `${MODE_LABELS[m.mode] || 'Heat-up'} to ${fmt(m.target_c, 1, ' °C')} from ${fmt(m.start_c, 1, ' °C')}${when ? `, started ${when}` : ''}`
    + `${m.from_start ? '' : ' (already heating when BenchMate began to watch: the time counts from then)'}`
    + `. Stable: within ±${h.band_c} °C for ${h.hold_s} s; the time counts from the peak${m.overshoot_c != null ? ` (${fmt(m.peak_c, 1, ' °C')})` : ''}`
    + `${m.total_s != null ? `, the whole heat-up took ${m.from_start ? '' : '≥ '}${duration(m.total_s)}` : ''}.${m.reason ? ` Interrupted: ${m.reason}.` : ''}`;
  const off = m.peak_c - m.target_c;
  const over = m.overshoot_c == null ? (m.state === 'settling' ? 'Not reached yet' : '–')
    : m.overshoot_c === 0 ? 'None' : `${off >= 0 ? '+' : '−'}${m.overshoot_c.toFixed(1)} °C`;
  // from the peak (the largest overshoot) until it is stable within the band
  const stable = m.state === 'settled' ? `${duration(m.settle_s)} after peak`
    : m.state === 'settling' ? (m.since_peak_s != null ? `Settling… ${duration(m.since_peak_s)} since peak` : `Heating… ${duration(m.elapsed_s)}`)
    : 'Interrupted';
  return [
    { k: `Overshoot · ${fmt(m.target_c, 0, ' °C')}`, v: over, title, cls: m.overshoot_c > 2 ? 'warn' : '' },
    { k: 'Stable at target', v: stable, title, cls: m.state === 'settled' ? 'good' : '' },
  ];
}

function renderState(status) {
  const s = status || {};
  // while a shot runs the facts are left out (the scale shows in the Weight gauge, brew-by-weight and the heat-up say how the shot was prepared): only a system state or a warning stays
  const running = !!(s.process && s.process.a);
  /** @type {any[]} */ const items = running ? [] : [
    scaleItem(s),   // not here, being on the screen already: the mode (mode bar), the pump flow (Flow gauge), the system state while ready (temperature gauge, banner), the running phase and time (Graphs head, Stop button)
    { k: 'Brew-by-weight', v: s.bta ? (s.bt ? 'Active for this profile' : 'Available, not used here') : 'Not available', cls: s.bta ? (s.bt ? 'good' : '') : 'warn' },
    ...heatupItems(state.heatup),
  ];
  // `sys`/`warn` only arrive on the slow evt:status frame (GaggiMate 1.9.0+); absent on older firmware.
  if (s.sys && s.sys.s !== 'ready') {
    const label = SYSTEM_STATE_LABELS[s.sys.s] || s.sys.s || '–';
    const msg = s.sys.m ? ` · ${s.sys.m}` : '';
    const errCode = Number(s.sys.c) ? ` (error ${s.sys.c})` : '';
    items.push({ k: 'System state', v: `${label}${msg}${errCode}`, cls: (s.sys.s === 'error' || s.sys.s === 'mismatch') ? 'warn' : '' });
  }
  const activeWarnings = Array.isArray(s.warn) ? s.warn.filter(w => w && w.a && Number(w.l) >= 1 && !(w.k === 'temperature' && Number(s.m) === 0)) : [];   // in standby the machine cools: nothing to warn of
  if (activeWarnings.length) {
    items.push({
      k: 'Machine warnings', wide: true,
      html: `<div class="warn-chips">${activeWarnings.length
        ? activeWarnings.map(w => { const lvl = Number(w.l) >= 2 ? 'bad' : 'warn'; return `<span class="warn-chip ${lvl}" title="${esc(`${machineWarning(w.k)} (${WARNING_SEVERITY_LABELS[w.l] || w.l})`)}">${WARN_ICONS[lvl]}${esc(machineWarning(w.k))}</span>`; }).join('')
        : `<span class="warn-chip good">${WARN_ICONS.good}None active</span>`}</div>`,
    });
  }
  // cell by cell: a cell whose markup did not change is left alone (the heat-up cells change every second, the warning triangles must not blink with them)
  const cells = items.map(it => `<div class="state-item${it.wide ? ' wide' : ''}"${it.title ? ` title="${esc(it.title)}"` : ''}><div class="k">${esc(it.k)}</div><div class="v ${it.cls || ''}">${it.html ?? esc(it.v)}</div></div>`);
  const grid = $('stateGrid');
  grid.hidden = !cells.length;
  while (grid.children.length > cells.length) grid.lastElementChild?.remove();
  cells.forEach((html, n) => {
    const old = /** @type {HTMLElement | undefined} */ (grid.children[n]);
    if (old && old.dataset.h === html) return;
    const t = document.createElement('template'); t.innerHTML = html;
    const cell = /** @type {HTMLElement} */ (t.content.firstElementChild); cell.dataset.h = html;
    if (old) old.replaceWith(cell); else grid.append(cell);
  });
}

// --- Pump, heater, puck, water and the running shot ----------------------------------------------
// From the same evt:status (firmware 1.9.0), as bar meters under the dials: pump `pw` and heater `hp` power
// in %, puck flow `pf`, water pumped `wp` (ml, this shot) split into the cup's weight and the water the
// puck holds; and above the chart the running shot: its phase, the phase's time or
// weight left against its target (`process.tt`/`pt`/`pp`), the elapsed time, the time left to the selected
// profile's planned length (its phases' durations are hard caps) and the puck resistance `pkr`
// (√bar per ml/s; infinite / null while no water goes through the puck).
function plannedSeconds(puid) {
  const row = puid == null ? null : profileById(puid);
  const full = row && state.profileDetails.get(row.file);
  if (!full) { if (row) profileDetail(row).catch(() => {}); return null; }  // fetched once, counted from the next reading
  return profileSeconds(full);
}
// A meter's moving look: a bar that moves water (pump, water) or a hot heater glows (the .flowing / .hot classes of the meter)
const setMeterMotion = (id, on, cls) => $(id).classList.toggle(cls, on);
function renderMoreInstruments(s, proc) {
  const weight = num(activeWeight(s)), water = num(s?.wp);
  // the small bar meters (no target): pump and heater power in %, puck flow, water pumped
  renderBar($('pumpMeter'), { value: num(s?.pw), max: 100, digits: 0 });
  renderBar($('heaterMeter'), { value: heaterDuty(s), max: 100, digits: 0 });
  renderBar($('puckMeter'), { value: num(s?.pf), max: 8 });
  // water: the cup's weight in full colour, the water the puck holds (pumped − weight) lighter after it
  const split = waterParts(water, weight, !!proc);
  renderBar($('waterMeter'), { value: water, inner: split.parts[1] == null ? null : split.parts[0], max: 80 });
  setMeterMotion('pumpMeter', (num(s?.pw) ?? 0) > 0, 'flowing');
  setMeterMotion('waterMeter', !!proc && (num(s?.fl) ?? 0) > 0.2, 'flowing');
  setMeterMotion('heaterMeter', (heaterDuty(s) ?? 0) > 60, 'hot');
  document.documentElement.dataset.shot = proc ? '1' : '0';
  $('waterMeter').title = split.held == null ? 'Water pumped this shot' : `Water pumped this shot: ${weight.toFixed(1)} g in the cup, ${split.held.toFixed(1)} ml held in the puck`;
  const phase = $('shotPhase');
  // a figure without a value is hidden with its label (never a "–")
  const fig = (id, text) => { $(id).textContent = text ?? ''; $(id).closest('.shot-fig').hidden = text == null; };
  if (!proc) {
    phase.textContent = 'No shot running'; phase.classList.add('idle');
    ['shotStep', 'shotElapsed', 'shotLeft', 'shotResistance'].forEach(id => fig(id, null));
    $('shotStepLabel').textContent = 'Phase left';
    $('shotBar').style.width = '0';
    $('shotBar').parentElement.hidden = true;  // no empty progress bar while idle
    return;
  }
  $('shotBar').parentElement.hidden = false;
  const f = shotFigures(proc, s.pkr, plannedSeconds(state.livePuid ?? s.puid));
  phase.classList.remove('idle');
  phase.textContent = f.phase;
  $('shotStepLabel').textContent = f.stepLabel;
  fig('shotStep', f.step);
  fig('shotElapsed', f.elapsed);
  fig('shotLeft', f.left);
  $('shotBar').style.width = `${f.barPct.toFixed(1)}%`;
  fig('shotResistance', f.resistance);
}

// --- Mode buttons: with Select on GaggiMate the only commands this page sends -------------------

// the mode question is only its title and the two buttons (after 1.5.61); Steam keeps its warning, as the machine may start its steam pump by itself
const MODE_CONFIRM = {
  2: 'Near the steam temperature the machine starts its steam pump by itself, as when you switch to steam on the machine: have the steam wand ready.',
};

// Start shot (confirmed) / Stop: POST /api/machine/shot. Start only in Brew mode, ready and idle;
// while anything runs the button stops it.
// btn-icons.js puts the pictogram into the button and re-draws it after every textContent write: rewriting the label every second made the triangle blink.
// An unchanged label is left alone; the same word with a new figure (Stop · 14.2 s) changes only the text node; another word (Stop for Start) redraws the icon.
function setText(el, text) {
  if (el.textContent === text) return;
  const node = el.lastChild;
  if (node && node.nodeType === 3 && el.querySelector('svg') && node.data.split(' ')[0] === text.split(' ')[0]) node.data = text;
  else el.textContent = text;
}
// Markup drawn again with every status (twice a second) is only written when it changed: a rewrite makes iOS draw the sprite icons (<use>) in it anew, which shows as a blink.
const lastHtml = new WeakMap();
function setHtml(el, html) { if (lastHtml.get(el) !== html) { lastHtml.set(el, html); el.innerHTML = html; } }
function renderShotButton(s) {
  const b = $('shotBtn');
  const running = !!(s && s.process && s.process.a);
  b.classList.toggle('stop', running);
  if (state.shotBusy) { b.disabled = true; return; }
  if (running) {
    const secs = Number(s.process.e) / 1000;
    b.disabled = false;
    b.classList.remove('ready');   // kept from before the shot, it painted Stop in Start's green
    setText(b, `Stop${Number.isFinite(secs) && secs > 0 ? ` · ${secs.toFixed(1)} s` : ''}`);
    b.title = 'Stop what is running on the machine';
    return;
  }
  setText(b, 'Start shot');
  const why = !s ? 'No live status from the machine.'
    : Number(s.m) !== 1 ? 'Switch to Brew to start a shot.'
    : s.sys && s.sys.s !== 'ready' ? `The machine is not ready (${s.sys.s}).` : '';
  b.disabled = !!why;
  // green once the temperature has been within the band of the target for the hold time
  // the colour stays green 8 s after the last stable reading: a temperature on the edge of the band must not make the button blink
  const h = state.heatup, now = Date.now();
  if (!why && h?.stable) state.stableAt = now;
  const stable = !why && (!!h?.stable || now - (state.stableAt || 0) < 8000);
  b.classList.toggle('ready', stable);
  const temp = !h ? '' : stable ? ` · temperature stable at ${fmt(s.tt, 1, ' °C')}`
    : ` · temperature not stable yet (green after ±${h.band_c} °C for ${h.hold_s} s${h.stable_s != null ? `: ${h.stable_s} s so far` : ''})`;
  const title = why || `Start a shot with ${s.p || 'the selected profile'}${temp}`;
  if (b.title !== title) b.title = title;
}

// The selected profile as a small picture for the start confirmation: pressure and flow, the phase borders, no axes.
async function miniCurve(puid) {
  try {
    const row = puid == null ? null : profileById(puid);
    const profile = row && await profileDetail(row);
    const phases = profile && Array.isArray(profile.phases) ? profile.phases : [];
    const pts = globalThis.GaggiMateProfileEngine?.buildCurveFromJsonPhases(phases) || [];
    if (!pts.length) return '';
    const css = getComputedStyle(document.documentElement);
    const line = css.getPropertyValue('--gm-line').trim(), cP = css.getPropertyValue('--gm-pressure').trim(), cF = css.getPropertyValue('--gm-flow').trim();
    const W = 400, H = 84, P = 6, maxT = Math.max(...pts.map(p => p.t), 1);
    const maxP = Math.max(12, ...pts.map(p => p.p)), maxF = Math.max(8, ...pts.map(p => p.fl));
    const X = t => P + t / maxT * (W - 2 * P), Y = (v, m) => P + (1 - v / m) * (H - 2 * P);
    const path = (v, m) => pts.map((p, i) => `${i ? 'L' : 'M'}${X(p.t).toFixed(1)},${Y(v(p), m).toFixed(1)}`).join(' ');
    let out = `<line x1="${P}" y1="${H - P}" x2="${W - P}" y2="${H - P}" stroke="${line}"/>`, t = 0;
    phases.forEach((ph, i) => { if (i) out += `<line x1="${X(t).toFixed(1)}" y1="${P}" x2="${X(t).toFixed(1)}" y2="${H - P}" stroke="${line}"/>`; t += Math.max(0, Number(ph.duration) || 0); });
    out += `<path d="${path(p => p.p, maxP)}" fill="none" stroke="${cP}" stroke-width="2.5" stroke-linejoin="round"/>`
      + `<path d="${path(p => p.fl, maxF)}" fill="none" stroke="${cF}" stroke-width="2.5" stroke-linejoin="round"/>`;
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Pressure and flow of ${esc(profile.label || 'the profile')}, ${Math.round(maxT)} s">${out}</svg>`;
  } catch { return ''; }  // no picture is no reason to hold the shot back
}

async function startOrStopShot() {
  const s = state.lastStatus;
  const stop = !!(s && s.process && s.process.a);
  if (!stop && !await gmConfirm({ title: 'Start a shot?', confirm: 'Start shot',
    ready: !!state.heatup?.stable, extra: await miniCurve(s?.puid),
    body: `Profile: ${s?.p || 'the one selected on the machine'}.

The machine starts brewing as soon as you confirm.`,
    warning: 'Portafilter locked in, cup (and scale) in place?' })) return;
  const out = $('modeResult');
  state.shotBusy = true; renderShotButton(s);
  out.className = 'select-result mode-result'; out.textContent = stop ? 'Stopping…' : 'Starting the shot…';
  try {
    const r = await api('/api/machine/shot', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: stop ? 'stop' : 'start' }) });
    out.className = `select-result mode-result ${r.ok ? 'ok' : 'error'}`;
    out.textContent = stop ? (r.ok ? 'Stopped.' : 'Sent, but the machine still reports it running.')
      : r.ok ? `Shot started${r.profile ? ` · ${r.profile}` : ''}.` : 'Sent, but the shot did not start: look at the machine’s screen.';
  } catch (err) {
    out.className = 'select-result mode-result error'; out.textContent = `${stop ? 'Not stopped' : 'Not started'}: ${err.message}`;
  } finally {
    state.shotBusy = false; renderShotButton(state.lastStatus);
    setTimeout(() => { if (out.textContent && !state.shotBusy) out.textContent = ''; }, 8000);
  }
}
$('shotBtn').addEventListener('click', startOrStopShot);

function renderModeBar(s) {  // s: the live status, null when there is none
  renderShotButton(s);
  renderStateBanner(s);
  const mode = s ? Number(s.m) : NaN;
  const blocked = !s ? 'No live status from the machine.'
    : shotRunning(s) ? 'A shot is running: switch the mode after it.'
    : s.sys && s.sys.s !== 'ready' ? `The machine is not ready (${s.sys.s}).` : '';
  const bar = $('modeBar');
  bar.classList.toggle('no-thumb', !Number.isFinite(mode) || mode < 0 || mode > 3);
  if (Number.isFinite(mode) && mode >= 0 && mode <= 3) bar.style.setProperty('--i', String(mode));
  for (const b of document.querySelectorAll('#modeBar .mode-btn')) {
    const current = Number(b.dataset.mode) === mode;
    b.setAttribute('aria-pressed', String(current));
    b.disabled = Boolean(state.modeBusy || blocked || current);
    b.title = blocked || (current ? 'The machine is in this mode' : `Switch to ${b.textContent}`);
  }
}

// --- State banner and the last shot (dash-state.js decides what is shown; this only draws it, and sends nothing to the machine) ---------------------
let postLookup = 0;  // the endedAt of the shot we are looking up in the shot list (a newer shot makes an older lookup stop)
function renderStateBanner(s) {
  const d = dashState(s, state.heatup);
  const banner = $('stateBanner');
  if (banner.dataset.state !== d.id) {
    banner.dataset.state = d.id; banner.dataset.tone = d.tone; $('stateDot').dataset.tone = d.tone === 'neutral' ? '' : d.tone; $('stateWord').textContent = d.label;
    $('tempStateWord').textContent = d.label; $('tempState').dataset.tone = d.tone;
    $('liveGrid').dataset.dash = d.id;
    renderHistoryChart();   // the lanes change their share of the height
  }
  if ($('stateDetail').textContent !== d.detail) $('stateDetail').textContent = $('tempState').title = d.detail;
  state.track = trackShot(state.track, s, Date.now());
  const ended = state.track.ended;
  if (ended && postLookup !== ended.endedAt) { postLookup = ended.endedAt; state.postRow = null; lookupShot(ended); }
  renderPostShot();
}
function renderPostShot() {
  const ended = state.track && state.track.ended, box = $('postShot');
  const model = postShotModel(ended, state.postRow);
  if (!model) { if (!box.hidden) { box.hidden = true; fitLive(); } return; }
  $('postProfile').textContent = model.profile;
  setHtml($('postFigs'), model.figures.map(f => `<span class="post-fig"><span>${esc(f.label)}</span><b>${esc(f.value)}</b>${f.unit ? `<span>${esc(f.unit)}</span>` : ''}${f.calculated ? '<span class="gm-tag" data-kind="calculated">calculated</span>' : ''}</span>`).join(''));
  $('postOpen').href = model.shotId != null ? `shot-viewer.html?shot=${model.shotId}` : 'shot-viewer.html';
  if (box.hidden) { box.hidden = false; fitLive(); }
}
// the recorded shot arrives a few seconds after the end (the server syncs it); look for it a few times, read-only
async function lookupShot(ended) {
  for (const wait of [5000, 9000, 16000, 30000]) {
    await new Promise(r => setTimeout(r, wait));
    if (postLookup !== ended.endedAt || !(state.track && state.track.ended)) return;
    try {
      const row = matchShotRow(await api('/api/shots'), ended);
      if (row) { state.postRow = row; renderPostShot(); lastShot.load(); return; }
    } catch { /* not there yet: try again */ }
  }
}
$('postShotClose').addEventListener('click', () => { if (state.track) state.track = { ...state.track, ended: null }; renderPostShot(); });

// on a wide screen (the 1100px of dashboard.css) the mode bar is the top of the gauge card, the machine facts and Start shot its foot and the result line the start of the Graphs head; narrower, they stand together in the control row
const wideScreen = matchMedia('(min-width:1100px)');
const placeModeBar = () => {
  const wide = wideScreen.matches;
  // the machine's facts (Scale ... warnings): the foot of the gauge card on a wide screen, in their own card below the first screen elsewhere
  (wide ? document.querySelector('.instruments') : document.querySelector('.state-card')).append($('stateBody'));
  document.querySelector(wide ? '.instruments' : '.control-row').prepend($('modeBar'));
  document.querySelector(wide ? '.instruments' : '.control-row').append($('shotBtn'));
  // the finished shot's card: on a wide screen over the last shot, so the gauge card keeps its height and Start shot covers none of the facts
  document.querySelector(wide ? '.dash-main' : '#dashState')[wide ? 'prepend' : 'append']($('postShot'));
  // the result of a mode switch or a shot start: in the Graphs head on a wide screen (the head row is gone there), else in the head row
  if (wide) document.querySelector('.shot-strip').prepend($('modeResult')); else document.querySelector('.live-head').append($('modeResult'));
};
wideScreen.addEventListener('change', placeModeBar);
placeModeBar();

async function switchMode(mode, label) {
  const icon = /steam/i.test(label) ? 'mode-steam' : /water/i.test(label) ? 'mode-water' : /stand/i.test(label) ? 'mode-standby' : 'mode-brew';
  if (!await gmConfirm({ title: `Switch to ${label}?`, icon, warning: MODE_CONFIRM[mode], confirm: `Switch to ${label}` })) return;
  const out = $('modeResult');
  state.modeBusy = true; renderModeBar(state.lastStatus);
  out.className = 'select-result mode-result'; out.textContent = `Switching to ${label}…`;
  try {
    const r = await api('/api/machine/mode', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode }) });
    if (state.lastStatus) { state.lastStatus = { ...state.lastStatus, m: r.machine_mode }; renderState(state.lastStatus); }
    out.className = `select-result mode-result ${r.ok ? 'ok' : 'error'}`;
    out.textContent = r.ok ? '' : `Sent, but the machine still reports ${MODE_LABELS[r.machine_mode] ?? 'another mode'}.`;
  } catch (err) {
    out.className = 'select-result mode-result error'; out.textContent = `Not switched: ${err.message}`;
  } finally {
    state.modeBusy = false; renderModeBar(state.lastStatus);
  }
}
for (const b of document.querySelectorAll('#modeBar .mode-btn')) b.addEventListener('click', () => switchMode(Number(b.dataset.mode), b.textContent));
renderModeBar(null);  // disabled until the first live status

const OTA_PHASE_LABELS = { 0: 'Idle', 1: 'Display firmware', 2: 'Display filesystem', 3: 'Controller firmware', 4: 'Finished', 5: 'Failed' };

function renderOtaProgress(otaProgress) {
  const strip = $('otaStrip');
  const phase = otaProgress ? Number(otaProgress.phase) : null;
  if (!Number.isFinite(phase) || phase === 0) { strip.hidden = true; return; }
  strip.hidden = false;
  $('otaPhase').textContent = OTA_PHASE_LABELS[phase] || `Phase ${phase}`;
  $('otaPhase').parentElement.parentElement.classList.toggle('warn', phase === 5);
  $('otaProgress').textContent = phase === 5 ? 'failed — firmware unchanged' : `${Number(otaProgress.progress ?? 0)}%`;
}

// --- Selected profile ------------------------------------------------------

function findProfileByPuid(puid) {
  if (!puid) return null;
  return [...state.profiles.values()].find(p => String(p.id ?? '') === String(puid)) || null;
}

async function ensureProfileCache() {
  if (state.profiles.size) return;
  try {
    const rows = await api('/api/profiles');
    state.profiles.clear();
    for (const p of rows) state.profiles.set(p.file, p);
  } catch (_err) { /* server may be unavailable; profile panel just stays in its "waiting" state */ }
}

function targetLabel(t) {
  if (!t) return '–';
  const op = { gte: '≥', lte: '≤', gt: '>', lt: '<', eq: '=' }[t.operator] || t.operator || '';
  if (t.type === 'ratio') return `ratio ${op} 1:${t.value ?? '–'}`;
  return `${t.type} ${op} ${t.value ?? '–'}`;
}

function renderProfilePhases(profile) {
  const phases = Array.isArray(profile?.phases) ? profile.phases : [];
  if (!phases.length) return '<div class="empty">This profile has no phases.</div>';
  const rows = phases.map((p, i) => {
    const pump = p.pump || {};
    const targets = Array.isArray(p.targets) ? p.targets.map(targetLabel).join(' or ') : '–';
    return `<tr>
      <td>${i + 1}</td>
      <td><strong>${esc(p.name || `Phase ${i + 1}`)}</strong></td>
      <td><span class="phase-type ${esc(p.phase || '')}">${esc(p.phase || '?')}</span></td>
      <td>${fmt(p.duration, 0, ' s')}</td>
      <td>${p.temperature ? fmt(p.temperature, 0, '°C') : 'profile temp'}</td>
      <td>${esc(pump.target || '–')}</td>
      <td>${pump.target === 'flow' ? fmt(pump.flow, 1, ' ml/s') : fmt(pump.pressure, 1, ' bar')}</td>
      <td>${esc(targets)}</td>
    </tr>`;
  }).join('');
  return `<div class="phaseTable"><table>
    <thead><tr><th>#</th><th>Name</th><th>Type</th><th>Duration</th><th>Temp</th><th>Pump target</th><th>Value</th><th>Stop condition</th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div>`;
}

function renderFindings(report) {
  if (!report || !report.findings.length) {
    return '<div class="finding good"><div class="finding-dot" style="background:var(--good)"></div><div><b>No V1 validator issues</b><div class="detail">Structure, targets and transitions look safe.</div></div></div>';
  }
  return report.findings.map(f => `<div class="finding ${esc(f.severity)}"><div class="finding-dot"></div><div><b>${esc(f.title)}${f.phase ? ` · ${esc(f.phase)}` : ''}</b><div class="detail">${esc(f.detail)}</div></div></div>`).join('');
}

// The machine's profiles: a list (the live-selected one marked), a preview of the clicked one
// (pressure/flow curve, phases, validator) and "Select on GaggiMate" - the only write to the
// machine on this page, after a confirmation; it never starts a brew.
const phasesText = n => `${n} phase${n === 1 ? '' : 's'}`;
const profileById = id => [...state.profiles.values()].find(p => String(p.id ?? '') === String(id)) || null;

function renderProfileList() {
  const list = $('profileList');
  const rows = [...state.profiles.values()].sort((a, b) => String(a.label || a.file).localeCompare(String(b.label || b.file)));
  if (!rows.length) {
    list.innerHTML = '<div class="empty">No profiles here yet. Press "Refresh from GaggiMate".</div>';
    return;
  }
  const shown = state.previewId ?? state.livePuid;
  const missing = state.livePuid && !profileById(state.livePuid)
    ? `<div class="empty">The machine reports a profile (id <code>${esc(state.livePuid)}</code>) that isn't in this list yet. Press "Refresh from GaggiMate".</div>` : '';
  list.innerHTML = missing + rows.map(p => {
    const detail = state.profileDetails.get(p.file);
    const meta = detail ? `${phasesText(detail.phases?.length || 0)} · ${fmt(detail.temperature, 0, '°C')}${detail.type ? ' · ' + esc(detail.type) : ''}` : esc(p.description || '');
    const live = state.livePuid ? String(p.id) === String(state.livePuid) : p.selected;
    return `<button type="button" class="profile-row" role="option" data-id="${esc(p.id)}" aria-selected="${String(p.id) === String(shown)}">
      <span class="pr-main"><span class="pr-name">${esc(p.label || p.file)}</span><span class="pr-meta">${meta}</span></span>
      ${p.utility ? '<span class="badge">utility</span>' : ''}${live ? '<span class="badge on">on the machine</span>' : ''}
    </button>`;
  }).join('');
  list.querySelectorAll('.profile-row').forEach(btn => btn.addEventListener('click', () => {
    state.previewId = btn.dataset.id;
    renderProfileList();
    renderProfilePreview(btn.dataset.id).then(() => {
      // stacked (≤ 860 px): the curve is under the whole list, so bring it into view
      if (matchMedia('(max-width:860px)').matches)
        $('profileBody').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    });
  }));
}

async function profileDetail(row) {
  let full = state.profileDetails.get(row.file);
  if (!full) { full = await api(`/api/profiles/${encodeURIComponent(row.file)}`); state.profileDetails.set(row.file, full); }
  return full;
}

function curveSvg(profile) {
  const phases = Array.isArray(profile.phases) ? profile.phases : [];
  const pts = globalThis.GaggiMateProfileEngine?.buildCurveFromJsonPhases(phases) || [];
  if (!pts.length) return '<div class="empty">This profile has no pump phases to draw.</div>';
  const css = getComputedStyle(document.documentElement);
  const line = css.getPropertyValue('--gm-line').trim(), muted = css.getPropertyValue('--gm-muted').trim();
  const cP = css.getPropertyValue('--gm-pressure').trim(), cF = css.getPropertyValue('--gm-flow').trim();
  const W = Math.round(Math.min(900, Math.max(300, ($('profileBody').clientWidth || 760) - 20)));
  const H = W < 520 ? 210 : 250, L = 30, R = 30, T = 30, B = 26, PW = W - L - R, PH = H - T - B;
  const maxT = Math.max(...pts.map(p => p.t), 1);
  const maxP = Math.max(12, ...pts.map(p => p.p)), maxF = Math.max(8, ...pts.map(p => p.fl));
  const X = t => L + t / maxT * PW, YP = p => T + (1 - p / maxP) * PH, YF = f => T + (1 - f / maxF) * PH;
  let out = '';
  [0, .25, .5, .75, 1].forEach(f => {
    const y = T + (1 - f) * PH;
    out += `<line x1="${L}" y1="${y}" x2="${W - R}" y2="${y}" stroke="${line}"/>`
      + `<text x="${L - 6}" y="${y + 4}" text-anchor="end" fill="${cP}" font-size="11">${+(maxP * f).toFixed(1)}</text>`
      + `<text x="${W - R + 6}" y="${y + 4}" fill="${cF}" font-size="11">${+(maxF * f).toFixed(1)}</text>`;
    const x = L + f * PW;
    if (W >= 520 || f !== .25 && f !== .75)  // fewer time labels on a narrow chart
      out += `<text x="${x}" y="${H - 8}" text-anchor="${f === 0 ? 'start' : f === 1 ? 'end' : 'middle'}" fill="${muted}" font-size="11">${Math.round(maxT * f)}s</text>`;
  });
  let t = 0;
  phases.forEach((ph, i) => {
    const d = Math.max(0, Number(ph.duration) || 0), x = X(t), w = Math.max(0, X(t + d) - x);
    if (i % 2) out += `<rect x="${x.toFixed(1)}" y="${T}" width="${w.toFixed(1)}" height="${PH}" fill="${muted}" opacity=".07"/>`;
    if (i) out += `<line x1="${x.toFixed(1)}" y1="${T - 4}" x2="${x.toFixed(1)}" y2="${H - B}" stroke="${muted}" stroke-opacity=".5"/>`;
    const full = `${i + 1}. ${ph.name || ''}`, fit = Math.floor((w - 6) / 6);
    const label = fit >= full.length ? full : fit >= 4 ? full.slice(0, fit - 1) + '…' : fit >= 1 ? String(i + 1) : '';
    if (label) out += `<text x="${(x + 4).toFixed(1)}" y="${T - 10}" fill="${muted}" font-size="11" font-weight="600">${esc(label)}<title>${esc(full)}</title></text>`;
    t += d;
  });
  const path = fn => pts.map((p, i) => `${i ? 'L' : 'M'}${X(p.t).toFixed(1)},${fn(p).toFixed(1)}`).join(' ');
  out += `<path d="${path(p => YP(p.p))}" fill="none" stroke="${cP}" stroke-width="2.5" stroke-linejoin="round"/>`
    + `<path d="${path(p => YF(p.fl))}" fill="none" stroke="${cF}" stroke-width="2.5" stroke-linejoin="round"/>`;
  return `<div class="profile-curve"><div class="curve-legend"><span><i style="background:${cP}"></i>Pressure (bar)</span><span><i style="background:${cF}"></i>Flow (ml/s)</span><span>target or limit of each phase</span></div>`
    + `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Pressure and flow curve of ${esc(profile.label || '')}">${out}</svg></div>`;
}

async function renderProfilePreview(id) {
  const body = $('profileBody');
  const row = profileById(id);
  if (!row) { body.innerHTML = '<div class="empty">Pick a profile to see its curve.</div>'; return; }
  body.dataset.rendered = String(id);
  try {
    const full = await profileDetail(row);
    if (body.dataset.rendered !== String(id)) return;  // another profile was clicked meanwhile
    const live = String(state.livePuid ?? '') === String(id) || (!state.livePuid && row.selected);
    body.innerHTML = `
      <p class="profile-title">${esc(full.label || row.file)}</p>
      <p class="profile-sub">id ${esc(full.id || id)} · ${phasesText(full.phases?.length || 0)} · target temp ${fmt(full.temperature, 0, '°C')}${full.description ? ' · ' + esc(full.description) : ''}</p>
      <div class="profile-actions">
        ${live ? '<span class="pill good">Selected on the machine</span>'
               : `<button id="selectProfileBtn" class="btn primary" type="button">Select on GaggiMate</button>`}
        <span id="selectResult" class="select-result" role="status"></span>
      </div>
      ${curveSvg(full)}
      ${renderProfilePhases(full)}
      <div class="findings">${renderFindings(validateProfile(full))}</div>`;
    $('selectProfileBtn')?.addEventListener('click', () => selectOnMachine(row, full));
    const table = body.querySelector('.phaseTable');  // a narrow screen: say that the columns go on sideways
    if (table && table.scrollWidth > table.clientWidth + 1)
      table.insertAdjacentHTML('afterend', '<p class="phase-hint">Swipe the table sideways for more columns →</p>');
  } catch (err) {
    body.innerHTML = `<div class="empty">Could not load profile detail: ${esc(err.message)}</div>`;
  }
}

async function selectOnMachine(row, full) {
  const name = full.label || row.label || row.id;
  if (!await gmConfirm({ title: `Select "${name}" on the GaggiMate?`, confirm: 'Select on GaggiMate',
    body: `The machine at ${state.host || 'the saved address'}.\n\nThis only changes the active profile; it does not start a brew.` })) return;
  const btn = $('selectProfileBtn'), out = $('selectResult');
  btn.disabled = true; out.className = 'select-result'; out.textContent = 'Selecting…';
  try {
    await api('/api/profiles/select', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: row.id }) });
    state.livePuid = String(row.id);  // the next live frame confirms it
    state.selectGraceUntil = Date.now() + 3000;  // a status sampled just before the switch must not flip it back
    await reloadProfiles();
    renderProfilePreview(row.id);
    setTimeout(() => { const r = $('selectResult'); if (r) { r.className = 'select-result ok'; r.textContent = `"${name}" is now selected on the machine.`; } }, 50);
  } catch (err) {
    btn.disabled = false; out.className = 'select-result error'; out.textContent = `Not selected: ${err.message}`;
  }
}

async function reloadProfiles() {
  state.profiles.clear(); state.profileDetails.clear();
  await ensureProfileCache();
  // details for the list's phase/temperature line (small JSON files, cached by the server)
  await Promise.all([...state.profiles.values()].map(p => profileDetail(p).catch(() => null)));
  renderProfileList();
  // no live status (machine off?): preview the profile the last sync reported as selected
  if (state.previewId == null && !state.livePuid) {
    const sel = [...state.profiles.values()].find(p => p.selected);
    if (sel) renderProfilePreview(sel.id);
  }
}

async function renderSelectedProfile(status) {
  const puid = status?.puid ? String(status.puid) : null;
  if (puid === state.livePuid) return;  // nothing changed since the last reading
  if (state.selectGraceUntil && Date.now() < state.selectGraceUntil && puid !== state.livePuid) return;
  state.livePuid = puid;
  if (!state.profiles.size) await reloadProfiles(); else renderProfileList();
  if (state.previewId == null && puid) renderProfilePreview(puid);
  else if (state.previewId != null) renderProfilePreview(state.previewId);  // its "selected" state may have changed
}

// --- Temperature & pressure history chart ---------------------------------

function pushHistory(s) {
  const now = Date.now();
  state.history.push(historySample(s, now));
  trimHistory(state.history, now);  // the last 5 minutes
}
// What the server recorded while this page was hidden or closed (it keeps the link open while the machine answers).
async function loadServerHistory() {
  try {
    const result = await api('/api/live/history');
    const now = Date.now();
    state.history = trimHistory(mergeServerHistory(state.history, result.samples, now - result.now), now);
    renderHistoryChart();
  } catch (_err) { /* the page's own samples stay */ }
}

// The chart's curves: temperature (ct), pressure (pr), flow (fl), weight (cw); a target is the dashed line of its curve and goes with it. All of it (the lanes under one time axis, their scales and headers,
// a curve hidden with its header button and kept in this browser, the crosshair under a pointer or a finger, the redraw when the box changes size) is the chart kit's lane chart, charts/timeseries.js; this page
// only says where the points are, which window of them to show and where the range line goes.
let historyChart = null;
function renderHistoryChart() { historyChart?.render(); }
historyChart = createTimeSeries({ host: $('historyChart'), lanes: LANES, getPoints: () => state.history, getWindow: focusWindow, onRange: text => { $('historyRange').textContent = text; } });

// The panel beside the gauges: the last recorded shot, or the live graphs (one press between them; a running shot always shows the graphs: dashboard.css). No shot yet: the graphs.
let hasLast = false, wantLast = false;   // the live graphs unless Last shot was pressed (the owner's choice)
function placePanel() {
  $('liveGrid').dataset.view = hasLast && wantLast ? 'last' : 'live';
  $('showLast').hidden = !hasLast;
}
const lastShot = createLastShot({ head: $('lastHead'), chart: $('lastChart'), next: $('lastNext'), open: $('lastOpen'), recent: $('recentShots') }, { onLoad: has => { hasLast = has; placePanel(); } });
$('showLive').addEventListener('click', () => { wantLast = false; placePanel(); $('showLast').focus({ preventScroll: true }); });
$('showLast').addEventListener('click', () => { wantLast = true; placePanel(); $('showLive').focus({ preventScroll: true }); });
lastShot.load();

// The gauges and the chart fill the window below the controls (tablets: no scrolling to see them);
// phones (≤ 700 px) keep a scrolling page.
function fitLive() {
  const grid = $('liveGrid');
  const top = grid.getBoundingClientRect().top + window.scrollY;
  document.documentElement.style.setProperty('--live-h', `${Math.max(window.innerHeight < 520 ? 220 : 380, Math.round(window.innerHeight - top - 16))}px`);
  renderHistoryChart();
}
window.addEventListener('load', fitLive);
if (window.ResizeObserver) { const ro = new ResizeObserver(() => fitLive()); ro.observe(document.querySelector('.dash-top')); ro.observe($('dashState')); }  // a wrapped head row
fitLive();

// --- Polling loop --------------------------------------------------------

// The machine address is set once on the Diagnose page; the server uses it for every request.
async function loadMachineHost() {
  try {
    const status = await api('/api/status');
    state.host = status.gaggimate_host || '';
  } catch (_err) { state.host = ''; }
}
// Settings (shell.js) announces a new address
document.addEventListener('gm-host-saved', e => {
  state.host = e.detail.host; state.history = []; renderHistoryChart();
  state.profiles.clear(); state.profileDetails.clear(); state.lastPuid = null;
  state.livePuid = null; state.previewId = null; $('profileBody').innerHTML = '';
  reloadProfiles();
});

function renderRings(v, scale) {
  renderRing($('tempGauge'), { value: v.ct, target: v.tt, min: scale.min, max: scale.max, unit: '°C', color: 'var(--gm-temp)' });
  renderRing($('pressureGauge'), { value: v.pr, target: v.pt, min: 0, max: 12, unit: 'bar', color: 'var(--gm-pressure)' });
  renderRing($('flowGauge'), { value: v.fl, target: v.tf, min: 0, max: 8, unit: 'ml/s', color: 'var(--gm-flow)' });
  renderRing($('weightGauge'), { value: v.cw, target: v.wt, min: 0, max: 60, unit: 'g', color: 'var(--gm-weight)' });
}

async function showLive(result) {
  const host = state.host || 'the GaggiMate';
  try {
    if (result.error) throw Object.assign(new Error(result.error), { kind: result.error_kind });
    if (!result.connected) { state.lastStatus = null; renderModeBar(null); setOffline(`No live status arrived from ${host} in time. Is it switched on and on the same network?`); return; }
    const s = result.status || {};
    state.lastStatus = s;
    state.heatup = result.heatup || null;
    renderModeBar(s);
    // the active weight (scale, or the flow estimate without one; 1.9.0 `cw`, older firmware `bw`);
    // its target while the running phase stops on weight
    const proc = s.process && s.process.a ? s.process : null;
    renderRings({ ct: s.ct, tt: s.tt, pr: s.pr, pt: s.pt, fl: s.fl, tf: s.tf, cw: activeWeight(s) ?? null, wt: proc && proc.tt === 'volumetric' ? proc.pt : null }, tempScale(s));
    renderMoreInstruments(s, proc);
    pushHistory(s);
    renderHistoryChart();
    renderState(s);
    renderOtaProgress(result.ota_progress);
    await renderSelectedProfile(s);
    if (state.polling) setStatus('Live', 'ok', `${host} · ${result.message_count} evt:status message${result.message_count === 1 ? '' : 's'} in ${result.sample_window_s} s`);
  } catch (err) {
    liveFailed(err.message, err.kind);
  }
}
function liveFailed(message, kind) {
  state.lastStatus = null; renderModeBar(null);
  const text = `${message} Trying again every 5 s.`;  // the server's LIVE_RETRY_MS
  if (kind === 'unreachable') setOffline(text);
  else setStatus(text, 'error');
}

// The server pushes each reading as it arrives (GET /api/live/stream, server-sent events); the browser reconnects by itself.
let liveStream = null;
function startPolling() {
  stopPolling();
  state.polling = true;
  liveStream = new EventSource('/api/live/stream');
  let failed = false;  // the server has already said what is wrong (it ends the stream after that)
  liveStream.onmessage = e => { const result = JSON.parse(e.data); failed = !!result.error; showLive(result); };
  liveStream.onerror = () => { if (!failed) liveFailed('The server does not answer.'); };
}
function stopPolling() {
  liveStream?.close();
  liveStream = null;
  state.polling = false;
}

$('syncProfilesBtn').addEventListener('click', async () => {
  const btn = $('syncProfilesBtn'); btn.disabled = true; btn.textContent = 'Reading…';
  try {
    await api('/api/sync/profiles', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });  // read-only
    await reloadProfiles();
    if (state.previewId ?? state.livePuid) renderProfilePreview(state.previewId ?? state.livePuid);
  } catch (err) {
    $('profileList').insertAdjacentHTML('afterbegin', `<div class="empty">Could not read the profiles: ${esc(err.message)}</div>`);
  } finally { btn.disabled = false; btn.textContent = 'Refresh from GaggiMate'; }
});
document.addEventListener('gm-theme-changed', () => { const id = state.previewId ?? state.livePuid; if (id) renderProfilePreview(id); });
let curveWidth = 0, resizeTimer = 0;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    const w = $('profileList').clientWidth, id = state.previewId ?? state.livePuid;
    if (id && Math.abs(w - curveWidth) > 40) { curveWidth = w; renderProfilePreview(id); }
    fitLive();  // the gauges and the chart follow the window; the chart is drawn at its shown size
  }, 200);
});
document.addEventListener('visibilitychange', () => {
  // pause while the tab is hidden, and resume only if it was running
  if (document.hidden) { state.resumeOnVisible = state.polling; stopPolling(); }
  else if (state.resumeOnVisible) {
    state.resumeOnVisible = false;
    lastShot.load();
    loadServerHistory().then(() => { if (document.hidden) state.resumeOnVisible = true; else startPolling(); });
  }
});

// Draw the empty dials straight away so the instrument panel never looks blank while connecting.
renderRings({}, tempScale(null));
renderMoreInstruments(null, null);
loadMachineHost().then(async () => { await Promise.all([reloadProfiles(), loadServerHistory()]); startPolling(); });
