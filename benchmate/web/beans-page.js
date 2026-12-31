// @ts-check
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const DAY = 86400000;
const DEFAULT_DOSE = 18;
// the grams one shot of this coffee takes: the owner's own dose, else the last one logged; never the roaster's recipe
const myDose = b => +b.my_dose_g || lastDoseG(b) || DEFAULT_DOSE;
let CURRENCY = '';  // Settings -> BenchMate: the currency of a price that has none
let META = { countries: [], species: [], roast_labels: [], base_processes: [], fermentations: [], process_suggestions: [], variety_suggestions: [] };
let BEANS = [];
let editing = null;   // working copy of the bean in the editor
let undoState = null;

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
  return data;
}
const setStatus = text => { $('status').textContent = text || ''; };
const failed = text => { setStatus(text); window.gmToast(text, $('status')); };

// ---------------------------------------------------------------- stock maths
const today = () => new Date(new Date().toDateString());
// the stock rules (bags, what is left, taking a dose, freshness, the ratio): inventory.js, tested in tests/run-tests.mjs
const { isoDay, round1, used, left, liveBags, activeBag, stockLeft, stockTotal, hasBags, inStock, roastDate, roastAgeDays, waitingNote,
  freshness, freshText, LANE_DAYS, stockGroup, correctUsage, parseRatio, fmtRatio, recipeText } = GaggiMateInventory;
const ICONS = {
  edit: '<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#edit"/></svg>',
  hide: '<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#hide"/></svg>',
  show: '<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#read"/></svg>',
};
const ageText = days => days == null ? '' : days < 0 ? 'roast date in the future' : days === 0 ? 'roasted today' : days === 1 ? '1 day old' : `${days} days old`;
const shortDay = d => new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const fmtDay = iso => new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { year: 'numeric', month: 'short', day: 'numeric' });
// Windows has no flag emoji (it would print the bare letters), so flags are shown elsewhere only.
const FLAGS = !/Windows/.test(navigator.userAgent);
const flag = name => {
  if (!FLAGS) return '';
  const code = META.countries.find(c => c.name.toLowerCase() === String(name).toLowerCase())?.code;
  return code ? String.fromCodePoint(...[...code].map(ch => 127397 + ch.charCodeAt(0))) : '';
};
const grams = g => g >= 1000 ? `${(g / 1000).toFixed(g >= 10000 ? 0 : 1)} kg` : `${Math.round(g)} g`;
// What one dose costs: from the bag in use when it has its own price, else the coffee's price for the pack (Pack size, else that bag's weight).
function doseCost(bean, dose) {
  const bag = activeBag(bean), own = +bag?.price > 0 && +bag?.weight_g > 0;
  const price = own ? +bag.price : +bean.price, pack = own ? +bag.weight_g : +bean.pack_weight_g || +bag?.weight_g;
  if (!(price > 0) || !(pack > 0) || !(dose > 0)) return '';
  const cost = price / pack * dose;
  const text = cost.toLocaleString('en-US', { maximumFractionDigits: cost >= 100 ? 0 : 2, minimumFractionDigits: cost >= 100 ? 0 : 2 });
  const currency = bean.currency || CURRENCY;  // a price without its own currency: the one in Settings
  return `${text}${currency ? ` ${currency}` : ''}`;
}

// ---------------------------------------------------------------- list
// The groups of the list, in this order: what is being drunk, what waits, the rest. Within a group the oldest roast comes first (drink it first), the finished ones by rating.
const GROUPS = [['open', 'Open now'], ['waiting', 'Waiting, unopened'], ['loose', 'No bags tracked'], ['finished', 'Finished, best first'], ['hidden', 'Hidden from stock']];
const byName = (a, b) => (a.name || '').localeCompare(b.name || '');
const byAge = (a, b) => (roastAgeDays(b) ?? -1) - (roastAgeDays(a) ?? -1) || byName(a, b);
const byRating = (a, b) => (b.my_rating ?? -1) - (a.my_rating ?? -1) || byName(a, b);
function grouped() {
  const q = $('search').value.trim().toLowerCase();
  const rows = BEANS.filter(b => !q || [b.name, b.roaster, b.region, b.farm, b.producer, b.variety, b.process, b.roast, b.notes,
    ...(b.origins || []).map(o => o.country), ...(b.tasting_notes || [])].join(' ').toLowerCase().includes(q));
  return GROUPS.map(([key, title]) => ({ key, title, rows: rows.filter(b => stockGroup(b) === key).sort(key === 'finished' ? byRating : key === 'open' || key === 'waiting' ? byAge : byName) }))
    .filter(g => g.rows.length);
}

function renderSummary() {
  const active = BEANS.filter(b => b.enabled !== false);
  const stocked = active.filter(b => hasBags(b) && stockLeft(b) > 0);
  const total = stocked.reduce((s, b) => s + stockLeft(b), 0);
  const peak = stocked.filter(b => freshness(roastAgeDays(b))?.cls === 'good').length;
  // with nothing in stock it says so instead of showing zeros
  $('sumLine').innerHTML = !stocked.length ? (active.some(b => !hasBags(b)) ? 'No bagged coffee in stock.' : 'No coffee in stock.')
    : `<b>${esc(grams(total))}</b> of coffee, about <b title="Counted with each coffee's own dose">${stocked.reduce((s, b) => s + Math.floor(stockLeft(b) / myDose(b)), 0)}</b> double shots. ${peak ? `<b>${peak}</b> of ${stocked.length} at peak.` : 'None at peak.'}`;
}

// Shown values in one form: an altitude as "2100–2300 m", the process as the generator's base process with the
// roaster's own words beside it when they don't say it ("Washed (mosott)")
const fold = s => String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase();
function fmtAltitude(v) {
  const t = String(v || '').trim().replace(/\s*[-–—]\s*/g, '–').replace(/\s*(m\.?\s*a\.?\s*s\.?\s*l\.?|masl|m)$/i, '');
  return /^[\d.,–\s]+$/.test(t) && t ? `${t} m` : String(v || '').trim();
}
function processText(b) {
  const raw = String(b.process || '').trim(), base = b.base_process || '';
  if (!base || !raw) return raw || base;
  return fold(raw).includes(fold(base)) ? raw : `${base} (${raw})`;
}
// The newest dose taken from any bag: from a rated shot (Viewer, Telegram bot) or by hand (an older entry)
function lastDose(b) {
  let last = null;
  for (const bag of b.bags || []) for (const u of bag.usage || []) if (+u.g > 0 && !u.adj && (!last || String(u.at) > String(last.at))) last = u;
  return last;
}

// a dose that ran over into the next bag is two rows of one shot: together they are the dose
function lastDoseG(b) {
  const last = lastDose(b);
  return last && (b.bags || []).flatMap(bag => bag.usage || []).filter(u => !u.adj && u.at === last.at && u.shot === last.shot).reduce((s, u) => s + +u.g, 0);
}

const ASPECTS = ['acidity', 'body', 'sweetness', 'bitterness', 'aftertaste', 'balance'];
const openTaste = new Set();   // the coffees whose "Taste details" fold is open (the coffee is redrawn after every save)
function ratingRow(b, part = 'rate') {
  const mine = Number.isInteger(b.my_rating) ? b.my_rating : null;
  const asp = b.my_aspects || {};
  const dots = Array.from({ length: 10 }, (_, i) => `<button type="button" class="rate-dot" data-act="rate" data-v="${i + 1}" aria-pressed="${mine === i + 1}" aria-label="Rate ${i + 1} of 10" title="${mine === i + 1 ? 'Clear the rating' : `Rate ${i + 1} of 10`}">${i + 1}</button>`).join('');
  const opts = v => `<option value="">–</option>${Array.from({ length: 10 }, (_, i) => `<option value="${i + 1}"${v === i + 1 ? ' selected' : ''}>${i + 1}</option>`).join('')}`;
  if (part === 'rate') return `<div class="rate" role="group" aria-label="My rating of ${esc(b.name)}"><span class="rate-label">My rating, 1 to 10</span><div class="rate-dots">${dots}</div></div>`;
  return `<details class="more taste" data-id="${esc(b.id)}"${openTaste.has(b.id) ? ' open' : ''}><summary>Taste details</summary>
      <p class="taste-hint">How strong you find it (10 = very acidic, very full, very sweet, very bitter), not how good it is. Leave empty what you did not notice.</p>
      <div class="taste-grid">${ASPECTS.map(k => `<label>${k[0].toUpperCase() + k.slice(1)}<select data-aspect="${k}">${opts(Number.isInteger(asp[k]) ? asp[k] : null)}</select></label>`).join('')}</div></details>`;
}

// ---- flavour wheel (flavor-wheel.js, flavor-match.js; read only: nothing is requested, nothing is written)
const flavourButton = b => {
  if (!window.gmFlavor || !(b.tasting_notes || []).length) return '';
  const { matchNotes, litIds, wheelSvg } = window.gmFlavor;
  const lit = litIds(matchNotes(b.tasting_notes).matched);
  return `<button type="button" class="wheel-btn" data-act="wheel" aria-label="Open the flavour wheel of ${esc(b.name)}" title="Flavour wheel">${wheelSvg({ size: 112, lit, labels: 'none', interactive: false })}</button>`;
};
let wheelBean = null, wheelPick = '', wheelOpener = null, wheelLang = 'en';    // the dialog always opens in English; the switch is for this visit only
const levelWord = l => (l === 2 ? 'group' : l === 1 ? 'family' : '');   // a match above a note says so: the wheel does not name the note
const pathOf = id => window.gmFlavor.crumbs(id, undefined, wheelLang).slice(1).map(c => c.name).join(' › ');
function showDetail() {
  const box = $('wheelDetail');
  if (!wheelPick) { box.innerHTML = '<p class="hint">Pick a note on the wheel or in the list to see where it sits.</p>'; return; }
  const { findNode, cardHtml, toneVar } = window.gmFlavor, node = findNode(wheelPick);
  box.innerHTML = cardHtml({ node, path: pathOf(wheelPick), lang: wheelLang, tone: node ? toneVar(node) : '' });
}
function drawWheel(focusSel = null) {
  const { matchNotes, litIds, wheelSvg, crumbs } = window.gmFlavor;
  const { matched, unmatched } = matchNotes(wheelBean.tasting_notes);
  $('wheelTitle').textContent = `Flavour wheel · ${wheelBean.name}`;
  $('wheelChart').dataset.view = 'zoomed';   // the wheel is round: every wedge carries its name inside (as on the Lexicon page), nothing is named beside it
  $('wheelChart').innerHTML = wheelSvg({ lit: litIds(matched), pick: wheelPick, labels: 'full', lang: wheelLang, inside: true, dimRest: true });   // the whole wheel in colour; the matches and the pick keep it, the rest steps back
  const trail = crumbs(wheelPick, undefined, wheelLang);
  $('wheelCrumbs').innerHTML = trail.map((c, i) => `<button type="button" class="crumb" data-focus="${esc(c.id)}"${i === trail.length - 1 ? ' aria-current="true"' : ''}>${esc(c.name)}</button>`).join('<span aria-hidden="true"> › </span>');
  $('wheelList').innerHTML = matched.map(m => `<li><button type="button" class="wheel-row" data-id="${esc(m.id)}"><b>${esc(m.note)}</b><span>${esc(pathOf(m.id))}${levelWord(m.level) ? ` · <i>${levelWord(m.level)}</i>` : ''}</span></button></li>`).join('');
  $('wheelRest').innerHTML = (matched.length ? '' : '<p class="hint">None of the notes is on the wheel yet.</p>')
    + (unmatched.length ? `<h4>Not on the wheel</h4><div class="tags">${unmatched.map(n => `<span class="tag">${esc(n)}</span>`).join('')}</div>` : '');
  $('wheelDialog').querySelectorAll('[data-lang]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.lang === wheelLang)));
  showDetail();
  if (focusSel) $('wheelDialog').querySelector(focusSel)?.focus();   // the pressed wedge, crumb or row was replaced: the focus goes to its successor, not to the page
}
function openWheel(bean, opener) {
  if (!window.gmFlavor) return;
  wheelBean = bean; wheelPick = ''; wheelOpener = opener || null; wheelLang = 'en';
  drawWheel();
  $('wheelDialog').showModal();
}
{
  const dlg = $('wheelDialog');
  const pickWedge = id => { wheelPick = id; drawWheel(`path[data-id="${CSS.escape(id)}"]`); };   // a pick lights its way down; the wheel stays whole
  dlg.addEventListener('click', e => {
    if (e.target === dlg) return dlg.close();                                  // a tap on the backdrop
    const lang = e.target.closest('[data-lang]');
    if (lang) { wheelLang = lang.dataset.lang === 'hu' ? 'hu' : 'en'; return drawWheel(); }
    const crumb = e.target.closest('.crumb');
    if (crumb) { wheelPick = crumb.dataset.focus; return drawWheel('.crumb[aria-current="true"]'); }
    const row = e.target.closest('.wheel-row');
    if (row) { wheelPick = row.dataset.id; drawWheel(`.wheel-row[data-id="${CSS.escape(row.dataset.id)}"]`); return; }
    const wedge = e.target.closest('path[data-id]');
    if (wedge) pickWedge(wedge.dataset.id);
  });
  dlg.addEventListener('keydown', e => {
    const wedge = e.target.closest?.('path[data-id]');
    if (wedge && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); pickWedge(wedge.dataset.id); }
  });
  dlg.addEventListener('close', () => { const opener = wheelOpener; wheelOpener = null; opener?.focus(); });
}
document.addEventListener('gm-flavor-ready', () => { if (BEANS.length) render(); });   // (not before the library has loaded: render() would say it is empty)
// ---- end flavour wheel

// The water that suits the coffee (web/water-recipes.js): a small fold-out, the pick first, then why and the grams; a taste suggestion only
function waterCard(b) {
  if (!window.gmWater) return '';
  const { suggestWater, recipe } = window.gmWater, s = suggestWater(b), r = recipe(s.id), alt = s.alt && recipe(s.alt);
  const line = x => `${x.id} · ${x.name} (GH ${x.gh} / KH ${x.kh})`;
  return `<details class="more water"><summary>Water: ${esc(line(r))}</summary>
    <p>${esc(s.why[0].toUpperCase() + s.why.slice(1))}.</p>
    <p>For 5 L of distilled water: <b>${r.epsom.toFixed(2)} g</b> Epsom salt + <b>${r.soda.toFixed(2)} g</b> baking soda.${alt ? ` If it tastes flat or sharp, try <b>${esc(line(alt))}</b>.` : ''}</p>
    <p class="hint">A taste suggestion, not a rule. <a href="coffee-water.html">How to make it and what to watch</a></p>
  </details>`;
}

// The freshness lane: days after roast on one scale, the peak (day 7 to 35) marked
const lanePct = d => 100 * d / LANE_DAYS;
const lane = d => `<div class="lane" role="img" aria-label="Day ${d} after roast; the peak is day 7 to 35"><i style="left:${lanePct(7)}%;width:${lanePct(28)}%"></i><u style="left:${Math.min(98.5, Math.max(1.5, lanePct(d)))}%"></u></div>`;
const laneDays = b => { const d = roastAgeDays(b); return stockLeft(b) > 0 && d != null && d >= 0 ? d : null; };
// a picture that cannot be loaded leaves the bean pictogram under it
const picture = (b, cls) => `<span class="bean-pic ${cls}"><svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#bean"/></svg>${b.image ? `<img src="${esc(b.image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">` : ''}</span>`;

function beanRow(b) {
  const d = laneDays(b), word = d == null ? '' : freshness(d).text.split(' · ')[0].toLowerCase();
  const figure = stockLeft(b) > 0 ? `<b>${esc(grams(stockLeft(b)))}</b><small>${d == null ? 'no roast date' : `day ${d}, ${word === 'peak' ? 'at peak' : word}`}</small>`
    : Number.isInteger(b.my_rating) ? `<b>${b.my_rating} / 10</b><small>my rating</small>` : '<small>not rated</small>';
  return `<button class="bean-row" type="button" data-id="${esc(b.id)}" aria-current="${b.id === chosen}">${picture(b, 'small')}
    <span class="br-name"><b>${esc(b.name)}</b><small>${esc(b.roaster || '')}</small></span><span class="br-fig">${figure}</span>${d == null ? '' : lane(d)}</button>`;
}

// The last shots pulled with this coffee, from the server's shot list (its saved scores and small curves)
function lastShots(b) {
  if (!SHOTS) return `<p class="hint">${shotsError ? `The shots could not be read: ${esc(shotsError)}` : 'Reading the shots…'}</p>`;
  const mine = SHOTS.of(b), scored = mine.filter(r => Number.isFinite(r.tech_score));
  if (!mine.length) return '<p class="hint">Not pulled yet. The first shot you rate with this coffee appears here.</p>';
  const avg = scored.length ? Math.round(scored.reduce((sum, r) => sum + r.tech_score, 0) / scored.length) : null;
  return `<p class="hint">${mine.length} in all${avg == null ? '' : `, average execution score ${avg}`}</p><div class="bean-shots">${mine.slice(0, 6).map(r => `<a class="bean-shot" href="shot-viewer.html?shot=${encodeURIComponent(r.file)}">
      <span class="bs-top">#${esc(globalThis.gmShotNo?.(r.id) ?? r.id)}<b title="Execution score">${Number.isFinite(r.tech_score) ? Math.round(r.tech_score) : '–'}</b></span>${SHOTS.curve(r)}
      <span>${r.dose_g ?? '–'} → ${r.final_weight_g > 0 ? (+r.final_weight_g).toFixed(1) : '–'} g</span><span>${Math.round(r.duration_s || 0)} s · grind ${esc(r.grind || '–')}</span><span>${r.timestamp_iso_utc ? esc(shortDay(r.timestamp_iso_utc)) : ''}</span></a>`).join('')}</div>`;
}

const tile = (label, value, unit = '', note = '') => `<div class="fig"><span>${label}</span><b>${value}${unit ? `<small>${unit}</small>` : ''}</b>${note ? `<em>${note}</em>` : ''}</div>`;
function beanCard(b) {
  const origins = (b.origins || []).map(o => `<span>${flag(o.country)} ${esc(o.country)}${o.percent != null ? ` ${esc(o.percent)}%` : ''}</span>`).join('');
  const l = stockLeft(b), days = laneDays(b), live = liveBags(b), dose = myDose(b);
  const last = lastDose(b);
  const bagText = bag => `${grams(left(bag))} of ${grams(+bag.weight_g || 0)}, ${bag.status === 'open' ? `opened${bag.opened_at ? ` ${shortDay(bag.opened_at)}` : ''}` : 'unopened'}`;
  const facts = [
    b.region && ['Region', b.region], (b.process || b.base_process) && ['Process', processText(b)], b.variety && ['Variety', b.variety],
    b.altitude && ['Altitude', fmtAltitude(b.altitude)], b.roast && ['Roast', b.roast], b.farm && ['Farm', b.farm], b.producer && ['Producer', b.producer],
    hasBags(b) && ['Bags', live.length ? live.map(bagText).join('; ') : `${b.bags.length} finished`],
    days == null && roastDate(b) && ['Roasted', fmtDay(roastDate(b))],
    last && ['Last dose', `${last.shot != null ? `shot #${globalThis.gmShotNo?.(last.shot) ?? last.shot}` : 'by hand'}, ${shortDay(String(last.at).slice(0, 10))}`],
  ].filter(Boolean).map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('');
  const badges = [];
  if (b.roast_profile) badges.push(`<span class="badge">${esc(b.roast_profile[0].toUpperCase() + b.roast_profile.slice(1))}</span>`);
  if ((b.origins || []).length > 1) badges.push('<span class="badge">Blend</span>');
  if (b.decaf) badges.push('<span class="badge">Decaf</span>');
  if (b.category === 'specialty') badges.push(`<span class="badge good">Specialty${b.score ? ` · ${esc(b.score)}` : ''}</span>`);
  if (b.enabled === false) badges.push('<span class="badge warn">Hidden from stock</span>');
  // under a fifth left it says so in words
  const waiting = live.length - 1;
  const note = l > 0 && l < 0.2 * stockTotal(b) ? '<span class="low-note">running low</span>' : waiting > 0 ? `+${waiting} bag${waiting > 1 ? 's' : ''} waiting${waitingNote(b)}` : '';
  const [cost, ...currency] = doseCost(b, dose).split(' ');
  const rated = Number.isInteger(b.my_rating);
  const figs = [
    ...(l > 0 ? [tile('Left', esc(grams(l)), '', note), tile('Enough for', Math.floor(l / dose), `shots of ${dose} g`)]
      : [tile('Left', hasBags(b) ? '0 g' : '–', hasBags(b) ? '' : 'no bags tracked, add one in Edit'), tile('Shots pulled', `<span id="shotsPulled">${SHOTS ? SHOTS.of(b).length : '–'}</span>`)]),
    tile('One double shot', cost ? esc(cost) : '–', cost ? esc(currency.join(' ')) : 'no price'),
    tile('My rating', rated ? b.my_rating : '–', rated ? '/ 10' : 'not rated'),
  ].join('');
  const recipe = recipeText(b.brew);
  const marks = ASPECTS.filter(k => Number.isInteger(b.my_aspects?.[k]));
  const hidden = b.enabled === false;
  return `<article class="bean panel" data-id="${esc(b.id)}">
    <button class="btn bean-back" data-act="back" type="button">‹ All coffees</button>
    <header class="bean-hero">${picture(b, 'big')}<div class="bean-title"><div class="origin">${origins || 'Origin not set'}</div>
      <h2>${esc(b.name)}</h2><div class="roaster">${esc(b.roaster || '')}</div>${beanLink(b.url, hasBags(b) && l <= 0)}${badges.length ? `<div class="badges">${badges.join('')}</div>` : ''}</div>
      <div class="bean-actions"><button class="btn" data-act="profile" type="button" title="Open the profile generator with this bean">Create profile</button>
      <button class="btn icon" data-act="edit" type="button" title="Edit" aria-label="Edit ${esc(b.name)}">${ICONS.edit}</button>
      <button class="btn icon" data-act="toggle" type="button" title="${hidden ? 'Show: back in stock' : 'Hide from stock (not deleted)'}" aria-label="${hidden ? 'Show' : 'Hide'}">${hidden ? ICONS.show : ICONS.hide}</button></div></header>
    ${days == null ? '' : `<section class="fresh"><div class="fresh-head"><b>${esc(freshText(days))}</b><span>Roasted ${esc(fmtDay(roastDate(b)))}, day ${days}</span></div>${lane(days)}
      <div class="scale" aria-hidden="true"><span style="left:${lanePct(7)}%">day 7</span><span style="left:${lanePct(35)}%">day 35</span><span>${LANE_DAYS}+</span></div></section>`}
    <div class="figs">${figs}</div>
    <div class="bean-pair">
      <div><section><h3>Recipe</h3>${recipe ? `<div class="recipe">${recipe.split(' · ').map(part => `<b>${esc(part)}</b>`).join('')}</div>` : '<p class="hint">No recipe saved yet. Add one in Edit.</p>'}
        ${waterCard(b)}</section>
        ${facts ? `<section><h3>About the bean</h3><dl class="facts">${facts}</dl></section>` : ''}</div>
      <section><h3>Taste</h3>${(b.tasting_notes || []).length ? `<div class="taste-row">${flavourButton(b)}<div class="tags">${b.tasting_notes.map(n => `<span class="tag">${esc(n)}</span>`).join('')}</div></div>` : '<p class="hint">No tasting notes.</p>'}
        ${ratingRow(b)}
        ${marks.length ? `<div class="marks">${marks.map(k => `<span>${k[0].toUpperCase() + k.slice(1)}</span><u><i style="width:${10 * b.my_aspects[k]}%"></i></u><b>${b.my_aspects[k]}</b>`).join('')}</div>` : ''}
        ${ratingRow(b, 'taste')}</section>
    </div>
    <section><h3>Last shots</h3><div id="lastShots">${lastShots(b)}</div>
      <details class="more working" data-working="${esc(b.id)}"><summary>What works</summary><div class="wk-body"></div></details></section>
  </article>`;
}

// ---------------------------------------------------------------- world map (world-map.js)
let HOME = null;  // Settings -> BenchMate: {country, city, lat, lon}
let mapKey = null;
// Redrawn only when the origins, the stock or your location changed, so a search keeps the zoom.
function renderMap(force = false) {
  const beans = BEANS.filter(b => b.enabled !== false);
  const key = JSON.stringify([HOME, beans.map(b => [b.id, b.name, b.roaster, (b.origins || []).map(o => o.country), inStock(b)])]);
  if (!force && key === mapKey) return;
  mapKey = key;
  import('./world-map.js')
    .then(m => m.renderWorldMap($('worldMap'), { beans, countries: META.countries, inStock, home: HOME, onPick: pickCountry }))
    .catch(e => { $('worldMap').querySelector('.wm-hint').textContent = `The map could not be drawn: ${e.message}`; });
}
// A country on the map or its chip: the list shows its coffees (the Search box holds the country's name). *Show all* on the map card clears it; so does typing something else.
let picked = '';
function pickCountry(name) {
  picked = name;
  $('search').value = name;
  renderList();
  $('search').scrollIntoView({ behavior: 'smooth', block: 'center' });
}
function syncShowAll() {
  if ($('search').value.trim().toLowerCase() !== picked.toLowerCase()) picked = '';
  $('wmPick').hidden = !picked;
  if (picked) $('wmPicked').textContent = `Showing coffees from ${picked}`;
}
$('wmShowAll').addEventListener('click', () => { $('search').value = ''; renderList(); });
document.addEventListener('gm-location-saved', e => { HOME = e.detail?.location || null; renderMap(true); });

// ---- the list, and the chosen coffee beside it. On a phone (upright or sideways) the coffee is a screen of its own: opening it adds a history entry,
// so Back, the iPhone's swipe and ‹ All coffees return to the list, where it was left.
const side = matchMedia('(min-width:761px) and (min-height:501px)');   // as beans.css
let chosen = history.state?.bean ?? null, listScroll = 0, hiddenOpen = false;
history.scrollRestoration = 'manual';
function setReading(on) { $('main').classList.toggle('reading', on); }   // only the phone's styles look at it
function openBean(id) {
  chosen = id;
  renderDetail();
  $('rows').querySelectorAll('.bean-row').forEach(r => r.setAttribute('aria-current', String(/** @type {HTMLElement} */ (r).dataset.id === id)));
  if (side.matches) { history.replaceState({ bean: id }, ''); if ($('beans').getBoundingClientRect().top < 0) $('beans').scrollIntoView(); return; }
  listScroll = window.scrollY;
  history.pushState({ bean: id, pushed: true }, '');
  setReading(true);
  window.scrollTo(0, 0);
  $('beans').querySelector('.bean-back').focus({ preventScroll: true });
}
function showList() {
  setReading(false);
  if (side.matches) return;
  window.scrollTo(0, listScroll);
  $('rows').querySelector('[aria-current="true"]')?.focus({ preventScroll: true });
}
function closeBean() {
  if (history.state?.pushed) { history.back(); return; }   // the list is right behind: popstate shows it
  history.replaceState(null, '');
  showList();
}
window.addEventListener('popstate', () => {
  const id = history.state?.bean;
  if (id && BEANS.some(b => b.id === id)) { chosen = id; render(); setReading(true); window.scrollTo(0, 0); } else showList();
});

function renderList() {
  syncShowAll();
  const groups = grouped(), searching = $('search').value.trim() !== '';
  $('rows').innerHTML = groups.map(g => {
    const rows = g.rows.map(beanRow).join('');
    return g.key === 'hidden' ? `<details class="more hidden-beans"${hiddenOpen || searching ? ' open' : ''}><summary>${g.title} (${g.rows.length})</summary><div class="bean-rows">${rows}</div></details>`
      : `<h2>${g.title}</h2><div class="bean-rows">${rows}</div>`;
  }).join('') || '<p class="hint">No coffee matches.</p>';
}
function renderDetail() {
  const bean = BEANS.find(b => b.id === chosen);
  $('beans').innerHTML = bean ? beanCard(bean) : '';
  if (bean) scoreShotsOf(bean);
}
function render() {
  const none = BEANS.length === 0;   // an empty library: only the message and New bean (no advice or map yet)
  $('emptyLibrary').hidden = !none;
  $('twoPane').hidden = none;
  $('sumLine').hidden = none;
  $('advicePanel').hidden = none;
  $('worldMap').hidden = none;
  if (!$('worldMap').dataset.init) { $('worldMap').dataset.init = '1'; $('worldMap').open = matchMedia('(min-width:961px)').matches; }   // open on a wide screen, closed on a phone; the choice stays while the page is open
  if (!BEANS.some(b => b.id === chosen)) {   // nothing chosen yet, or it was deleted: the first one that is in use
    chosen = GROUPS.map(([key]) => BEANS.filter(b => stockGroup(b) === key).sort(key === 'finished' ? byRating : byAge)[0]).find(Boolean)?.id ?? null;
    if ($('main').classList.contains('reading')) closeBean();
  }
  renderSummary();
  renderMap();
  renderList();
  renderDetail();
}

// The shot list is read once, after the library: a coffee's own shots by the Insights page's rule, the curve as in the Viewer's list
let SHOTS = null, shotsError = '';
async function loadShots() {
  try {
    const [rows, engine, table] = await Promise.all([api('/api/shots'), import('./insights-engine.js'), import('./shots/shot-table.js')]);
    const newest = rows.filter(r => !r.deleted && !r.test).reverse();   // the server lists the oldest first
    SHOTS = { of: bean => newest.filter(r => engine.beanForShot({ notes: { beanType: r.coffee } }, BEANS)?.id === bean.id), curve: table.signatureHtml };
  } catch (e) { shotsError = e.message; }
  drawShots();
}
function drawShots() {
  const bean = BEANS.find(b => b.id === chosen);
  if (!bean || !$('lastShots')) return;
  $('lastShots').innerHTML = lastShots(bean);
  if (SHOTS && $('shotsPulled')) $('shotsPulled').textContent = String(SHOTS.of(bean).length);
  scoreShotsOf(bean);
}
// This coffee's shots without an execution score yet: worked out as on the Viewer's list and kept on this server; one run after the other (*What works* does the same)
function scoreShotsOf(bean) {
  const todo = SHOTS ? SHOTS.of(bean).filter(r => r.score_key && !r.scored) : [];
  if (!todo.length) return;
  todo.forEach(r => { r.scored = true; });   // asked for once
  import('./bean-working-card.js').then(m => m.scoreInTurn(todo.map(r => ({ ...r, scored: false })), { onScore: (file, score) => { const r = todo.find(x => x.file === file); if (r) r.tech_score = score; } }))
    .then(() => { if (chosen === bean.id) drawShots(); }).catch(() => {});
}

async function load() {
  try {
    const settings = await api('/api/settings').catch(() => ({}));
    HOME = settings.home_location || null;
    CURRENCY = settings.currency || '';
    BEANS = await api('/api/beans');
    render();
    document.dispatchEvent(new Event('gm-beans-changed'));
  } catch (e) {
    setStatus(`Could not load the library: ${e.message}`);
  }
}

async function saveBean(bean) {
  let stored;
  try {
    stored = await api('/api/beans', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ bean }) });
  } catch (err) {
    if (/changed since you opened|not found/i.test(err.message)) {   // a shot used the bag, or the coffee is gone: show what the server has now
      await load();
      err.message += ' The list was reloaded: try again.';
    }
    throw err;
  }
  const i = BEANS.findIndex(b => b.id === stored.id);
  if (i >= 0) BEANS[i] = stored; else { BEANS.push(stored); chosen = stored.id; }
  render();
  document.dispatchEvent(new Event('gm-beans-changed'));
  return stored;
}

// ---------------------------------------------------------------- card actions
function showToast(text, undo) {
  undoState = undo || null;
  $('toastText').textContent = text;
  $('toastUndo').hidden = !undo;
  $('toast').hidden = false;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => { $('toast').hidden = true; undoState = null; }, 6000);
}

// The rating and the taste marks are saved one after the other per coffee, each from the record the last save stored: two quick
// changes (a rating, then a mark) cannot overwrite each other with a stale copy.
const saveChain = new Map();
let lastRate = { id: '', v: 0, at: 0 };
function serial(id, job) {   // the next save starts from the record the last one stored (rating, mark, Use and Hide alike)
  const next = (saveChain.get(id) || Promise.resolve()).then(job);
  saveChain.set(id, next.catch(() => {}));
  return next;
}
function patchBean(id, patchOf) {
  return serial(id, async () => {
    const bean = BEANS.find(b => b.id === id);
    if (!bean) return;
    try { await saveBean({ ...bean, ...patchOf(bean) }); } catch (err) { failed(`Could not save: ${err.message}`); }
  });
}
// every save redraws the coffee: a keyboard user gets the focus back on the control they were using
function keepFocus(selector) {
  if (document.activeElement && document.activeElement !== document.body) return;
  document.querySelector(selector)?.focus();
}

$('beans').addEventListener('click', async e => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const bean = BEANS.find(b => b.id === btn.closest('.bean').dataset.id);
  if (!bean) return;
  const act = btn.dataset.act;
  if (act === 'back') return closeBean();
  if (act === 'edit') return openEditor(bean);
  if (act === 'wheel') return openWheel(bean, btn);
  if (act === 'rate') {
    const v = Number(btn.dataset.v);
    const again = lastRate.id === bean.id && lastRate.v === v && Date.now() - lastRate.at < 700;  // a double tap sets, it does not clear
    lastRate = { id: bean.id, v, at: Date.now() };
    if (again) return;
    await patchBean(bean.id, b => ({ my_rating: b.my_rating === v ? null : v }));
    keepFocus(`article.bean[data-id="${CSS.escape(bean.id)}"] [data-act="rate"][data-v="${v}"]`);
    return;
  }
  if (act === 'profile') { location.href = `generator.html?bean=${encodeURIComponent(bean.id)}`; return; }
  try {
    await serial(bean.id, async () => {
      const cur = BEANS.find(b => b.id === bean.id);   // after any save still running for this coffee
      if (!cur) return;
      const before = structuredClone(cur);
      if (act === 'toggle') {
        const after = await saveBean({ ...cur, enabled: cur.enabled === false });
        showToast(after.enabled ? `${after.name} is in use again` : `${after.name} hidden from stock`, before);
      }
    });
  } catch (err) {
    failed(`Could not save: ${err.message}`);
  }
});
$('rows').addEventListener('click', e => {
  const row = e.target.closest('.bean-row');
  if (row) openBean(row.dataset.id);
});
$('rows').addEventListener('toggle', e => { if (!$('search').value.trim()) hiddenOpen = e.target.open; }, true);
$('beans').addEventListener('change', async e => {
  const sel = e.target.closest('select[data-aspect]');
  if (!sel) return;
  const bean = BEANS.find(b => b.id === sel.closest('.bean')?.dataset.id);
  if (!bean) return;
  const key = sel.dataset.aspect, value = sel.value === '' ? null : Number(sel.value);
  await patchBean(bean.id, b => ({ my_aspects: { ...(b.my_aspects || {}), [key]: value } }));
  keepFocus(`article.bean[data-id="${CSS.escape(bean.id)}"] select[data-aspect="${key}"]`);
});
$('beans').addEventListener('toggle', e => {
  const d = e.target.closest?.('details.taste');
  if (d) d.open ? openTaste.add(d.dataset.id) : openTaste.delete(d.dataset.id);
}, true);
$('toastUndo').addEventListener('click', async () => {
  const before = undoState;
  $('toast').hidden = true;
  undoState = null;
  if (before) { try { await saveBean({ ...before, updated_at: BEANS.find(b => b.id === before.id)?.updated_at }); setStatus('Undone.'); } catch (e) { failed(`Undo failed: ${e.message}`); } }
});

// ---------------------------------------------------------------- editor
// The product page as a link (http/https only; it opens in a new tab); a finished coffee is bought again there.
function beanLink(url, again) {
  let u;
  try { u = new URL(url); } catch { return ''; }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return '';
  return `<a class="bean-link" href="${esc(u.href)}" target="_blank" rel="noopener noreferrer" title="${esc(u.href)}">${again ? 'Buy it again' : 'Roaster’s page'} ↗</a>`;
}

const blankBean = () => ({ name: '', roaster: '', enabled: true, origins: [], tasting_notes: [], bags: [], brew: {}, category: 'normal' });
const newBag = () => ({ id: Math.random().toString(36).slice(2, 10), roast_date: '', weight_g: null, price: null, batch: '', opened_at: '', status: 'unopened', usage: [] });
const FIELDS = { fName: 'name', fRoaster: 'roaster', fRegion: 'region', fFarm: 'farm', fProducer: 'producer', fAltitude: 'altitude',
  fVariety: 'variety', fProcess: 'process', fRoast: 'roast', fHarvest: 'harvest', fImporter: 'importer', fCert: 'certification',
  fCurrency: 'currency', fUrl: 'url', fImage: 'image', fDescription: 'description', fNotes: 'notes' };
const numOrNull = v => v === '' || v == null || Number.isNaN(+v) ? null : +v;
// Ratio and yield follow each other through the dose; the one typed last leads.
let brewLead = 'ratio';
function syncBrew(changed) {
  if (changed === 'ratio' || changed === 'yield') brewLead = changed;
  const dose = +$('bDose').value;
  if (!(dose > 0)) return;
  if (brewLead === 'ratio') {
    const r = parseRatio($('bRatio').value);
    if (r) $('bYield').value = String(round1(dose * r));
  } else {
    const y = +$('bYield').value;
    if (y > 0) $('bRatio').value = fmtRatio(y / dose);
  }
}

function openEditor(bean, title) {
  fillEditor(bean, title);
  $('importBox').hidden = !!bean.id;   // a new bean reads a roaster's page here (the Import dialog before, up to 1.5.65)
  $('importUrl').value = ''; $('importText').value = ''; $('pasteBox').open = false;
  $('importPreview').hidden = true; $('importPreview').innerHTML = '';
  resetReread();
  $('editor').showModal();
  growAll();  // measured once the dialog is shown
  $('fName').focus();
}
// a textarea as tall as its text (the CSS min-height and 60vh max-height bound it; past that it scrolls)
function autoGrow(el) {
  el.style.height = 'auto';
  el.style.height = `${el.scrollHeight + 2}px`;
}
const growAll = () => document.querySelectorAll('#editor textarea.grow').forEach(autoGrow);
document.querySelectorAll('#editor textarea.grow').forEach(el => el.addEventListener('input', () => autoGrow(el)));
function fillEditor(bean, title) {
  editing = structuredClone(bean);
  editing.bags = (editing.bags || []).map(b => ({ ...newBag(), ...b, usage: b.usage || [] }));
  $('editorTitle').textContent = title || (bean.id ? `Edit · ${bean.name}` : 'New bean');
  for (const [id, key] of Object.entries(FIELDS)) $(id).value = editing[key] ?? '';
  $('fSpecies').value = editing.species || '';
  $('fCategory').value = editing.category === 'specialty' ? 'specialty' : 'normal';
  $('fDecaf').checked = !!editing.decaf;
  $('fEnabled').checked = editing.enabled !== false;
  $('fBase').value = editing.base_process || '';
  $('fFerm').value = editing.fermentation || '';
  $('fRoastLevel').value = editing.roast_level ?? '';
  $('fRoastProfile').value = editing.roast_profile || '';
  $('fPrice').value = editing.price ?? ''; $('fPack').value = editing.pack_weight_g ?? ''; $('fScore').value = editing.score ?? ''; $('fMyDose').value = editing.my_dose_g ?? '';
  if (!editing.id && !editing.currency && CURRENCY) $('fCurrency').value = CURRENCY;  // a new coffee: the currency in Settings
  const brew = editing.brew || {};
  $('bDose').value = brew.dose_g ?? ''; $('bRatio').value = fmtRatio(brew.ratio); $('bTemp').value = brew.temperature_c ?? '';
  $('bYield').value = brew.yield_g ?? (brew.dose_g && brew.ratio ? round1(brew.dose_g * brew.ratio) : '');
  brewLead = 'ratio';
  $('bTime').value = brew.time_s ?? ''; $('bNote').value = brew.note ?? '';
  $('editorDelete').hidden = !editing.id;
  $('editorError').textContent = '';
  renderOrigins(); renderNotes(); renderBags();
}

// Re-read with Gemini (a saved coffee, a Gemini key): its product page read again and the coffee put in English, then
// the saved values and Gemini's side by side; Use these fills the editor, Save stores it as any edit.
let reread = null;  // {current, ai, res, choices}
function resetReread() {
  reread = null;
  $('translateNotesMsg').textContent = '';
  const show = GEMINI.enabled && (!!editing.id || !!editing.url || !!$('importText').value.trim());   // a new bean: once a page was read
  $('rereadBox').hidden = !show;
  if (!show) return;
  $('rereadPreview').hidden = true; $('rereadPreview').innerHTML = '';
  $('rereadBtn').disabled = false; $('rereadBtn').textContent = rereadLabel();
  let host = '';
  try { host = editing.url ? new URL(editing.url).hostname.replace(/^www\./, '') : ''; } catch { /* no page */ }
  const pasted = !host && !!$('importText').value.trim();   // a new bean read from pasted page text
  $('rereadHint').textContent = (host ? `Reads the product page (${host}) again and puts this coffee in English`
    : pasted ? 'Reads the pasted page text and puts this coffee in English' : 'No product page saved: translates this coffee into English')
    + ". Sends the coffee's details (not your notes or stock)" + (host ? " and the page's visible text" : pasted ? ' and the pasted text' : '') + ' to the AI of Settings → AI (Gemini, Groq or OmniRoute, in the order set there); '
    + 'Gemini may also search Google with the coffee’s name and farm for the origin details still missing (marked web).';
}
const rereadLabel = () => (editing?.id ? 'Re-read with AI' : 'Read with AI');
$('rereadBtn').addEventListener('click', async () => {
  const current = readEditor();
  if (!current.name) { $('editorError').textContent = 'The bean needs a name.'; $('fName').focus(); return; }
  $('editorError').textContent = '';
  $('rereadBtn').disabled = true; $('rereadBtn').textContent = 'Re-reading…';
  try {
    const res = await api('/api/beans/reread', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ bean: current, text: $('importText').value }) });
    reread = { current, ai: res.bean, res, choices: {} };
    renderReread();
  } catch (e) {
    $('editorError').textContent = e.message;
  } finally {
    $('rereadBtn').disabled = false; $('rereadBtn').textContent = rereadLabel();
  }
});
function renderReread() {
  const { current, ai, res, choices } = reread;
  const rows = GaggiMateBeanMerge.compare(current, ai);
  const differ = rows.filter(r => r.state !== 'same').length;
  const kb = Math.max(1, Math.round(res.sent_chars / 1000));
  const read = res.source === 'page' ? 'read the product page' : `translated the saved details${res.page_error ? ` (the page could not be read: ${res.page_error})` : ''}`;
  const who = aiName(res.model);
  $('rereadPreview').innerHTML = `<p class="ai-head"><b>${who}</b> (${esc(res.model)}, about ${kb}k characters sent) ${esc(read)}. `
    + (differ ? `${differ} ${differ === 1 ? 'field is' : 'fields are'} not the same: ${who}'s is picked where both have a value, yours where ${who} found nothing; choose for each.` : 'Every field is the same in both.')
    + `</p>`
    + compareHtml(rows, choices, { left: editing.id ? 'Saved' : 'Yours', fallback: 'ai', name: 'rr' })   // the radio says AI (a service's name breaks the column); the line above names it
    + webSourcesHtml(rows, res.web_sources)
    + `<div class="ai-actions"><button class="btn ghost" id="rereadDiscard" type="button">Discard</button><button class="btn primary" id="rereadApply" type="button">Use these</button></div>`;
  $('rereadPreview').hidden = false;
  wireCompare($('rereadPreview'), choices);
  $('rereadDiscard').addEventListener('click', resetReread);
  $('rereadApply').addEventListener('click', () => {
    const merged = GaggiMateBeanMerge.merge(readEditor(), ai, choices, 'ai');   // what is in the form now, not when the AI was asked
    fillEditor(merged, $('editorTitle').textContent);
    growAll();
    reread = null;
    $('rereadPreview').innerHTML = `<p class="applied">Filled in from ${who}: check the fields below, then press Save.</p>`;
  });
}

function renderOrigins() {
  const input = $('originInput');
  $('originChips').querySelectorAll('.chip').forEach(c => c.remove());
  editing.origins.forEach((o, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.innerHTML = `${flag(o.country)} ${esc(o.country)} <input class="pct" type="number" min="0" max="100" step="1" placeholder="%" value="${o.percent ?? ''}" aria-label="${esc(o.country)} share %"><button type="button" aria-label="Remove ${esc(o.country)}">×</button>`;
    chip.querySelector('input').addEventListener('input', e => { editing.origins[i].percent = numOrNull(e.target.value); });
    chip.querySelector('button').addEventListener('click', () => { editing.origins.splice(i, 1); renderOrigins(); });
    $('originChips').insertBefore(chip, input);
  });
}
function addOrigin() {
  const value = $('originInput').value.trim();
  if (!value) return;
  const known = META.countries.find(c => c.name.toLowerCase() === value.toLowerCase());
  const country = known ? known.name : value;
  if (!editing.origins.some(o => o.country.toLowerCase() === country.toLowerCase())) editing.origins.push({ country, percent: null });
  $('originInput').value = '';
  renderOrigins();
}
$('originInput').addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addOrigin(); } });
$('originInput').addEventListener('change', addOrigin);

function renderNotes() {
  const input = $('noteInput');
  $('noteChips').querySelectorAll('.chip').forEach(c => c.remove());
  editing.tasting_notes.forEach((n, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip';
    chip.innerHTML = `${esc(n)}<button type="button" aria-label="Remove ${esc(n)}">×</button>`;
    chip.querySelector('button').addEventListener('click', () => { editing.tasting_notes.splice(i, 1); renderNotes(); });
    $('noteChips').insertBefore(chip, input);
  });
  updateTranslateNotes();
}
// Translate to English (an AI set up, at least one note): only the notes' text goes; the chips are replaced, nothing is saved until Save
function updateTranslateNotes() {
  $('translateNotesRow').hidden = !(GEMINI.enabled && editing.tasting_notes.length > 0);
}
$('translateNotesBtn').addEventListener('click', async () => {
  const btn = $('translateNotesBtn');
  btn.disabled = true; btn.textContent = 'Translating…'; $('translateNotesMsg').textContent = '';
  try {
    const res = await api('/api/beans/notes-english', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ notes: editing.tasting_notes }) });
    editing.tasting_notes = res.notes; renderNotes();
    $('translateNotesMsg').textContent = res.changed ? `Translated (${res.model}). Nothing is saved until you press Save.` : 'The notes are already in English.';
  } catch (e) {
    $('translateNotesMsg').textContent = `Could not translate: ${e.message}. The notes are unchanged.`;
  } finally {
    btn.disabled = false; btn.textContent = 'Translate to English';
  }
});
function addNotes() {
  const parts = $('noteInput').value.split(/[,;]/).map(s => s.trim()).filter(Boolean);
  for (const p of parts) if (!editing.tasting_notes.some(n => n.toLowerCase() === p.toLowerCase())) editing.tasting_notes.push(p);
  $('noteInput').value = '';
  renderNotes();
}
$('noteInput').addEventListener('keydown', e => {
  if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); addNotes(); }
  if (e.key === 'Backspace' && !e.target.value && editing.tasting_notes.length) { editing.tasting_notes.pop(); renderNotes(); }
});
$('noteInput').addEventListener('blur', addNotes);

function renderBags() {
  const rows = editing.bags.map((b, i) => `<tr data-i="${i}">
    <td data-l="Roast date"><input type="date" data-k="roast_date" value="${esc(b.roast_date)}" aria-label="Roast date"></td>
    <td data-l="Weight (g)"><input type="number" min="1" step="1" data-k="weight_g" value="${b.weight_g ?? ''}" aria-label="Bag weight"></td>
    <td data-l="Price"><input type="number" min="0" step="0.01" data-k="price" value="${b.price ?? ''}" placeholder="${esc($('fPrice').value)}" aria-label="Bag price" title="This bag's price; empty: the coffee's"></td>
    <td data-l="Batch / lot"><input type="text" data-k="batch" value="${esc(b.batch)}" aria-label="Batch"></td>
    <td data-l="Opened"><input type="date" data-k="opened_at" value="${esc(b.opened_at)}" aria-label="Opened"></td>
    <td data-l="Status"><select data-k="status" aria-label="Status">${['unopened', 'open', 'empty'].map(s => `<option value="${s}"${b.status === s ? ' selected' : ''}>${s[0].toUpperCase() + s.slice(1)}</option>`).join('')}</select></td>
    <td data-l="Used (g)"><input type="number" min="0" step="0.1" data-k="used" value="${Math.round(used(b) * 10) / 10}" aria-label="Used grams"></td>
    <td class="left" data-l="Left">${b.weight_g ? grams(left(b)) : '–'}</td>
    <td class="tdBtns"><span class="rowbtns"><button class="btn" data-act="up" type="button" aria-label="Move up" ${i === 0 ? 'disabled' : ''}>↑</button><button class="btn" data-act="down" type="button" aria-label="Move down" ${i === editing.bags.length - 1 ? 'disabled' : ''}>↓</button><button class="btn danger" data-act="del" type="button" aria-label="Remove bag">×</button></span></td>
  </tr>`).join('');
  $('bagRows').innerHTML = rows || '<tr><td colspan="9" class="hint">No bags yet.</td></tr>';
  renderRoastDate();
}
function renderRoastDate() {
  const bag = activeBag(editing), date = roastDate(editing);
  $('fRoastDate').value = date;
  const days = date ? Math.floor((/** @type {any} */ (today()) - /** @type {any} */ (new Date(date + 'T00:00:00'))) / DAY) : null;
  $('fRoastDateHint').textContent = (date ? `${ageText(days)} · ` : '')
    + (bag ? 'the bag in use (also in Bags below)' : 'no bag tracked: kept with the coffee');
}
$('fRoastDate').addEventListener('change', () => {
  const bag = activeBag(editing), value = $('fRoastDate').value;
  if (bag) { bag.roast_date = value; renderBags(); }
  else { editing.roast_date = value; renderRoastDate(); }
});
$('bagRows').addEventListener('change', e => {
  const el = e.target.closest('[data-k]');
  if (!el) return;
  const bag = editing.bags[+el.closest('tr').dataset.i];
  const k = el.dataset.k;
  if (k === 'used') correctUsage(bag, el.value);  // one adjustment row, so the history stays additive
  else if (k === 'weight_g' || k === 'price') bag[k] = numOrNull(el.value);
  else bag[k] = el.value;
  if (k === 'status' && el.value === 'open' && !bag.opened_at) bag.opened_at = isoDay(today());
  renderBags();
});
$('fPrice').addEventListener('change', () => renderBags());   // the bags' empty price fields show the coffee's
$('bagRows').addEventListener('click', e => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const i = +btn.closest('tr').dataset.i;
  const bags = editing.bags;
  if (btn.dataset.act === 'del') bags.splice(i, 1);
  if (btn.dataset.act === 'up' && i > 0) [bags[i - 1], bags[i]] = [bags[i], bags[i - 1]];
  if (btn.dataset.act === 'down' && i < bags.length - 1) [bags[i + 1], bags[i]] = [bags[i], bags[i + 1]];
  renderBags();
});
$('addBag').addEventListener('click', () => {
  const bag = newBag();
  bag.weight_g = numOrNull($('fPack').value) ?? editing.bags.at(-1)?.weight_g ?? null;
  bag.roast_date = isoDay(today());
  editing.bags.push(bag);
  renderBags();
});

function readEditor() {
  addOrigin(); addNotes();
  const bean = { ...editing };
  for (const [id, key] of Object.entries(FIELDS)) bean[key] = $(id).value.trim();
  bean.species = $('fSpecies').value; bean.category = $('fCategory').value;
  bean.decaf = $('fDecaf').checked; bean.enabled = $('fEnabled').checked;
  bean.base_process = $('fBase').value || null; bean.fermentation = $('fFerm').value || null;
  bean.roast_level = $('fRoastLevel').value === '' ? null : +$('fRoastLevel').value;
  bean.roast_profile = $('fRoastProfile').value;
  bean.price = numOrNull($('fPrice').value); bean.pack_weight_g = numOrNull($('fPack').value); bean.score = numOrNull($('fScore').value); bean.my_dose_g = numOrNull($('fMyDose').value);
  bean.brew = { dose_g: numOrNull($('bDose').value), ratio: parseRatio($('bRatio').value), yield_g: numOrNull($('bYield').value),
    temperature_c: numOrNull($('bTemp').value), time_s: numOrNull($('bTime').value), note: $('bNote').value.trim() };
  return bean;
}

$('editorSave').addEventListener('click', async () => {
  const bean = readEditor();
  if (!bean.name) { $('editorError').textContent = 'The bean needs a name.'; $('fName').focus(); return; }
  const noWeight = bean.bags.findIndex(b => b.status !== 'empty' && !(+b.weight_g > 0));
  if (noWeight >= 0) {  // a bag in stock needs its weight (the server refuses it too)
    $('editorError').textContent = `Add the weight of bag ${noWeight + 1} (Bags).`;
    $('bagRows').querySelector(`tr[data-i="${noWeight}"] input[data-k="weight_g"]`)?.focus();
    return;
  }
  if ($('bRatio').value.trim() && bean.brew.ratio == null) {
    $('editorError').textContent = 'Write the ratio like 1:2.25.'; $('bRatio').focus(); return;
  }
  try {
    const stored = await saveBean(bean);
    $('editor').close();
    setStatus(`Saved ${stored.name}.`);
  } catch (e) { $('editorError').textContent = e.message; }
});
$('bDose').addEventListener('input', () => syncBrew('dose'));
$('bRatio').addEventListener('input', () => syncBrew('ratio'));
$('bYield').addEventListener('input', () => syncBrew('yield'));
$('bRatio').addEventListener('change', () => { const r = parseRatio($('bRatio').value); if (r) $('bRatio').value = fmtRatio(r); });
$('editorDelete').addEventListener('click', async () => {
  if (!editing?.id || !await gmConfirm({ title: `Delete "${editing.name}"?`, confirm: 'Delete', danger: true,
    body: 'The coffee and all of its bags are removed from the library. Shots rated with it keep their notes.',
    warning: 'This cannot be undone (Hide keeps it without showing it in stock).' })) return;
  try {
    await api(`/api/beans/${encodeURIComponent(editing.id)}`, { method: 'DELETE' });
    BEANS = BEANS.filter(b => b.id !== editing.id);
    $('editor').close();
    render();
    setStatus(`Deleted ${editing.name}.`);
  } catch (e) { $('editorError').textContent = e.message; }
});
$('newBtn').addEventListener('click', () => openEditor(blankBean()));

// ---------------------------------------------------------------- reading a roaster's page (a new bean's editor, after 1.5.65)
// who answered: a model name from Groq / OmniRoute ends in ' (Groq)' / ' (OmniRoute)' (gemini_client.SUFFIX)
const aiName = model => (/ \((Groq|OmniRoute)\)$/.exec(model || '') || [0, 'Gemini'])[1];
let GEMINI = { enabled: false };
// the two drafts field by field: the same, found by one only (Gemini's marked), or a choice where they differ
// two drafts field by field (bean-merge.js): one value where they agree or one side only has it (Gemini's marked),
// a radio pair where they differ; `left` names the first side, `fallback` is the side picked until the user chooses
function compareHtml(rows, choices, { left, right = 'AI', fallback, name }) {
  const value = r => {
    if (r.state !== 'same') {  // the two are not the same: always both, the user picks
      const choice = GaggiMateBeanMerge.pick(r, choices, fallback);
      const opt = (side, who, text, none) => `<label class="opt"><input type="radio" name="${name}-${esc(r.key)}" value="${side}" data-key="${esc(r.key)}"${choice === side ? ' checked' : ''}>`
        + `<span class="who${side === 'ai' ? ' ai' : ''}">${who}</span><span${text ? '' : ' class="none"'}>${esc(text || none)}`
        + `${side === 'ai' && r.web ? '<span class="web-tag" title="Found by a Google search, not on the page: check it">web</span>' : ''}</span></label>`;
      return opt('page', left, r.page, 'empty: leave it so') + opt('ai', esc(right), r.ai, 'nothing found: empty it');
    }
    return `${esc(r.page)}<span class="same">same in both</span>`;
  };
  return `<dl class="cmp">${rows.map(r => `<dt class="${r.state === 'same' ? '' : 'differ'}">${esc(r.label)}</dt>`
    + `<dd${r.key === 'description' ? ' class="long"' : ''}>${value(r)}</dd>`).join('')}</dl>`;
}
function wireCompare(host, choices) {
  host.querySelectorAll('input[type=radio]').forEach(el => el.addEventListener('change', () => { choices[el.dataset.key] = el.value; }));
}
// the fields Gemini found with a Google search and the pages it rests on (Google's links to them, new tab)
function webSourcesHtml(rows, sources) {
  const web = rows.filter(r => r.web && r.state !== 'same').map(r => r.label.toLowerCase());
  const links = (sources || []).filter(s => /^https?:\/\//.test(s.url))
    .map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title || 'source')} ↗</a>`);
  if (!web.length && !links.length) return '';
  return `<p class="web-sources">${web.length ? `Found by a Google search (web): ${esc(web.join(', '))}. Check them before you take them. ` : ''}`
    + `${links.length ? `Searched pages: ${links.join(' · ')}` : ''}</p>`;
}
// Read page: the page's draft fills only the fields still empty in the form (what you typed stays); the AI read then compares
$('importRun').addEventListener('click', async () => {
  const url = $('importUrl').value.trim(), text = $('importText').value;
  if (!url && !text.trim()) { $('editorError').textContent = 'Enter the product page address, or paste the page text.'; $('importUrl').focus(); return; }
  $('editorError').textContent = '';
  $('importRun').disabled = true; $('importRun').textContent = 'Reading…';
  try {
    const result = await api('/api/beans/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url, text }) });
    const current = readEditor(), draft = result.bean;
    const rows = GaggiMateBeanMerge.compare(current, draft);
    const merged = GaggiMateBeanMerge.merge(current, draft, {}, 'page');   // 'page' = the form's side: a field only the page has is taken, one you filled stays
    merged.sources = { ...(draft.sources || {}), ...(current.sources || {}) };   // merge marks taken fields 'gemini': these came from the page
    if (!current.url && draft.url) merged.url = draft.url;
    // what is not a compared field: the page's starting bag (with the pack's weight), picture, import time, specialty and decaf, where the form has none
    for (const k of ['image', 'imported_at']) if (!merged[k] && draft[k]) merged[k] = draft[k];
    if (!(current.bags || []).length && draft.bags?.length) merged.bags = draft.bags;
    if (draft.category === 'specialty') merged.category = 'specialty';
    if (draft.decaf) merged.decaf = true;
    fillEditor(merged, $('editorTitle').textContent);
    growAll();
    const filled = rows.filter(r => r.state === 'ai').map(r => r.label), kept = rows.filter(r => r.state === 'differ').map(r => r.label);
    $('importPreview').innerHTML = `<p>${filled.length ? `<b>Filled from the page:</b> ${esc(filled.join(', '))}.` : 'The page had nothing for the empty fields.'}`
      + (kept.length ? ` <b>Kept yours:</b> ${esc(kept.join(', '))}.` : '') + ' Check the fields, then press Save.</p>'
      + (result.warnings?.length ? `<ul class="warn-list">${result.warnings.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '');
    $('importPreview').hidden = false;
    resetReread();   // the AI read is offered now that the coffee has a page
  } catch (e) {
    $('editorError').textContent = e.message;
    if (/HTTP 40[13]|429|503|JavaScript|block/i.test(e.message)) $('pasteBox').open = true;
  } finally {
    $('importRun').disabled = false; $('importRun').textContent = 'Read page';
  }
});
$('importUrl').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('importRun').click(); } });
// A JSON file of this app's coffees: a bean, a list of beans, or {beans: [...]}; the server adds the new ones.
$('importJsonBtn').addEventListener('click', () => { $('importJsonFile').value = ''; $('importJsonFile').click(); });
$('importJsonFile').addEventListener('change', async () => {
  const file = $('importJsonFile').files[0];
  if (!file) return;
  $('editorError').textContent = '';
  let beans;
  try {
    const data = JSON.parse(await file.text());
    beans = Array.isArray(data) ? data : Array.isArray(data?.beans) ? data.beans : data && typeof data === 'object' ? [data] : null;
    if (!beans?.length) throw new Error('no coffee in it');
  } catch (e) { $('editorError').textContent = `${file.name} is not a coffee JSON file: ${e.message}`; return; }
  $('importJsonBtn').disabled = true;
  try {
    const r = await api('/api/beans/import-json', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ beans }) });
    const names = list => list.map(b => esc(b.name || b.id || '?')).join(', ');
    $('importPreview').innerHTML = `<div><b>${r.imported.length} ${r.imported.length === 1 ? 'coffee' : 'coffees'} added</b>${r.imported.length ? `: ${names(r.imported)}` : ''}</div>`
      + (r.skipped.length ? `<ul class="warn-list">${r.skipped.map(b => `<li>${esc(b.name || b.id || 'An entry')}: ${esc(b.reason)}</li>`).join('')}</ul>` : '');
    $('importPreview').hidden = false;
    if (r.imported.length) await load();
  } catch (e) {
    $('editorError').textContent = e.message;
  } finally {
    $('importJsonBtn').disabled = false;
  }
});

// "What works" (1.5.32): the card is loaded when its fold is first opened (toggle does not bubble: captured); the module is loaded here because this is a classic script
document.addEventListener('toggle', e => {
  const d = e.target;
  if (!d.matches || !d.matches('details[data-working]') || !d.open || d.dataset.loaded) return;
  d.dataset.loaded = '1';
  const bean = BEANS.find(b => b.id === d.dataset.working), body = d.querySelector('.wk-body');
  if (bean) import('./bean-working-card.js').then(m => m.mountWorking(body, bean, BEANS)).catch(err => { body.textContent = `Could not load: ${err.message}`; });
}, true);

// ---------------------------------------------------------------- start
$('search').addEventListener('input', renderList);
document.addEventListener('gm-currency-saved', e => { CURRENCY = e.detail.currency || ''; render(); });
(async () => {
  try { META = await api('/api/beans/meta'); } catch { /* keep the defaults */ }
  api('/api/explain/status').then(st => { GEMINI = st || { enabled: false }; }).catch(() => {});  // Read with AI: only with an AI set up (Settings → AI)
  const opt = (v, l = v) => `<option value="${esc(v)}">${esc(l)}</option>`;
  $('countryList').innerHTML = META.countries.map(c => opt(c.name)).join('');
  $('varietyList').innerHTML = META.variety_suggestions.map(v => opt(v)).join('');
  $('processList').innerHTML = META.process_suggestions.map(v => opt(v)).join('');
  $('fSpecies').innerHTML += META.species.map(v => opt(v)).join('');
  $('fBase').innerHTML += META.base_processes.map(v => opt(v)).join('');
  $('fFerm').innerHTML += META.fermentations.map(v => opt(v, v === 'None' ? 'None / conventional' : v)).join('');
  $('fRoastLevel').innerHTML += META.roast_labels.map((v, i) => opt(i, v)).join('');
  if (history.state?.bean && !side.matches) setReading(true);   // back from the generator or a shot: the same coffee
  await load();
  loadShots();
})();
