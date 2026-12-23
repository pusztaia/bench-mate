// @ts-check
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state = { cartons: [], types: [], presets: [], log: [], summary: null, broken: [], logos: {} };
const logoOf = name => (state.logos || {})[String(name || '').trim().toLowerCase()] || '';
const logoImg = name => { const s = logoOf(name); return s ? `<img class="logo" src="${esc(s)}" alt="">` : ''; };
let defaultCurrency = '';

async function api(path, body, method) {
  const res = await fetch(path, { method: method || (body === undefined ? 'GET' : 'POST'), headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}
const money = (v, cur) => `${Number(v).toLocaleString('en-GB', { maximumFractionDigits: 2, minimumFractionDigits: v % 1 ? 2 : 0 })}${cur ? ' ' + cur : ''}`;
const dayLabel = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

function say(html, cls) { const n = $('logNote'); n.className = 'note' + (cls ? ' ' + cls : ''); n.innerHTML = html; }
let sayTimer = 0;

let shotRows = new Map();   // shot id -> the shot's row with its rating note (the app's saved rating over the machine's), for the Drinks list
async function loadShots() {
  try { const r = await fetch('/api/insights', { cache: 'no-store' }); shotRows = new Map(r.ok ? (await r.json()).shots.map(x => [String(x.id), x]) : []); } catch { shotRows = new Map(); }
}
async function load() {
  try { state = await api('/api/milk'); } catch (e) { say(esc(e.message), 'error'); return; }
  render();
  if (state.log.some(r => r.shot_id && !shotRows.has(String(r.shot_id)))) { await loadShots(); renderDrinks(); }   // the shots' data arrives a moment later; the list is already there
}

function render() {
  $('drinkButtons').innerHTML = state.presets.map(p => `<span class="drink-split"><button class="btn primary" type="button" data-drink="${esc(p.id)}">${esc(p.name)}<small>${p.ml} ml</small></button><button class="btn primary adj" type="button" data-adjust="${esc(p.id)}" title="Another amount, just this once" aria-label="${esc(p.name)}: another amount, just this once"><svg class="gm-icon gm-icon-s" aria-hidden="true"><use href="icons/ui.svg#edit"/></svg></button></span>`).join('');
  const cartons = state.cartons;
  const live = cartons.filter(c => c.status !== 'empty'), used = cartons.filter(c => c.status === 'empty');
  $('cartons').innerHTML = cartons.length ? groupCartons(live).map(cartonHtml).join('') + (used.length
    ? `<details class="used" style="grid-column:1/-1"><summary>Used up (${used.length})</summary><div class="cartons">${used.map(c => cartonHtml({ ...c, ids: [c.id] })).join('')}</div></details>` : '')
    : '<div class="empty" style="grid-column:1/-1">No cartons yet. Add the milk you have with <b>+ New carton</b>, then log each drink with one tap.</div>';
  if (state.broken.length) $('cartons').insertAdjacentHTML('beforeend', `<p class="hint" style="grid-column:1/-1">Not readable, skipped: ${state.broken.map(esc).join(', ')}</p>`);
  renderStock(); renderConsumption(); renderCost(); renderDrinks();
  const fresh = !cartons.length && !(state.summary && state.summary.drink_count);   // nothing yet: one card says what to do, not four that say "nothing"
  $('stockPanel').hidden = fresh;
  $('usePanels').hidden = fresh;
  $('drinksPanel').hidden = fresh;
  $('newCartonBtn').classList.toggle('primary', !cartons.length);   // the drinks above are the page's main action once there is milk
}

// a bottle in the Machine view's brass: a cap while it is sealed, a window onto the milk, filled to what is left
let bottleN = 0;
function pack(c) {
  const id = `bw${++bottleN}`;
  const empty = c.status === 'empty', sealed = c.status === 'sealed';
  const frac = empty ? 0 : Math.max(0, Math.min(1, c.left_ml / c.volume_ml));
  const kind = empty ? 'empty' : sealed ? 'full' : 'started';
  const wx = 15, wy = 27, ww = 26, wh = 44, y = Math.round((wy + wh * (1 - frac)) * 10) / 10;
  const tip = `${kind}${empty ? '' : ': ' + c.left_ml + ' of ' + c.volume_ml + ' ml'}${c.expired ? ' (expired)' : ''}`;
  const surface = frac > 0 && frac < 1 ? `<path d="M${wx} ${y} q6.5 -2 13 0 t13 0 V${wy + wh} H${wx}Z" fill="url(#milkg)"/>` : frac >= 1 ? `<rect x="${wx}" y="${wy}" width="${ww}" height="${wh}" fill="url(#milkg)"/>` : '';
  return `<svg class="pack ${kind}" viewBox="0 0 56 84" role="img" aria-label="${esc(tip)}"><title>${esc(tip)}</title>
    <clipPath id="${id}"><rect x="${wx}" y="${wy}" width="${ww}" height="${wh}" rx="5"/></clipPath>
    <rect x="21" y="9" width="14" height="10" rx="2" fill="url(#brass)"/>
    ${sealed ? '<rect x="19" y="2" width="18" height="9" rx="3" fill="url(#brass)" stroke="#3a2a1d" stroke-width=".7"/>' : '<ellipse cx="28" cy="9.5" rx="6" ry="1.8" fill="#16100b"/>'}
    <rect x="6" y="17" width="44" height="64" rx="8" fill="url(#brass)" stroke="#3a2a1d" stroke-width=".8"/>
    <rect x="${wx - 1}" y="${wy - 1}" width="${ww + 2}" height="${wh + 2}" rx="6" fill="#16100b" stroke="${c.expired ? '#f2b84b' : '#e8cc7c'}" stroke-width="1.6"/>
    <g clip-path="url(#${id})">${surface}</g>
    ${[[11, 22], [45, 22], [11, 76], [45, 76]].map(([cx, cy]) => `<circle cx="${cx}" cy="${cy}" r="1.7" fill="url(#rivet)"/>`).join('')}
  </svg>`;
}
function renderStock() {
  const types = state.types || [];
  $('stockNote').textContent = '';
  if (!types.length) { $('stock').innerHTML = '<div class="empty">No milk in the house yet. Add cartons with <b>+ New carton</b>.</div>'; return; }
  $('stock').innerHTML = types.map(t => {
    const live = t.cartons.filter(c => c.status !== 'empty');
    const sum = `<b>${t.full}</b> full · <b>${t.started}</b> started${t.empty ? ` · ${t.empty} empty` : ''} · ${t.left_ml} ml left`;
    return `<article class="type${(live.length ? live : t.cartons).length > 8 ? ' many' : ''}"><h3>${logoImg(t.name)}${esc(t.name)}</h3><div class="sum">${sum}</div><div class="packs">${crates((live.length ? live : t.cartons).map(pack))}</div></article>`;
  }).join('') + '<p class="hint">A bottle with a cap is sealed (full); an open one is filled to what is left; a faint empty one is used up.</p>';
}

// the bottles stand in crates of 8, like a shelf: a full crate is a row of eight; more than eight stand one behind the other in one row
function crates(bottles) {
  if (bottles.length > 8) return `<div class="crate stack">${bottles.map((b, i) => `<span class="slot" style="z-index:${bottles.length - i}">${b}</span>`).join('')}</div>`;
  const out = [];
  for (let i = 0; i < bottles.length; i += 8) out.push(`<div class="crate">${bottles.slice(i, i + 8).join('')}</div>`);
  return out.join('');
}

// identical sealed cartons (same name, size, price, best-before) share one card; open ones stay single (each has its own rest)
function groupCartons(list) {
  const out = [], seen = new Map();
  for (const c of list) {
    if (c.status !== 'sealed') { out.push({ ...c, ids: [c.id] }); continue; }
    const key = [c.name, c.volume_ml, c.price, c.currency, c.expires_on].join('|');
    if (seen.has(key)) { const g = seen.get(key); g.ids.push(c.id); g.left_ml += c.left_ml; } else { const g = { ...c, ids: [c.id] }; seen.set(key, g); out.push(g); }
  }
  return out;
}

function cartonHtml(c) {
  const pct = c.volume_ml ? Math.max(0, Math.min(100, c.left_ml / c.volume_ml * 100)) : 0;
  // 1.5 phase 6b: four states that differ in form and in word: Sealed (a full bar, neutral), Open (what is left, a green lamp), Empty (greyed, the name struck through), Expired (a warning lamp, the date)
  const state = c.status === 'empty' ? 'empty' : c.expired ? 'expired' : c.status === 'open' ? 'open' : 'sealed';
  const status = c.status === 'empty' ? '<span class="state">Empty</span>' : c.status === 'open' ? '<span class="state open">Open</span>' : `<span class="state">Sealed${c.ids.length > 1 ? ` × ${c.ids.length}` : ''}</span>`;
  const expiredTag = c.expired && c.status !== 'empty' ? '<span class="state expired">Expired</span>' : '';
  const expiry = c.expires_on ? `<span class="${c.expired ? 'expired' : ''}">${c.expired ? 'Expired ' : 'Best before '}${dayLabel(c.expires_on)}</span>` : '';
  const price = c.price != null ? `<span>${money(c.price, c.currency || defaultCurrency)} / carton</span>` : '';
  return `<article class="carton ${c.status === 'empty' ? 'empty' : ''}" data-state="${state}" data-id="${esc(c.id)}" data-ids="${esc(c.ids.join(','))}">
    <div style="display:flex;justify-content:space-between;gap:8px;align-items:start"><h3>${logoImg(c.name)}${esc(c.name)}</h3><span class="states">${expiredTag}${status}</span></div>
    <div class="left">${c.ids.length > 1 ? `<b>${c.ids.length}</b> × ${c.volume_ml} ml` : `<b>${c.left_ml}</b> of ${c.volume_ml} ml`}</div>
    <div class="bar" role="meter" aria-label="Milk left" aria-valuemin="0" aria-valuemax="${c.volume_ml}" aria-valuenow="${c.left_ml}"><i style="width:${pct}%"></i></div>
    <div class="meta">${expiry}${price}</div>
    <div class="acts">${c.status === 'sealed' ? '<button class="btn" type="button" data-act="open">Open</button>' : ''}${c.status === 'open' && c.ids.length === 1 ? '<button class="btn" type="button" data-act="left">Set amount</button>' : ''}${c.status === 'open' && !c.used_ml && !c.adjust_ml ? '<button class="btn" type="button" data-act="seal">Seal again</button>' : ''}${c.status !== 'empty' ? '<button class="btn" type="button" data-act="empty">Out of milk</button>' : ''}<button class="btn" type="button" data-act="edit">Edit</button><button class="btn" type="button" data-act="delete">Delete${c.ids.length > 1 ? ' one' : ''}</button>${c.ids.length > 1 ? '<button class="btn" type="button" data-act="delete-all">Delete all</button>' : ''}</div>
  </article>`;
}

function bars(items, key, label, w = 560, h = 130) {
  const max = Math.max(1, ...items.map(i => i.ml));
  const bw = w / items.length;
  const parts = items.map((it, i) => {
    const bh = Math.round(it.ml / max * (h - 22));
    return `<g><title>${esc(label(it))}: ${it.ml} ml</title><rect x="${(i * bw + bw * 0.15).toFixed(1)}" y="${h - 14 - bh}" width="${(bw * 0.7).toFixed(1)}" height="${Math.max(bh, it.ml ? 1 : 0)}" rx="2"/></g>`;
  }).join('');
  return `<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(key)}: ${items.map(i => i.ml).join(', ')} ml">${parts}<text x="0" y="${h}">${esc(label(items[0]))}</text><text x="${w}" y="${h}" text-anchor="end">${esc(label(items[items.length - 1]))}</text><text x="0" y="9">max ${max} ml</text></svg>`;
}

// 1.5 phase 6b: one chart with a day / week switch (the choice is kept in this browser); with fewer than two bars there is nothing to compare, so a line says so instead of a tall empty chart
let consRange = (() => { try { return localStorage.getItem('gm-milk-range') === 'weeks' ? 'weeks' : 'days'; } catch { return 'days'; } })();
function renderConsumption() {
  const s = state.summary;
  if (!s || !s.drink_count) { $('consumption').innerHTML = '<div class="empty">Nothing logged yet.</div>'; return; }
  const types = s.drinks.map(d => `<span><b>${d.count}</b> ${esc(d.name)}</span>`).join('');
  const weeks = consRange === 'weeks', items = weeks ? s.weeks : s.days, filled = items.filter(i => i.ml > 0).length;
  const chart = filled < 2 ? `<p class="hint">${filled ? `One ${weeks ? 'week' : 'day'} so far: ${Math.round(items.find(i => i.ml > 0).ml)} ml.` : 'Nothing in this period.'} The chart appears with the second.</p>`
    : bars(items, weeks ? 'Milk a week' : 'Milk a day', weeks ? d => 'week of ' + dayLabel(d.week) : d => dayLabel(d.day));
  $('consumption').innerHTML = `<div class="seg" role="group" aria-label="Period"><button type="button" data-range="days" aria-pressed="${!weeks}">14 days</button><button type="button" data-range="weeks" aria-pressed="${weeks}">12 weeks</button></div>
    <p class="chart-title">${weeks ? 'Milk a week, last 12 weeks' : 'Milk a day, last 14 days'}</p>${chart}
    <div class="types">${types}<span>${s.drink_count} ${s.drink_count === 1 ? 'drink' : 'drinks'} in all</span></div>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest('#consumption [data-range]');
  if (!b) return;
  consRange = b.dataset.range === 'weeks' ? 'weeks' : 'days';
  try { localStorage.setItem('gm-milk-range', consRange); } catch { /* not kept */ }
  renderConsumption();
  $('consumption').querySelector(`[data-range="${consRange}"]`)?.focus();
});

function renderCost() {
  const s = state.summary;
  if (!s || !s.drink_count) { $('cost').innerHTML = '<div class="empty">Nothing logged yet.</div>'; return; }
  const priced = s.cost.map(c => `<div>${s.cost.length > 1 ? `<p class="cur">${esc(c.currency || 'No currency')}</p>` : ''}<div class="tiles">
      <div class="tile"><div class="k">This week</div><div class="v">${money(c.week, c.currency || defaultCurrency)}</div></div>
      <div class="tile"><div class="k">This month</div><div class="v">${money(c.month, c.currency || defaultCurrency)}</div></div>
      <div class="tile"><div class="k">Per drink</div><div class="v">${money(c.per_drink, c.currency || defaultCurrency)}</div></div>
      <div class="tile"><div class="k">In all</div><div class="v">${money(c.total, c.currency || defaultCurrency)}</div></div></div></div>`).join('');
  const note = s.unpriced_drinks ? `<p class="hint">${s.unpriced_drinks} ${s.unpriced_drinks === 1 ? 'drink was' : 'drinks were'} made from a carton without a price: not counted in the cost. Add the price to a carton with <b>Edit</b>.</p>` : '';
  $('cost').innerHTML = (priced || '<div class="empty">No carton has a price yet. Add one with <b>Edit</b>.</div>') + note;
}

function renderDrinks() {
  const byId = new Map(state.cartons.map(c => [c.id, c]));
  const groups = [];
  for (const r of state.log) { const g = groups.find(x => x.id === r.drink_id); if (g) g.rows.push(r); else groups.push({ id: r.drink_id, name: r.name, at: r.at, rows: [r] }); }
  const drinkHtml = g => {
    const ml = g.rows.reduce((a, r) => a + r.ml, 0);
    const sid = g.rows[0].shot_id, shot = sid ? shotRows.get(String(sid)) : null, n = shot?.notes || {};
    // the shot's data from its rating: the coffee, the stars, the recipe (dose -> yield) and the grind; the number alone when the shot is not known here
    const recipe = n.doseIn && n.doseOut ? `${n.doseIn} g → ${n.doseOut} g` : n.doseOut ? `${n.doseOut} g` : n.doseIn ? `${n.doseIn} g` : '';
    const shotLine = !sid ? '' : `<div class="when shotline">Shot #${esc((globalThis.gmShotNo?.(sid) ?? sid))}${[n.beanType, shot?.rating ? `★ ${shot.rating}` : '', recipe, n.grindSetting ? `grind ${n.grindSetting}` : ''].filter(Boolean).map(x => ` · ${esc(x)}`).join('')}</div>`;
    const from = g.rows.map(r => (byId.get(r.carton_id) || {}).name || (r.carton_id ? 'deleted carton' : 'no carton')).join(' + ');
    const when = new Date(g.at).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    return `<div class="drink"><div><div class="what">${(g.rows[0].servings || 1) > 1 ? `${g.rows[0].servings} × ` : ''}${esc(g.name)} · ${Math.round(ml)} ml</div><div class="when">${when} · ${esc(from)}</div>${shotLine}</div><button class="btn" type="button" data-undo="${esc(g.id)}">Undo</button></div>`;
  };
  // 1.5 phase 6b: the latest ten drinks are in view, the older ones (up to 60) wait under one fold, so the page is not a mile of rows
  const shown = groups.slice(0, 60), first = shown.slice(0, 10), more = shown.slice(10);
  $('drinks').innerHTML = groups.length ? first.map(drinkHtml).join('') + (more.length ? `<details class="used drinks-more"><summary>Older drinks (${more.length})</summary>${more.map(drinkHtml).join('')}</details>` : '') : '<div class="empty">No drinks logged yet.</div>';
}

// -- logging ------------------------------------------------------------------------------------------------------
let logging = false;
async function logDrink(drink, ml) {
  if (logging) return;
  logging = true;
  try {
    const r = await api('/api/milk/consume', { drink, ml });
    const total = r.rows.reduce((a, x) => a + x.ml, 0);
    clearTimeout(sayTimer);
    say(`Logged ${Math.round(total)} ml${r.rows.some(x => !x.carton_id) ? ' (no carton to take it from)' : ''}. <button class="btn" type="button" data-undo="${esc(r.drink_id)}">Undo</button>`, r.rows.some(x => !x.carton_id) ? 'warn' : 'ok');
    sayTimer = setTimeout(() => say(''), 60000);
    await load();
  } catch (e) { say(esc(e.message), 'error'); }
  finally { logging = false; }
}
async function undo(id) {
  try { await api(`/api/milk/log/${encodeURIComponent(id)}`, undefined, 'DELETE'); clearTimeout(sayTimer); say('Undone.', 'ok'); await load(); }
  catch (e) { say(esc(e.message), 'error'); }
}
document.addEventListener('click', e => {
  const t = e.target.closest('button');
  if (!t) return;
  if (t.dataset.drink) logDrink(t.dataset.drink);
  else if (t.dataset.adjust) openAdjust(t.dataset.adjust);
  else if (t.dataset.undo) undo(t.dataset.undo);
});
// a drink with another amount, this one time (the drink's own amount is set in Edit drinks)
let adjustFor = null;
function openAdjust(id) {
  const p = state.presets.find(x => x.id === id);
  if (!p) return;
  adjustFor = p; $('adjName').textContent = p.name; $('adjMl').value = p.ml; $('adjust').hidden = false; $('adjMl').focus(); $('adjMl').select();
}
function closeAdjust() { adjustFor = null; $('adjust').hidden = true; }
function logAdjusted() {
  const ml = Number($('adjMl').value);
  if (!adjustFor || !(ml >= 1 && ml <= 1000)) { say('Type the milk in ml (1-1000).', 'warn'); return; }
  logDrink(adjustFor.id, ml); closeAdjust();
}
$('adjLog').addEventListener('click', logAdjusted);
$('adjCancel').addEventListener('click', closeAdjust);
$('adjMl').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); logAdjusted(); } else if (e.key === 'Escape') closeAdjust(); });
$('otherBtn').addEventListener('click', () => { const ml = Number($('otherMl').value); if (!ml) { say('Type the milk in ml first.', 'warn'); return; } logDrink('other', ml); $('otherMl').value = ''; });

// -- cartons ----------------------------------------------------------------------------------------------------------
let editingId = '';
// -- the logo of the milk in the dialog (stored by name, at once: it is not part of the carton) ---------------------------------------
function showLogo() {
  const name = $('cName').value, has = !!logoOf(name);
  $('logoNow').innerHTML = has ? `${logoImg(name)}<span>The logo of "${esc(name.trim())}"</span>` : '<span>No logo yet.</span>';
  $('logoRemove').hidden = !has; $('logoCands').innerHTML = '';
}
// a picture is shrunk in the browser before it is saved (the longest side 256 px, a JPEG on white); an SVG stays as it is
function shrink(dataUrl) {
  if (/^data:image\/svg/.test(dataUrl)) return Promise.resolve(dataUrl);
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 256 / Math.max(img.naturalWidth, img.naturalHeight)), w = Math.max(1, Math.round(img.naturalWidth * k)), h = Math.max(1, Math.round(img.naturalHeight * k));
      const c = document.createElement('canvas'); c.width = w; c.height = h;
      const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, w, h); x.drawImage(img, 0, 0, w, h);
      resolve(c.toDataURL('image/jpeg', 0.88));
    };
    img.onerror = () => reject(new Error('The picture could not be read.'));
    img.src = dataUrl;
  });
}
async function saveLogo(image) {
  await api('/api/milk/logo', { name: $('cName').value, image: await shrink(image) });
  state = await api('/api/milk'); render(); showLogo();
}
$('cName').addEventListener('input', showLogo);
$('logoFind').addEventListener('click', async () => {
  const note = $('logoNote'), btn = $('logoFind');
  if (!$('cName').value.trim()) { note.textContent = 'Type the milk\'s name first.'; return; }
  const site = $('cSite').value.trim();
  btn.disabled = true; note.textContent = site ? 'Reading the website…' : 'Looking for the brand\'s website…'; $('logoCands').innerHTML = '';
  try {
    const r = await api('/api/milk/logo/find', { name: $('cName').value, url: site });
    note.textContent = r.candidates.length ? `From ${r.website} — pick the logo:` : r.message;
    $('logoCands').innerHTML = r.candidates.map((c, i) => `<button type="button" data-i="${i}" aria-label="Use this picture"><img src="${esc(c.image)}" alt=""></button>`).join('');
    $('logoCands').onclick = async e => { const b = e.target.closest('button[data-i]'); if (!b) return; try { await saveLogo(r.candidates[Number(b.dataset.i)].image); note.textContent = 'Saved.'; } catch (err) { note.textContent = err.message; } };
  } catch (err) { note.textContent = err.message; } finally { btn.disabled = false; }
});
$('logoUpload').addEventListener('click', () => $('logoFile').click());
$('logoFile').addEventListener('change', () => {
  const f = $('logoFile').files[0]; $('logoFile').value = ''; if (!f) return;
  const r = new FileReader();
  r.onload = async () => { try { await saveLogo(r.result); $('logoNote').textContent = 'Saved.'; } catch (err) { $('logoNote').textContent = err.message; } };
  r.readAsDataURL(f);
});
$('logoRemove').addEventListener('click', async () => {
  try { await api(`/api/milk/logo/${encodeURIComponent($('cName').value.trim())}`, undefined, 'DELETE'); state = await api('/api/milk'); render(); showLogo(); } catch (err) { $('logoNote').textContent = err.message; }
});

let editingIds = [];
function openCarton(c, ids) {
  editingId = c ? c.id : ''; editingIds = c ? (ids || [c.id]) : [];
  $('cartonTitle').textContent = c ? (editingIds.length > 1 ? `Edit ${editingIds.length} cartons` : 'Edit carton') : 'New carton';
  $('cName').value = c ? c.name : ''; $('cVolume').value = c ? c.volume_ml : 1000; $('cExpires').value = c ? c.expires_on : '';
  $('cSite').value = c ? (c.website || '') : '';
  $('cPrice').value = c && c.price != null ? c.price : ''; $('cCurrency').value = c ? c.currency : defaultCurrency;
  $('cCountField').hidden = !!c; $('cCount').value = 1;
  $('cartonError').textContent = ''; showLogo();
  $('cartonDialog').showModal();
}
$('newCartonBtn').addEventListener('click', () => openCarton(null));
$('cartonCancel').addEventListener('click', () => $('cartonDialog').close());
$('cartonForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    const fields = { name: $('cName').value, volume_ml: $('cVolume').value, expires_on: $('cExpires').value, price: $('cPrice').value, currency: $('cCurrency').value, website: $('cSite').value.trim() };
    if (editingId) for (const id of editingIds) await api('/api/milk/cartons', { id, ...fields });   // a group of identical cartons is edited together
    else await api('/api/milk/cartons', { ...fields, count: $('cCount').value });
    $('cartonDialog').close(); await load();
  } catch (err) { $('cartonError').textContent = err.message + (editingIds.length > 1 ? ' Some of the cartons may be saved already.' : ''); await load().catch(() => {}); }
});
$('cartons').addEventListener('click', async e => {
  const b = e.target.closest('button[data-act]'); if (!b) return;
  const card = b.closest('.carton'); const c = state.cartons.find(x => x.id === card.dataset.id); if (!c) return;
  try {
    const ids = (card.dataset.ids || c.id).split(',');
    if (b.dataset.act === 'edit') return openCarton(c, ids);
    if (b.dataset.act === 'open') await api('/api/milk/cartons/open', { id: c.id });
    if (b.dataset.act === 'seal') {   // opened by mistake: nothing has been taken from it
      if (!await gmConfirm({ title: 'Seal it again?', body: `"${c.name}" goes back to sealed, as if it had never been opened.`, confirm: 'Seal again' })) return;
      await api('/api/milk/cartons/seal', { id: c.id });
    }
    if (b.dataset.act === 'left') {   // the milk left in an open carton, typed by hand (not a drink: no consumption, no cost)
      const ok = await gmConfirm({ title: `Milk left in "${c.name}"`, confirm: 'Save amount', cancel: 'Cancel',
        body: `Type how much is left (of ${c.volume_ml} ml), e.g. after pouring some away or measuring it. It is not counted as a drink.`,
        extra: `<input id="leftInput" type="number" inputmode="decimal" min="1" max="${c.volume_ml}" step="1" value="${c.left_ml}" aria-label="Milk left in ml" style="width:8em"> ml` });
      if (!ok) return;
      await api('/api/milk/cartons/left', { id: c.id, left_ml: String($('leftInput').value).replace(',', '.') });
    }
    if (b.dataset.act === 'empty') {
      if (!await gmConfirm({ title: 'Out of milk?', body: `Mark "${c.name}" as empty. The ${c.left_ml} ml left is not counted as used.`, confirm: 'Out of milk' })) return;
      await api('/api/milk/cartons/empty', { id: c.id });
    }
    if (b.dataset.act === 'delete-all') {
      if (!await gmConfirm({ title: `Delete ${ids.length} cartons?`, body: `All ${ids.length} "${c.name}" cartons are removed. This cannot be undone.`, confirm: 'Delete all', danger: true })) return;
      for (const id of ids) await api(`/api/milk/cartons/${encodeURIComponent(id)}`, undefined, 'DELETE');
    }
    if (b.dataset.act === 'delete') {
      if (!await gmConfirm({ title: 'Delete this carton?', body: `"${c.name}" and the drinks logged against it are removed. This cannot be undone.`, confirm: 'Delete', danger: true })) return;
      await api(`/api/milk/cartons/${encodeURIComponent(c.id)}`, undefined, 'DELETE');
    }
    await load();
  } catch (err) { say(esc(err.message), 'error'); await load().catch(() => {}); }
});

// -- the drinks (presets) ----------------------------------------------------------------------------------------------------
function presetRow(p) { return `<div class="preset-row"><input data-f="name" maxlength="30" aria-label="Drink name" value="${esc(p.name)}"><input data-f="ml" type="number" min="5" max="1000" aria-label="Milk in ml" value="${esc(p.ml)}"><button class="btn" type="button" data-rm aria-label="Remove">×</button></div>`; }
$('presetsBtn').addEventListener('click', () => { $('presetRows').innerHTML = state.presets.map(presetRow).join(''); $('presetsError').textContent = ''; $('presetsDialog').showModal(); });
$('presetAdd').addEventListener('click', () => $('presetRows').insertAdjacentHTML('beforeend', presetRow({ name: '', ml: 100 })));
$('presetRows').addEventListener('click', e => { const b = e.target.closest('[data-rm]'); if (b) b.closest('.preset-row').remove(); });
$('presetsCancel').addEventListener('click', () => $('presetsDialog').close());
$('presetsForm').addEventListener('submit', async e => {
  e.preventDefault();
  const presets = [...$('presetRows').querySelectorAll('.preset-row')].map(r => ({ name: r.querySelector('[data-f=name]').value, ml: r.querySelector('[data-f=ml]').value }));
  try { await api('/api/milk/presets', { presets }); $('presetsDialog').close(); await load(); } catch (err) { $('presetsError').textContent = err.message; }
});

fetch('/api/settings').then(r => r.json()).then(s => { defaultCurrency = s.currency || ''; render(); }).catch(() => {});
load().then(() => { if (location.hash === '#log') document.querySelector('#drinkButtons [data-drink]')?.focus(); });   // 1.5: the Dashboard's Log a drink opens here with the first drink button ready (it logs nothing by itself)
