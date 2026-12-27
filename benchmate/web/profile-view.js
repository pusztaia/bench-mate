// @ts-check
// Profiles -> Your profiles: every profile of the machine, saved here or used before, with its curve, and the chosen one beside it with the real pressure of its shots
// (/api/profiles/library, /api/insights), and where to set the grinder for it (grind-start.js). Reads only; Select, Send, Delete and the editor are profile-page.js's own, which ask first. Also the two views' tabs.
import { createTabs } from './viewer/tabs.js';
import { scoreShots } from './tech-scores.js';
import { api } from './util.js';
import { askGrind, loadGrind, mountGrind } from './grind-start.js';

const { esc, n1, count, day, total, power, yieldOf, matchShots, inOrder, sums, shotsSay, miniSvg, planSvg, keysHtml, stepsHtml, factsHtml } = globalThis.GaggiMateProfileLibrary;
const $ = id => /** @type {any} */ (document.getElementById(id));
const main = $('main');
/** @type {any} */
const view = { lib: null, rows: [], read: false, all: [], id: history.state?.profile || '', error: '' };
const phone = matchMedia('(max-width:700px)');   // as generator.css: the chosen profile is a screen of its own
const chosen = () => view.all.find(p => p.uid === view.id);
const nice = l => esc(l).replaceAll(' · ', '\u00a0· ');   // no line starts with the dot

function rowHtml(p) {
  const q = sums(p), y = yieldOf(p.phases), twin = p.phases.length && view.all.some(o => o !== p && o.where === p.where && o.label === p.label);
  const facts = [p.dose > 0 && `${n1(p.dose)} g in`, y && `stops at ${n1(y)} g`, p.temperature > 0 && `${n1(p.temperature)} °C`].filter(Boolean).join(', ').replace(/^s/, 'S');
  return `<button type="button" class="pr-item" data-uid="${esc(p.uid)}" aria-pressed="${p.uid === view.id}">${miniSvg(p.utility ? [] : p.phases)}<span><b>${nice(p.label)}</b>`
    + `${twin && facts ? `<small>${facts}</small>` : ''}${p.selected ? '<small class="use">Selected on the GaggiMate</small>' : ''}`
    + `<small>${p.utility ? 'Cleaning, not a coffee' : q.n ? `${count(q.n, 'shot')}${q.stars ? `, ${q.stars.toFixed(1)} ★` : ''}, last ${day(p.shots.at(-1).timestamp_iso_utc)}` : 'No shots yet'}</small></span></button>`;
}
function renderList() {
  const of = where => inOrder(view.all.filter(p => p.where === where)), saved = of('saved'), brewed = saved.filter(p => p.shots.length), idle = saved.filter(p => !p.shots.length), gone = of('gone'), machine = of('machine');
  const fold = (id, title, list) => list.length ? `<details id="${id}"${$(id)?.open || list.some(p => p.uid === view.id) ? ' open' : ''}><summary>${title} (${list.length})</summary>${list.map(rowHtml).join('')}</details>` : '';
  $('machineList').innerHTML = machine.map(rowHtml).join('') || '<p class="pr-dim">None read yet. Refresh reads them from the machine.</p>';
  $('savedList').innerHTML = (brewed.map(rowHtml).join('') || (idle.length ? '' : '<p class="pr-dim">Nothing saved yet. Make a new profile, upload one, or keep a copy of one from the machine.</p>'))
    + fold('foldIdle', 'Not brewed yet', idle) + fold('foldGone', 'Used before, now gone', gone);
}
const button = (act, label, cls = '') => `<button type="button" class="btn${cls}" data-act="${act}">${label}</button>`;
function actions(p) {
  if (p.where === 'machine') return (p.selected || !p.id ? '' : button('select', 'Select on GaggiMate', ' primary')) + (p.utility || !p.id ? '' : button('edit', 'Edit') + button('copy', 'Save a copy here') + (p.selected ? '' : button('delete', 'Delete')));
  if (p.where === 'saved') return button('send', 'Send to GaggiMate', ' primary') + button('edit', 'Edit') + button('download', 'Download') + button('delete', 'Delete');
  return p.phases.length ? button('copy', 'Save a copy here', ' primary') : '';
}
const WHERE = { machine: 'On the GaggiMate', saved: 'Saved in BenchMate', gone: 'Used before, not on the GaggiMate any more' };
function renderOne() {
  const p = chosen(), box = $('one');
  if (!p) { box.innerHTML = `<p class="pr-dim">${view.lib ? 'No profile yet.' : view.error ? esc(view.error) : 'Reading the profiles…'}</p>`; return; }
  const q = sums(p), last = p.shots.filter(r => r.curve?.p?.length > 1).slice(-12), phases = p.phases, y = yieldOf(phases), silent = phases.length > 0 && phases.every(power) && !last.length;
  const held = box.contains(document.activeElement) ? document.activeElement.dataset.act || document.activeElement.id || 'box' : '';   // the keyboard's place, kept over a redraw
  const changed = p.where === 'saved' && p.modified_utc ? `, changed ${fmtModified(p.modified_utc)}` : '';
  box.innerHTML = `<button type="button" class="btn pr-back">All profiles</button><p class="pr-where${p.selected ? ' use' : ''}">${p.selected ? 'Selected on the GaggiMate' : WHERE[p.where]}${esc(changed)}</p><h2 class="pr-name">${nice(p.label)}</h2>`
    + (p.description ? `<p class="pr-say">${esc(p.description)}</p>` : '')
    + factsHtml([p.temperature > 0 && ['Water', n1(p.temperature), '°C'], p.dose > 0 && ['Coffee in', n1(p.dose), 'g'], y && ['Stops at', n1(y), 'g'], phases.length && ['Longest', n1(total(phases)), 's']])
    + (p.utility || p.where === 'gone' ? '' : '<section class="pr-grind" id="grind" aria-label="Where to set the grinder"></section>')
    + (silent ? '<p class="pr-dim">This profile sets the power of the pump, not a pressure or a flow, so it has no curve.</p>' : phases.length || last.length ? `<div class="pr-chart"></div>${keysHtml(phases, last.length)}` : '')
    + (phases.length ? '' : '<p class="pr-dim">BenchMate has only the shots of this profile, not its phases.</p>')
    + (q.n ? `<h3>What your shots say</h3><p class="pr-say">${esc(shotsSay(p))}</p>${factsHtml([['Rating', q.stars ? `${q.stars.toFixed(1)} ★` : '–'], ['Execution', q.tech == null ? '–' : String(Math.round(q.tech))], ['In the cup', q.cup == null ? '–' : n1(q.cup), q.cup == null ? '' : 'g'], p.versions > 1 && ['Versions kept', String(p.versions)]])}` : '')
    + (phases.length ? `<h3>${count(phases.length, 'phase')}</h3>${stepsHtml(phases, p.temperature)}` : '')
    + `<div class="actions pr-acts">${actions(p)}</div>`;
  if ($('grind') && view.read) mountGrind($('grind'), p, view.rows);   // not before the shots are read: it would say, and send, that there are none
  drawChart(last);
  if (held) (box.querySelector(`[data-act="${held}"], select#${held}`) || box).focus({ preventScroll: true });
}
function drawChart(last) {
  const host = $('one').querySelector('.pr-chart'), p = chosen();
  if (host?.clientWidth && p) host.innerHTML = planSvg(host.clientWidth, p.phases, last || p.shots.filter(r => r.curve?.p?.length > 1).slice(-12));
}
function render() {
  if (view.lib) view.all = matchShots(view.lib, view.rows);
  if (!chosen() && view.all.length) view.id = (view.all.find(p => p.selected) || inOrder(view.all.filter(p => p.where === 'machine'))[0] || inOrder(view.all)[0]).uid;
  renderList(); renderOne();
}
// Read again after anything changed (profile-page.js calls it); `id` chooses a profile, as after a save.
async function reload(id) {
  try { view.lib = await api('/api/profiles/library'); view.error = ''; } catch (e) { view.error = `Could not read the profiles: ${e.message}`; }
  if (id) view.id = id;
  render();
}
window.gmProfilesReload = reload;

// --- one profile chosen: beside the list, or on a phone in its place (with a history entry, so Back and the swipe return to the list where it was left) ---
let listScroll = 0;
history.scrollRestoration = 'manual';
const setReading = on => main.classList.toggle('reading', on);
function choose(uid) {
  view.id = uid;
  renderOne();
  $('mine').querySelectorAll('.pr-item').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.uid === uid)));
  if (!phone.matches) { history.replaceState({ profile: uid }, ''); if ($('one').getBoundingClientRect().top < 0) $('one').scrollIntoView(); return; }
  listScroll = scrollY;
  history.pushState({ profile: uid, pushed: true }, '');
  setReading(true); drawChart(); scrollTo(0, 0);
  $('one').querySelector('.pr-back').focus({ preventScroll: true });
}
function showList() {
  setReading(false);
  if (!phone.matches) return;
  scrollTo(0, listScroll);
  $('mine').querySelector('.pr-item[aria-pressed="true"]')?.focus({ preventScroll: true });
}
addEventListener('popstate', () => {
  const uid = history.state?.profile;
  if (uid && phone.matches && view.all.some(p => p.uid === uid)) { view.id = uid; setReading(true); render(); scrollTo(0, 0); } else showList();
});

// A copy of a profile that is on the machine or gone from it, into Saved in BenchMate (nothing is written to the machine).
async function keepCopy(p) {
  const { label, description, temperature, dose, phases } = p;
  const profile = { label, type: 'pro', description: description || '', temperature, ...(dose > 0 ? { dose } : {}), utility: false, phases };
  const file = await saveCopy(profile);
  if (file) await reload(`saved:${file}`);
}
const ACTS = {
  grind: p => askGrind(p, view.rows, renderOne, view.all),
  select: (p, b) => selectMachineProfile(p.id, p.label, b),
  edit: (p, b) => p.where === 'machine' ? openMachineProfileEditor(p.id, b) : openProfileEditor(p.file),
  copy: p => keepCopy(p),
  send: (p, b) => sendSavedProfile(p.file, b),
  download: p => downloadSavedProfile(p.file),
  delete: async (p, b) => { if (await (p.where === 'machine' ? deleteMachineProfile(p.id, p.label, b) : deleteSavedProfile(p.file)) && main.classList.contains('reading')) back(); },
};
const back = () => { if (history.state?.pushed) history.back(); else { history.replaceState(null, ''); showList(); } };
$('mine').addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.uid) choose(b.dataset.uid);
  else if (b.matches('.pr-back')) back();
  else if (b.dataset.act && chosen()) ACTS[b.dataset.act](chosen(), b);
});

// --- the two views ---
const tabs = createTabs({ list: $('prTabs'), panels: { mine: $('mine'), new: $('new') }, onSelect: id => {
  $('uploadProfiles').hidden = id !== 'mine';
  if (id === 'mine') drawChart(); else renderAll();   // drawn at the width it has once it shows
} });
const params = new URLSearchParams(location.search);
const fromAddress = () => { if (location.hash === '#new' || params.get('bean')) tabs.select('new'); };
fromAddress();
addEventListener('hashchange', fromAddress);
let width = 0;
new ResizeObserver(() => { if (main.clientWidth === width) return; width = main.clientWidth; if (tabs.current() === 'mine') drawChart(); else renderAll(); }).observe(main);

(async () => {
  await reload();
  if (view.id && history.state?.pushed && phone.matches) { setReading(true); drawChart(); }
  const grind = loadGrind().catch(() => {});   // no coffee list: the page goes without the grinder's section
  try { view.rows = (await api('/api/insights')).shots || []; view.read = true; } catch (e) { setStatus(`The shots could not be read: ${e.message}`); return; }
  await grind;
  render();
  const byFile = new Map(view.rows.map(r => [r.file, r]));
  await scoreShots(view.rows, { onScore: (file, score) => { const r = byFile.get(file); if (r) r.tech_score = score; }, onBatch: () => { if (document.activeElement?.tagName !== 'SELECT') renderOne(); } });   // an open list would close
})();
