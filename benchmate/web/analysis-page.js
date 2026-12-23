// @ts-check
// Shots -> Analysis: the shots synced here, one at a time (chart + analysis table), side by side (compare) and over time (statistics),
// plus the one sync with the machine. Reads this server's routes only (/api/shots, /api/shots/<file>, /api/insights, pins); it never
// writes to the GaggiMate. State lives in the URL hash (#view=list | #view=shot&shot=<file> | #view=compare&cmp=a,b | #view=stats&profile=&days=&metric=).
// The list view (2026-11-27) is the shared table / phone cards (shots/shot-table.js) with a Compare tick per row (at most 4) and the pin; a row opens the shot view
// (‹ List, ‹ ›); Compare (n) opens the ticked shots side by side.
import { normalizeShot } from './shot-parser.js';
import { diagnoseShot } from './diagnostic-engine.js';
import { scoreShots } from './tech-scores.js';
import { scoreSummary } from './execution-score.js';
import { scoreStripHtml } from './score-strip.js';
import { mountNavigator, headActionsHtml, setSyncBusy } from './shots/navigator.js';
import { listHtml, sortRows, nextSort, sortNote, widthClass, shotBarHtml, neighbours, tick, tickAreaClick, keepFocus } from './shots/shot-table.js';
import { phaseMetrics, COLUMNS, PRESETS, formatCell, compareShots, aggregateStats } from './analysis-engine.js';
import { chartSvg, chartPoint, trendSvg, COMPARE_COLORS, SERIES as AN_SERIES } from './analysis-chart.js';
import { pictogram } from './viewer/icons.js';
import { createChartView } from './viewer/chartview.js';
import { filterRows, groupCounts, fillMenu } from './viewer/library.js';
import { wireShotKeys } from './viewer/shortcuts.js';
import { otherProfile } from './analysis-library.js';
import { sheetFilters } from './viewer/coffee-picker.js';
import { readoutCardHtml, placeCard, hideCard } from './readout-card.js';
import { esc, api } from './util.js';

const $ = id => document.getElementById(id);
mountNavigator($('navBar'));   // the shared bar above the list (search, sort, filters, count, chips), before anything looks for its elements
$('headActions').innerHTML = headActionsHtml({ files: false });   // the Sync icon in the head row, before the sync looks for its button
const state = {
  serverAvailable: false, rows: [], byFile: new Map(), pins: new Set(), favorites: new Set(), insights: null, notesByFile: new Map(), notesObj: new Map(), unrated: false,
  view: 'list', shot: '', cmp: [], ticks: new Set(), sort: 'newest', dir: 'desc', profile: '', days: 'all', metric: 'duration',   // profile: the Statistics' (the list's filters are its menus)
  hidden: new Set(), preset: 'overview', shown: '',
};
const remembered = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } };
const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* a private window: the choice is not kept */ } };

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// ---------------------------------------------------------------- the status line and the sync
function setStatus(msg, error = false) { $('status').textContent = msg; $('status').style.color = error ? 'var(--gm-crit)' : 'var(--gm-muted)'; }
function setOffline(tip) { $('status').replaceChildren(window.gmOfflineIcon(tip)); $('status').style.color = ''; }

function renderArchiveProgress(progress) {
  const box = $('archiveProgress'), name = progress?.state || 'idle';
  if (name === 'idle') { box.classList.add('hidden'); return; }
  box.classList.remove('hidden', 'done', 'failed');
  if (name === 'done') box.classList.add('done');
  if (name === 'failed') box.classList.add('failed');
  const total = Number(progress?.total) || 0, processed = Number(progress?.processed) || 0;
  const pct = Number.isFinite(Number(progress?.percent)) ? Number(progress.percent) : (total ? processed / total * 100 : 0);
  const safe = Math.max(0, Math.min(100, pct));
  $('archiveProgressBar').style.width = `${safe}%`;
  $('archiveProgressPct').textContent = `${safe.toFixed(safe < 10 && safe !== 0 ? 1 : 0)}%`;
  box.querySelector('[role="progressbar"]')?.setAttribute('aria-valuenow', String(Math.round(safe)));
  let label = 'Preparing sync…';
  if (progress?.phase === 'downloading') label = `Checking shots ${processed} / ${total}`;
  else if (progress?.phase === 'finalizing') label = 'Finishing…';
  else if (name === 'done') label = `Sync complete · ${total} shots checked`;
  else if (name === 'failed') label = 'Sync failed';
  $('archiveProgressLabel').textContent = label;
  const current = progress?.current_id;
  $('archiveProgressCurrent').textContent = current != null ? `Current shot #${String((globalThis.gmShotNo?.(current) ?? current)).padStart(6, '0')}` : (progress?.phase === 'index' ? 'Reading GaggiMate shot index…' : name === 'done' ? 'All available shot logs processed' : '');
  $('archiveProgressCounts').textContent = `New ${Number(progress?.created) || 0} · Existing ${Number(progress?.skipped) || 0} · Errors ${Number(progress?.errors_count) || 0}`;
}

async function waitForArchiveCompletion() {
  for (;;) {
    const progress = await api('/api/archive/progress');
    renderArchiveProgress(progress);
    if (progress.state === 'done') return progress;
    if (progress.state === 'failed') throw Object.assign(new Error(progress.error || 'sync failed'), { kind: progress.error_kind });
    await sleep(250);
  }
}

const refreshProfileCache = async (sync = false) => {
  if (sync) await api('/api/sync/profiles', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  return api('/api/profiles');
};

$('syncBtn').addEventListener('click', async () => {
  if (!state.serverAvailable) { setStatus('Syncing needs the local server (server.py).', true); return; }
  setSyncBusy($('syncBtn'), true);
  try {
    setStatus('Syncing profiles and shots from the GaggiMate (read only)…');
    const profiles = await refreshProfileCache(true);
    renderArchiveProgress({ state: 'starting', phase: 'index', processed: 0, total: 0, created: 0, skipped: 0, errors_count: 0, percent: 0 });
    const r = await fetch('/api/archive/sync/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ delay_ms: 200 }) });
    if (r.status !== 202 && r.status !== 409) throw new Error((await r.json().catch(() => ({}))).error || `${r.status} ${r.statusText}`);
    const progress = await waitForArchiveCompletion();   // 409: a sync is already running; wait for that one
    const res = progress.result || {};
    await loadRows(true);
    const errors = Number(progress.errors_count) || 0;
    setStatus(`Sync complete · ${profiles.length} machine profiles · ${Number(res.created) || 0} new shot${Number(res.created) === 1 ? '' : 's'} · ${state.rows.length} in total${errors ? ` · ${errors} error${errors === 1 ? '' : 's'}` : ''}`, errors > 0);
  } catch (err) {
    if (err.kind === 'unreachable') { renderArchiveProgress({ state: 'idle' }); setOffline(`${err.message} Showing the shots and profiles already saved here.`); }
    else { try { renderArchiveProgress(await api('/api/archive/progress')); } catch { /* keep what is shown */ } setStatus(`Sync failed: ${err.message}`, true); }
  } finally {
    setSyncBusy($('syncBtn'), false);
  }
});

// ---------------------------------------------------------------- the URL hash
function readHash() {
  const q = new URLSearchParams(location.hash.slice(1)), shot = q.get('shot') || '';
  let view = ['list', 'shot', 'compare', 'stats'].includes(q.get('view')) ? q.get('view') : 'list';
  if (view === 'shot' && !state.byFile.has(shot)) view = 'list';
  return { view, shot, cmp: (q.get('cmp') || '').split(',').filter(Boolean), profile: q.get('profile') || '', days: q.get('days') || 'all', metric: q.get('metric') || 'duration' };
}
// push: a new history entry (a shot or Compare opened from the list), so Back and ‹ List return to it; the entry remembers it was pushed (as the Viewer's)
function writeHash(push = false) {
  const q = new URLSearchParams({ view: state.view });
  if (state.view === 'shot' && state.shot) q.set('shot', state.shot);
  if (state.view === 'compare' && state.cmp.length) q.set('cmp', state.cmp.join(','));
  if (state.view === 'stats') { if (state.profile) q.set('profile', state.profile); q.set('days', state.days); q.set('metric', state.metric); }
  if (push) history.pushState({ pushed: true }, '', `#${q}`);
  else history.replaceState({ pushed: state.view !== 'list' && history.state?.pushed === true }, '', `#${q}`);
}

// ---------------------------------------------------------------- the list view
const when = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); };
const stars = n => n > 0 ? `★${n}` : '';

function sortedRows() {
  const q = $('libSearch').value.trim().toLowerCase().replace(/^#/, '');
  const text = r => `${r.id} ${r.profile_name || ''} ${state.notesByFile.get(r.file) || ''}`.toLowerCase();
  const rows = state.rows.filter(r => !q || text(r).includes(q));
  return sortRows(filterRows(rows, { profile: $('libProfile').value, coffee: $('libCoffee').value, unrated: state.unrated, sort: 'newest' }), state.sort, state.dir);
}
// as listed: the pinned shots first (‹ › follow this order too)
const listedRows = () => { const rows = sortedRows(); return [...rows.filter(r => state.pins.has(r.file)), ...rows.filter(r => !state.pins.has(r.file))]; };

// the profile of the first ticked shot (Compare's reference); the other profiles' shots are dimmed
const chosenProfile = () => state.byFile.get([...state.ticks][0])?.profile_name;

function renderLibrary() {
  const groups = groupCounts(state.rows);
  fillMenu($('libProfile'), 'All profiles', groups.profiles);
  fillMenu($('libCoffee'), 'All coffees', groups.coffees);
  const rows = sortedRows(), cls = widthClass(innerWidth);
  $('libCount').textContent = `${rows.length} / ${state.rows.length} shots${sortNote(cls, state.sort, state.dir)}`;   // a sort no heading of this width shows is said here
  $('libSort').value = state.sort;   // the phone's menu follows a heading's sort
  $('libUnrated').textContent = `Unrated ${groups.unrated}`;
  $('libUnrated').setAttribute('aria-pressed', String(state.unrated));
  if (!state.rows.length) { $('stList').innerHTML = '<p class="st-empty">No shots synced yet: press Sync with GaggiMate.</p>'; return; }
  const chosen = chosenProfile();
  const opts = { cls, sort: state.sort, dir: state.dir, current: state.shot, ticks: true, ticked: state.ticks, pins: state.pins, favorites: state.favorites, dim: r => otherProfile(r, chosen) };
  const pinned = rows.filter(r => state.pins.has(r.file)), rest = rows.filter(r => !state.pins.has(r.file));
  keepFocus($('stList'), () => { $('stList').innerHTML = listHtml(rows, pinned.length ? { ...opts, groups: [{ caption: 'Pinned', rows: pinned }, { caption: 'All shots', rows: rest }] } : opts); });   // one table, a caption row per group
}

$('libSearch').addEventListener('input', renderLibrary);
$('libSort').addEventListener('change', () => { Object.assign(state, nextSort('', 'desc', $('libSort').value)); renderLibrary(); });   // the phone's menu: each sort its first way
sheetFilters($('libProfile'), $('libCoffee'), () => state.rows);
$('libProfile').addEventListener('change', renderLibrary);
$('libCoffee').addEventListener('change', renderLibrary);
$('libUnrated').addEventListener('click', () => { state.unrated = !state.unrated; renderLibrary(); });
for (const q of ['(min-width:1180px)', '(min-width:761px)']) matchMedia(q).addEventListener('change', renderLibrary);   // the columns follow the width

$('stList').addEventListener('click', async e => {
  const head = e.target.closest('.st-sort');
  if (head) { Object.assign(state, nextSort(state.sort, state.dir, head.dataset.sort)); return renderLibrary(); }
  const pin = e.target.closest('.st-pin');
  if (pin) return togglePin(pin.dataset.key);
  if (tickAreaClick(e.target)) return;   // beside the box: it ticks, the shot does not open
  const box = e.target.closest('.st-tick');
  if (box) {
    const t = tick(state.ticks, box.dataset.key, 4);
    if (t.refused) { box.checked = false; setStatus('Compare takes at most 4 shots.', true); return; }
    state.ticks = t.ticked; setStatus(''); return renderLibrary();
  }
  const row = e.target.closest('[data-key]');
  if (row) openShot(row.dataset.key, true);
});
$('stList').addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-key][tabindex]')) { e.preventDefault(); e.target.click(); } });   // Enter or Space opens a focused row (Space would scroll)

async function togglePin(file) {
  const want = !state.pins.has(file);
  if (want) state.pins.add(file); else state.pins.delete(file);
  renderLibrary();
  try { state.pins = new Set((await api('/api/shots/pins', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ file, pinned: want }) })).pins); }
  catch (err) { if (want) state.pins.delete(file); else state.pins.add(file); setStatus(`Pin not saved: ${err.message}`, true); }
  renderLibrary();
}

// ---------------------------------------------------------------- loading one shot (cached)
const shots = new Map();   // file -> Promise of { shot (normalized), metrics }
function loadShot(file) {
  if (!shots.has(file)) {
    shots.set(file, api(`/api/shots/${encodeURIComponent(file)}?fresh=0`).then(raw => { const shot = normalizeShot(raw); return { shot, metrics: phaseMetrics(shot) }; })
      .catch(err => { shots.delete(file); throw err; }));
  }
  return shots.get(file);
}

// ---------------------------------------------------------------- the score strip (as the Viewer's diagnosis)
const diagnoses = new Map();
function diagnosisOf(file) {
  if (!diagnoses.has(file)) {
    const row = state.byFile.get(file);
    diagnoses.set(file, Promise.all([loadShot(file), row?.profile_file ? api(`/api/profiles/${encodeURIComponent(row.profile_file)}`).catch(() => null) : null]).then(([{ shot }, profile]) => {
      const d = diagnoseShot(shot, profile, { descriptors: shot.notes?.notes || '' }, []);
      return { score: d.tooShort || d.notScored ? null : d.technicalScore, tooShort: !!d.tooShort, notScored: d.notScored || '', sub: scoreSummary(d.scoreBreakdown), action: d.recommendation?.action || '' };
    }).catch(() => { diagnoses.delete(file); return null; }));
  }
  return diagnoses.get(file);
}
async function showScore(file) {
  const box = $('shotScore'), d = await diagnosisOf(file);
  if (state.shot !== file || !d) { if (state.shot === file) { box.hidden = true; box.innerHTML = ''; } return; }
  box.innerHTML = scoreStripHtml(d, { openHref: `shot-viewer.html?shot=${encodeURIComponent(state.byFile.get(file)?.id ?? '')}` });
  box.hidden = false;
}

// ---------------------------------------------------------------- the shot view
const chartSize = box => { const w = Math.max(320, Math.round(box.clientWidth || 640)); return { width: w, height: w < 560 ? 260 : 340 }; };

// the pictogram of each figure, as on the Shot Viewer's chart
const AN_ICON = { pressure: 'gauge', flow: 'faucet', temperature: 'thermometer', weight: 'scale' };
const AN_METRIC = { pressure_bar: 'pressure', pump_flow_ml_s: 'flow', temperature_c: 'temperature', weight: 'weight' };

function attachReadout(box, readout, series, opts) {
  const svg = box.querySelector('svg');
  if (!svg || !box.querySelector('path')) return;
  const move = e => {
    const rect = svg.getBoundingClientRect(), x = (e.clientX - rect.left) / rect.width * opts.width;
    const p = chartPoint(series, opts, x);
    if (!p) return;
    // one shot: a row per visible figure; compared shots: one row per shot, for the chosen figure
    const metric = AN_METRIC[opts.metric] || 'pressure';
    const rows = series.length === 1
      ? p.values.map(v => ({ icon: AN_ICON[v.key], color: AN_SERIES[v.key]?.color, label: v.label, value: v.value, unit: v.unit }))
      : p.values.map((v, i) => ({ icon: AN_ICON[metric], color: series[i].color, label: v.label, value: v.value, unit: v.unit }));
    readout.innerHTML = readoutCardHtml({ title: `${p.t.toFixed(1)} s`, subtitle: series.length === 1 ? '' : AN_SERIES[metric]?.label ?? '', groups: [rows] });
    placeCard(readout, e.clientX, e.clientY);
    let line = svg.querySelector('line.cursor');
    if (!line) { line = document.createElementNS('http://www.w3.org/2000/svg', 'line'); line.setAttribute('class', 'cursor'); line.setAttribute('stroke', 'var(--gm-muted)'); line.setAttribute('stroke-width', '1'); svg.appendChild(line); }
    const px = Math.max(44, Math.min(opts.width - 46, x));
    line.setAttribute('x1', px); line.setAttribute('x2', px); line.setAttribute('y1', 24); line.setAttribute('y2', opts.height - 26);
  };
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', () => { hideCard(readout); svg.querySelector('line.cursor')?.remove(); });
}

function renderTable(metrics) {
  const keys = PRESETS[state.preset] || PRESETS.overview;
  const head = keys.map(k => `<th scope="col">${esc(COLUMNS[k].label)}${COLUMNS[k].unit ? `<small>${esc(COLUMNS[k].unit)}</small>` : ''}</th>`).join('');
  const row = (r, cls = '') => `<tr${cls ? ` class="${cls}"` : ''}>${keys.map(k => `<td>${esc(formatCell(k, r))}</td>`).join('')}</tr>`;
  $('phaseTable').innerHTML = !metrics?.total ? '<tbody><tr><td>Not enough samples to analyse this shot.</td></tr></tbody>'
    : `<thead><tr>${head}</tr></thead><tbody>${metrics.phases.map(r => row(r)).join('')}${row(metrics.total, 'total')}</tbody>`;
}

// the same chart card as the Shot Viewer's (curves, phases, zoom, replay, the card beside the pointer)
const charts = createChartView({
  card: $('chartCard'), legend: $('cvLegend'), main: $('cvMain'), temp: $('cvTemp'), readout: $('cvReadout'),
  play: $('cvPlay'), stop: $('cvStop'), full: $('cvFull'), zoomIn: $('cvZoomIn'), zoomOut: $('cvZoomOut'), zoomReset: $('cvZoomReset'), prev: $('cvPrev'), next: $('cvNext'), phaseChip: $('cvPhase'),
});
const chartMessage = text => { charts.show(null); $('cvMain').innerHTML = `<div class="vw-empty">${text}</div>`; $('cvTemp').innerHTML = ''; };

async function renderShot() {
  const file = state.shot, row = state.byFile.get(file);
  $('shotScore').hidden = true;
  if (!row) {
    $('shotTitle').textContent = 'Pick a shot'; $('shotSub').textContent = '';
    chartMessage(state.rows.length ? 'Pick a shot from the list.' : 'No shots synced yet: press Sync with GaggiMate.');
    $('phaseTable').innerHTML = '';
    return;
  }
  $('shotTitle').textContent = `#${(globalThis.gmShotNo?.(row.id) ?? row.id)} · ${row.profile_name || 'Unknown profile'}`;
  $('shotSub').textContent = [when(row.timestamp_iso_utc), row.duration_s != null ? `${row.duration_s.toFixed(1)} s` : '', row.final_weight_g ? `${row.final_weight_g} g` : '', stars(row.rating)].filter(Boolean).join(' · ');
  let loaded;
  try { loaded = await loadShot(file); }
  catch (err) { if (state.shot === file) { chartMessage(`This shot could not be read: ${esc(err.message)}`); $('phaseTable').innerHTML = ''; } return; }
  if (state.shot !== file) return;   // another shot was picked meanwhile
  charts.show(loaded.shot);
  renderTable(loaded.metrics);
  showScore(file);
}

function openShot(file, push = false) {
  if (!state.byFile.has(file)) return;
  state.shot = file;
  setView('shot', push && !$('listView').hidden);   // a new entry only from the list: ‹ › replace it, so ‹ List and Back still go to the list
}
function renderBar() {
  const row = state.byFile.get(state.shot), { prev, next } = neighbours(listedRows().map(r => r.file), state.shot);
  $('stBar').innerHTML = shotBarHtml({ title: row ? `#${(globalThis.gmShotNo?.(row.id) ?? row.id)} · ${row.profile_name || 'Unknown profile'}` : '', prev, next });
}
function backToList() { if (history.state?.pushed) history.back(); else setView('list'); }   // after a link to a shot there is no list behind it: show it here
$('stBar').addEventListener('click', e => {
  if (e.target.closest('.st-back')) return backToList();
  const step = e.target.closest('.st-prev, .st-next');
  if (step?.dataset.key) openShot(step.dataset.key);
});
// ← / k the previous shot, → / j the next (as the bar's ‹ ›), Esc back to the list: in the shot view only (shortcuts.js, as the Viewer's)
const stepTo = sel => { const key = $('stBar').querySelector(sel)?.dataset.key; if (key) openShot(key); return !!key; };
wireShotKeys({ active: () => !$('shotView').hidden, prev: () => stepTo('.st-prev'), next: () => stepTo('.st-next'), back: backToList });

$('tablePreset').addEventListener('change', async e => {
  state.preset = e.target.value; remember('gm-an-preset', state.preset);
  if (state.shot) { try { renderTable((await loadShot(state.shot)).metrics); } catch { /* shown by renderShot */ } }
});

// ---------------------------------------------------------------- compare
$('cmpPicker').addEventListener('click', e => {   // × on a chip: out of the comparison, and unticked in the list
  const b = e.target.closest('[data-remove]');
  if (!b) return;
  state.cmp = state.cmp.filter(f => f !== b.dataset.remove); state.ticks.delete(b.dataset.remove);
  writeHash(); renderCompare();
});
// the curve is chosen with pictogram buttons; the (hidden) select keeps the choice
function drawMetricButtons() {
  const select = $('cmpMetric');
  $('cmpMetricBtns').innerHTML = [...select.options].map(o => {
    const key = AN_METRIC[o.value] || 'pressure';
    return `<button type="button" class="an-metric" data-metric="${esc(o.value)}" aria-pressed="${o.value === select.value}" style="--c:${AN_SERIES[key]?.color}">${pictogram(AN_ICON[key], 20)}<span>${esc(o.textContent)}</span></button>`;
  }).join('');
}
$('cmpMetricBtns').addEventListener('click', e => {
  const b = e.target.closest('.an-metric');
  if (!b) return;
  $('cmpMetric').value = b.dataset.metric;
  $('cmpMetric').dispatchEvent(new Event('change'));
});
$('cmpMetric').addEventListener('change', () => { drawMetricButtons(); renderCompare(); });
drawMetricButtons();

async function renderCompare() {
  const files = state.cmp.filter(f => state.byFile.has(f));
  if (files.length !== state.cmp.length) { state.cmp = files; writeHash(); }
  $('cmpNote').textContent = '';
  $('cmpPicker').innerHTML = files.map((f, i) => `<span class="an-pick" style="--c:${COMPARE_COLORS[i]}"><span class="an-pick-ic">${pictogram(AN_ICON[AN_METRIC[$('cmpMetric').value] || 'pressure'], 18)}</span><i></i>#${esc((globalThis.gmShotNo?.(state.byFile.get(f).id) ?? state.byFile.get(f).id))} · ${esc(state.byFile.get(f).profile_name || '')}${i === 0 ? ' (reference)' : ''}<button type="button" data-remove="${esc(f)}" aria-label="Remove shot #${esc((globalThis.gmShotNo?.(state.byFile.get(f).id) ?? state.byFile.get(f).id))}">×</button></span>`).join('');
  if (files.length < 2) {
    $('cmpChart').innerHTML = '<div class="an-empty">Pick two shots to compare.</div>'; $('cmpTable').innerHTML = '';
    $('cmpNote').textContent = files.length ? 'Tick one more shot in the list.' : '';
    return;
  }
  try {
    const loaded = await Promise.all(files.map(loadShot));
    if (files.join() !== state.cmp.join()) return;   // the picks changed meanwhile
    await loadInsights().catch(() => {});   // the notes: the ground coffee and the grind of each shot
    if (files.join() !== state.cmp.join()) return;
    const items = loaded.map((l, i) => ({ file: files[i], shot: l.shot, total: l.metrics.total, notes: state.notesObj.get(files[i]) }));
    const cmp = compareShots(items);
    const series = items.map((it, i) => ({ label: `#${(globalThis.gmShotNo?.(state.byFile.get(it.file).id) ?? state.byFile.get(it.file).id)}`, shot: it.shot, color: COMPARE_COLORS[i] }));
    const box = $('cmpChart'), opts = { ...chartSize(box), metric: $('cmpMetric').value };
    box.innerHTML = chartSvg(series, opts);
    attachReadout(box, $('cmpReadout'), series, opts);
    const sign = d => d === null ? '' : ` <small>${d > 0 ? '+' : ''}${d}</small>`;
    $('cmpTable').innerHTML = `<thead><tr><th scope="col">Figure</th>${series.map(s => `<th scope="col">${esc(s.label)}</th>`).join('')}</tr></thead><tbody>${cmp.rows.map(r => `<tr><td>${esc(r.label)}${r.unit ? ` <small>${esc(r.unit)}</small>` : ''}</td>${r.values.map((v, i) => `<td>${r.texts ? esc(r.texts[i] ?? '–') : v === null ? '–' : (Math.round(v * 10) / 10).toFixed(1)}${i ? sign(r.diffs[i]) : ''}</td>`).join('')}</tr>`).join('')}</tbody>`;
  } catch (err) { $('cmpNote').textContent = err.message; }
}

// ---------------------------------------------------------------- statistics
async function loadInsights() {
  if (!state.insights) state.insights = api('/api/insights').then(r => { state.notesByFile = new Map(r.shots.map(s => [s.file, [s.notes?.beanType, s.notes?.notes].filter(Boolean).join(' ')])); state.notesObj = new Map(r.shots.map(s => [s.file, s.notes || {}])); return r.shots; }).catch(err => { state.insights = null; throw err; });
  return state.insights;
}
const fmtStat = (s, d = 1) => !s.n ? '–' : s.n === 1 || !s.sd ? s.avg.toFixed(d) : `${s.avg.toFixed(d)} ± ${s.sd.toFixed(d)}`;

async function renderStats() {
  let rows;
  try { rows = await loadInsights(); } catch (err) { $('statsTable').innerHTML = `<tbody><tr><td>Statistics could not be read: ${esc(err.message)}</td></tr></tbody>`; return; }
  const all = aggregateStats(rows, { periodDays: null });
  $('statsProfile').innerHTML = `<option value="">All shots</option>${all.groups.map(g => `<option value="${esc(g.key)}">${esc(g.name)} (${g.count})</option>`).join('')}`;
  $('statsProfile').value = all.groups.some(g => g.key === state.profile) ? state.profile : '';
  state.profile = $('statsProfile').value;
  $('statsDays').value = ['30', '90', '365', 'all'].includes(state.days) ? state.days : 'all';
  if (!['duration', 'yield', 'ratio', 'score', 'rating'].includes(state.metric)) state.metric = 'duration';
  $('statsMetric').value = state.metric;
  const opts = { periodDays: state.days === 'all' ? null : Number(state.days), profileKey: state.profile || null };
  const stats = aggregateStats(rows, opts);
  $('statsNote').textContent = `${stats.groups.reduce((a, g) => a + g.count, 0)} shots${state.days === 'all' ? '' : ` in the last ${state.days} days`}; ± is the spread of the shots (backflush runs and shots deleted on the machine are left out)`;
  $('statsTable').innerHTML = stats.groups.length
    ? `<thead><tr><th scope="col">Profile</th><th scope="col">Shots</th><th scope="col">Time<small>s</small></th><th scope="col">Yield<small>g</small></th><th scope="col">Ratio<small>1:x</small></th><th scope="col">Score</th><th scope="col">Rating</th></tr></thead><tbody>${stats.groups.map(g => `<tr><td>${esc(g.name)}</td><td>${g.count}</td><td>${fmtStat(g.duration)}</td><td>${fmtStat(g.yield)}</td><td>${fmtStat(g.ratio, 2)}</td><td>${fmtStat(g.score, 0)}</td><td>${fmtStat(g.rating)}</td></tr>`).join('')}</tbody>`
    : '<tbody><tr><td>No shots in this period.</td></tr></tbody>';
  const unit = { duration: 's', yield: 'g', ratio: '', score: '', rating: '' }[state.metric];
  const box = $('statsTrend');
  box.innerHTML = trendSvg(stats.trend(state.metric), { ...chartSize(box), height: 220, unit, label: `Trend of ${state.metric}` });
}
for (const [id, key] of [['statsProfile', 'profile'], ['statsDays', 'days'], ['statsMetric', 'metric']]) {
  $(id).addEventListener('change', e => { state[key] = e.target.value; writeHash(); renderStats(); });
}

// ---------------------------------------------------------------- the views: the list, one shot, Compare, Statistics (one shown)
history.scrollRestoration = 'manual';   // the list's place is put back here (listScroll), not by the browser
let listScroll = 0, shown = '';   // shown: the view (and shot) on screen, so a re-render of it (a Sync's applyHash) keeps the scroll
function setView(view, push = false) {
  if (view === 'shot' && !state.byFile.has(state.shot)) view = 'list';
  const fromList = !$('listView').hidden, was = shown;
  shown = view === 'shot' ? `shot:${state.shot}` : view;
  if (fromList && view !== 'list') listScroll = scrollY;   // kept only while the list is shown
  state.view = view;
  for (const b of $('viewSwitch').querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.view === (view === 'list' ? 'shot' : view)));
  $('listView').hidden = view !== 'list'; $('shotView').hidden = view !== 'shot'; $('compareView').hidden = view !== 'compare'; $('statsView').hidden = view !== 'stats';
  writeHash(push);
  if (view === 'list') { renderLibrary(); if (!fromList) requestAnimationFrame(() => scrollTo(0, listScroll)); return; }
  if (shown !== was && (view === 'shot' || fromList)) scrollTo(0, 0);   // a new view or another shot starts at the top
  if (view === 'shot') { renderBar(); charts.redraw(); renderShot(); }   // the chart card is measured while visible
  else if (view === 'compare') renderCompare(); else renderStats();
}
$('viewSwitch').addEventListener('click', e => {   // Shot: the list, to pick one; when this page pushed the entry the list is right behind it (one Back then leaves the page)
  const b = e.target.closest('button[data-view]');
  if (!b) return;
  if (b.dataset.view === 'compare') { state.cmp = [...state.ticks]; return setView('compare', state.view !== 'compare'); }   // Compare compares the ticked shots (fewer than two: it asks for them)
  if (b.dataset.view === 'shot' && state.view !== 'list' && history.state?.pushed) history.back(); else setView(b.dataset.view === 'shot' ? 'list' : b.dataset.view);
});
window.addEventListener('hashchange', () => { applyHash(); });

function applyHash() {
  const h = readHash();
  Object.assign(state, { shot: state.byFile.has(h.shot) ? h.shot : state.shot, cmp: [...new Set(h.cmp)].slice(0, 4), profile: h.profile, days: h.days, metric: h.metric });
  if (h.view === 'compare' && !state.ticks.size) state.ticks = new Set(state.cmp.filter(f => state.byFile.has(f)));   // a Compare opened from a link: its shots are ticked in the list
  setView(h.view);
}

// ---------------------------------------------------------------- start
async function loadRows(keep = false) {
  const list = await api('/api/shots');
  state.rows = list.filter(r => !r.deleted);
  state.byFile = new Map(state.rows.map(r => [r.file, r]));
  state.ticks = new Set([...state.ticks].filter(f => state.byFile.has(f)));   // a shot the sync removed is no longer ticked for Compare
  if (keep) { shots.clear(); diagnoses.clear(); state.insights = null; }
  try { state.pins = new Set((await api('/api/shots/pins')).pins); } catch { state.pins = new Set(); }
  if (!keep) { try { state.favorites = new Set((await api('/api/shots/favorites')).favorites); } catch { state.favorites = new Set(); } }   // the Viewer's ♥ (a list of files on this server), read once
  renderLibrary();
  if (keep) applyHash();
  // shots without a current score are worked out in the background, once (as on the Viewer)
  if (state.rows.some(r => r.file && r.score_key && !r.scored)) {
    let timer = null;
    scoreShots(state.rows, { onScore: (file, score) => { const r = state.byFile.get(file); if (r) { r.tech_score = score; r.scored = true; } clearTimeout(timer); timer = setTimeout(renderLibrary, 400); } });
  }
}

async function init() {
  state.preset = remembered('gm-an-preset', 'overview'); $('tablePreset').value = PRESETS[state.preset] ? state.preset : 'overview';
  try {
    await api('/api/status');
    state.serverAvailable = true;
    await loadRows();
    loadInsights().then(renderLibrary).catch(() => {});   // the notes make the search find coffees
    applyHash();
    try {
      setStatus('Reading profiles from GaggiMate…');
      const profiles = await refreshProfileCache(true);
      setStatus('');   // connected and nothing to say: the line is for a sync, a problem or an empty library (the list shows the counts)
    } catch (err) {
      const msg = `${err.message} Showing the ${state.rows.length} shot${state.rows.length === 1 ? '' : 's'} saved here.`;
      if (err.kind === 'unreachable' && state.rows.length) setOffline(msg); else setStatus(msg, !state.rows.length);
    }
    if (!state.rows.length) setStatus('No shots synced yet: press Sync with GaggiMate.');
  } catch {
    setStatus('The local server (server.py) is not reachable.', true);
    applyHash();
  }
}
let resizeTimer = null, lastWidth = 0;
new ResizeObserver(([entry]) => {   // redraw the charts when the width changes (rotating the device, a sheet opening), not for a height change of our own making
  const width = Math.round(entry.contentRect.width);
  if (width === lastWidth) return;
  lastWidth = width;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (state.view === 'shot') renderShot(); else if (state.view === 'compare') renderCompare(); else if (state.view === 'stats') renderStats(); }, 200);
}).observe($('main'));
init();
