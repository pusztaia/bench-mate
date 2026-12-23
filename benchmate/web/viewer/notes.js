// @ts-check
// The Rating & notes card of a shot, its editor dialog and the batch editor. Notes are saved here (POST /api/shots/notes); they go to the
// GaggiMate only when the person confirms "Write to GaggiMate" / "Save & write to GaggiMate".
import { api, post, icon } from '../util.js';
import { pickCoffee, pickOption } from './coffee-picker.js';
import { esc } from '../util.js';

/** The espresso machine pictogram of a note that is on the GaggiMate. */
export const MACHINE_ICON = '<svg class="gm-icon gm-icon-l machine-ico" role="img" aria-label="on the GaggiMate"><title>Written to the GaggiMate</title><use href="icons/ui.svg#machine"/></svg>';
export const TOOLS_ICON = '<img class="tools-ico" src="icons/icon.svg" width="22" height="22" alt="">';
const ICONS = {
  download: icon('download', 'btn-ico'),
  trash: icon('trash', 'btn-ico'),
  close: icon('close', 'btn-ico'),
  check: icon('save', 'btn-ico'),
};
export const BALANCE = ['balanced', 'sour', 'bitter', 'sweet', 'thin', 'dry'];
const CARD_FACTS = ['Yield', 'Ground coffee', 'Ratio', 'Grind', 'Grinder RPM', 'Basket', 'Puck screen'];
const FIELDS = ['rating', 'balanceTaste', 'doseIn', 'doseOut', 'grindSetting', 'grindRpm', 'basket', 'puckScreen', 'beanType', 'notes', 'bean_id'];

/** The note's fields as the form keeps them (text for everything but the rating). */
export function noteForm(notes) {
  const n = notes && typeof notes === 'object' ? notes : {};
  return { rating: Number(n.rating) || 0, balanceTaste: n.balanceTaste || '', doseIn: n.doseIn ?? '', doseOut: n.doseOut ?? '', grindSetting: n.grindSetting ?? '', grindRpm: n.grindRpm ?? '', basket: n.basket ?? '', puckScreen: n.puckScreen ?? '', beanType: n.beanType ?? '', notes: n.notes ?? '', bean_id: n.bean_id ?? '' };
}

const same = (a, b) => a != null && a !== '' && String(a) === String(b);
/** The earlier shots of the same profile, newest first. rows: the library's rows; shot: { profile_id, profile_name, timestamp_iso_utc }; file: the open shot's file. */
export function earlierSameProfile(rows, shot, file) {
  const ts = String(shot?.timestamp_iso_utc || '');
  return (Array.isArray(rows) ? rows : [])
    .filter(r => r && !r.local && !r.deleted && r.file !== file && r.timestamp_iso_utc && ts && String(r.timestamp_iso_utc) < ts
      && (same(r.profile_id, shot.profile_id) || (!r.profile_id && same(r.profile_name, shot.profile_name))))
    .sort((a, b) => String(b.timestamp_iso_utc).localeCompare(String(a.timestamp_iso_utc)));
}
const HAS_SETUP = n => ['bean_id', 'beanType', 'doseIn', 'grindSetting', 'grindRpm'].some(k => String(n?.[k] ?? '') !== '');
/** The editor's starting values: what the shot's note already holds stays; an empty yield takes the measured weight, and an empty coffee, ground coffee, grind and
 *  grinder RPM take those of prev (the note of the last shot with the same profile); the coffee only when it is still in the library (libraryIds, when given).
 *  -> { form, fields } with the labels of what was filled in. */
export function suggestForm(form, finalWeight, prev, libraryIds = null) {
  const out = { ...form }, fields = [];
  if (String(out.doseOut ?? '') === '' && Number.isFinite(finalWeight) && finalWeight > 0) { out.doseOut = String(Math.round(finalWeight * 10) / 10); fields.push('yield'); }
  if (prev && HAS_SETUP(prev)) {
    if (String(out.bean_id ?? '') === '' && String(out.beanType ?? '') === '' && prev.bean_id && (!libraryIds || libraryIds.has(prev.bean_id))) { out.bean_id = prev.bean_id ?? ''; out.beanType = prev.beanType ?? ''; fields.push('coffee'); }
    for (const [key, label] of [['doseIn', 'ground coffee'], ['grindSetting', 'grind'], ['grindRpm', 'grinder RPM']]) {
      if (String(out[key] ?? '') === '' && String(prev[key] ?? '') !== '') { out[key] = prev[key]; fields.push(label); }
    }
  }
  return { form: out, fields };
}

/** The lines of the card: [[label, value]] for what the note holds (an empty list when it holds nothing). */
export function noteFacts(notes, finalWeight) {
  const n = noteForm(notes), rows = [];
  const yieldG = n.doseOut !== '' ? `${n.doseOut} g` : (Number.isFinite(finalWeight) ? `${finalWeight.toFixed(1)} g (measured)` : '');
  if (yieldG) rows.push(['Yield', yieldG]);
  if (n.beanType) rows.push(['Coffee', n.beanType]);
  if (n.doseIn !== '') rows.push(['Ground coffee', `${n.doseIn} g`]);
  const ratio = Number(n.doseIn) > 0 && Number(n.doseOut) > 0 ? (Number(n.doseOut) / Number(n.doseIn)).toFixed(2) : '';
  if (ratio) rows.push(['Ratio', `1 : ${ratio}`]);
  if (n.balanceTaste) rows.push(['Balance', n.balanceTaste]);
  if (n.grindSetting !== '') rows.push(['Grind', String(n.grindSetting)]);
  if (n.grindRpm !== '') rows.push(['Grinder RPM', String(n.grindRpm)]);
  if (n.basket) rows.push(['Basket', n.basket]);
  if (n.puckScreen) rows.push(['Puck screen', n.puckScreen]);
  if (n.notes) rows.push(['Tasting notes', n.notes]);
  return rows;
}

/** Has this shot's saved note not been written to the machine yet? */
export function needsMachineWrite(local) {
  if (!local?.saved_at) return false;
  return !local.machine_written_at || Date.parse(local.saved_at) > Date.parse(local.machine_written_at);
}

/** els: { card, stars, fav, test (the Test mark), edit, body, state, dialog }; deps: { store, milk, confirm(opts), report(msg, isError), download(), remove(), onFavoritesChange() (the list's ♥ redraws) }. */
export function createNotes(els, { store, milk, confirm, report, download, remove, onFavoritesChange }) {
  let entry = null;

  // the Favourite mark: a BenchMate-only list of shot files (GET/POST /api/shots/favorites); never part of the note, never written to the machine
  let favorites = new Set();
  const renderFavorite = () => {
    if (!els.fav) return;
    const file = entry && !entry.row.local ? entry.row.file : '';
    els.fav.hidden = !file;
    const on = !!file && favorites.has(file);
    els.fav.setAttribute('aria-pressed', String(on));
    els.fav.setAttribute('aria-label', on ? 'Remove from favourites' : 'Favourite');
  };
  const loadFavorites = async () => { try { favorites = new Set((await api('/api/shots/favorites')).favorites); } catch { favorites = new Set(); } renderFavorite(); onFavoritesChange?.(); };
  els.fav?.addEventListener('click', async () => {
    if (!entry || entry.row.local) return;
    const file = entry.row.file, want = !favorites.has(file);
    els.fav.disabled = true;
    try { favorites = new Set((await post('/api/shots/favorites', { file, favorite: want })).favorites); }
    catch (err) { report(`Not changed: ${err.message}`, true); }
    els.fav.disabled = false;
    renderFavorite();
    onFavoritesChange?.();
  });

  // the Test mark (1.5.71): the row's `test` (GET /api/shots), set with POST /api/shots/tests; a test shot is left out of Insights and needs no coffee or rating
  const renderTest = () => {
    if (!els.test) return;
    const file = entry && !entry.row.local ? entry.row.file : '';
    els.test.hidden = !file;
    const on = !!file && !!entry.row.test;
    els.test.setAttribute('aria-pressed', String(on));
    els.test.setAttribute('aria-label', on ? 'Not a test shot' : 'Mark as a test');
  };
  els.test?.addEventListener('click', async () => {
    if (!entry || entry.row.local) return;
    const row = entry.row, want = !row.test;
    els.test.disabled = true;
    try { row.test = (await post('/api/shots/tests', { file: row.file, test: want })).tests.includes(row.file); }
    catch (err) { report(`Not changed: ${err.message}`, true); }
    els.test.disabled = false;
    render();
    onFavoritesChange?.();   // the list redraws its marks and counts
  });

  const starButtons = rating => [1, 2, 3, 4, 5].map(n => `<button type="button" class="star" data-star="${n}" aria-label="${n} star${n > 1 ? 's' : ''}" aria-pressed="${n <= rating}">★</button>`).join('');

  function render() {
    els.card.hidden = !entry;
    if (!entry) return;
    const local = entry.row.local, notes = entry.raw.notes, form = noteForm(notes);
    const filled = form.rating > 0;
    const onMachine = !local && entry.raw.local_notes?.machine_written_at && !needsMachineWrite(entry.raw.local_notes) && !(entry.raw.local_notes?.changed_on_machine ?? []).length;
    els.stars.innerHTML = `<button type="button" class="nt-star" data-rated="${filled}" aria-label="${filled ? `Rated ${form.rating} of 5` : 'Not rated'}"${local ? ' disabled' : ' title="Rate it in the editor"'}>${icon('rate', 'nt-star-ico')}${filled ? `<b>${form.rating}</b>` : ''}</button>`;
    els.edit.hidden = !!local;
    els.edit.title = noteFacts(notes, NaN).length ? 'Edit the details, download as JSON, delete' : 'Add details: rating, coffee, dose, taste';
    // the card shows the numbers only (Balance and the tasting notes stay in the editor); the coffee goes under the shot's name
    // a test shot shows none of its note's details (coffee, dose, grind, basket …): only the shot's own date, time and yield; the note is not changed
    const facts = noteFacts(entry.row.test ? {} : notes, entry.norm.shot.final_weight_g).filter(([k]) => CARD_FACTS.includes(k));   // a test shot: as with no note (the measured yield)
    const coffee = entry.row.test ? '' : form.beanType || '';
    if (els.coffee) { els.coffee.textContent = coffee; els.coffee.hidden = !coffee; }
    const hasNote = FIELDS.some(k => String(notes?.[k] ?? '') !== '' && notes?.[k] !== 0);
    // Saved: the BenchMate icon when the note is kept here only, the GaggiMate and the BenchMate icon when the machine has it too
    const saved = !local && entry.raw.local_notes?.saved_at
      ? `<span>Saved</span><b class="nt-saved-ico" role="img" aria-label="${onMachine ? 'Saved on the GaggiMate and in BenchMate' : 'Saved in BenchMate only'}" title="${onMachine ? 'Saved on the GaggiMate and in BenchMate' : 'Saved in BenchMate only (not written to the GaggiMate yet)'}">${onMachine ? MACHINE_ICON : ''}${TOOLS_ICON}</b>` : '';
    if (els.saved) { els.saved.innerHTML = saved; els.saved.hidden = !saved; }
    els.body.innerHTML = facts.map(([k, v]) => `<div class="nt-fact"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('')
      + (entry.row.test ? '<p class="nt-hint">A test shot: left out of Insights; no coffee or rating needed.</p>'
        : hasNote ? '' : '<p class="nt-hint">Add details to rate it and note the coffee, dose and taste.</p>');
    renderState();
    renderFavorite();
    renderTest();
  }

  function renderState() {
    const lines = [], changed = entry.raw.local_notes?.changed_on_machine ?? [];
    if (!entry.row.local && changed.length) {
      lines.push(`<div class="nt-warn"><p>The GaggiMate's note changed since you saved this one (${esc(changed.join(', '))}). The machine's values are shown.</p>`
        + '<button type="button" class="btn" data-act="use-machine">Use GaggiMate\'s</button> <button type="button" class="btn" data-act="keep-mine">Keep mine</button></div>');
    }
    els.state.hidden = !lines.length;
    els.state.innerHTML = lines.join('');
  }

  // ---- saving
  async function save(form, { write = false, shots = null } = {}) {
    const s = entry.norm.shot;
    const body = { shot_id: String(s.id), shot_ts: s.timestamp_iso_utc || '', notes: form, write_machine: write };
    const answer = await post('/api/shots/notes', body);
    if (answer.machine_error) report(`Saved here, but the GaggiMate could not be written: ${answer.machine_error}`, true);
    else report(write ? 'Saved here and written to the GaggiMate.' : 'Saved.');
    await refresh(entry.key, form.rating);
    return answer;
  }
  async function refresh(key, rating) {
    store.patchRow(key, { rating: Number(rating) || 0 });
    await store.select(key);
  }

  els.stars.addEventListener('click', e => { if (entry && !entry.row.local && e.target.closest('.nt-star')) els.edit.click(); });   // the card shows the rating; it is given in the editor
  els.state.addEventListener('click', async e => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (!act || !entry) return;
    const s = entry.norm.shot;
    try {
      if (act === 'use-machine') await save(noteForm(entry.raw.notes));                           // what is shown is the machine's: keep it here too
      else if (act === 'keep-mine') { const mine = await api(`/api/notes/${encodeURIComponent(s.id)}`); await save(noteForm(mine)); }
    } catch (err) { report(`Could not save: ${err.message}`, true); }
  });

  // ---- the editor dialog (one shot) and the batch editor (several shots with the same form)
  let beansCache = null;
  async function beans() {
    if (!beansCache) { try { beansCache = await api('/api/beans'); } catch { beansCache = []; } }
    return beansCache;
  }
  const stockText = bean => {
    const inv = globalThis.GaggiMateInventory;
    if (!inv || !(bean.bags || []).length) return '';
    return ` · ${Math.round(inv.stockLeft(bean))} g left`;
  };
  // the baskets and puck screens of Inventory -> Gear (names), and the ones in use now: read when the editor opens, so a change on the Gear page shows
  async function gear() {
    try {
      const data = await api('/api/equipment'), items = Array.isArray(data?.items) ? data.items : [];
      const names = kind => items.filter(i => i && i.kind === kind && i.name).map(i => String(i.name));
      const active = kind => String(items.find(i => i && i.kind === kind && i.id === data?.active?.[kind])?.name ?? '');
      return { basket: names('basket'), screen: names('screen'), active: { basket: active('basket'), puckScreen: active('screen') } };
    } catch { return { basket: [], screen: [], active: { basket: '', puckScreen: '' } }; }
  }
  /** The options of a gear choice: none, the owned items, and (when it is not among them) the name the shot already holds. */
  const gearOptions = (names, current) => [['', '–', !current], ...names.map(n => [n, n, n === current]),
    ...(current && !names.includes(current) ? [[current, `${current} (not in Gear)`, true]] : [])].map(([v, l, sel]) => `<option value="${esc(v)}"${sel ? ' selected' : ''}>${esc(l)}</option>`).join('');
  function formHtml({ title, form, milkField, library, tools, prefill = null, gearList = { basket: [], screen: [] } }) {
    const pre = label => (prefill?.fields.includes(label) ? ' data-prefilled' : '');
    const opt = (v, label, sel) => `<option value="${esc(v)}"${sel ? ' selected' : ''}>${esc(label)}</option>`;
    // a choice is a button that opens the sheet; the hidden select behind it keeps the value
    const choice = (id, label, key, options) => `<div class="cp-field"><span id="${id}Label">${label}</span><button type="button" class="cp-open" id="${id}Btn" data-for="${id}" aria-haspopup="dialog" aria-describedby="${id}Label"${pre(key)}></button><select id="${id}" hidden>${options}</select></div>`;
    return `<form method="dialog" class="vw-form" id="ntForm"><div class="vw-head"><h3>${esc(title)}</h3><button type="button" class="gm-close" data-close aria-label="Close" title="Close">✕</button></div>
      <div class="nt-row"><span id="rateLabel">Rating</span><span class="nt-stars" id="dlgStars" role="group" aria-labelledby="rateLabel">${starButtons(form.rating)}</span></div>
      ${choice('fBean', 'Coffee (from the library)', 'coffee', opt('', 'Not from the library', !form.bean_id) + library.map(b => opt(b.id, `${b.name || b.id}${stockText(b)}`, b.id === form.bean_id)).join(''))}
      <div class="nt-pair"><label>Ground coffee (g)<input id="fDoseIn"${pre('ground coffee')} inputmode="decimal" placeholder="e.g. 18" value="${esc(form.doseIn)}"></label>
      <label>Yield (g)<input id="fDoseOut"${pre('yield')} inputmode="decimal" placeholder="shot weight" value="${esc(form.doseOut)}"></label></div>
      <div class="nt-pair"><label>Grind<input id="fGrind"${pre('grind')} placeholder="e.g. 8" value="${esc(form.grindSetting)}"></label>
      <label>Grinder RPM<input id="fRpm"${pre('grinder RPM')} inputmode="numeric" placeholder="e.g. 1400" value="${esc(form.grindRpm)}"></label></div>
      <div class="nt-pair">${choice('fBasket', 'Basket', 'basket', gearOptions(gearList.basket, form.basket))}
      ${choice('fScreen', 'Puck screen', 'puck screen', gearOptions(gearList.screen, form.puckScreen))}</div>
      ${choice('fBalance', 'Balance', 'balance', opt('', '–', !form.balanceTaste) + BALANCE.map(v => opt(v, v, v === form.balanceTaste)).join(''))}
      <label>Tasting notes<textarea id="fNotes" rows="3" placeholder="e.g. sweet but muted fruit, chocolate, dry finish">${esc(form.notes)}</textarea></label>
      ${milkField ? `<label>Milk (ml)<input id="fMilk" inputmode="decimal" placeholder="whole shot" value="${esc(milkField.value)}"${milkField.disabled ? ' disabled title="Tap a drink on the shot first"' : ''}></label>` : ''}
      ${prefill?.fields.length ? `<p class="nt-hint nt-pre-note">Filled in for you (outlined): ${esc(prefill.fields.join(', '))}, from ${esc(prefill.from)}. Nothing is saved until you press Save.</p>` : ''}
      <p class="nt-hint">Only the fields you fill in change; everything else on each shot stays. The ground coffee is taken from the chosen coffee once per shot.</p>
      <div class="vw-dlg-actions">${tools ? `<span class="vw-dlg-tools"><button type="button" class="btn iconBtn" data-act="json" aria-label="Download JSON" title="Download this shot as JSON, with its rating">${ICONS.download}</button><button type="button" class="btn iconBtn danger" data-act="del" aria-label="Delete shot" title="Delete this shot from this server (and, if you ask, from the GaggiMate)">${ICONS.trash}</button></span>` : ''}
        <span class="vw-dlg-main"><button type="button" class="btn withIco" data-save="write" title="Saves here, then writes the note to the GaggiMate (asked first)">${MACHINE_ICON}Save &amp; write</button><button type="button" class="btn primary withIco" data-save="local">${ICONS.check}Save</button></span></div></form>`;
  }
  function readForm(dlg, library) {
    const v = id => dlg.querySelector(id)?.value.trim() ?? '';
    const bean = library.find(b => b.id === v('#fBean'));
    return { rating: Number(dlg.dataset.rating) || 0, balanceTaste: v('#fBalance'), doseIn: v('#fDoseIn').replace(',', '.'), doseOut: v('#fDoseOut').replace(',', '.'), grindSetting: v('#fGrind'), grindRpm: v('#fRpm'), basket: v('#fBasket'), puckScreen: v('#fScreen'), beanType: bean ? (bean.name || '') : '', notes: dlg.querySelector('#fNotes').value.trim(), bean_id: bean ? bean.id : '' };
  }
  async function openDialog({ title, form, milkField, onSave, tools = false, prefill = null, gearList = null }) {
    const [library, gears] = await Promise.all([beans(), gearList || gear()]), dlg = els.dialog;
    dlg.innerHTML = formHtml({ title, form, milkField, library, tools, prefill, gearList: gears });
    dlg.dataset.rating = String(form.rating);
    const paint = () => dlg.querySelectorAll('#dlgStars .star').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.star) <= Number(dlg.dataset.rating))));
    const show = select => { dlg.querySelector(`#${select.id}Btn`).textContent = select.selectedOptions[0].textContent; };
    dlg.querySelectorAll('.cp-field select').forEach(show);
    dlg.onclick = async e => {
      const open = e.target.closest('.cp-open');
      if (open) {
        const select = dlg.querySelector(`#${open.dataset.for}`), picked = v => { select.value = v; show(select); };
        if (select.id === 'fBean') pickCoffee(els.picker, library, select.value, picked);
        else pickOption(els.picker, dlg.querySelector(`#${select.id}Label`).textContent, [...select.options].map(o => ({ value: o.value, label: o.textContent })), select.value, picked);
        return;
      }
      const star = e.target.closest('#dlgStars [data-star]');
      if (star) { const n = Number(star.dataset.star); dlg.dataset.rating = String(Number(dlg.dataset.rating) === n ? 0 : n); paint(); return; }
      if (e.target.closest('[data-close]')) { dlg.close(); return; }
      const act = e.target.closest('[data-act]')?.dataset.act;
      if (act === 'json') { download?.(); return; }
      if (act === 'del') { dlg.close(); remove?.(); return; }
      const saver = e.target.closest('[data-save]');
      if (!saver) return;
      const write = saver.dataset.save === 'write';
      try {
        if (write && !await confirm({ title: 'Write to the GaggiMate?', body: 'The note is saved here and then written to the machine, replacing its note for the shot(s).', confirm: 'Save & write to GaggiMate', cancel: 'Cancel' })) return;
        await onSave(readForm(dlg, library), write, dlg.querySelector('#fMilk')?.value.trim());
        dlg.close();
      } catch (err) { report(`Could not save: ${err.message}`, true); }
    };
    dlg.showModal();
  }

  /** The note of the last earlier shot with the same profile that has a coffee, dose or grind (at most the five latest are read); null when there is none. */
  async function previousSetup(shot, file) {
    for (const row of earlierSameProfile(store.all(), shot, file).slice(0, 5)) {
      try {
        const raw = await api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`);
        if (HAS_SETUP(raw?.notes)) return { note: noteForm(raw.notes), id: row.id ?? raw?.shot?.id };
      } catch { /* try the next one */ }
    }
    return null;
  }

  els.edit.addEventListener('click', async () => {
    if (!entry || entry.row.local) return;
    const mine = entry, s = entry.norm.shot, current = milk.current();
    const prev = await previousSetup(s, entry.row.file);
    if (entry !== mine) return;   // another shot was picked while the last one was read
    const library = await beans();
    if (entry !== mine) return;
    const { form, fields } = suggestForm(noteForm(entry.raw.notes), s.final_weight_g, prev?.note, new Set(library.map(b => b.id)));
    const gearList = await gear();   // read once: the editor takes it too
    if (entry !== mine) return;
    // a shot with no note at all is being rated now: the basket and the puck screen in use now are offered (a shot that already has a note keeps what it has: nobody knows what it was pulled with)
    const fresh = !FIELDS.some(k => String(entry.raw.notes?.[k] ?? '') !== '' && entry.raw.notes?.[k] !== 0);
    const gearFilled = fresh ? [['basket', 'basket'], ['puckScreen', 'puck screen']].filter(([key]) => !form[key] && gearList.active[key]).map(([key, label]) => { form[key] = gearList.active[key]; return label; }) : [];
    const sources = [fields.includes('yield') ? 'the measured weight' : '', prev && fields.some(f => f !== 'yield') ? `shot #${(globalThis.gmShotNo?.(prev.id) ?? prev.id)} with the same profile` : '', gearFilled.length ? 'the gear in use' : ''].filter(Boolean);
    const allFields = [...fields, ...gearFilled];
    openDialog({
      title: `Edit shot #${(globalThis.gmShotNo?.(s.id) ?? s.id)} · ${s.profile_name}`, form,
      prefill: allFields.length ? { fields: allFields, from: sources.join(' and ') } : null,
      gearList,
      tools: true,
      milkField: { value: current?.drink && current.ml ? String(current.ml) : '', disabled: !current?.drink },
      onSave: async (form, write, milkMl) => {
        await save(form, { write });
        if (current?.drink && milkMl && Number(milkMl) !== Number(current.ml)) await milk.setAmount(milkMl);
      },
    });
  });

  /** The batch editor: several server shots (library rows) get the same filled-in fields. */
  async function rateMany(rows) {
    const shots = rows.filter(r => !r.local).map(r => ({ shot_id: String(r.id), shot_ts: r.timestamp_iso_utc || '' }));
    if (!shots.length) return false;
    let done = false;
    await openDialog({
      title: `Rate ${shots.length} shot${shots.length === 1 ? '' : 's'}`, form: noteForm({}), milkField: null,
      onSave: async (form, write) => {
        const answer = await post('/api/shots/notes/batch', { shots, notes: form, write_machine: write });
        const bad = (answer.results || []).filter(r => !r.ok || r.machine_error).length;
        report(bad ? `${shots.length - bad} of ${shots.length} shots saved; ${bad} had a problem.` : `${shots.length} shot${shots.length === 1 ? '' : 's'} rated${write ? ' and written to the GaggiMate' : ''}.`, !!bad);
        done = true;
        await store.loadRows();
        if (entry) await store.select(entry.key);
      },
    });
    return done;
  }

  return { show(next) { entry = next; render(); }, render, rateMany, loadFavorites, favorites: () => favorites, openEditor: () => els.edit.click() };
}
