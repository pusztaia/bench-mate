// @ts-check
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state = { cartons: [], types: [], presets: [], log: [], summary: null, broken: [], logos: {}, next: null };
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

function say(html, cls) { const n = $('logNote'); n.className = 'note' + (cls ? ' ' + cls : ''); n.innerHTML = html; if (cls === 'error') window.gmToast(n.textContent, n); }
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

const icon = (name, cls = '') => `<svg class="gm-icon${cls}" aria-hidden="true"><use href="icons/ui.svg#${name}"/></svg>`;
const drinkIcon = p => icon(/flat/i.test(p.name) ? 'flat-white' : /cortad|macch/i.test(p.name) ? 'cortado' : 'cappuccino');
const DAY_MS = 864e5;
const dayKey = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const litres = ml => `${(ml / 1000).toLocaleString('en-GB', { maximumFractionDigits: 1 })} l`;
const longDay = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const daysBetween = (a, b) => Math.round((new Date(b.slice(0, 10) + 'T00:00:00').getTime() - new Date(a.slice(0, 10) + 'T00:00:00').getTime()) / DAY_MS);
const many = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

function render() {
  const cartons = state.cartons, fresh = !cartons.length && !(state.summary && state.summary.drink_count);   // nothing yet: one card says what to do, not four that say "nothing"
  $('drinkButtons').innerHTML = state.presets.map(p => `<span class="drink-split"><button class="drink-tile" type="button" data-drink="${esc(p.id)}">${drinkIcon(p)}<b>${esc(p.name)}</b><small>${p.ml} ml</small></button><button class="adj" type="button" data-adjust="${esc(p.id)}" title="Another amount, just this once" aria-label="${esc(p.name)}: another amount, just this once">${icon('edit')}</button></span>`).join('');
  renderSum(); renderOpen(); renderShelf(); renderUse(); renderDrinks();
  $('shelfPanel').hidden = fresh;
  $('usePanel').hidden = fresh;
  $('drinksPanel').hidden = fresh;
  $('newCartonBtn').classList.toggle('primary', !cartons.length);   // the drinks are the page's main action once there is milk
}

// ml a day over the last 14 days, or since the first drink when that is later; 0 = no drink in that time
function pace() {
  const s = state.summary, first = s ? s.days.findIndex(d => d.ml > 0) : -1;
  if (first < 0) return 0;
  const older = s.weeks.some(w => w.ml > 0 && w.week < s.days[0].day);
  return s.days.reduce((a, d) => a + d.ml, 0) / (older ? 14 : 14 - first);
}
function renderSum() {
  const good = state.cartons.filter(c => c.status !== 'empty' && !c.expired), ml = good.reduce((a, c) => a + c.left_ml, 0), a = pace(), days = a ? Math.floor(ml / a) : 0;
  $('sumLine').innerHTML = !good.length ? (state.cartons.length ? 'No milk left to use.' : '')
    : `<b>${litres(ml)}</b> of milk${a ? `, about <b>${days}</b> ${days === 1 ? 'day' : 'days'} at your pace of ${Math.round(a)} ml a day.` : ` in ${many(good.length, 'carton')}.`}`;
}

// -- the open carton ------------------------------------------------------------------------------------------------
const PIC_TOP = 74, PIC_H = 176;   // the carton's window in cartonPic, in its own units
const milkDown = c => PIC_H * (1 - Math.max(0, Math.min(1, c.left_ml / c.volume_ml)));
function cartonPic(c) {
  const half = Math.round(c.volume_ml / 2);
  const ticks = [.75, .5, .25].map(f => { const y = PIC_TOP + PIC_H * (1 - f); return `<path class="tick" d="M20 ${y}h${f === .5 ? 18 : 11}"/>${f === .5 ? `<text x="43" y="${y + 4}">${half}</text>` : ''}`; }).join('');
  return `<svg class="carton-pic" viewBox="0 0 168 262" role="img" aria-label="Milk left"><rect class="cap" x="66" y="2" width="36" height="16" rx="5"/><path class="skin" d="M38 18h92l24 40v184a14 14 0 0 1-14 14H28a14 14 0 0 1-14-14V58z"/>
    <clipPath id="cartonIn"><path d="M20 64h128v176a10 10 0 0 1-10 10H30a10 10 0 0 1-10-10z"/></clipPath><g clip-path="url(#cartonIn)"><rect class="milk" x="20" y="${PIC_TOP}" width="128" height="${PIC_H + 4}"/></g>${ticks}<path class="fold" d="M14 58h140"/></svg>`;
}
const openOne = () => state.cartons.find(c => c.status === 'open');
function renderOpen() {
  const c = openOne(), box = $('openCarton'), next = state.next;
  $('nextNote').textContent = next ? `${c ? 'When it runs out' : 'With the next drink'}, ${c && next.name === c.name ? 'the next ' : ''}${next.name} is opened${next.expires_on ? ` (best before ${longDay(next.expires_on)})` : ''}.`
    : c ? 'No other carton that is still good.' : state.cartons.some(x => x.status !== 'empty') ? 'Only expired milk is left: a drink is logged without a carton until you open one or add milk.'
      : state.cartons.length ? 'No milk left: a drink is logged without a carton.' : 'No cartons yet. Add the milk you have with New carton, then log each drink with one tap.';
  if (!c) { box.innerHTML = ''; box.dataset.id = ''; return; }
  const usual = [...(state.summary?.drinks || [])].map(d => state.presets.find(p => p.name === d.name)).find(Boolean) || state.presets[0];
  const n = usual ? Math.floor(c.left_ml / usual.ml) : 0;
  // how long the finished cartons lasted, so "opened 3 days ago" says something; three are the least to tell
  const spans = state.cartons.filter(x => x.status === 'empty' && x.opened_at && x.emptied_at).slice(0, 12).map(x => Math.max(1, daysBetween(x.opened_at, x.emptied_at))), lo = Math.min(...spans), hi = Math.max(...spans);
  const ago = c.opened_at ? Math.max(0, daysBetween(c.opened_at, dayKey(new Date()))) : null;
  const text = `<div class="brand">${logoImg(c.name)}<h3>${esc(c.name)}</h3></div><p class="left">${c.left_ml} <small>of ${c.volume_ml} ml</small></p><p class="say">${c.expired ? `<span class="expired">Expired ${dayLabel(c.expires_on)}.</span> ` : ''}${usual ? (n ? `Enough for <b>${n}</b> × ${esc(usual.name)}. ` : `Not enough for one ${esc(usual.name)}. `) : ''}${ago == null ? '' : `Opened ${ago ? `${dayLabel(c.opened_at)}, ${many(ago, 'day')} ago` : 'today'}${spans.length >= 3 ? `; your cartons last ${lo === hi ? many(lo, 'day') : `${lo} to ${hi} days`}` : ''}.`}</p>`;
  if (box.dataset.id !== c.id) { box.dataset.id = c.id; box.innerHTML = `${cartonPic(c)}<div class="open-text"></div><div class="acts"></div>`; }   // the same carton keeps its picture, so the level moves
  box.querySelector('.open-text').innerHTML = text;
  box.querySelector('.acts').innerHTML = actsHtml(c, 1);
  /** @type {SVGElement} */ (box.querySelector('.milk')).style.transform = `translateY(${milkDown(c)}px)`;
}

// -- the shelf ------------------------------------------------------------------------------------------------------
// identical sealed cartons (same name, size, price, best-before) share one row; open ones stay single (each has its own rest)
function groupCartons(list) {
  const out = [], seen = new Map();
  for (const c of list) {
    if (c.status !== 'sealed') { out.push({ ...c, ids: [c.id] }); continue; }
    const key = [c.name, c.volume_ml, c.price, c.currency, c.expires_on].join('|');
    if (seen.has(key)) seen.get(key).ids.push(c.id); else { const g = { ...c, ids: [c.id] }; seen.set(key, g); out.push(g); }
  }
  return out;
}
const actBtn = (act, label, plain = '') => `<button class="btn" type="button" data-act="${act}"${plain}>${label}</button>`;
const iconBtn = (act, name, label) => `<button class="btn icon" type="button" data-act="${act}" aria-label="${label}" title="${label}">${icon(name)}</button>`;
function actsHtml(c, n) {
  const one = n > 1 ? ' one' : '';
  if (c.status === 'open') return `${actBtn('left', 'Set amount', ' data-noicon')}${!c.used_ml && !c.adjust_ml ? actBtn('seal', 'Seal again') : ''}${actBtn('empty', 'Out of milk', ' data-noicon')}${iconBtn('edit', 'edit', 'Edit carton')}${iconBtn('delete', 'trash', 'Delete carton')}`;
  return `${c.expired ? actBtn('discard', n > 1 ? 'Throw them out' : 'Throw it out') : ''}${actBtn('open', `Open${one}`)}${c.expired ? '' : actBtn('empty', 'Out of milk')}${actBtn('edit', 'Edit')}${actBtn('delete', `Delete${one}`)}${n > 1 ? actBtn('delete-all', 'Delete all') : ''}`;
}
function rowHtml(c, wasOpen) {
  const n = c.ids.length, key = [c.name, c.volume_ml, c.price, c.currency, c.expires_on, c.status].join('|');
  const when = [c.expired ? `<b>Expired ${dayLabel(c.expires_on)}</b>` : c.expires_on ? `Best before ${longDay(c.expires_on)}` : '', c.price != null ? `${money(c.price, c.currency || defaultCurrency)}${n > 1 ? ' each' : ''}` : '', c.status === 'open' ? 'also open' : ''].filter(Boolean).join(', ');
  const full = Math.round(c.left_ml / c.volume_ml * 100);
  return `<details class="type${c.expired ? ' expired' : ''}" data-key="${esc(key)}" data-id="${esc(c.id)}" data-ids="${esc(c.ids.join(','))}"${wasOpen.has(key) ? ' open' : ''}><summary>${logoImg(c.name) || `<span class="pic">${icon('milk')}</span>`}<h3>${esc(c.name)}</h3><span class="n">${c.status === 'open' ? `${c.left_ml} <small>ml</small>` : `${n} <small>× ${litres(c.volume_ml)}</small>`}</span><span class="chev" aria-hidden="true"></span><span class="when">${when || 'Sealed'}</span><span class="marks" aria-hidden="true">${`<i${c.status === 'open' ? ` style="--full:${full}%"` : ''}></i>`.repeat(Math.min(n, 48))}</span></summary><div class="acts">${actsHtml(c, n)}</div></details>`;
}
function renderShelf() {
  const main = openOne(), used = state.cartons.filter(c => c.status === 'empty'), live = state.cartons.filter(c => c.status !== 'empty' && c !== main);
  const wasOpen = new Set([...$('cartons').querySelectorAll('.type[open]')].map(d => d.dataset.key)), usedOpen = !!$('cartons').querySelector('.used[open]');
  const rows = groupCartons(live).sort((a, b) => Number(b.expired) - Number(a.expired));   // the server's order: open first, then by best-before
  const good = live.filter(c => c.status === 'sealed' && !c.expired), worth = new Map();
  for (const c of good) if (c.price != null) { const cur = c.currency || defaultCurrency; worth.set(cur, (worth.get(cur) || 0) + c.price); }
  $('shelfSum').textContent = good.length ? `${good.length} sealed${worth.size ? `, worth ${[...worth].map(([cur, v]) => money(v, cur)).join(' + ')}` : ''}` : '';
  $('cartons').innerHTML = (rows.length ? `<div class="types">${rows.map(c => rowHtml(c, wasOpen)).join('')}</div>` : '<p class="hint">Nothing sealed on the shelf. <b>New carton</b> adds milk.</p>')
    + (used.length ? `<details class="used"${usedOpen ? ' open' : ''}><summary>Used up (${used.length})</summary>${used.map(c => `<div class="used-row" data-id="${esc(c.id)}"><div><b>${esc(c.name)}</b><span>${c.opened_at ? `${dayLabel(c.opened_at)} to ` : ''}${c.emptied_at ? dayLabel(c.emptied_at.slice(0, 10)) : ''}, ${c.used_ml} ml${c.price == null ? ', no price' : ''}</span></div><div class="acts">${iconBtn('edit', 'edit', 'Edit carton')}${iconBtn('delete', 'trash', 'Delete carton')}</div></div>`).join('')}</details>` : '')
    + (state.broken.length ? `<p class="hint">Not readable, skipped: ${state.broken.map(esc).join(', ')}</p>` : '');
}

// -- milk and cost --------------------------------------------------------------------------------------------------
// one chart with a day / week switch (the choice is kept in this browser); with fewer than two bars there is nothing to compare, so a line says so
let consRange = (() => { try { return localStorage.getItem('gm-milk-range') === 'weeks' ? 'weeks' : 'days'; } catch { return 'days'; } })();
function renderUse() {
  const s = state.summary, weeks = consRange === 'weeks';
  $('rangeSeg').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String((b.dataset.range === 'weeks') === weeks)));
  if (!s || !s.drink_count) { $('consumption').innerHTML = '<p class="hint">Nothing logged yet.</p>'; $('cost').innerHTML = ''; return; }
  const all = weeks ? s.weeks.map(w => ({ day: w.week, ml: w.ml })) : s.days, items = weeks ? all.slice(Math.max(0, all.findIndex(i => i.ml > 0))) : all;   // the weeks before the first drink are left out
  const filled = items.filter(i => i.ml > 0), max = Math.max(1, ...items.map(i => i.ml)), mean = pace(), name = i => `${weeks ? 'week of ' : ''}${dayLabel(i.day)}`;
  $('consumption').innerHTML = filled.length < 2 ? `<p class="hint">${filled.length ? `One ${weeks ? 'week' : 'day'} so far: ${filled[0].ml} ml. The chart appears with the second.` : `No drinks in the last ${weeks ? '12 weeks' : '14 days'}.`}</p>`
    : `<p class="hint">${weeks ? 'Milk a week, in ml. The last bar is this week, not over yet.' : `Milk a day, in ml. The dashed line is your average, ${Math.round(mean)} ml.`}</p>
    <div class="bars" role="img" aria-label="${weeks ? 'Milk a week' : 'Milk a day'}: ${items.map(i => `${name(i)} ${i.ml} ml`).join(', ')}">${items.map((i, k) => `<div class="bar${k === items.length - 1 ? ' now' : ''}" title="${name(i)}: ${i.ml} ml"><em>${i.ml || ''}</em><i style="height:${(i.ml / max * 84).toFixed(1)}%"></i></div>`).join('')}${weeks ? '' : `<span class="mean" style="bottom:${(mean / max * 84).toFixed(1)}%"></span>`}</div>
    <div class="names" aria-hidden="true">${items.map((i, k) => { const t = weeks ? dayLabel(i.day) : String(Number(i.day.slice(8))); return `<span>${k === items.length - 1 ? `<b>${t}</b>` : t}</span>`; }).join('')}</div>`;
  const fig = (k, v, cur) => `<div class="fig"><span>${k}</span><b>${money(Math.abs(v) >= 100 ? Math.round(v) : v, '')} <small>${esc(cur)}</small></b></div>`;
  const cost = s.cost.map(c => { const cur = c.currency || defaultCurrency; return `${s.cost.length > 1 ? `<p class="cur">${esc(cur || 'No currency')}</p>` : ''}<div class="figs">${fig('This week', c.week, cur)}${fig('This month', c.month, cur)}${fig('Per drink', c.per_drink, cur)}${fig('In all', c.total, cur)}</div>`; }).join('');
  $('cost').innerHTML = (cost || '<p class="hint">No carton has a price yet. Add one with <b>Edit</b>.</p>') + `<p class="hint">${s.drinks.map(d => `${d.count} × ${esc(d.name)}`).join(', ')}: ${many(s.drink_count, 'drink')} in all.${s.unpriced_drinks ? ` ${s.unpriced_drinks} of them took milk from no carton, or from one without a price: that milk is not in the cost.` : ''}</p>`;
}
$('rangeSeg').addEventListener('click', e => {
  const b = /** @type {HTMLElement} */ (e.target).closest('button');
  if (!b) return;
  consRange = b.dataset.range === 'weeks' ? 'weeks' : 'days';
  try { localStorage.setItem('gm-milk-range', consRange); } catch { /* not kept */ }
  renderUse();
});

// -- the drinks, day by day: five days in view, the older ones (up to 60 drinks) under one fold --------------------
function renderDrinks() {
  const byId = new Map(state.cartons.map(c => [c.id, c])), groups = new Map();
  for (const r of state.log) { const g = groups.get(r.drink_id); if (g) g.rows.push(r); else groups.set(r.drink_id, { id: r.drink_id, name: r.name, at: new Date(r.at), rows: [r] }); }
  const total = g => g.rows.reduce((a, r) => a + r.ml, 0);
  const drinkHtml = g => {
    const sid = g.rows[0].shot_id, shot = sid ? shotRows.get(String(sid)) : null, n = shot?.notes || {}, no = globalThis.gmShotNo?.(sid) ?? sid;
    // the shot's data from its rating: the coffee, the stars, the recipe (dose -> yield) and the grind; the number alone when the shot is not known here
    const recipe = n.doseIn && n.doseOut ? `${n.doseIn}\u00a0g → ${n.doseOut}\u00a0g` : n.doseOut ? `${n.doseOut} g` : n.doseIn ? `${n.doseIn} g` : '';
    const facts = [g.at.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }), n.beanType, shot?.rating ? `★\u00a0${shot.rating}` : '', recipe, n.grindSetting ? `grind\u00a0${n.grindSetting}` : ''].filter(Boolean).map(esc).join(', ');
    const from = g.rows.map(r => (byId.get(r.carton_id) || {}).name || (r.carton_id ? 'deleted carton' : 'no carton')).join(' + '), servings = g.rows[0].servings || 1;
    return `<div class="drink">${drinkIcon(g)}<div><div class="what"><b>${servings > 1 ? `${servings} × ` : ''}${esc(g.name)}, ${Math.round(total(g))} ml</b><span>${esc(from)}</span></div><div class="when${sid ? ' shotline' : ''}">${facts}${sid ? `, ${shot?.file ? `<a href="shot-viewer.html?shot=${encodeURIComponent(shot.file)}">shot\u00a0#${esc(no)}</a>` : `shot #${esc(no)}`}` : ''}</div></div><button class="btn icon" type="button" data-undo="${esc(g.id)}" aria-label="Undo ${esc(g.name)}" title="Undo">${icon('undo')}</button></div>`;
  };
  const days = new Map();
  for (const g of [...groups.values()].slice(0, 60)) { const k = dayKey(g.at); if (days.has(k)) days.get(k).push(g); else days.set(k, [g]); }
  const today = dayKey(new Date());
  const dayHtml = ([k, list]) => `<div class="day">${k === today ? 'Today' : new Date(k + 'T00:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'short' })}<span>${Math.round(list.reduce((a, g) => a + total(g), 0))} ml</span></div>${list.map(drinkHtml).join('')}`;
  const all = [...days], more = all.slice(5), wasOpen = !!$('drinks').querySelector('.drinks-more[open]');
  $('drinks').innerHTML = all.length ? all.slice(0, 5).map(dayHtml).join('') + (more.length ? `<details class="used drinks-more"${wasOpen ? ' open' : ''}><summary>Earlier drinks (${more.reduce((a, d) => a + d[1].length, 0)})</summary>${more.map(dayHtml).join('')}</details>` : '') : '<p class="hint">No drinks logged yet.</p>';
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
// a drink with another amount, this one time (the drink's own amount is set in Edit drinks): its pencil fills the amount field and names the button
let adjustFor = null;
function openAdjust(id) {
  const p = state.presets.find(x => x.id === id);
  if (!p) return;
  adjustFor = p; $('otherMl').value = p.ml; $('otherBtn').textContent = `Log ${p.name}`; $('adjCancel').hidden = false; $('otherMl').focus(); $('otherMl').select();
}
function closeAdjust() { adjustFor = null; $('otherMl').value = ''; $('otherBtn').textContent = 'Log other'; $('adjCancel').hidden = true; }
function logOther() {
  const ml = Number($('otherMl').value);
  if (!(ml >= 1 && ml <= 1000)) { say('Type the milk in ml (1-1000).', 'warn'); return; }
  logDrink(adjustFor ? adjustFor.id : 'other', ml); closeAdjust();
}
$('otherBtn').addEventListener('click', logOther);
$('adjCancel').addEventListener('click', closeAdjust);
$('otherMl').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); logOther(); } else if (e.key === 'Escape') closeAdjust(); });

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
$('main').addEventListener('click', async e => {   // the open carton, a row of the shelf, a used-up carton
  const b = e.target.closest('button[data-act]'); if (!b) return;
  const card = b.closest('[data-id]'); const c = state.cartons.find(x => x.id === card.dataset.id); if (!c) return;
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
    if (b.dataset.act === 'discard') {
      if (!await gmConfirm({ title: ids.length > 1 ? `Throw out ${ids.length} cartons?` : 'Throw it out?', body: `The expired "${c.name}" ${ids.length > 1 ? 'cartons are' : 'carton is'} marked as empty. The milk is not counted as used.`, confirm: ids.length > 1 ? 'Throw them out' : 'Throw it out' })) return;
      for (const id of ids) await api('/api/milk/cartons/empty', { id });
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
