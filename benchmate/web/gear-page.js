// @ts-check
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path, body, method) {
  const res = await fetch(path, { method: method || (body === undefined ? 'GET' : 'POST'), headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}
const KINDS = [
  { kind: 'grinder', title: 'Grinders', one: 'grinder', fields: [
    { k: 'type', label: 'Type', options: ['flat', 'conical', 'other'] },
    { k: 'burr_mm', label: 'Burr size (mm)', num: true },
    { k: 'burr_material', label: 'Burr material / coating' },
    { k: 'burr_profile', label: 'Burr profile', ph: 'e.g. Sweet Lab, low fines', max: 60 },
    { k: 'grind_scale', label: 'Grind scale', ph: 'e.g. 0–90, 1 step' },
    { k: 'espresso_range', label: 'Espresso range on it', ph: 'e.g. 8–14' } ] },
  { kind: 'basket', title: 'Baskets', one: 'basket', fields: [
    { k: 'type', label: 'Type', options: ['standard', 'precision', 'ridgeless', 'other'] },
    { k: 'diameter_mm', label: 'Diameter (mm)', num: true },
    { k: 'dose_min_g', label: 'Smallest dose (g)', num: true },
    { k: 'dose_max_g', label: 'Largest dose (g)', num: true } ] },
  { kind: 'screen', title: 'Puck screens', one: 'puck screen', fields: [
    { k: 'diameter_mm', label: 'Diameter (mm)', num: true },
    { k: 'thickness_mm', label: 'Thickness (mm)', num: true },
    { k: 'material', label: 'Material', max: 40 } ] },
  { kind: 'scale', title: 'Scales', one: 'scale', fields: [
    { k: 'connection', label: 'Connection', options: ['bluetooth', 'wired', 'other'] },
    { k: 'capacity_g', label: 'Capacity (g)', num: true },
    { k: 'resolution_g', label: 'Resolution (g)', num: true },
    { k: 'response_ms', label: 'Response time (ms)', num: true } ] },
];
let state = { items: [], active: {} };
let editing = null;   // { kind, id|null }
const say = (text, cls) => { const n = $('gearNote'); n.className = 'note' + (cls ? ' ' + cls : ''); n.textContent = text || ''; };
const g = n => String(Number(n)).replace(/\.0+$/, '');

function facts(it) {
  const parts = [];
  if (it.kind === 'grinder') {
    if (it.type) parts.push(it.type);
    if (it.burr_mm) parts.push(`${g(it.burr_mm)} mm burrs`);
    if (it.burr_material) parts.push(it.burr_material);
    if (it.burr_profile) parts.push(it.burr_profile);
    if (it.grind_scale) parts.push(`scale ${it.grind_scale}`);
    if (it.espresso_range) parts.push(`espresso ${it.espresso_range}`);
  } else if (it.kind === 'basket') {
    if (it.type) parts.push(it.type);
    if (it.diameter_mm) parts.push(`${g(it.diameter_mm)} mm`);
    if (it.dose_min_g && it.dose_max_g) parts.push(`${g(it.dose_min_g)}–${g(it.dose_max_g)} g`);
    else if (it.dose_min_g || it.dose_max_g) parts.push(`${g(it.dose_min_g || it.dose_max_g)} g`);
  } else if (it.kind === 'scale') {
    if (it.connection) parts.push(it.connection);
    if (it.capacity_g) parts.push(`${g(it.capacity_g)} g`);
    if (it.resolution_g) parts.push(`${g(it.resolution_g)} g resolution`);
    if (it.response_ms) parts.push(`${g(it.response_ms)} ms`);
  } else {
    if (it.diameter_mm) parts.push(`${g(it.diameter_mm)} mm`);
    if (it.thickness_mm) parts.push(`${g(it.thickness_mm)} mm thick`);
    if (it.material) parts.push(it.material);
  }
  return parts.join(' · ');
}

function render() {
  const inUse = k => state.items.find(i => i.id === state.active[k]);
  $('setup').innerHTML = '<span class="lab">Current setup</span>' + KINDS.map(K => {
    const it = inUse(K.kind);
    return `<span class="pick"><small>${esc(K.one)}</small><b class="${it ? '' : 'none'}"${it ? ` title="${esc(it.name)}"` : ''}>${it ? esc(it.name) : 'none chosen'}</b></span>`;
  }).join('');
  $('kinds').innerHTML = KINDS.map(K => {
    const items = state.items.filter(i => i.kind === K.kind);
    const cards = items.map(it => `<article class="item${it.id === state.active[K.kind] ? ' use' : ''}">
      <h3>${esc(it.name)}</h3>${facts(it) ? `<p class="facts">${esc(facts(it))}</p>` : ''}${it.ai_notes ? `<p class="notes">${esc(it.ai_notes)}</p>` : ''}
      <div class="row"><button class="btn use-btn" type="button" data-act="use" data-kind="${K.kind}" data-id="${esc(it.id)}" aria-pressed="${it.id === state.active[K.kind]}">${it.id === state.active[K.kind] ? 'In use' : 'Use this'}</button>
        <button class="btn" type="button" data-act="edit" data-id="${esc(it.id)}">Edit</button><button class="btn" type="button" data-act="delete" data-id="${esc(it.id)}">Delete</button></div></article>`).join('');
    return `<section class="panel" aria-label="${esc(K.title)}"><div class="panel-head"><h2>${esc(K.title)}</h2><button class="btn" type="button" data-act="add" data-kind="${K.kind}">+ Add</button></div>
      <div class="cards">${cards || `<p class="empty">No ${esc(K.one)} yet.</p>`}</div></section>`;
  }).join('');
}

async function load() {
  try { state = await api('/api/equipment'); say(''); } catch (e) { say(`Could not load the gear: ${e.message}`, 'error'); }
  render();
}

function openItem(kind, item) {
  const K = KINDS.find(x => x.kind === kind);
  editing = { kind, id: item ? item.id : null };
  $('itemTitle').textContent = item ? `Edit ${K.one}` : `New ${K.one}`;
  $('fName').value = item ? item.name : '';
  $('fNotes').value = item ? (item.ai_notes || '') : '';
  $('fFields').innerHTML = K.fields.map(f => f.options
    ? `<div class="field"><label for="f_${f.k}">${esc(f.label)}</label><select id="f_${f.k}"><option value="">—</option>${f.options.map(o => `<option value="${o}"${item && item[f.k] === o ? ' selected' : ''}>${o}</option>`).join('')}</select></div>`
    : `<div class="field"><label for="f_${f.k}">${esc(f.label)}</label><input id="f_${f.k}" ${f.num ? 'inputmode="decimal"' : ''} maxlength="${f.max || 60}" placeholder="${esc(f.ph || '')}" value="${item && item[f.k] != null ? esc(item[f.k]) : ''}"></div>`).join('');
  $('itemError').textContent = '';
  $('itemDialog').showModal();
}

$('itemCancel').addEventListener('click', () => $('itemDialog').close());
$('itemForm').addEventListener('submit', async e => {
  e.preventDefault();
  const K = KINDS.find(x => x.kind === editing.kind);
  const body = { kind: editing.kind, name: $('fName').value, ai_notes: $('fNotes').value };
  if (editing.id) body.id = editing.id;
  for (const f of K.fields) body[f.k] = $(`f_${f.k}`).value;
  try { await api('/api/equipment/items', body); $('itemDialog').close(); await load(); }
  catch (err) { $('itemError').textContent = err.message; }
});

document.addEventListener('click', async e => {
  const b = e.target.closest('button[data-act]');
  if (!b) return;
  const it = state.items.find(i => i.id === b.dataset.id);
  try {
    if (b.dataset.act === 'add') return openItem(b.dataset.kind, null);
    if (b.dataset.act === 'edit' && it) return openItem(it.kind, it);
    if (b.dataset.act === 'use') await api('/api/equipment/active', { kind: b.dataset.kind, id: b.dataset.id });
    if (b.dataset.act === 'delete' && it) {
      if (!await gmConfirm({ title: `Delete this ${it.kind === 'screen' ? 'puck screen' : it.kind}?`, body: `"${it.name}" is removed from your gear. This cannot be undone.`, confirm: 'Delete', danger: true })) return;
      await api(`/api/equipment/items/${encodeURIComponent(it.id)}`, undefined, 'DELETE');
    }
    await load();
  } catch (err) { say(err.message, 'error'); await load(); }
});

// Import JSON: a file with a list of items ([...] or {"items": [...]}), each with a kind and its fields; nothing is written on an error
$('importBtn').addEventListener('click', () => $('importFile').click());
$('importFile').addEventListener('change', async e => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    const r = await api('/api/equipment/import', Array.isArray(data) ? { items: data } : data);
    await load();
    say(`Imported ${r.added} item${r.added === 1 ? '' : 's'}${r.skipped ? `, ${r.skipped} already here (skipped)` : ''}.`, 'ok');
  } catch (err) { say(`Import failed: ${err instanceof SyntaxError ? 'that is not a JSON file' : err.message}`, 'error'); }
});

load();
