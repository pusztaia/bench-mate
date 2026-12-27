// @ts-check
// Inventory -> Gear: the parts in use as four drawings, what the shots say about the picked one (figures: gear-engine.js) and its own
// data. Reads /api/equipment and /api/insights; writes only the gear list and the shots' execution scores (this app's data, never the machine's).
import { coffeeSlots, usualGrind } from './insights-engine.js';
import { NOTE_KEY, shotsWith, unnamed, sumUp, doseCounts, doseAxis, ground, grindLanes, speeds, weightStops } from './gear-engine.js';
import { scoreShots } from './tech-scores.js';
import { esc, api, post } from './util.js';

const $ = id => /** @type {any} */ (document.getElementById(id));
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
// kind: the picked part; id: the item whose data is shown (the one in use, until another of its kind is picked)
const state = { items: [], active: {}, rows: [], beans: [], shotsError: '', kind: 'basket', id: '' };
let editing = null;   // { kind, id|null }
const say = (text, cls) => { const n = $('gearNote'); n.className = 'note' + (cls ? ' ' + cls : ''); n.textContent = text || ''; if (cls === 'error') window.gmToast(text, n); };
const g = n => String(Number(n));
const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const day = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const span = s => (s.first == null ? '' : day(s.first) === day(s.last) ? day(s.first) : `${day(s.first)} to ${day(s.last)}`);
const of = kind => state.items.filter(i => i.kind === kind);
const inUse = kind => state.items.find(i => i.id === state.active[kind]);
const picked = () => state.items.find(i => i.id === state.id && i.kind === state.kind);
let slots = new Map();
const coffeeColor = name => { const slot = slots.get(name); return slot ? `var(--gm-cat-${slot})` : 'var(--gm-cat-other)'; };

// --- the drawings -----------------------------------------------------------------------------
const clamp = (mm, or) => Math.max(20, Math.min(76, Number(mm) || or)) / 2;   // a typed size never leaves the picture
const dots = (r, n, size) => Array.from({ length: n }, (_, i) => { const a = i / n * 2 * Math.PI; return `<circle class="ge-hole" cx="${(r * Math.cos(a)).toFixed(1)}" cy="${(r * Math.sin(a)).toFixed(1)}" r="${size}"/>`; }).join('');
const art = inner => `<svg viewBox="-40 -40 80 80" aria-hidden="true">${inner}</svg>`;
const ART = {
  grinder(it) {
    const r = clamp(it.burr_mm, 64), hub = r * .42, at = (m, a) => `${(m * Math.cos(a)).toFixed(1)} ${(m * Math.sin(a)).toFixed(1)}`;
    return art(`<circle class="ge-ink ge-metal" r="${r}"/><circle class="ge-ink" r="${hub}"/>${Array.from({ length: 12 }, (_, i) => { const a = i / 12 * 2 * Math.PI;
      return `<path class="ge-ink" d="M${at(hub, a)}L${at(r * .98, a + .62)}"/><path class="ge-ink ge-thin" d="M${at(r * .62, a + .42)}L${at(r * .98, a + .79)}M${at(r * .72, a + .57)}L${at(r * .98, a + .94)}"/>`; }).join('')}${dots(r * .27, 3, 2)}`);
  },
  basket(it) {
    const r = clamp(it.diameter_mm, 58);
    return art(`<path class="ge-puck" d="M${1 - r} -7H${r - 1}V8q0 4-4 4H${5 - r}q-4 0-4-4Z"/><path class="ge-ink" d="M${-r - 5} -13H${-r}V7q0 5 5 5H${r - 5}q5 0 5-5V-13H${r + 5}"/><path class="ge-ink ge-thin" stroke-dasharray=".1 3.4" d="M-22 14.5H22"/>${it.diameter_mm
      ? `<path class="ge-ink ge-thin" d="M${-r} 27H${r}M${-r} 24.5v5M${r} 24.5v5"/><text y="37" text-anchor="middle" style="font-size:7px">${g(it.diameter_mm)} mm</text>` : ''}`);
  },
  screen(it) {
    const r = clamp(it.diameter_mm, 58), k = r / 29;
    return art(`<circle class="ge-ink ge-metal" r="${r}"/><circle class="ge-hole" r=".95"/>${[[4, 6], [8.5, 12], [13, 18], [17.5, 24], [22, 30], [26, 36]].map(([a, n]) => dots(a * k, n, .95)).join('')}`);
  },
  scale() {
    const last = [...state.rows].reverse().find(r => r.final_weight_g > 0);
    return art(`<rect class="ge-ink ge-metal" x="-34" y="-34" width="68" height="68" rx="9"/><rect class="ge-ink" x="-28" y="-28" width="56" height="40" rx="5"/><text y="27" text-anchor="middle" style="font-size:12px;font-weight:600;fill:var(--gm-text)">${last ? `${last.final_weight_g.toFixed(1)} g` : ''}</text>`);
  },
};

// --- the parts in use ---------------------------------------------------------------------------
const doseText = it => (it.dose_min_g && it.dose_max_g ? `${g(it.dose_min_g)} to ${g(it.dose_max_g)} g` : it.dose_min_g ? `from ${g(it.dose_min_g)} g` : it.dose_max_g ? `up to ${g(it.dose_max_g)} g` : '');
const LINES = {
  grinder(it) { const c = ground(state.rows); return [[it.burr_mm && `${g(it.burr_mm)} mm`, it.type, (it.burr_mm || it.type) && 'burrs'].filter(Boolean).join(' '), c.shots ? `${c.kg.toFixed(1)} kg ground in ${count(c.shots, 'shot')}` : '']; },
  basket: it => [doseText(it), count(shotsWith(state.rows, it).length, 'shot')],
  screen: it => [[it.diameter_mm && `${g(it.diameter_mm)} mm`, it.thickness_mm && `${g(it.thickness_mm)} mm thick`].filter(Boolean).join(', '), count(shotsWith(state.rows, it).length, 'shot')],
  scale(it) { const w = weightStops(state.rows); return [[it.resolution_g && `${g(it.resolution_g)} g steps`, it.connection].filter(Boolean).join(', '), w.shots.length ? `${Math.round(w.near / w.shots.length * 100)}% of shots within 0.5\u00a0g` : '']; },
};
function renderSetup() {
  $('setup').innerHTML = KINDS.map(K => {
    const it = inUse(K.kind);
    return `<button type="button" class="ge-part" data-kind="${K.kind}" aria-pressed="${K.kind === state.kind}"><span class="ge-art">${it ? ART[K.kind](it) : ''}</span><small>${esc(K.one[0].toUpperCase() + K.one.slice(1))}</small>
      <b class="${it ? '' : 'none'}">${it ? esc(it.name) : 'None in use'}</b><span class="ge-line">${it ? LINES[K.kind](it).filter(Boolean).map(l => `<span>${esc(l)}</span>`).join('') : ''}</span></button>`;
  }).join('');
}

// --- what the shots say -------------------------------------------------------------------------
const nums = s => `<span class="ge-nums"><span aria-label="${count(s.count, 'shot')}">${s.count}</span><span>${s.stars == null ? '–' : `${s.stars.toFixed(1)} ★`}</span><span>${s.tech == null ? '–' : Math.round(s.tech)}</span></span>`;
const cols = (first, second = '') => `<div class="ge-cols" aria-hidden="true"><span>${esc(first)}</span><span>${esc(second)}</span><span class="ge-nums"><span>Shots</span><span>Rating</span><span>Execution</span></span></div>`;
const line = (name, small, s, color = '') => `<div class="ge-item"${color ? ` style="--c:${color}"` : ''}><span class="ge-name">${color ? '<i></i>' : ''}${esc(name)}<small>${esc(small)}</small></span><span class="ge-strip"></span>${nums(s)}</div>`;

// The items of a kind to pick from; the shots only name baskets and puck screens
function chooser(K) {
  const named = K.kind in NOTE_KEY;
  return (named ? cols(K.one[0].toUpperCase() + K.one.slice(1), K.kind === 'basket' ? 'Its dose range, and the doses you used' : '') : '') + of(K.kind).map(it => {
    const s = sumUp(shotsWith(state.rows, it)), use = it.id === state.active[K.kind];
    return `<button type="button" class="ge-item" data-item="${esc(it.id)}" aria-pressed="${it.id === state.id}"><span class="ge-name">${esc(it.name)}<small class="${use ? 'use' : ''}">${use ? 'In use' : s.count ? esc(span(s)) : named ? 'Not used yet' : 'On the shelf'}</small></span><span class="ge-strip"></span>${named ? nums(s) : ''}</button>`;
  }).join('');
}

const strips = () => /** @type {any[]} */ ([...$('evidence').querySelectorAll('.ge-strip')]);
const EVIDENCE = {
  basket(K) {
    const list = of('basket'), axis = doseAxis(state.rows, list), doses = list.map(b => doseCounts(shotsWith(state.rows, b), b));
    const over = list.map((b, i) => ({ b, n: doses[i].filter(d => b.dose_max_g > 0 && d.value > b.dose_max_g).reduce((a, d) => a + d.count, 0) })).filter(o => o.n);
    const none = unnamed(state.rows, 'basket');
    $('evidence').innerHTML = chooser(K) + over.map(o => `<p class="ge-say"><b>${o.n} of ${count(shotsWith(state.rows, o.b).length, 'shot')}</b> in the ${esc(o.b.name)} had more than its ${g(o.b.dose_max_g)} g.</p>`).join('')
      + (none ? `<p class="ge-dim">${count(none, 'shot')} ${none === 1 ? 'names' : 'name'} no basket, so ${none === 1 ? 'it is' : 'they are'} not counted here.</p>` : '');
    if (!axis) return;
    const most = Math.max(1, ...doses.flat().map(d => d.count));
    strips().forEach((el, i) => {
      const b = list[i], W = Math.max(120, el.clientWidth), x = v => 8 + (v - axis[0]) / (axis[1] - axis[0]) * (W - 16), lo = b.dose_min_g || b.dose_max_g, hi = b.dose_max_g || b.dose_min_g;
      if (!lo && !doses[i].length) return;
      el.innerHTML = `<svg viewBox="0 0 ${W} 62" height="62" role="img" aria-label="${esc([lo && `Made for ${doseText(b)}`, doses[i].length ? `used with ${doses[i].map(d => `${g(d.value)} g in ${count(d.count, 'shot')}`).join(', ')}` : 'no dose yet'].filter(Boolean).join('; '))}">${lo
        ? `<rect x="${x(lo) - (lo === hi ? 4 : 0)}" y="34" width="${Math.max(8, x(hi) - x(lo))}" height="8" rx="4" fill="var(--gm-line-strong)"/>${lo === hi ? '' : `<text x="${x(lo)}" y="58" text-anchor="middle">${g(lo)}</text>`}<text x="${x(hi)}" y="58" text-anchor="middle">${g(hi)} g</text>` : ''}${doses[i].map(d => {
        const h = Math.max(4, d.count / most * 28);
        return `<rect x="${x(d.value) - 3.5}" y="${32 - h}" width="7" height="${h}" rx="2" fill="${d.out ? 'var(--gm-warn)' : 'var(--gm-cat-1)'}"/>`;
      }).join('')}</svg>`;
    });
  },
  grinder(K) {
    const lanes = grindLanes(state.rows, state.beans).slice(0, 8), speed = speeds(state.rows), most = Math.max(1, ...speed.map(s => s.count)), many = of('grinder').length > 1;
    $('evidence').innerHTML = (many || !inUse('grinder') ? chooser(K) : '') + (many ? '<p class="ge-dim">A shot does not say which grinder it used: the figures below are from all of them.</p>' : '')
      + (lanes.length ? cols('Coffee', 'Grind setting, a bigger dot is more shots') + lanes.map(l => { const v = l.settings.map(s => s.value), lo = Math.min(...v), hi = Math.max(...v);
        return line(l.name, lo === hi ? g(lo) : `${g(lo)} to ${g(hi)}, mostly ${usualGrind(l.rows) ?? '–'}`, sumUp(l.rows), coffeeColor(l.name)); }).join('') : '<p class="ge-dim">No shot has a grind setting yet: note it when you rate a shot.</p>')
      + (speed.length ? `<p class="ge-sub">Grinding speed</p><div class="ge-speed">${speed.map(s => `<span>${g(s.value)} rpm</span><i style="width:${s.count / most * 100}%"></i><span>${count(s.count, 'shot')}</span>`).join('')}</div>` : '');
    if (!lanes.length) return;
    const all = lanes.flatMap(l => l.settings.map(s => s.value)), lo = Math.floor(Math.min(...all) - 1), hi = Math.ceil(Math.max(...all) + 1);
    strips().slice(-lanes.length).forEach((el, i) => {
      const W = Math.max(120, el.clientWidth), x = v => 10 + (v - lo) / (hi - lo) * (W - 20), last = i === lanes.length - 1, H = last ? 48 : 30;
      el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${esc(lanes[i].settings.map(s => `${g(s.value)}: ${count(s.count, 'shot')}`).join(', '))}"><path class="ge-ink ge-thin" d="M10 15H${W - 10}"/>${lanes[i].settings.map(s =>
        `<circle cx="${x(s.value)}" cy="15" r="${Math.min(11, 3 + Math.sqrt(s.count) * 1.6)}" fill="${coffeeColor(lanes[i].name)}" fill-opacity=".85"/>`).join('')}${last ? [lo, Math.round((lo + hi) / 2), hi].map(v => `<text x="${x(v)}" y="45" text-anchor="middle">${v}</text>`).join('') : ''}</svg>`;
    });
  },
  screen(K) {
    const it = picked(), rows = it ? shotsWith(state.rows, it) : [], none = unnamed(state.rows, 'screen');
    const baskets = [...new Set(rows.map(r => String(r.notes?.basket || '').trim()))].sort((a, b) => Number(!a) - Number(!b));
    $('evidence').innerHTML = chooser(K) + (rows.length ? `<p class="ge-sub">Used with</p>${baskets.map(n => { const s = sumUp(rows.filter(r => String(r.notes?.basket || '').trim() === n)); return line(n || 'No basket noted', span(s), s); }).join('')}` : '')
      + (none ? `<p class="ge-dim">${count(none, 'shot')} ${none === 1 ? 'names' : 'name'} no puck screen, so ${none === 1 ? 'it is' : 'they are'} not counted here.</p>` : '');
  },
  scale(K) {
    const { shots, near } = weightStops(state.rows), many = of('scale').length > 1;
    $('evidence').innerHTML = (many || !inUse('scale') ? chooser(K) : '') + (shots.length
      ? `<p class="ge-dim">Each dot is a shot that stopped by weight: the cup against the weight its profile asked for.</p><div class="ge-chart"></div><p class="ge-say"><b>${near} of ${count(shots.length, 'shot')}</b> landed within 0.5 g.</p>${shots.some(s => Math.abs(s.off) > 3) ? '<p class="ge-dim">Shots more than 3 g off stand at the edge.</p>' : ''}`
      : '<p class="ge-dim">No shot has stopped by weight yet.</p>');
    const box = $('evidence').querySelector('.ge-chart');
    if (!box) return;
    const W = Math.max(240, box.clientWidth), H = 250, times = shots.map(s => Date.parse(s.row.timestamp_iso_utc)), t0 = Math.min(...times), t1 = Math.max(...times);
    const x = t => 50 + (t1 === t0 ? .5 : (t - t0) / (t1 - t0)) * (W - 62), y = v => 12 + (3 - Math.max(-3, Math.min(3, v))) / 6 * (H - 46);
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${near} of ${count(shots.length, 'shot')} within half a gram of the target"><rect x="50" y="${y(.5)}" width="${W - 62}" height="${y(-.5) - y(.5)}" rx="4" fill="var(--gm-sunken)"/>${[[3, '+3 g'], [0, 'target'], [-3, '−3 g']].map(([v, l]) =>
      `<path class="ge-ink ge-thin" d="M50 ${y(v)}H${W - 12}"/><text x="42" y="${y(v) + 4}" text-anchor="end">${l}</text>`).join('')}${shots.map((s, i) => `<circle cx="${x(times[i])}" cy="${y(s.off)}" r="4" fill="${s.near ? 'var(--gm-cat-1)' : 'var(--gm-warn)'}" fill-opacity=".8"><title>#${esc(s.row.id)}: ${s.off > 0 ? '+' : ''}${s.off} g</title></circle>`).join('')}<text x="50" y="${H - 6}">${day(t0)}</text>${t1 === t0 ? '' : `<text x="${W - 12}" y="${H - 6}" text-anchor="end">${day(t1)}</text>`}</svg>`;
  },
};
const TITLE = { grinder: 'Where your coffees landed', basket: 'Your baskets', screen: 'Your puck screens', scale: 'How close the cup lands' };
function renderEvidence() {
  const K = KINDS.find(k => k.kind === state.kind);
  $('kindTitle').textContent = of(K.kind).length ? TITLE[K.kind] : K.title;
  $('addBtn').textContent = `Add ${K.one}`;
  $('addBtn').dataset.kind = K.kind;
  if (!of(K.kind).length) $('evidence').innerHTML = `<p class="empty">No ${esc(K.one)} yet.</p>`;
  else if (state.shotsError) $('evidence').innerHTML = `${chooser(K)}<p class="note error">Could not load the shots: ${esc(state.shotsError)}</p>`;
  else EVIDENCE[K.kind](K);
}

// --- the picked item's own data -------------------------------------------------------------------
function renderOne() {
  const it = picked(), box = $('one');
  box.hidden = !it;
  if (!it) return;
  const K = KINDS.find(k => k.kind === it.kind), use = it.id === state.active[it.kind], id = esc(it.id);
  const facts = K.fields.filter(f => it[f.k] != null && it[f.k] !== '').map(f => { const unit = f.label.match(/\((.+)\)$/); return [f.label.replace(/ \(.+\)$/, ''), `${f.num ? g(it[f.k]) : it[f.k]}${unit ? ` ${unit[1]}` : ''}`]; });
  box.innerHTML = `<div class="ge-head"><h2>${esc(it.name)}</h2><span class="ge-state${use ? ' use' : ''}">${use ? 'In use' : 'On the shelf'}</span></div>
    <dl class="ge-facts">${facts.map(([l, v]) => `<div><dt>${esc(l)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
    <h3>Notes for the AI</h3>${it.ai_notes ? `<p class="ge-notes">${esc(it.ai_notes)}</p>` : ''}<p class="ge-dim">${it.ai_notes ? 'Sent with your AI questions only while this one is in use, never to the GaggiMate.' : 'None yet. Edit it to tell the AI what it fits and how it behaves.'}</p>
    <div class="ge-acts">${use ? '' : `<button class="btn primary" type="button" data-act="use" data-kind="${it.kind}" data-id="${id}">Use this</button>`}<button class="btn" type="button" data-act="edit" data-id="${id}">Edit</button><button class="btn" type="button" data-act="delete" data-id="${id}">Delete</button></div>`;
}

function render() {
  if (!picked()) state.id = (inUse(state.kind) || of(state.kind)[0])?.id || '';
  slots = coffeeSlots(state.rows, state.beans);
  renderSetup(); renderEvidence(); renderOne();
}

async function load() {
  try { const store = await api('/api/equipment'); state.items = store.items || []; state.active = store.active || {}; say(''); } catch (e) { say(`Could not load the gear: ${e.message}`, 'error'); }
  render();
}
async function loadShots() {
  try {
    const [insights, beans] = await Promise.all([api('/api/insights'), api('/api/beans').catch(() => [])]);
    state.rows = insights.shots || [];
    state.beans = Array.isArray(beans) ? beans : beans.beans || [];
  } catch (e) { state.shotsError = e.message; }
  render();
  const byFile = new Map(state.rows.map(r => [r.file, r]));
  await scoreShots(state.rows, {
    onScore: (file, score) => { const r = byFile.get(file); if (r) { r.tech_score = score; r.scored = true; } },
    onProgress: (done, total) => { $('scoreStatus').textContent = done < total ? `Working out the execution score of each shot (only once): ${done} of ${total}…` : ''; },
    onBatch: render,
  });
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
  try { const saved = await post('/api/equipment/items', body); state.kind = editing.kind; state.id = (saved.item || saved).id || ''; $('itemDialog').close(); await load(); }
  catch (err) { $('itemError').textContent = err.message; }
});

document.addEventListener('click', async e => {
  const b = /** @type {any} */ (e.target).closest('button');
  if (!b) return;
  if (b.dataset.kind && !b.dataset.act) {
    if (state.kind !== b.dataset.kind) { state.kind = b.dataset.kind; state.id = state.active[state.kind] || ''; }
    render();
    return $('setup').querySelector(`[data-kind="${state.kind}"]`).focus({ preventScroll: true });
  }
  if (b.dataset.item) {
    state.id = b.dataset.item;
    render();
    return [...$('evidence').querySelectorAll('[data-item]')].find(x => /** @type {any} */ (x).dataset.item === state.id)?.focus({ preventScroll: true });
  }
  const it = state.items.find(i => i.id === b.dataset.id);
  try {
    if (b.dataset.act === 'add') return openItem(b.dataset.kind, null);
    if (b.dataset.act === 'edit' && it) return openItem(it.kind, it);
    if (b.dataset.act === 'use') { await post('/api/equipment/active', { kind: b.dataset.kind, id: b.dataset.id }); return load(); }
    if (b.dataset.act === 'delete' && it) {
      if (!await gmConfirm({ title: `Delete this ${it.kind === 'screen' ? 'puck screen' : it.kind}?`, body: `"${it.name}" is removed from your gear. This cannot be undone.`, confirm: 'Delete', danger: true })) return;
      await api(`/api/equipment/items/${encodeURIComponent(it.id)}`, { method: 'DELETE' });
      return load();
    }
  } catch (err) { await load(); say(err.message, 'error'); }
});

// Import JSON: a file with a list of items ([...] or {"items": [...]}), each with a kind and its fields; nothing is written on an error
$('importBtn').addEventListener('click', () => $('importFile').click());
$('importFile').addEventListener('change', async e => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    const r = await post('/api/equipment/import', Array.isArray(data) ? { items: data } : data);
    await load();
    say(`Imported ${r.added} item${r.added === 1 ? '' : 's'}${r.skipped ? `, ${r.skipped} already here (skipped)` : ''}.`, 'ok');
  } catch (err) { say(`Import failed: ${err instanceof SyntaxError ? 'that is not a JSON file' : err.message}`, 'error'); }
});

let width = 0;   // the drawings are as wide as their panel: again on a new width
new ResizeObserver(() => { const w = $('main').clientWidth; if (w !== width) { width = w; if (state.items.length) renderEvidence(); } }).observe($('main'));

load().then(loadShots);
