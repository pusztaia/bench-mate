// @ts-check
// Shots -> Usage: what the coffee of the shots and the milk of the drinks were, week by week, over one range (the same weeks in both panels).
import { RANGES, coffeeSlots, filterShots, weeklySpend, milkUse } from './insights-engine.js';
import { esc, api } from './util.js';

const $ = id => document.getElementById(id);
const state = { rows: [], beans: [], milk: [], milkError: '', currency: '', range: '90', unit: 'cost', loaded: false };
try { const saved = localStorage.getItem('gm-usage-range'); if (RANGES.some(r => r[0] === saved)) state.range = saved; } catch {}
try { if (localStorage.getItem('gm-insights-unit') === 'grams') state.unit = 'grams'; } catch {}   // (the key from when the panel was on Insights)

const num = v => Math.round(v).toLocaleString('en-US');
const count = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const shortDate = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const weekName = t => `Week of ${new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}`;
function money(v, cur) {
  const n = Math.abs(v) >= 100 ? num(v) : v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return cur ? `${n} ${cur}` : n;
}
const grams = v => `${num(v)} g`;
const fig = (label, value, unit) => `<div><span>${label}</span><b>${esc(value)} <small>${esc(unit)}</small></b></div>`;
// A coffee's colour is the one it has on Insights (coffeeSlots)
const coffeeColor = name => { const slot = state.slots?.get(name); return slot ? `var(--gm-cat-${slot})` : 'var(--gm-cat-other)'; };

// --- the bars: a column per week, its parts from the baseline up; a press on a week tells its details ---
// Four round steps from 0 that cover the biggest week closely (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8 × 10ⁿ).
function ticksTo(max) {
  const raw = max / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map(m => m * mag).find(s => s * 4 >= max);
  return [0, 1, 2, 3, 4].map(k => k * step);
}
/** bars: [{t, title, parts: [{v, fill}]}]; returns the last week that has a bar (-1: none, and nothing is drawn) */
function drawBars(box, bars, label) {
  const sums = bars.map(b => b.parts.reduce((a, p) => a + p.v, 0)), used = sums.map(v => v > 0).lastIndexOf(true);
  if (used < 0) return -1;
  const n = bars.length, W = Math.max(240, Math.round(box.clientWidth || 600)), H = 210, ticks = ticksTo(Math.max(...sums)), top = ticks.at(-1);
  // the axis in whole numbers unless its step is below one (a price in euros)
  const tick = v => v.toLocaleString('en-US', { maximumFractionDigits: ticks[1] >= 1 ? 0 : 2 });
  const L = 14 + 7 * Math.max(...ticks.map(v => tick(v).length)), y = v => 10 + (1 - v / top) * (H - 38), band = (W - L) / n, bw = Math.max(2, Math.min(40, band * 0.72));
  let out = ticks.map(v => `<line x1="${L}" x2="${W}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--gm-line)"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${tick(v)}</text>`).join('');
  const every = Math.ceil(52 / band);
  bars.forEach((b, i) => {
    const x = L + band * i + (band - bw) / 2;
    let base = 0;
    for (const p of b.parts) {   // a 2 px gap between two parts
      const yTop = y(base + p.v), h = y(base) - yTop;
      base += p.v;
      out += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, h - 2).toFixed(1)}" rx="${Math.min(3, bw / 3).toFixed(1)}" fill="${p.fill}"/>`;
    }
    const end = i === n - 1 && band < 44;   // the last label must not run out of the chart
    if ((n - 1 - i) % every === 0) out += `<text x="${(end ? W : x + bw / 2).toFixed(1)}" y="${H - 6}" text-anchor="${end ? 'end' : 'middle'}">${shortDate(b.t)}</text>`;
    out += `<rect class="in-hit" data-week="${i}" x="${(L + band * i).toFixed(1)}" y="0" width="${band.toFixed(1)}" height="${H - 24}"><title>${esc(b.title)}</title></rect>`;
  });
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${esc(label)}">${out}</svg>`;
  return used;
}
const markWeek = (box, i) => box.querySelectorAll('.in-hit').forEach(r => r.classList.toggle('on', Number(r.dataset.week) === i));
// the week told at first: the last full one, or the last one with a bar
const firstTold = (used, n) => Math.min(used, Math.max(0, n - 2));
for (const [id, tell] of /** @type {[string, (i: number) => void][]} */ ([['spendChart', i => sayCoffee(i)], ['milkChart', i => sayMilk(i)]])) {
  $(id).addEventListener('click', e => { const hit = e.target.closest('.in-hit'); if (hit) tell(Number(hit.dataset.week)); });
}

// --- Coffee spend: dose × the price of a gram, stacked by coffee ---
const ROWS_SHOWN = 8;   // more coffees than this wait under a fold
function renderCoffee(sp) {
  const cur = sp.currency, first = sp.weeks.findIndex(w => w.shots);
  // the weekly average runs from the first week with a priced shot
  const pricedWeeks = sp.shots ? sp.weeks.length - first : 0, avg = pricedWeeks ? sp.total / pricedWeeks : 0, allGrams = sp.grams + sp.unpricedGrams;
  state.spend = { ...sp, avg, first };
  $('spendStats').innerHTML = fig(pricedWeeks ? `Spent in ${count(pricedWeeks, 'week')}` : 'Spent', sp.shots ? money(sp.total, '') : '–', cur) + fig('A week', sp.shots ? money(avg, '') : '–', cur) + fig('A shot', sp.shots ? money(sp.total / sp.shots, '') : '–', cur)
    + fig('Coffee used', allGrams >= 1000 ? (allGrams / 1000).toFixed(2) : String(Math.round(allGrams)), allGrams >= 1000 ? 'kg' : 'g');
  const rows = sp.coffees.map(c => {
    const used = sp.weeks.reduce((a, w) => ({ g: a.g + (w.byCoffee[c]?.grams || 0), cost: a.cost + (w.byCoffee[c]?.cost || 0) }), { g: 0, cost: 0 });
    return `<li style="--c:${coffeeColor(c)}"><i></i><b>${esc(c)}</b><span>${grams(used.g)}</span><em>${esc(money(used.cost, cur))}</em></li>`;
  });
  if (sp.unpriced) rows.push(`<li><i></i><b>Without a price</b><span>${grams(sp.unpricedGrams)}</span><em>–</em></li>`);
  $('spendList').innerHTML = `<ul class="us-list">${rows.slice(0, ROWS_SHOWN).join('')}</ul>${rows.length > ROWS_SHOWN ? `<details class="in-fold"><summary>${count(rows.length - ROWS_SHOWN, 'more coffee')}</summary><ul class="us-list">${rows.slice(ROWS_SHOWN).join('')}</ul></details>` : ''}`;
  const all = sp.shots + sp.unpriced + sp.otherCurrency;
  $('spendNote').innerHTML = [sp.unpriced ? `<em>${sp.shots} of ${count(all, 'shot')} priced.</em> ${count(sp.unpriced, 'shot')} without a priced coffee ${sp.unpriced === 1 ? 'is' : 'are'} only in Grams: pick the coffee in the <a href="shot-viewer.html">Viewer</a> and give it a price on <a href="beans.html">Beans</a>.` : '',
    sp.otherCurrency ? `${count(sp.otherCurrency, 'shot')} priced in another currency than ${esc(cur || 'the most used one')} ${sp.otherCurrency === 1 ? 'is' : 'are'} not added.` : '',
    sp.assumedCurrency ? `${count(sp.assumedCurrency, 'shot')} of a coffee whose price has no currency ${sp.assumedCurrency === 1 ? 'is' : 'are'} counted in ${esc(cur)} (set it on Beans, or a default in Settings → BenchMate).` : ''].filter(Boolean).join(' ');
  $('spendFold').hidden = !sp.shots && !sp.unpriced;
  $('spendTable').innerHTML = `<table><thead><tr><th>Week of</th><th>Shots</th>${sp.coffees.map(c => `<th>${esc(c)}</th>`).join('')}<th>Coffee (all)</th><th>Total</th></tr></thead><tbody>`
    + [...sp.weeks].reverse().map(w => `<tr><td>${esc(shortDate(w.t))}</td><td>${w.shots + w.unpricedShots}</td>${sp.coffees.map(c => `<td>${w.byCoffee[c] ? esc(money(w.byCoffee[c].cost, '')) : '–'}</td>`).join('')}<td>${w.grams + w.unpricedGrams ? grams(w.grams + w.unpricedGrams) : '–'}</td><td>${w.total ? esc(money(w.total, cur)) : '–'}</td></tr>`).join('')
    + '</tbody></table>';
  drawCoffee();
}
function drawCoffee() {
  const sp = state.spend, box = $('spendChart'), cost = state.unit === 'cost';
  $('spendUnits').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.unit === state.unit)));
  const used = drawBars(box, sp.weeks.map(w => {
    const parts = sp.coffees.filter(c => w.byCoffee[c]).map(c => ({ fill: coffeeColor(c), v: cost ? w.byCoffee[c].cost : w.byCoffee[c].grams }));
    if (!cost && w.unpricedGrams) parts.push({ fill: 'var(--gm-cat-other)', v: w.unpricedGrams });
    return { t: w.t, parts, title: `Week of ${shortDate(w.t)}: ${cost ? money(w.total, sp.currency) : grams(w.grams + w.unpricedGrams)}` };
  }), `${cost ? 'Coffee spend' : 'Coffee used'} per week, ${count(sp.weeks.length, 'week')}. The numbers are in the table below.`);
  if (used < 0) {
    box.innerHTML = `<p class="in-empty">${sp.unpriced ? 'No shot in these weeks has a coffee with a price.' : 'No shots in these weeks.'}</p>`;
    $('weekSay').textContent = '';
  } else sayCoffee(firstTold(used, sp.weeks.length));
}
function sayCoffee(i) {
  const sp = state.spend, w = sp.weeks[i], cost = state.unit === 'cost';
  markWeek($('spendChart'), i);
  const names = sp.coffees.filter(c => w.byCoffee[c]).map(c => `${c} ${cost ? money(w.byCoffee[c].cost, sp.currency) : grams(w.byCoffee[c].grams)} (${count(w.byCoffee[c].shots, 'shot')})`);
  if (w.unpricedShots) names.push(`${count(w.unpricedShots, 'shot')} without a price${cost ? '' : ` ${grams(w.unpricedGrams)}`}`);
  const pct = sp.avg > 0 ? Math.round(100 * (w.total - sp.avg) / sp.avg) : 0;
  // the newest week is still running: not compared with the average
  const than = cost && w.shots && i >= sp.first && i < sp.weeks.length - 1 ? (pct ? `, ${Math.abs(pct)}% ${pct > 0 ? 'over' : 'under'} your average` : ', your average') : '';
  $('weekSay').innerHTML = `<b>${esc(weekName(w.t))}:</b> ${names.length ? `${esc(cost ? money(w.total, sp.currency) : grams(w.grams + w.unpricedGrams))}${than}. ${esc(names.join(', '))}.` : 'no shot.'}`;
}
$('spendUnits').addEventListener('click', e => {
  const b = e.target.closest('[data-unit]');
  if (!b) return;
  state.unit = b.dataset.unit;
  try { localStorage.setItem('gm-insights-unit', state.unit); } catch {}
  if (state.loaded) drawCoffee();
});

// --- Milk and cost: the milk of the logged drinks, the price of their cartons ---
function renderMilk(m) {
  state.use = m;
  const main = m.cost[0], cur = main ? main.currency : state.currency, first = m.weeks.findIndex(w => w.cost[main?.currency]), paidWeeks = main ? m.weeks.length - first : 0;
  const litres = ml => (ml >= 1000 ? [(ml / 1000).toFixed(1), 'l'] : [String(ml), 'ml']);
  $('milkStats').innerHTML = fig(paidWeeks ? `Spent in ${count(paidWeeks, 'week')}` : 'Spent', main ? money(main.amount, '') : '–', cur) + fig('A week', main ? money(main.amount / paidWeeks, '') : '–', cur)
    + fig('A drink', main ? money(main.amount / main.drinks, '') : '–', cur) + fig('Milk used', ...litres(m.ml));
  $('milkList').innerHTML = m.drinks.map(d => `<li><b>${esc(d.name)}</b><span>${d.count} ×</span><em>${litres(d.ml).join(' ')}</em></li>`).join('');
  $('milkNote').innerHTML = [m.cost.length > 1 ? `Not added: ${m.cost.slice(1).map(c => `${esc(money(c.amount, c.currency || 'without a currency'))} for ${count(c.drinks, 'drink')}`).join(', ')}.` : '',
    m.unpriced ? `<em>${count(m.unpriced, 'drink')} of ${m.count}</em> took milk from no carton, or from one without a price: that milk is not in the cost. Add the price on <a href="milk.html">Milk</a>.` : ''].filter(Boolean).join(' ');
  const last = m.weeks.length - 1, used = drawBars($('milkChart'), m.weeks.map((w, i) => ({ t: w.t, title: `Week of ${shortDate(w.t)}: ${num(w.ml)} ml`,
    parts: w.ml ? [{ v: w.ml, fill: i === last ? 'var(--gm-text)' : 'color-mix(in srgb,var(--gm-text) 45%,var(--gm-surface))' }] : [] })),
  `Milk a week, in ml: ${m.weeks.map(w => `${shortDate(w.t)} ${w.ml}`).join(', ')}`);
  if (used < 0) {
    $('milkChart').innerHTML = `<p class="in-empty">${state.milkError ? `Could not load the milk: ${esc(state.milkError)}` : state.milk.length ? 'No drinks in these weeks.' : 'No drinks logged yet. Log one on <a href="milk.html">Milk</a>.'}</p>`;
    $('milkSay').textContent = '';
  } else sayMilk(firstTold(used, m.weeks.length));
}
function sayMilk(i) {
  const m = state.use, w = m.weeks[i], now = i === m.weeks.length - 1 ? ' This week is not over yet.' : '';
  markWeek($('milkChart'), i);
  const cost = Object.entries(w.cost).map(([cur, c]) => money(c.amount, cur)).join(' + ');
  $('milkSay').innerHTML = `<b>${esc(weekName(w.t))}:</b> ${w.ml ? `${num(w.ml)} ml in ${count(w.count, 'drink')}${cost ? `, ${esc(cost)}` : ''}.` : 'no milk.'}${now}`;
}

// --- the range, the drawing, the data ---
const firstDrink = () => (state.milk.length ? new Date(`${state.milk[0].week}T12:00:00`).getTime() : Infinity);
function render() {
  const now = Date.now(), days = /** @type {any} */ (RANGES.find(r => r[0] === state.range)[2]);
  const rows = filterShots([...state.rows], { now, beans: state.beans });
  state.slots = coffeeSlots(rows, state.beans);
  const sp = weeklySpend(rows, state.beans, { now, days, currency: state.currency, since: firstDrink() });
  renderCoffee(sp);
  renderMilk(milkUse(state.milk, sp.weeks, state.currency));
}
$('ranges').innerHTML = RANGES.map(([k, label]) => `<button type="button" data-range="${k}" aria-pressed="${k === state.range}">${label}</button>`).join('');
$('ranges').addEventListener('click', e => {
  const b = e.target.closest('[data-range]');
  if (!b) return;
  state.range = b.dataset.range;
  try { localStorage.setItem('gm-usage-range', state.range); } catch {}
  $('ranges').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  if (state.loaded) render();
});
// the charts are drawn at their shown width: again when it changes
let shownWidth = 0;
new ResizeObserver(([entry]) => {
  const w = Math.round(entry.contentRect.width);
  if (w === shownWidth) return;
  shownWidth = w;
  if (state.loaded) render();
}).observe($('usage'));
async function load() {
  try {
    const [insights, beans, settings, milk] = await Promise.all([api('/api/insights'), api('/api/beans').catch(() => []), api('/api/settings').catch(() => ({})),
      api('/api/milk').catch(e => { state.milkError = e.message; return null; })]);
    state.rows = insights.shots || [];
    state.beans = Array.isArray(beans) ? beans : beans.beans || [];
    state.currency = settings.currency || '';   // a price without a currency of its own (Settings -> BenchMate)
    state.milk = milk?.summary.weeks || [];
    state.loaded = true;
    render();
  } catch (e) {
    $('spendChart').innerHTML = `<p class="in-empty">Could not load the shots: ${esc(e.message)}</p>`;
  }
}
document.addEventListener('gm-currency-saved', e => { state.currency = e.detail?.currency || ''; if (state.loaded) render(); });
load();
