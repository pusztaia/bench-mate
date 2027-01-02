// @ts-check
// Shots -> Viewer: connects the page to the store, the library, the charts, the table, the files and the sync. On a phone two views: the list
// (shot-viewer.html) and one shot (shot-viewer.html?shot=<file>, with ‹ List and ‹ › above it). From 761 px both stand side by side (1.6.17): a press in the list changes the shot beside it.
// The rating card, milk, PID, diagnosis, delete and batch live in their own modules (notes.js ...), mounted from here.
import { createStore } from './store.js';
import { createLibrary } from './library.js';
import { createChartView } from './chartview.js';
import { createTableView } from './tableview.js';
import { createSync } from './sync.js';
import { readShotFiles, loadStatus } from './files.js';
import { createNotes } from './notes.js';
import { createMilk } from './milk.js';
import { mountPid, wirePid, mountPidPanel, pidPopHtml } from './pid.js';
import { stopReason } from './icons.js';
import { deleteShots } from './remove.js';
import { wireShortcuts } from './shortcuts.js';
import { sheetFilters } from './coffee-picker.js';
import { createShotDiagnosis } from '../shot-diagnosis.js';
import { scoreStripHtml } from '../score-strip.js';
import { createTabs } from './tabs.js';
import { mountNavigator, headActionsHtml, wireHeadActions } from '../shots/navigator.js';
import { shotBarHtml, neighbours, shotName, shotFigures, figuresHtml, lowScore } from '../shots/shot-table.js';
import { esc, api, firmwareText } from '../util.js';
import { brewCost, beanForShot } from '../insights-engine.js';

const $ = id => document.getElementById(id);
const remembered = key => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* a private window: not kept */ } };

mountNavigator(document.getElementById('navBar'));   // the shared bar above the list (search, sort, filters, count, chips), before anything looks for its elements
$('headActions').innerHTML = headActionsHtml({ files: true });   // the Sync icon and the ⋯ menu (Open files, Open folder), before the sync looks for its button
wireHeadActions($('headActions'));
const store = createStore();
const sync = createSync({ button: $('syncBtn'), status: $('status'), box: $('archiveProgress'), label: $('archiveProgressLabel'), pct: $('archiveProgressPct'), bar: $('archiveProgressBar'), current: $('archiveProgressCurrent'), counts: $('archiveProgressCounts') },
  { available: () => store.state.serverOk, onDone: async () => { await store.loadRows(); scoreNew(); } });

let notes = null;   // made below (it needs the sync's status line); the list asks it for the favourites
sheetFilters($('libProfile'), $('libCoffee'), () => store.all());
const library = createLibrary({ search: $('libSearch'), profile: $('libProfile'), coffee: $('libCoffee'), sort: $('libSort'), unrated: $('libUnrated'), tests: $('libTests'), count: $('libCount'), list: $('stList'), selectBtn: $('selectBtn') }, store, {
  onOpen: key => openShot(key, { push: true }),
  favorites: () => notes?.favorites() ?? new Set(),
  onSelectionChange: keys => { $('batchCount').textContent = `${keys.length} selected`; $('batchRate').disabled = !keys.length; $('batchDelete').disabled = !keys.length; },
});
const charts = createChartView({
  card: $('chartCard'), legend: $('cvLegend'), main: $('cvMain'), temp: $('cvTemp'), readout: $('cvReadout'),
  play: $('cvPlay'), stop: $('cvStop'), full: $('cvFull'), zoomIn: $('cvZoomIn'), zoomOut: $('cvZoomOut'), zoomReset: $('cvZoomReset'), prev: $('cvPrev'), next: $('cvNext'), phaseChip: $('cvPhase'), compact: true,
});
const table = createTableView({ view: $('tbView'), aggregation: $('tbAgg'), table: $('tbTable'), hint: $('tbHint'), compact: $('tbCompact'), comfortable: $('tbComfort'), wrap: $('tbWrap') }, { remembered, remember });

// ---- the rating card, milk, PID, diagnosis and delete
const confirm = o => window.gmConfirm(o);
const report = (msg, isError = false) => { sync.setStatus(msg, isError); if (isError) window.gmToast(msg, $('status')); };
const milk = createMilk({ row: $('milkRow'), brand: $('milkBrand') }, {
  ask: async info => {
    const list = info.cartons || [];
    const label = c => `${c.name}, ${c.volume_ml} ml${c.expires_on ? `, ${c.expired ? 'expired' : 'best before'} ${c.expires_on}` : ''}`;
    const ok = await confirm({ title: 'Open a new carton?', body: `The open milk is used up and ${info.remaining_ml} ml of this drink is still missing. Open which sealed carton for it, or go without?`, confirm: 'Open this carton', cancel: 'No, not now',
      extra: list.length ? `<select id="newCartonPick" aria-label="Sealed carton to open">${list.map((c, i) => `<option value="${esc(c.id)}"${i ? '' : ' selected'}>${esc(label(c))}</option>`).join('')}</select>` : '' });
    return ok ? (document.getElementById('newCartonPick')?.value || true) : false;
  },
  report,
  onChange: () => drawHead(),
});
notes = createNotes({ card: $('notesCard'), saved: $('shotSaved'), stars: $('ntStars'), fav: $('ntFav'), test: $('ntTest'), edit: $('ntEdit'), body: $('ntBody'), hint: $('ntHint'), state: $('ntState'), dialog: $('dialog'), picker: $('coffeePick') }, { store, milk, confirm, report, download: downloadJson, remove: removeShot, onFavoritesChange: () => { if (store.all().length) library.render(); }, onNote: form => drawHead(form) });
notes.loadFavorites();
const diagnosis = createShotDiagnosis();
wirePid($('pidIcon'), $('pidPop'));

// ---- the shot's details, one at a time (Phases, Diagnosis, PID): tabs under the chart; the choice is remembered in this browser
const tabs = createTabs({ list: $('vwTabs'), storageKey: 'gm-viewer-tab', panels: { phases: $('tabPhases'), diagnosis: $('tabDiagnosis'), pid: $('tabPid') } });
$('dxHost').addEventListener('dx:rendered', e => {
  const { score, findings } = e.detail, row = store.state.shot?.row;
  if (row && score != null) { row.tech_score ??= score; $('shotFacts').querySelector('.score b').textContent = String(Math.round(row.tech_score)); }   // a file from the computer, or a shot scored after its head was drawn
  $('vwScore').innerHTML = scoreStripHtml(e.detail, { tags: true, details: true });   // the result under the chart
  $('resultCard').hidden = false;
  $('tabBtnDiagnosis').title = `${score == null ? 'Not scored' : `Execution ${score}`} · ${findings} ${findings === 1 ? 'finding' : 'findings'}`;
});

$('vwScore').addEventListener('click', e => {   // Details: the Diagnosis tab opens and comes into view
  if (!e.target.closest('[data-act="details"]')) return;
  tabs.select('diagnosis');
  $('detailCard').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
});

// ---- one shot
const sayCost = e => { const f = e.target.closest('.gm-fig.cost'); if (f && (e.type === 'click' || e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); window.gmToast(f.title); } };
$('shotFacts').addEventListener('click', sayCost);
$('shotFacts').addEventListener('keydown', sayCost);
const when = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '–' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); };
// the library and the currency the brew's cost is counted with, read again for each shot
let prices = { beans: [], currency: '' }, noteNow = null;
async function loadPrices() {
  const [beans, settings] = await Promise.all([api('/api/beans').catch(() => []), api('/api/settings').catch(() => ({}))]);
  prices = { beans, currency: settings.currency || '' };
  drawHead();
}
const money = v => v.toLocaleString('en-GB', { maximumFractionDigits: v >= 100 ? 0 : 2 });
const amounts = sums => Object.entries(sums).map(([c, v]) => `${money(v)} ${c}`.trim()).join(' + ');
// The Cost figure: the total only; the parts are in its title and on a press.
function costFigure(s, form) {
  const row = { id: Number(s.id), timestamp_iso_utc: s.timestamp_iso_utc, notes: form };
  const { sums, parts, missing } = brewCost(row, beanForShot(row, prices.beans), milk.cost(), prices.currency);
  const all = Object.entries(sums), [one] = all;
  return { label: missing.length ? `Cost, no ${missing.join(' or ')} price` : 'Cost', cls: 'cost',
    value: !all.length ? '–' : all.length === 1 ? money(one[1]) : amounts(sums), unit: all.length === 1 ? one[0] : '',
    title: [...parts.map(([name, part]) => `${name} ${amounts(part)}`), ...missing.map(name => `${name}: no price`)].join(' · ') };
}
// The heading (the coffee, else the profile), the line under it and the figures; `form` is the shot's note as notes.js reads it (empty for a test), so an edit shows at once
function drawHead(form = noteNow) {
  if (!store.state.shot || !form) return;
  noteNow = form;
  const { norm: { shot: s }, row } = store.state.shot;
  const { title, sub } = shotName({ profile_name: s.profile_name, coffee: form.beanType, test: row.test });
  $('shotTitle').textContent = title;
  $('shotMeta').innerHTML = [sub, `#${globalThis.gmShotNo?.(s.id) ?? s.id}`, when(s.timestamp_iso_utc)].filter(Boolean).map(t => `<span>${esc(t)}</span>`).join('');
  const figs = shotFigures({ score: row.tech_score, duration_s: s.duration_s, yield_g: form.doseOut !== '' ? form.doseOut : s.final_weight_g, dose_g: form.doseIn, grind: form.grindSetting });
  $('shotFacts').innerHTML = figuresHtml(row.test ? figs : [...figs, costFigure(s, form)]);
  const cost = $('shotFacts').querySelector('.cost');
  if (cost) { cost.tabIndex = 0; cost.setAttribute('role', 'button'); }
  $('shotStop').innerHTML = `<span>Stop reason</span><b>${stopReason(s.final_exit_reason_name) || '–'}</b>`;
  drawFirmware();
}
const drawFirmware = () => { $('shotFirmware').innerHTML = `<span>Firmware</span><b>${esc(firmwareText(store.state.shot.raw.firmware) || 'not known')}</b>`; };
// Shots without a technical score yet (a new one after a sync, for instance): worked out in the background, once, newest first
// (tech-scores.js keeps the score on this server). Only the shot's score cell is written as each arrives: rebuilding the
// whole list for every score made it stutter. One redraw at the end puts a list sorted by score in order.
function scoreNew() {
  let changed = false;
  import('../tech-scores.js').then(m => m.scoreShots(store.state.rows, {
    onScore: (file, score) => {
      const r = store.state.rows.find(x => x.file === file);
      if (!r) return;
      r.tech_score = score; r.scored = true; changed = true;
      const cell = $('stList').querySelector(`[data-key="${CSS.escape(r.key)}"] [data-score]`);
      if (cell && score !== null) { cell.textContent = String(Math.round(score)); cell.classList.toggle('low', lowScore(score)); }
    },
  })).then(() => { if (changed) library.render(); }).catch(() => {});
}
store.subscribe((what, state) => {
  if (what === 'rows') library.render();
  if (what === 'firmware') {   // it came after the shot was drawn: only its own lines, an open editor or PID popover stays as it is
    const { raw: { pid, firmware } } = state.shot;
    drawFirmware();
    $('pidPop').innerHTML = pidPopHtml(pid, firmware);
    mountPidPanel($('pidBody'), pid, { firmware });
  }
  if (what === 'shot') {
    library.render();
    if (!state.selected && !$('shotView').hidden) { if (side.matches) openFirst(); else backToList(); return; }   // the open shot was deleted
    if (!state.shot) { $('headCard').hidden = true; $('notesCard').hidden = true; $('detailCard').hidden = true; charts.show(null); table.show(null); if (state.error) sync.setStatus(state.error, true); return; }
    $('headCard').hidden = false;
    charts.show(state.shot.norm);
    table.show(state.shot.norm);
    $('detailCard').hidden = false;
    noteNow = null;
    notes.show(state.shot);
    loadPrices();
    milk.show(state.shot);
    const pidOpts = { local: !!state.shot.row.local, firmware: state.shot.raw.firmware };
    mountPid($('pidIcon'), $('pidPop'), state.shot.raw.pid, pidOpts);
    mountPidPanel($('pidBody'), state.shot.raw.pid, pidOpts);
    $('resultCard').hidden = true;   // until the diagnosis of this shot is ready (dx:rendered)
    diagnosis.show(state.shot.raw);
  }
});

// ---- the two views: the list, or one shot. Opening a shot from the list adds a history entry (Back, the iPhone's swipe, ‹ List return to the list);
// ‹ › replace it. The entry remembers whether this page pushed it, so ‹ List after a link to a shot (no list behind it) stays on this page.
history.scrollRestoration = 'manual';   // the list's place is put back here (listScroll), not by the browser
let listScroll = 0;
const side = matchMedia('(min-width:761px)');   // list and shot side by side (as the page's styles)
function showView(which) {   // 'list' | 'shot'
  const list = which === 'list';
  if (!list && !$('listView').hidden) listScroll = window.scrollY;
  $('listView').hidden = !list && !side.matches; $('shotView').hidden = side.matches ? !store.state.selected : list;
  if (list) { library.render(); requestAnimationFrame(() => window.scrollTo(0, listScroll)); }
  else { renderBar(); window.scrollTo(0, 0); charts.redraw?.(); }
}
function renderBar() {
  const key = store.state.selected;
  if (!key) return;
  const { prev, next } = neighbours(library.visibleKeys(), key);
  $('stBar').innerHTML = shotBarHtml({ title: '', prev, next });
}
function openShot(key, { push = false } = {}) {
  push = push && !$('listView').hidden && !side.matches;   // side by side the address only follows the shot; a new entry only from the list: a file opened from a shot replaces it, so ‹ List still goes to the list
  store.select(key);
  const row = store.rowOf(key), u = new URL(location.href);
  if (row && !row.local) u.searchParams.set('shot', row.file); else u.searchParams.delete('shot');
  const state = { view: 'shot', key, pushed: push || history.state?.pushed === true };
  if (push) history.pushState(state, '', u); else history.replaceState(state, '', u);
  showView('shot');
  if (side.matches) $('stList').querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
}
// side by side with no shot chosen: the first listed one, without changing the address
function openFirst() {
  const key = library.visibleKeys()[0];
  if (key) store.select(key);
  showView(key ? 'shot' : 'list');
}
function backToList() {
  if (side.matches) return;   // the list is beside the shot
  if (history.state?.view === 'shot' && history.state.pushed) { history.back(); return; }   // the list entry is right behind: popstate shows it
  const u = new URL(location.href);
  u.searchParams.delete('shot');
  history.replaceState({ view: 'list' }, '', u);
  showView('list');
}
$('stBar').addEventListener('click', e => {
  if (e.target.closest('.st-back')) { backToList(); return; }
  const step = e.target.closest('.st-prev, .st-next');
  if (step?.dataset.key) openShot(step.dataset.key);   // replace, not push: Back still returns to the list
});
// the shot an address names: ?shot=<file>, or ?shot=<id> (the Telegram bot's, the Dashboard's and Analysis' links)
const linked = () => { const want = new URLSearchParams(location.search).get('shot'); return want ? store.all().find(r => r.file === want) ?? store.state.rows.find(r => String(r.id) === want) : null; };
window.addEventListener('popstate', () => {
  const row = (history.state?.view === 'shot' && store.rowOf(history.state.key)) || linked();
  if (row) { if (store.state.selected !== row.key) store.select(row.key); showView('shot'); } else if (side.matches) openFirst(); else showView('list');
});
side.addEventListener('change', () => { if (side.matches && !store.state.selected) openFirst(); else showView(side.matches || linked() ? 'shot' : 'list'); });   // the phone was turned, the window resized

// ---- delete, and the batch bar
function removeShot() { const entry = store.state.shot; if (entry) deleteShots([entry.row], { confirm, report, store }); }
$('batchAll').addEventListener('click', () => library.tickAll());
$('batchRate').addEventListener('click', () => notes.rateMany(library.chosen().map(k => store.rowOf(k)).filter(Boolean)));
$('batchDelete').addEventListener('click', async () => {
  const done = await deleteShots(library.chosen().map(k => store.rowOf(k)).filter(Boolean), { confirm, report, store });
  if (done) library.clearTicks();
});
$('selectBtn').addEventListener('click', () => { $('batchBar').hidden = !library.selecting(); });

// ---- downloads
function downloadJson() {
  const entry = store.state.shot;
  if (!entry) return;
  const blob = new Blob([JSON.stringify(entry.raw, null, 2)], { type: 'application/json' });
  const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `shot-${String(entry.norm.shot.id).padStart(6, '0')}.json` });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// ---- files from the computer: drop, picker, folder
async function loadFiles(files) {
  const list = [...files].filter(f => /\.json$/i.test(f.name) || f.type === 'application/json');
  if (!list.length) { sync.setStatus('No .json files in that selection.', true); return; }
  const { shots, skipped } = await readShotFiles(list, { known: new Set([...store.state.local.values()].map(l => l.key)) });
  store.addLocal(shots);
  sync.setStatus(loadStatus({ loaded: shots.length, skipped: skipped.length, total: store.all().length }), shots.length === 0 && skipped.length > 0);
  library.render();   // the list view shows the new rows; one file alone opens
  if (shots.length === 1) openShot(`local:${shots[0].key}`, { push: true });
}
$('openFiles').addEventListener('click', () => $('filePick').click());
$('openFolder').addEventListener('click', () => $('folderPick').click());
for (const input of [$('filePick'), $('folderPick')]) input.addEventListener('change', () => { loadFiles(input.files); input.value = ''; });
const zone = document.body;
zone.addEventListener('dragover', e => { if (e.dataTransfer?.types?.includes('Files')) { e.preventDefault(); zone.classList.add('vw-drop'); } });
zone.addEventListener('dragleave', e => { if (e.target === zone || !e.relatedTarget) zone.classList.remove('vw-drop'); });
zone.addEventListener('drop', e => { if (e.dataTransfer?.files?.length) { e.preventDefault(); zone.classList.remove('vw-drop'); loadFiles(e.dataTransfer.files); } });

// ← → / k j and Esc work in the shot view only; in the list the keys keep scrolling the page
wireShortcuts({ keys: () => library.visibleKeys(), current: () => store.state.selected, open: k => openShot(k), back: backToList, active: () => !$('shotView').hidden, help: $('help'), helpBtn: $('helpBtn') });

// ---- start
(async function start() {
  await store.loadRows();
  scoreNew();
  if (store.state.serverOk) sync.setStatus('');   // nothing to say at rest (the list shows how many shots there are); the line is for a sync, a file load or a problem
  else sync.setStatus('The local server is not running (server.py): you can still open shot files from your computer.', true);
  library.render();
  const row = linked();
  if (row) openShot(row.key);   // a link to a shot: the shot view directly; ‹ List then shows the whole list
  else { history.replaceState({ view: 'list' }, '', location.href); if (side.matches) openFirst(); else showView('list'); }
})();
