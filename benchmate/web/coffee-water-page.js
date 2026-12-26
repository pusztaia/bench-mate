// @ts-check
// Knowledge -> Coffee water: the calculator (recipe, litres, one step of KH more or less), the steps with the same grams, and the water each coffee of the library suits.
// Read only: it reads /api/beans, nothing is sent or written. The sums are water-recipes.js's.
import { RECIPES, LITRES, KH_STEP, KH_FROM, KH_TO, recipe, mix, suggestWater } from './water-recipes.js';
import { coffeesOf } from './flavor-coffees.js';
import { esc, api } from './util.js';

const $ = id => /** @type {HTMLElement} */ (document.getElementById(id));
const RULER = [20, 60], FIRST = 9, MIN_LITRES = 0.5, MAX_LITRES = 20;
const SUITS = { A: 'floral, tea-like, citrus', B: 'berry, melon, stone fruit', C: 'any espresso, a new coffee', D: 'winey, jammy, fermented' };
const asked = new URLSearchParams(location.search).get('water') || '';
const st = { id: recipe(asked) ? asked : 'C', shift: 0, litres: LITRES, own: false, all: false, /** @type {any[]} */ coffees: [] };
const g = v => v.toFixed(2);
const litres = () => (st.litres === 1 ? '1 litre' : `${st.litres} litres`);
const cap = s => s.charAt(0).toUpperCase() + s.slice(1);

function rulerSvg(m) {
  const w = Math.max(280, Math.round($('ruler').clientWidth || 640)), x = kh => Math.round((16 + (kh - RULER[0]) / (RULER[1] - RULER[0]) * (w - 32)) * 10) / 10;
  const by = RECIPES.map(r => ({ r, list: st.coffees.filter(c => c.water.id === r.id).slice(0, 12) })), rows = Math.max(0, ...by.map(b => b.list.length));
  const text = Math.min(w - 26, Math.max(26, x(m.kh)));
  return `<svg viewBox="0 0 ${w} ${rows ? 88 + rows * 15 : 80}" role="img" aria-label="Alkalinity from ${RULER[0]} to ${RULER[1]} ppm: ${RECIPES.map(r => `${r.name} ${r.kh}`).join(', ')}. Yours: ${m.kh}.">
    <text x="0" y="12">Livelier acids, clearer</text><text x="${w}" y="12" text-anchor="end">Rounder, calmer</text>
    <path class="kn-line" d="M16 48H${w - 16}M16 43V53M${w - 16} 43V53"/>
    ${by.map(({ r, list }) => `<circle class="kn-stop" cx="${x(r.kh)}" cy="48" r="5"/>${r.kh === m.kh ? '' : `<text class="strong" x="${x(r.kh)}" y="74" text-anchor="middle">${r.kh}</text>`}${list.map((c, i) => `<circle class="kn-cof${c.open ? ' open' : ''}" cx="${x(r.kh)}" cy="${90 + i * 15}" r="5.5"><title>${esc(c.name)}</title></circle>`).join('')}`).join('')}
    <circle class="kn-here" cx="${x(m.kh)}" cy="48" r="12"/><text class="strong" x="${text}" y="30" text-anchor="middle">KH ${m.kh}</text></svg>
    <p class="kn-dim">Alkalinity (KH) in ppm.${rows ? ' Each circle under the line is a coffee of yours at the water it suits; a filled one is open now.' : ''}</p>`;
}

function draw() {
  const m = mix(st.id, st.shift, st.litres), r = /** @type {any} */ (recipe(m.id)), changed = m.kh !== r.kh;
  const mine = changed ? [] : st.coffees.filter(c => c.open && c.water.id === m.id).map(c => c.name);
  $('say').textContent = `${m.name} water${changed ? ', adjusted' : ''}: ${g(m.epsom)}\u00a0g of Epsom salt and ${g(m.soda)}\u00a0g of baking soda.`;
  $('sub').textContent = `For ${litres()} of distilled water.${mine.length ? ` It suits ${mine.length > 3 ? `${mine.length} coffees that are` : mine.join(' and ') + ','} open now.` : ''}`;
  $('ruler').innerHTML = rulerSvg(m);
  $('recipes').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.water === m.id)));
  document.querySelectorAll('[data-litres]').forEach(b => { const v = /** @type {HTMLElement} */ (b).dataset.litres; b.setAttribute('aria-pressed', String(v === 'own' ? st.own : !st.own && Number(v) === st.litres)); });
  $('own').hidden = !st.own;
  $('salts').innerHTML = `<div class="kn-salt"><span>Epsom salt<small>GH ${m.gh} ppm</small></span><b>${g(m.epsom)} <small>g</small></b></div><div class="kn-salt"><span>Baking soda<small>KH ${m.kh} ppm</small></span><b>${g(m.soda)} <small>g</small></b></div>`
    + (m.off > 3 ? `<p class="kn-dim">So little soda is hard to weigh: a 0.01 g scale can be ${Math.round(m.off)} % off.${st.litres < LITRES ? ` ${LITRES} litres is more exact.` : ''}</p>` : '');
  $('tuneSay').textContent = changed ? `${m.name} is KH ${r.kh}; yours is now ${m.kh}.` : `One step is ${KH_STEP} ppm of KH. Taste a few shots before the next step.${m.id === 'D' ? ' If this water turns chalky or flat, go back to Balanced.' : ''}`;
  /** @type {HTMLButtonElement} */ ($('sharp')).disabled = m.kh >= KH_TO;
  /** @type {HTMLButtonElement} */ ($('flat')).disabled = m.kh <= KH_FROM;
  $('back').hidden = !changed;
  $('steps').innerHTML = [`Pour a clean glass of water${st.litres === LITRES ? ' (150 to 250 ml)' : ''} out of the ${litres()} of distilled water.`,
    `Weigh <b>${g(m.epsom)} g of Epsom salt</b> (MgSO₄·7H₂O, plain, with no scent or additive) and <b>${g(m.soda)} g of baking soda</b> (NaHCO₃, not baking powder). A scale that shows 0.01 g is best.`,
    'Dissolve both completely in the glass, pour it back, close the bottle and shake it well.',
    `Label it <b>${esc(m.name)} ${m.gh}/${m.kh}</b> with the date, and use one water for several shots in a row while you dial in.`].map(s => `<li><span>${s}</span></li>`).join('');
}
function drawSuits() {
  $('suitsBox').hidden = !st.coffees.length;
  $('suits').innerHTML = (st.all ? st.coffees : st.coffees.slice(0, FIRST)).map(c => `<button type="button" class="kn-row kn-suit" data-water="${c.water.id}"><b>${esc(c.name)}${c.open ? ' <span class="kn-dim">open now</span>' : ''}</b><span class="r">${esc(recipe(c.water.id)?.name)}</span><span class="kn-notes">${esc(cap(c.water.why))}.</span></button>`).join('');
  $('suitsMore').hidden = st.coffees.length <= FIRST;
  $('suitsMore').textContent = st.all ? 'Show fewer' : `Show all ${st.coffees.length} coffees`;
}

document.addEventListener('click', e => {
  const b = /** @type {HTMLElement | null} */ (/** @type {Element} */ (e.target).closest('[data-water], [data-litres], #sharp, #flat, #back, #suitsMore'));
  if (!b) return;
  if (b.id === 'suitsMore') { st.all = !st.all; return drawSuits(); }
  if (b.dataset.water) { st.id = b.dataset.water; st.shift = 0; } else if (b.id === 'back') st.shift = 0;
  else if (b.id === 'sharp') st.shift += KH_STEP;
  else if (b.id === 'flat') st.shift -= KH_STEP;
  else if (b.dataset.litres === 'own') st.own = true;
  else { st.own = false; st.litres = Number(b.dataset.litres); }
  draw();
  if (b.dataset.litres === 'own') { const i = /** @type {HTMLInputElement} */ ($('ownLitres')); i.value = String(st.litres); i.focus(); i.select(); }
  if (b.id === 'back') $('sharp').focus({ preventScroll: true });   // the button that was pressed is gone
  if (b.classList.contains('kn-suit')) $('say').scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
});
$('ownLitres').addEventListener('input', e => {
  const i = /** @type {HTMLInputElement} */ (e.target), v = Math.round(Number(i.value.trim().replace(',', '.')) * 10) / 10, ok = v >= MIN_LITRES && v <= MAX_LITRES;
  i.setAttribute('aria-invalid', String(!ok));
  if (ok) { st.litres = v; draw(); }
});
let width = innerWidth;
addEventListener('resize', () => { if (innerWidth !== width) { width = innerWidth; draw(); } });

$('recipes').innerHTML = RECIPES.map(r => `<button type="button" class="kn-recipe" data-water="${r.id}" aria-pressed="false"><b>${esc(r.name)}</b><em>${r.gh} / ${r.kh}</em><span>${SUITS[r.id]}</span></button>`).join('');
draw();
try {
  st.coffees = coffeesOf(await api('/api/beans')).map(c => ({ ...c, water: suggestWater(c.bean) }));
  const open = st.coffees.find(c => c.open);
  if (!recipe(asked) && open && !st.shift && st.id === 'C') st.id = open.water.id;   // the water of a coffee that is open now, unless the address or a press chose one
  draw();
  drawSuits();
} catch { /* the calculator works without the library */ }
