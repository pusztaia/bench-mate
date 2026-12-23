// @ts-check
// Beans -> a coffee's Details -> "What works" (1.5.32): where the favourite shots' recipe lies and how the execution score moves with the age of the beans.
// cardHtml is a pure function (tests/run-bean-working-card.mjs); mountWorking reads the app's own routes only (nothing is written, nothing leaves this server)
// and works out the execution score of the coffee's shots that have none yet (tech-scores.js, kept on the server like the Insights page does).
import { esc, api } from './util.js';
import { analyse } from './bean-working.js';
import { beanForShot } from './insights-engine.js';
import { scoreShots } from './tech-scores.js';

const fmt = (v, digits) => String(Number(Number(v).toFixed(digits)));
const span = (r, f) => (r ? `${fmt(r.lo, f.digits)}–${fmt(r.hi, f.digits)}${f.unit ? ` ${f.unit}` : ''}` : '–');
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

function recipeHtml(m) {
  const r = m.recipe;
  if (!r.enough) return `<p class="wk-sub">Where your good shots are: mark at least ${r.need} shots as favourites in the Viewer (the heart by the stars). ${r.have} of ${r.need} so far.</p>`;
  const rows = r.figures.map(f => {
    const where = f.inside == null ? '' : f.inside ? 'inside' : 'outside';
    return `<tr><th scope="row">${esc(f.label)}</th><td>${esc(span(f.good, f))}</td><td>${esc(span(f.all, f))}</td>`
      + `<td>${f.last == null ? '–' : `${esc(fmt(f.last, f.digits))}${f.unit ? ` ${esc(f.unit)}` : ''}${where ? ` <span class="wk-where ${where}">${where}</span>` : ''}`}</td></tr>`;
  }).join('');
  const words = r.grindWords.length ? `<p class="wk-sub">Grind (words): ${r.grindWords.map(esc).join(', ')}</p>` : '';
  return `<h4>Where your good shots are</h4><p class="wk-sub">${plural(r.have, 'favourite')}${r.figures[0]?.good.iqr ? ': the middle half of them' : ': from the lowest to the highest'}.</p>`
    + `<div class="wk-scroll"><table class="wk-table"><thead><tr><th></th><th>Favourites</th><th>All shots</th><th>Latest shot</th></tr></thead><tbody>${rows}</tbody></table></div>${words}`;
}

const AGE_NOTE = {
  'no-roast': 'Add a roast date to a bag of this coffee (Edit) to see how the shots change with the age of the beans.',
  few: 'Not enough shots yet: this needs at least 3 age windows with 3 scored shots each.',
  flat: 'No clear change with the age of the beans yet: the best and the weakest window are within 5 points.',
};

function ageHtml(m) {
  const a = m.age;
  const peak = a.buckets.find(b => b.from === a.peakFrom);
  const note = a.note === 'peak' && peak ? `Best execution at ${peak.from}–${peak.to} days after roasting.` : AGE_NOTE[a.note];
  const bars = a.buckets.map(b => `<li class="wk-bucket${b.from === a.peakFrom ? ' peak' : ''}"><span class="wk-range">${b.from}–${b.to} d</span>`
    + `<span class="wk-bar" role="img" aria-label="${b.meanScore == null ? 'No scored shots' : `Execution score ${Math.round(b.meanScore)} of 100`}"><i style="width:${b.meanScore == null ? 0 : Math.round(b.meanScore)}%"></i></span>`
    + `<span class="wk-val">${b.meanScore == null ? '–' : Math.round(b.meanScore)}</span><span class="wk-sub">${plural(b.n, 'shot')}, ${b.good} favourite${b.good === 1 ? '' : 's'}</span></li>`).join('');
  return `<h4>With the age of the beans</h4><p class="wk-sub">${esc(note)}</p>${bars ? `<ul class="wk-buckets">${bars}</ul>` : ''}`
    + '<p class="wk-sub">The execution score says how well the machine did what the profile asked, not how it tasted: read it with the favourites.</p>';
}

export function cardHtml(m, { scoring = '', error = '' } = {}) {
  const c = m.counts;
  return `<div class="wk-card"><p class="wk-head">${plural(c.shots, 'shot')}, ${plural(c.good, 'favourite')}, ${c.scored} scored</p>`
    + `${scoring ? `<p class="wk-status" role="status">${esc(scoring)}</p>` : ''}${error ? `<p class="wk-status bad" role="status">The shots could not be read: ${esc(error)}</p>` : ''}`
    + `${recipeHtml(m)}${ageHtml(m)}</div>`;
}

// scoreShots takes one run at a time per page and drops a call made during a run (it only queues the newest): two folds opened one after the other must score in turn
let turn = Promise.resolve();
export function scoreInTurn(rows, opts, run = scoreShots) {
  const next = turn.then(() => run(rows, opts), () => run(rows, opts));
  turn = next.catch(() => {});
  return next;
}

const roastDaysOf = bean => [...(bean.bags || []).map(b => b.roast_date), bean.roast_date].filter(d => typeof d === 'string' && d);

/** Draw the card of `bean` into `host`; `beans` is the whole library (a shot's coffee is found the way the Insights page does it). */
export async function mountWorking(host, bean, beans) {
  const draw = (rows, favorites, opts) => { host.innerHTML = cardHtml(analyse(rows, favorites, roastDaysOf(bean)), opts); };
  const read = async () => {
    const [ins, fav] = await Promise.all([api('/api/insights'), api('/api/shots/favorites')]);
    return { rows: (ins.shots || []).filter(r => beanForShot(r, beans)?.id === bean.id), favorites: fav.favorites || [] };
  };
  let data;
  try { data = await read(); } catch (err) { draw([], [], { error: err.message }); return; }
  draw(data.rows, data.favorites);
  const todo = data.rows.filter(r => r.file && r.score_key && !r.scored);
  if (!todo.length) return;
  draw(data.rows, data.favorites, { scoring: `Scoring ${plural(todo.length, 'shot')}…` });
  try {
    await scoreInTurn(todo, { onProgress: (done, total) => draw(data.rows, data.favorites, { scoring: `Scoring ${done} of ${total}…` }) });
    data = await read();
    draw(data.rows, data.favorites);
  } catch (err) { draw(data.rows, data.favorites, { error: err.message }); }
}
