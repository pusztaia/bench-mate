// @ts-check
// Shots -> Analysis: up to four shots side by side against the others of their profile or coffee (Compare), the table to pick them from (Shots) and every profile's averages (Profiles),
// plus the one sync with the machine. Reads this server's routes only (/api/insights, /api/shots/<file>, pins); it never writes to the GaggiMate. Backflush runs and the shots marked as
// a test are not coffees, so they are left out (/api/insights). The state is in the URL hash: #view=compare|shots|profiles&group=p:<profile>|c:<coffee>|all&cmp=<file>,<file>&days=<n>.
import { normalizeShot } from './shot-parser.js';
import { scoreShots } from './tech-scores.js';
import { headActionsHtml, setSyncBusy } from './shots/navigator.js';
import { sortRows, nextSort } from './shots/shot-table.js';
import { filterRows } from './viewer/library.js';
import { sheetSelect, shotFacts, recentFirst, lastShotText } from './viewer/coffee-picker.js';
import { compactShot, differences, headline, aggregateStats, ENOUGH } from './analysis-engine.js';
import { LETTERS, CURVES, BAND_FROM, timeEnd, secondAt, xOf, frameSvg, stripSvg, trendSvg, dotsSvg, sparkSvg, sayFigure, figureOf } from './analysis-chart.js';
import { esc, api, post } from './util.js';

const $ = id => /** @type {any} */ (document.getElementById(id));
$('headActions').innerHTML = headActionsHtml({ files: false });   // the Sync icon in the head row, before the sync looks for its button
const VIEWS = ['compare', 'shots', 'profiles'], MOST = 4;
const GROUP_READ = 24;   // shortcut: "usual" is worked out from the newest 24 shots of a group (each is a file of 100 KB or more); a server route with the small curves when that is too few
const FIRST_FIGURES = 6, FIRST_ROWS = 9;
/** @type {any} */
const state = {
  serverAvailable: false, rows: [], byFile: new Map(), pins: new Set(), data: new Map(),   // rows: newest first; data: file -> compactShot, or null when the file could not be read
  view: 'compare', group: '', picks: [], days: '', sort: 'newest', dir: 'desc', unrated: false,
  curve: 'p', phase: 'duration_s', figure: '', allFigures: false, allRows: false,
};
const finite = v => typeof v === 'number' && Number.isFinite(v);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const no = r => globalThis.gmShotNo?.(r.id) ?? r.id;
const at = (iso, o) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', o); };
const day = iso => at(iso, { day: 'numeric', month: 'short' });
const when = iso => at(iso, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const letter = i => (i < 0 ? '<span class="an-let off"></span>' : `<span class="an-let an-${LETTERS[i]}">${LETTERS[i]}</span>`);
const profileOf = r => r.profile_name || 'Unknown profile';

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
    await loadRows();
    const errors = Number(progress.errors_count) || 0;
    setStatus(`Sync complete · ${profiles.length} machine profiles · ${Number(res.created) || 0} new shot${Number(res.created) === 1 ? '' : 's'} · ${state.rows.length} in total${errors ? ` · ${errors} error${errors === 1 ? '' : 's'}` : ''}`, errors > 0);
  } catch (err) {
    if (err.kind === 'unreachable') { renderArchiveProgress({ state: 'idle' }); setOffline(`${err.message} Showing the shots and profiles already saved here.`); }
    else { try { renderArchiveProgress(await api('/api/archive/progress')); } catch { /* keep what is shown */ } setStatus(`Sync failed: ${err.message}`, true); }
  } finally {
    setSyncBusy($('syncBtn'), false);
  }
});

// ---------------------------------------------------------------- the group and the picked shots
const inGroup = () => state.rows.filter(r => state.group === 'all' || (state.group.startsWith('c:') ? r.coffee || '' : profileOf(r)) === state.group.slice(2));
const picked = () => state.picks.map(f => state.byFile.get(f)).filter(Boolean);
const usualRows = group => group.slice(0, GROUP_READ);
const known = group => state.group === 'all' || group.length > 0;
function setGroup(value) {
  state.group = value;
  Object.assign(state, { allRows: false, figure: '', picks: inGroup().slice(0, 2).map(r => r.file) });
}
function toggle(file) {
  const i = state.picks.indexOf(file);
  if (i >= 0) state.picks.splice(i, 1);
  else if (state.picks.length < MOST) state.picks.push(file);
  else return toast('Four shots at most. Take one off first.');
  render();
}
let toastTimer = 0;
function toast(text) {
  const box = document.querySelector('.an-toast') || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'an-toast', role: 'status' }));
  /** @type {any} */ (box).hidden = false; box.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => { /** @type {any} */ (box).hidden = true; }, 2500);
}

/** The choices of a "Profile or coffee" sheet: the last used first. */
function groupOptions() {
  const of = (kind, word, pick) => [...shotFacts(state.rows.filter(pick), pick)].map(([name, f]) => ({ value: `${kind}:${name}`, label: name, line: [word, lastShotText(f.last)].filter(Boolean).join(', '), right: String(f.n), last: f.last }));
  return recentFirst([{ value: 'all', label: 'Every shot', line: count(state.rows.length, 'shot'), top: true }, ...of('p', 'Profile', profileOf), ...of('c', 'Coffee', r => r.coffee || '')]);
}
const PERIODS = [['', 'All time'], ['30', '30 days'], ['90', '90 days'], ['365', 'A year']];
for (const id of ['group', 'shotsGroup']) {
  sheetSelect($(id), 'Profile or coffee', groupOptions);
  $(id).addEventListener('change', e => { setGroup(e.target.value); render(); });
}
for (const id of ['shotsDays', 'profilesDays']) {
  $(id).replaceChildren(...PERIODS.map(([v, l]) => new Option(l, v)));
  sheetSelect($(id), 'Period', () => PERIODS.map(([value, label]) => ({ value, label })));
  $(id).addEventListener('change', e => { state.days = e.target.value; render(); });
}
function fillGroups() {
  for (const id of ['group', 'shotsGroup']) { $(id).replaceChildren(...groupOptions().map(o => new Option(o.label, o.value))); $(id).value = state.group; }
}

// ---------------------------------------------------------------- reading the shots (each once)
const reading = new Map();
function read(row) {
  if (!reading.has(row.file)) {
    reading.set(row.file, api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`).then(raw => compactShot(normalizeShot(raw))).catch(() => null).then(data => { state.data.set(row.file, data); }));
  }
  return reading.get(row.file);
}
const asked = () => `${state.view} ${state.group} ${state.picks.join()}`;
async function readAll(rows) {   // four at a time: the picked ones are drawn first, the rest is their background
  const queue = rows.filter(r => !state.data.has(r.file));
  await Promise.all(Array.from({ length: 4 }, async () => { for (let r = queue.shift(); r; r = queue.shift()) await read(r); }));
}

// ---------------------------------------------------------------- Compare
function renderShelf(group) {
  const rows = [...group.filter(r => state.pins.has(r.file)), ...group.filter(r => !state.pins.has(r.file))], open = $('shelf').classList.contains('open');
  const top = Math.max(3, ...group.flatMap(r => r.curve?.p ?? [])), shown = rows.filter((r, i) => state.allRows || i < FIRST_ROWS || state.picks.includes(r.file));
  keepFocus($('rows'), () => {
    $('rows').innerHTML = shown.map(r => {
      const i = state.picks.indexOf(r.file), facts = [finite(r.duration_s) ? `${r.duration_s.toFixed(0)} s` : '', r.final_weight_g > 0 ? `${r.final_weight_g.toFixed(0)} g` : 'no weight', r.rating > 0 ? `${r.rating} ★` : ''].filter(Boolean).join(', ');
      return `<button type="button" class="an-row${i < 0 ? '' : ` an-${LETTERS[i]}`}" data-pick="${esc(r.file)}" aria-pressed="${i >= 0}">${letter(i)}${sparkSvg(r, top)}<span><b>${esc(when(r.timestamp_iso_utc))}${state.pins.has(r.file) ? ' ★' : ''}</b><small>${facts}</small>${state.group.startsWith('p:') ? '' : `<small>${esc(profileOf(r))}</small>`}</span></button>`;
    }).join('');
  });
  $('rowsMore').hidden = rows.length <= FIRST_ROWS;
  $('rowsMore').textContent = state.allRows ? `Show the first ${FIRST_ROWS}` : `Show all ${rows.length} shots`;
  $('shelfBtn').textContent = open ? 'Close the list' : 'Choose shots';
  $('shelfBtn').setAttribute('aria-expanded', String(open));
  $('shelfSay').textContent = `${count(group.length, 'shot')}. ${$('shelfBtn').offsetParent && !open ? `${state.picks.length} picked.` : 'Tap to add or remove, four at most.'}`;
}
/** Runs redraw() and gives the keyboard focus back to the button with the same data-… value. */
function keepFocus(root, redraw) {
  const a = /** @type {any} */ (document.activeElement), kind = root.contains(a) && ['pick', 'tick', 'pin', 'sort', 'figure', 'profile'].find(k => a.dataset[k] != null), sel = kind && `[data-${kind}="${CSS.escape(a.dataset[kind])}"]`;
  redraw();
  if (sel) root.querySelector(sel)?.focus({ preventScroll: true });
}

async function renderCompare() {
  const group = inGroup(), rows = picked(), key = asked();
  renderShelf(group);
  $('quick').hidden = group.length < ENOUGH;
  $('quick').querySelector('[data-quick="last"]').hidden = group.length < MOST;
  $('picks').innerHTML = rows.map((r, i) => `<div class="an-pick">${letter(i)}<span><a href="shot-viewer.html?shot=${encodeURIComponent(r.id ?? '')}">Shot #${esc(no(r))}</a>${esc([when(r.timestamp_iso_utc), finite(r.tech_score) ? `execution ${Math.round(r.tech_score)}` : '', r.rating > 0 ? `${r.rating} ★` : ''].filter(Boolean).join(', '))}${new Set(rows.map(profileOf)).size > 1 ? `<br>${esc(profileOf(r))}` : ''}</span></div>`).join('');
  if (rows.some(r => !state.data.has(r.file))) { $('say').textContent = 'Reading the shots…'; $('sayNote').textContent = ''; }
  await readAll(rows);
  if (key !== asked()) return;   // something else was picked meanwhile
  drawCompare();
  if (usualRows(group).every(r => state.data.has(r.file))) return;
  await readAll(usualRows(group));
  if (key === asked()) drawCompare();
}
/** What is on screen, for the pointer over the charts. */
let drawn = { picks: [], tMax: 30 };
function drawCompare() {
  const all = inGroup(), rows = picked(), few = usualRows(all), of = r => ({ row: r, data: state.data.get(r.file) || undefined });
  const picks = rows.map(of), group = few.map(of), said = headline(picks, group), lost = rows.filter(r => state.data.get(r.file) === null);
  $('say').textContent = !state.rows.length ? 'No shots yet' : rows.length && !picks.some(p => p.data) ? 'This shot could not be read.' : said.title === 'Shot A' ? `Shot A, ${day(rows[0].timestamp_iso_utc)}` : said.title;
  $('sayNote').textContent = !state.rows.length ? 'Sync with the GaggiMate (at the top right) brings them here.' : [said.note, lost.length && picks.some(p => p.data) ? `Could not be read: ${lost.map(r => `#${no(r)}`).join(', ')}.` : ''].filter(Boolean).join(' ');
  const has = picks.some(p => p.data?.c.p.length);
  for (const id of ['figuresPanel', 'phasesPanel', 'curve']) $(id).hidden = !has;
  if (!has) { $('charts').innerHTML = ''; $('keys').innerHTML = ''; return; }
  drawCharts(picks, group, few.length < all.length ? `the newest ${few.length} shots here` : `the ${few.length} shots here`);
  drawFigures(picks, group);
  drawPhases(picks);
}
const NO_DATA = { c: { p: [], f: [], w: [], t: [] }, total: {}, phases: [], drop_s: null };   // a shot that could not be read keeps its letter

function drawCharts(picks, group, who) {
  const mine = picks.map(p => p.data ?? NO_DATA), others = group.filter(g => g.data), wide = others.length >= BAND_FROM, back = wide ? others.map(g => g.data) : others.filter(g => !state.picks.includes(g.row.file)).map(g => g.data);
  const tMax = timeEnd(mine, back), phone = innerWidth <= 700;
  drawn = { picks: mine, tMax };
  $('curve').innerHTML = CURVES.map(c => `<button type="button" data-curve="${c.key}" aria-pressed="${c.key === state.curve}">${c.short}</button>`).join('');
  $('charts').innerHTML = CURVES.map(c => `<div class="an-chart${c.key === state.curve ? ' on' : ''}"><h3>${c.name}<span>${c.unit}</span></h3></div>`).join('');
  const width = Math.max(240, Math.floor([...$('charts').children].find(e => e.clientWidth)?.clientWidth || 0));
  [...$('charts').children].forEach((box, i) => box.insertAdjacentHTML('beforeend', frameSvg(CURVES[i], mine, back, { width, height: phone ? 230 : 190, tMax })));
  $('keys').innerHTML = `${wide ? `<span><i></i>The middle half of ${who}</span>` : back.length ? '<span><i class="line"></i>The other shots here</span>' : ''}<span>${phone ? 'Touch the chart to read a second of it' : 'Touch or point at a chart to read all four at the same second'}</span>`;
}
function readAt(t) {
  [...$('charts').children].forEach((box, i) => {
    const c = CURVES[i], line = box.querySelector('.an-cursor');
    if (!line) return;
    if (t !== null) { const x = xOf(t, line.ownerSVGElement.viewBox.baseVal.width, drawn.tMax); line.setAttribute('x1', x); line.setAttribute('x2', x); }
    line.style.display = t === null ? '' : 'block';
    box.querySelector('h3').innerHTML = `${c.name}<span>${c.unit}${t === null ? '' : `, at ${t.toFixed(1)} s`}</span>` + (t === null ? '' : drawn.picks.map((p, j) => { const v = p.c[c.key][Math.round(t * 2)]; return `<span class="v an-${LETTERS[j]}"><i></i>${LETTERS[j]} ${finite(v) ? v.toFixed(1) : '–'}</span>`; }).join(''));
  });
}
for (const type of ['pointermove', 'pointerdown']) {
  $('charts').addEventListener(type, e => {
    const svg = e.target.closest('svg');
    if (!svg) return;
    const r = svg.getBoundingClientRect(), w = svg.viewBox.baseVal.width;
    readAt(secondAt((e.clientX - r.left) / r.width * w, w, drawn.tMax));
  });
}
$('charts').addEventListener('pointerleave', () => readAt(null));

function drawFigures(picks, group) {
  const all = differences(picks, group), alone = picks.length === 1, bare = alone && group.length < ENOUGH, usual = alone && !bare, shown = state.allFigures ? all : all.slice(0, FIRST_FIGURES), box = $('figures');
  $('figuresTitle').textContent = bare ? 'Its figures' : alone ? 'Against the usual' : 'What differed';
  box.classList.toggle('four', picks.length === MOST);
  box.style.setProperty('--n', picks.length + (usual ? 1 : 0));
  const said = (f, v, i, first) => {
    const [n, unit] = sayFigure(f, v), by = i && finite(v) && finite(first) ? v - first : null;
    return `<span>${n}${unit ? `<i> ${unit}</i>` : ''}${by === null ? (picks.length > 1 ? '<small>&nbsp;</small>' : '') : `<small>${Math.abs(by) < 0.5 * 10 ** -f.d ? 'same' : `${by > 0 ? '+' : '−'}${Math.abs(by).toFixed(f.d)}`}</small>`}</span>`;
  };
  keepFocus(box, () => {
    box.innerHTML = `<div class="an-figs-head"><span>${bare ? '' : 'Most different first'}</span><span>${bare ? '' : 'Every dot is a shot of this group'}</span><div class="an-vals">${picks.map((p, i) => `<span>${letter(i)}</span>`).join('')}${usual ? '<span>Usual</span>' : ''}</div></div>`
      + shown.map(o => `<button type="button" class="an-fig" data-figure="${o.f.key}" aria-expanded="${o.f.key === state.figure}"><b>${o.f.name}</b><span class="an-strip"></span><span class="an-vals">${o.values.map((v, i) => said(o.f, v, i, o.values[0])).join('')}${usual ? `<span class="usual">${sayFigure(o.f, o.usual)[0]}</span>` : ''}</span></button>${o.f.key === state.figure ? '<div class="an-trend"></div>' : ''}`).join('');
  });
  if (!bare) box.querySelectorAll('.an-strip').forEach((e, i) => { e.innerHTML = stripSvg(shown[i].f, shown[i].values, shown[i].all, Math.max(90, Math.floor(e.clientWidth))); });
  const trend = box.querySelector('.an-trend'), f = figureOf(state.figure);
  if (trend) {
    const points = [...group].reverse().map(g => ({ at: g.row.timestamp_iso_utc, v: f.get(g.row, g.data), pick: state.picks.indexOf(g.row.file) })), svg = trendSvg(f, points, trend.clientWidth);
    trend.innerHTML = `${svg}<p class="an-dim">${svg ? `${f.name}, shot by shot. The band is the middle half.` : 'Only one shot here has this figure.'}</p>`;
  }
  $('figuresMore').hidden = all.length <= FIRST_FIGURES;
  $('figuresMore').textContent = state.allFigures ? `Show the first ${FIRST_FIGURES}` : `Show all ${all.length} figures`;
}

const PHASE_FIGURES = [['duration_s', 'Time', 'Time, s'], ['pressure_avg', 'Pressure', 'Average pressure, bar'], ['flow_avg', 'Flow', 'Average pump flow, ml/s'], ['weight_gain_g', 'Cup', 'Into the cup, g'], ['temp_avg', 'Temp.', 'Average temperature, °C']];
function drawPhases(picks) {
  const lists = picks.map(p => p.data?.phases ?? []), long = l => l.reduce((n, x) => n + (x.duration_s || 0), 0), most = Math.max(...lists.map(long), 1), s = v => `${Number((v || 0).toFixed(1))} s`;
  $('bars').innerHTML = lists.map((l, i) => `<div class="an-bar an-${LETTERS[i]}">${letter(i)}<div style="width:${long(l) / most * 100}%">${l.map(x => `<i style="flex:${Math.max(x.duration_s || 0, 0.1)} 1 0" title="${esc(x.name)}, ${s(x.duration_s)}"><b>${esc(x.name)}</b><span>${s(x.duration_s)}</span></i>`).join('')}</div></div>`).join('');
  // a phase too short for its name shows none (it is in the table); emptying one gives its neighbours its padding, so look again
  for (let n = 0; n < 4; n++) $('bars').querySelectorAll('i:not(.narrow)').forEach(e => { if (e.clientWidth < 30 || [...e.children].some(c => c.scrollWidth > c.clientWidth)) { e.classList.add('narrow'); e.innerHTML = ''; } });
  // the rows in the order of the phases; a phase that only a later shot has goes to its place among them. The same name twice in a shot: the second is a row of its own
  const named = lists.map(l => { const seen = new Map(); return l.map(x => { const n = (seen.get(x.name) || 0) + 1; seen.set(x.name, n); return { ...x, label: n > 1 ? `${x.name} (${n})` : x.name }; }); }), names = [];
  named.forEach(l => l.forEach((x, i) => { if (!names.includes(x.label)) names.splice(i ? names.indexOf(l[i - 1].label) + 1 : 0, 0, x.label); }));
  const [key, , label] = PHASE_FIGURES.find(f => f[0] === state.phase);
  $('phaseFigure').innerHTML = PHASE_FIGURES.map(f => `<button type="button" data-phase="${f[0]}" aria-pressed="${f[0] === key}">${f[1]}</button>`).join('');
  $('phaseTable').innerHTML = `<thead><tr><th scope="col">${label}</th>${picks.map((p, i) => `<th scope="col">${letter(i)}</th>`).join('')}</tr></thead><tbody>${names.map(n => `<tr><th scope="row">${esc(n)}</th>${named.map(l => { const v = l.find(x => x.label === n)?.[key]; return `<td>${finite(v) ? v.toFixed(1) : '–'}</td>`; }).join('')}</tr>`).join('')}</tbody>`;
}

// ---------------------------------------------------------------- Shots: the table to pick from
const inPeriod = rows => (state.days ? rows.filter(r => Date.parse(r.timestamp_iso_utc) >= Date.now() - Number(state.days) * 86400000) : rows);
const COLUMNS = [['newest', 'Shot', 'text'], ['coffee', 'Coffee', 'text an-wide'], ['time', 'Time, s', ''], ['yield', 'Cup, g', ''], ['ratio', 'Ratio', 'an-wide'], ['grind', 'Grind', 'an-wide'], ['score', 'Execution', ''], ['rating', 'Rating', '']];
function renderShots() {
  const found = filterRows(inPeriod(inGroup()), { query: $('find').value, unrated: state.unrated }), sorted = sortRows(found, state.sort, state.dir), rows = [...sorted.filter(r => state.pins.has(r.file)), ...sorted.filter(r => !state.pins.has(r.file))];
  const oneCoffee = state.group.startsWith('c:'), one = v => (v > 0 ? v.toFixed(1) : '–');
  $('shotsTitle').textContent = count(rows.length, 'shot');
  $('unrated').setAttribute('aria-pressed', String(state.unrated));
  keepFocus($('shotsTable'), () => {
    $('shotsTable').innerHTML = !rows.length ? `<tbody><tr><td class="text an-none">${state.rows.length ? 'No shot matches.' : 'No shots yet. Sync with the GaggiMate (at the top right) brings them here.'}</td></tr></tbody>`
      : `<thead><tr><th scope="col"><span class="sr-only">Compare</span></th>${COLUMNS.map(([key, label, cls]) => {
        const sort = key === 'coffee' && oneCoffee ? 'profile' : key, on = state.sort === sort;
        return `<th scope="col" class="${cls}"${on ? ` aria-sort="${state.dir === 'asc' ? 'ascending' : 'descending'}"` : ''}><button type="button" data-sort="${sort}">${sort === 'profile' ? 'Profile' : label}${on ? (state.dir === 'asc' ? ' ↑' : ' ↓') : ''}</button></th>`;
      }).join('')}<th scope="col" class="an-wide"><span class="sr-only">Pin</span></th></tr></thead><tbody>${rows.map(r => {
        const i = state.picks.indexOf(r.file), f = esc(r.file), pinned = state.pins.has(r.file);
        return `<tr data-row="${f}"${i < 0 ? '' : ' class="on"'}><td><button type="button" class="an-tick" data-tick="${f}" aria-pressed="${i >= 0}" aria-label="Compare shot #${esc(no(r))}">${letter(i)}</button></td><td class="text"><b>${esc(day(r.timestamp_iso_utc))}</b> <small>#${esc(no(r))}</small></td><td class="text an-wide">${esc(oneCoffee ? profileOf(r) : r.coffee || '–')}</td>`
          + `<td>${finite(r.duration_s) ? r.duration_s.toFixed(0) : '–'}</td><td>${one(r.final_weight_g)}</td><td class="an-wide">${sayFigure(figureOf('ratio'), figureOf('ratio').get(r))[0]}</td><td class="an-wide">${esc(r.grind || '–')}</td><td>${finite(r.tech_score) ? Math.round(r.tech_score) : '–'}</td><td>${r.rating > 0 ? `${r.rating} ★` : '–'}</td>`
          + `<td class="an-wide"><button type="button" class="an-pin" data-pin="${f}" aria-pressed="${pinned}" aria-label="${pinned ? 'Unpin' : 'Pin'} shot #${esc(no(r))}">${pinned ? '★' : '☆'}</button></td></tr>`;
      }).join('')}</tbody>`;
  });
  $('go').hidden = !state.picks.length;
  $('go').textContent = state.picks.length === 1 ? 'See it against the rest' : `Compare ${state.picks.length} shots`;
}
async function togglePin(file) {
  const want = !state.pins.has(file), set = on => { if (on) state.pins.add(file); else state.pins.delete(file); renderShots(); };
  set(want);
  try { state.pins = new Set((await post('/api/shots/pins', { file, pinned: want })).pins); renderShots(); }
  catch (err) { set(!want); setStatus(`Pin not saved: ${err.message}`, true); }
}

// ---------------------------------------------------------------- Profiles
function renderProfiles() {
  const rows = inPeriod(state.rows), list = aggregateStats(rows), scores = rows.map(r => r.tech_score).filter(finite), low = Math.max(0, Math.min(98, ...scores) - 2);
  const spread = (s, unit) => (s.n ? `${s.avg.toFixed(1)} ${unit}${s.n > 2 ? `<small>± ${s.sd.toFixed(1)}</small>` : ''}` : '–');
  $('profilesTitle').textContent = `${count(list.length, 'profile')}, ${count(rows.length, 'shot')}`;
  $('profiles').innerHTML = !list.length ? '<p class="an-none">No shots in this period.</p>' : `<div class="an-prof head"><b>Profile</b><div class="scale"><span>${low}</span><span>Execution, a dot per shot</span><span>100</span></div><span>Execution</span><span>Time</span><span>In the cup</span><span>Rating</span></div>`
    + list.map(g => `<button type="button" class="an-prof" data-profile="${esc(g.name)}"><b>${esc(g.name)}<small>${count(g.rows.length, 'shot')}, last ${esc(day(g.rows[g.rows.length - 1].timestamp_iso_utc))}</small></b><svg></svg><span data-label="Execution">${g.score.n ? g.score.avg.toFixed(0) : '–'}</span><span data-label="Time">${spread(g.duration, 's')}</span><span data-label="In the cup">${spread(g.yield, 'g')}</span><span data-label="Rating">${g.rating.n ? `${g.rating.avg.toFixed(1)} ★` : '–'}</span></button>`).join('');
  $('profiles').querySelectorAll('button svg').forEach((e, i) => { e.outerHTML = dotsSvg(list[i].rows.map(r => r.tech_score), list[i].score.avg, low, Math.max(90, Math.floor(e.getBoundingClientRect().width))); });
}

// ---------------------------------------------------------------- the view on screen and the address
function render() {
  for (const v of VIEWS) $(`${v}View`).hidden = v !== state.view;
  $('viewSwitch').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === state.view)));
  for (const id of ['group', 'shotsGroup']) $(id).value = state.group;
  for (const id of ['shotsDays', 'profilesDays']) $(id).value = state.days;
  if (state.rows.length) history.replaceState(null, '', address());
  if (state.view === 'compare') renderCompare(); else if (state.view === 'shots') renderShots(); else renderProfiles();
}
const address = () => `#${new URLSearchParams({ view: state.view, ...(state.group ? { group: state.group } : {}), ...(state.picks.length ? { cmp: state.picks.join(',') } : {}), ...(state.days ? { days: state.days } : {}) })}`;
function show(view) {   // a new entry, so Back returns to the view before
  if (view !== state.view) { state.view = view; history.pushState(null, '', address()); }
  render(); scrollTo(0, 0);
}
function applyHash() {
  const q = new URLSearchParams(location.hash.slice(1)), old = { list: 'shots', stats: 'profiles', shot: 'compare' }, view = q.get('view') || '';   // the addresses before 1.6.24 still open
  const files = [...new Set((q.get('cmp') || q.get('shot') || '').split(',').filter(f => state.byFile.has(f)))].slice(0, MOST), names = new Set(files.map(f => profileOf(state.byFile.get(f))));
  state.view = VIEWS.includes(view) ? view : old[view] || 'compare';
  state.days = PERIODS.some(p => p[0] === q.get('days')) ? q.get('days') : '';
  state.group = q.get('group') || '';
  const group = state.group && known(inGroup()) ? inGroup() : [];
  if (!group.length || files.some(f => !group.includes(state.byFile.get(f)))) setGroup(names.size > 1 ? 'all' : `p:${names.size ? [...names][0] : state.rows.length ? profileOf(state.rows[0]) : ''}`);
  else if (!files.length) setGroup(state.group);
  if (files.length) state.picks = files;
  render();
}
addEventListener('popstate', applyHash);

$('main').addEventListener('click', e => {
  const b = e.target.closest('button, tr[data-row]');
  if (!b) return;
  const d = b.dataset;
  if (d.view) show(d.view);
  else if (d.pick || d.tick || d.row) toggle(d.pick || d.tick || d.row);
  else if (d.pin) togglePin(d.pin);
  else if (d.sort) { Object.assign(state, nextSort(state.sort, state.dir, d.sort)); renderShots(); }
  else if (d.profile != null) { setGroup(`p:${d.profile}`); show('compare'); }
  else if (d.curve) { state.curve = d.curve; drawCompare(); $('curve').querySelector(`[data-curve="${d.curve}"]`).focus({ preventScroll: true }); }
  else if (d.phase) { state.phase = d.phase; drawCompare(); $('phaseFigure').querySelector(`[data-phase="${d.phase}"]`).focus({ preventScroll: true }); }
  else if (d.figure) { state.figure = state.figure === d.figure ? '' : d.figure; drawCompare(); }
  else if (d.quick) {
    const group = inGroup(), scored = group.filter(r => finite(r.tech_score)).sort((x, y) => y.tech_score - x.tech_score);
    if (d.quick === 'best') { if (scored.length < 2) return toast('Two shots with an execution score are needed.'); state.picks = [scored[0].file, scored[scored.length - 1].file]; } else state.picks = group.slice(0, d.quick === 'last' ? MOST : 2).map(r => r.file);
    render();
  } else if (b.id === 'shelfBtn') { $('shelf').classList.toggle('open'); renderShelf(inGroup()); }
  else if (b.id === 'rowsMore') { state.allRows = !state.allRows; renderShelf(inGroup()); }
  else if (b.id === 'figuresMore') { state.allFigures = !state.allFigures; drawCompare(); }
  else if (b.id === 'unrated') { state.unrated = !state.unrated; renderShots(); }
  else if (b.id === 'go') show('compare');
});
$('find').addEventListener('input', renderShots);

// ---------------------------------------------------------------- start
async function loadRows() {
  state.rows = (await api('/api/insights')).shots.reverse();   // newest first
  state.byFile = new Map(state.rows.map(r => [r.file, r]));
  state.data.clear(); reading.clear();
  try { state.pins = new Set((await api('/api/shots/pins')).pins); } catch { state.pins = new Set(); }
  fillGroups();
  applyHash();
  // shots without a current score are worked out in the background, once (as on the Viewer)
  if (state.rows.some(r => r.score_key && !r.scored)) {
    let timer = 0;
    scoreShots(state.rows, { onScore: (file, score) => { const r = state.byFile.get(file); if (r) { r.tech_score = score; r.scored = true; } clearTimeout(timer); timer = window.setTimeout(render, 400); } });
  }
}
async function init() {
  try {
    await api('/api/status');
    state.serverAvailable = true;
    await loadRows();
  } catch { setStatus('The local server (server.py) is not reachable.', true); applyHash(); return; }
  try {
    setStatus('Reading profiles from GaggiMate…');
    await refreshProfileCache(true);
    setStatus('');   // connected and nothing to say: the line is for a sync or a problem
  } catch (err) {
    const msg = `${err.message} Showing the ${count(state.rows.length, 'shot')} saved here.`;
    if (err.kind === 'unreachable' && state.rows.length) setOffline(msg); else setStatus(msg, !state.rows.length);
  }
}
let resizeTimer = 0, lastWidth = 0;
new ResizeObserver(([entry]) => {   // the drawings are made for their width: again when it changes (rotating the device), not for a height change of our own making
  const width = Math.round(entry.contentRect.width);
  if (width === lastWidth) return;
  const first = !lastWidth;
  lastWidth = width;
  clearTimeout(resizeTimer);
  if (!first) resizeTimer = window.setTimeout(render, 200);
}).observe($('main'));
init();
