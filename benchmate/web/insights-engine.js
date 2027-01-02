// @ts-check
// Shots -> Insights without the DOM: the filter, the headline, the score trend, the recipe on average,
// the coffee year and the streaks, from the rows of GET /api/insights. shot-insights.html draws with
// these; tests/run-tests.mjs tests them. Dates are the browser's local days.

export const DAY_MS = 24 * 60 * 60 * 1000;
export const RANGES = [['7', '7 d', 7], ['30', '30 d', 30], ['90', '90 d', 90], ['all', 'All', Infinity]];

// The rating's stars (1-5) as a 0-100 score; unrated (0) is none.
export const starScore = rating => (Number(rating) >= 1 ? Math.min(5, Number(rating)) * 20 : null);
export const isPerfect = row => Number(row?.rating) === 5;

const fold = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
const mean = xs => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const num = v => { const n = typeof v === 'string' ? parseFloat(v.replace(',', '.')) : Number(v); return Number.isFinite(n) ? n : null; };

export const shotTime = row => { const t = Date.parse(row?.timestamp_iso_utc || ''); return Number.isFinite(t) ? t : null; };
export function dayKey(t) {
  const d = new Date(t);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
const startOfDay = t => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
const addDays = (t, n) => { const d = new Date(t); d.setDate(d.getDate() + n); return d.getTime(); };

// The coffee of a shot in the library: the linked bean, else the one bean of that name.
export function beanForShot(row, beans) {
  const id = row?.notes?.bean_id;
  if (id) { const b = beans.find(x => x.id === id); if (b) return b; }
  const name = fold(row?.notes?.beanType);
  if (!name) return null;
  const same = beans.filter(b => fold(b.name) === name);
  return same.length === 1 ? same[0] : null;
}
export const coffeeName = (row, beans) => beanForShot(row, beans)?.name || row?.notes?.beanType || '';

// The shots of the last `days` days (Infinity: all) whose coffee, its origin country or the profile contains the query,
// and, with a beanId, of that library coffee only.
export function filterShots(rows, { days = Infinity, query = '', now = Date.now(), beans = [], beanId = '' } = {}) {
  const q = fold(query);
  const from = Number.isFinite(days) ? startOfDay(addDays(now, -(days - 1))) : -Infinity;
  return rows.filter(r => {
    const t = shotTime(r);
    if (t == null || t < from || t > now + DAY_MS) return false;
    if (beanId && beanForShot(r, beans)?.id !== beanId) return false;
    return !q || fold(coffeeName(r, beans)).includes(q) || fold(r.profile_name).includes(q)
      || (beanForShot(r, beans)?.origins || []).some(o => fold(o.country).includes(q));
  });
}

// The library's coffees that have shots, for the coffee picker: [{bean, count}], by name.
export function beansWithShots(rows, beans) {
  const counts = new Map();
  for (const r of rows) { const b = beanForShot(r, beans); if (b) counts.set(b, (counts.get(b) || 0) + 1); }
  return [...counts].map(([bean, count]) => ({ bean, count }))
    .sort((a, b) => String(a.bean.name).localeCompare(String(b.bean.name)) || String(a.bean.roaster || '').localeCompare(String(b.bean.roaster || '')));
}

// One shot's coffee as a key: the library bean's id, else the name in its note; '' without a coffee.
export const coffeeKey = (row, beans) => beanForShot(row, beans)?.id || (fold(row?.notes?.beanType) && `name:${fold(row.notes.beanType)}`) || '';

// The coffees of the shots, the most recently brewed first and the shots without a coffee last:
// [{key, name, roaster (only when two coffees share the name), rows (oldest first), stars (1-5), tech}].
export function coffeeLanes(rows, beans) {
  const groups = new Map();
  for (const r of [...rows].sort((a, b) => shotTime(a) - shotTime(b))) {
    const key = coffeeKey(r, beans);
    if (!groups.has(key)) groups.set(key, { key, name: coffeeName(r, beans).trim(), roaster: beanForShot(r, beans)?.roaster || '', rows: [] });
    groups.get(key).rows.push(r);
  }
  const list = [...groups.values()], last = g => shotTime(g.rows[g.rows.length - 1]);
  return list.map(g => ({ ...g, roaster: list.some(x => x !== g && fold(x.name) === fold(g.name)) ? g.roaster : '',
    stars: mean(g.rows.filter(r => r.rating >= 1).map(r => Number(r.rating))), tech: mean(g.rows.map(r => r.tech_score).filter(Number.isFinite)) }))
    .sort((a, b) => Number(!a.key) - Number(!b.key) || last(b) - last(a));
}

// The colour slot (1..slots) of each coffee, by name: the coffees in the order of their first shot take the slots in turn, so a
// coffee keeps its colour whatever the filter; only the `slots` coffees started last have one (older ones: 0, the neutral colour).
export function coffeeSlots(rows, beans, slots = 7) {
  const names = [];
  for (const r of [...rows].sort((a, b) => shotTime(a) - shotTime(b))) { const n = coffeeName(r, beans).trim(); if (n && !names.includes(n)) names.push(n); }
  return new Map(names.map((n, i) => [n, i >= names.length - slots ? i % slots + 1 : 0]));
}

// How many shots have a coffee of the library (beanForShot): the map and the coffee picker only see those.
export const linkedCount = (rows, beans) => rows.filter(r => beanForShot(r, beans)).length;

// The headline: shot count, the mean star score and technical score, last week's star mean against it.
export const HIGH_SCORE = 85;
export function headline(rows, { days = Infinity, now = Date.now() } = {}) {
  const stars = rows.map(r => starScore(r.rating)).filter(v => v != null);
  const techs = rows.map(r => r.tech_score).filter(Number.isFinite);
  const weekFrom = startOfDay(addDays(now, -6));
  const week = rows.filter(r => shotTime(r) >= weekFrom).map(r => starScore(r.rating)).filter(v => v != null);
  const starMean = mean(stars), techMean = mean(techs), weekMean = mean(week);
  const span = Number.isFinite(days) ? `in the last ${days} days` : 'in all';
  const count = `${rows.length} shot${rows.length === 1 ? '' : 's'} ${span}`, five = v => (v / 20).toFixed(1);
  let word, detail;
  if (!rows.length) { word = 'No shots yet.'; detail = `No shots ${span}.`; }
  else if (starMean == null) { word = 'Not rated yet.'; detail = `${count}. Rate them in the Viewer to see how they taste.`; }
  else if (weekMean == null) { word = 'Quiet week.'; detail = `${count}. None rated in the last week.`; }
  else {
    const diff = weekMean - starMean;
    // a week that is still excellent (≥ 85, four stars and up) is not "dipping" for a few points below a high average
    word = diff >= 3 ? 'Improving.' : diff <= -3 ? (weekMean >= HIGH_SCORE ? 'Holding high.' : 'Dipping.') : 'Steady.';
    detail = `${count}. Your last week averaged ${five(weekMean)} stars, against ${five(starMean)} overall.`;
  }
  return { count: rows.length, rated: stars.length, scored: techs.length, starMean, techMean, weekMean, word, detail };
}

// One trend point per shot, oldest first: its star score and technical score (either can be null).
export const trendPoints = rows => rows.map(r => ({ t: shotTime(r), id: r.id, star: starScore(r.rating), tech: Number.isFinite(r.tech_score) ? r.tech_score : null }));

// The moving average of `key` at each point (oldest first): the mean of the values of the last `days` days up to
// and including that shot (null while there is none). Set as `${key}Avg`.
export function movingAverage(points, key, days = 7) {
  const span = days * DAY_MS;
  let from = 0;
  return points.map((p, i) => {
    while (points[from].t <= p.t - span) from++;
    const vals = points.slice(from, i + 1).map(q => q[key]).filter(v => v != null);
    return { ...p, [`${key}Avg`]: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null };
  });
}

// The recipe on average: brew time, grind range, dose, yield (entered, else measured) and ratio.
export function recipe(rows) {
  const times = rows.map(r => num(r.duration_s)).filter(v => v != null && v > 0);
  const doses = rows.map(r => num(r.notes?.doseIn)).filter(v => v != null && v > 0);
  const yieldOf = r => num(r.notes?.doseOut) ?? num(r.final_weight_g);
  const yields = rows.map(yieldOf).filter(v => v != null && v > 0);
  const ratios = rows.map(r => { const d = num(r.notes?.doseIn), y = yieldOf(r); return d > 0 && y > 0 ? y / d : null; }).filter(v => v != null);
  const grinds = rows.map(r => String(r.notes?.grindSetting ?? '').trim()).filter(Boolean);
  let grind = null;
  if (grinds.length && grinds.every(g => /^\d+([.,]\d+)?$/.test(g))) {  // settings as numbers: the range
    const numeric = grinds.map(num), lo = Math.min(...numeric), hi = Math.max(...numeric);
    grind = lo === hi ? fmt(lo) : `${fmt(lo)}–${fmt(hi)}`;
  } else if (grinds.length) {  // words or mixed: the most used settings
    const counts = new Map();
    grinds.forEach(g => counts.set(g, (counts.get(g) || 0) + 1));
    grind = [...counts].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([g]) => g).join(', ');
  }
  return { brewTimeS: mean(times), grind, doseG: mean(doses), yieldG: mean(yields), ratio: mean(ratios) };
}
const fmt = v => (Number.isInteger(v) ? String(v) : v.toFixed(1));

// The grind setting used most (as typed), null without one; on a tie the newer one of rows given oldest first.
export function usualGrind(rows) {
  const counts = new Map();
  for (const r of rows) { const g = String(r.notes?.grindSetting ?? '').trim().replace(',', '.'); if (g) counts.set(g, (counts.get(g) || 0) + 1); }
  return [...counts].reverse().sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
}
// The lowest and highest time, dose and yield of the shots: {time, dose, yield}, each [lo, hi] or null.
export function recipeSpread(rows) {
  const span = get => { const v = rows.map(get).filter(x => x != null && x > 0); return v.length ? [Math.min(...v), Math.max(...v)] : null; };
  return { time: span(r => num(r.duration_s)), dose: span(r => num(r.notes?.doseIn)), yield: span(r => num(r.notes?.doseOut) ?? num(r.final_weight_g)) };
}
// The shots whose grind setting is a number, oldest first: [{row, grind}] (the chart of one coffee).
export const grindSteps = rows => rows.filter(r => /^\d+([.,]\d+)?$/.test(String(r.notes?.grindSetting ?? '').trim())).map(row => ({ row, grind: num(String(row.notes.grindSetting).trim()) }));

// One recipe per coffee (a grind range over two coffees is no recipe): [{name, count, ...recipe}], the most
// brewed first; shots without a coffee together under name '' at the end.
export function recipesByCoffee(rows, beans = []) {
  const groups = new Map();
  for (const r of rows) {
    const name = coffeeName(r, beans).trim(), key = fold(name);
    if (!groups.has(key)) groups.set(key, { name, rows: [] });
    groups.get(key).rows.push(r);
  }
  return [...groups.values()]
    .map(g => ({ name: g.name, count: g.rows.length, ...recipe(g.rows), usualGrind: usualGrind(g.rows) }))
    .sort((a, b) => /** @type {any} */ ((!a.name)) - /** @type {any} */ ((!b.name)) || b.count - a.count || a.name.localeCompare(b.name));
}

// The coffee year's length in weeks: the last 12 months, but a short history starts at its first shot (at least
// 9 weeks), so the grid is not a year of empty cells.
export function yearWeeks(rows, { now = Date.now(), max = 53, min = 9 } = {}) {
  const times = rows.map(shotTime).filter(t => t != null && t <= now + DAY_MS);
  if (!times.length) return min;
  // whole weeks between the two Mondays (rounded: a clock change makes a week an hour shorter or longer)
  const weeks = Math.round((mondayOf(now) - mondayOf(Math.min(...times))) / (7 * DAY_MS)) + 1;
  return Math.max(min, Math.min(max, weeks));
}

// --- What the coffee cost: per shot, per week -------------------------------------
export const DEFAULT_DOSE_G = 18;  // as the Beans page's stock (a shot without a dose and a coffee without a recipe)

// A shot's coffee in grams: the dose in its note, else the owner's dose for its coffee, else the recipe's, else 18 g.
export function shotDose(row, bean) {
  return [num(row?.notes?.doseIn), num(bean?.my_dose_g), num(bean?.brew?.dose_g)].find(v => v != null && v > 0) ?? DEFAULT_DOSE_G;
}
// What one gram of a coffee costs: its price over its pack size (else the weight of its first bag); null without both.
export function pricePerGram(bean) {
  const price = num(bean?.price);
  const pack = num(bean?.pack_weight_g) ?? num((bean?.bags || []).find(b => num(b.weight_g) > 0)?.weight_g);
  return price > 0 && pack > 0 ? price / pack : null;
}
// One gram of one bag: its own price over its weight; without its own price, the coffee's.
export function bagPricePerGram(bean, bag) {
  const price = num(bag?.price), weight = num(bag?.weight_g);
  return price > 0 && weight > 0 ? price / weight : pricePerGram(bean);
}
// The bag open on a day: the latest one opened up to that day ('Opened' in the Bags table); null before the first.
const bagOpenOn = (bean, day) => (bean?.bags || []).reduce((best, b) => (b.opened_at && b.opened_at <= day && (!best || b.opened_at >= best.opened_at) ? b : best), null);
// One gram of a shot's coffee: by the grams it took from each bag (a rated shot has usage rows); an unrecorded shot by the bag open on its day; else the coffee's price.
export function shotPricePerGram(row, bean) {
  let grams = 0, cost = 0;
  for (const bag of bean?.bags || []) {
    const per = bagPricePerGram(bean, bag);
    for (const u of bag.usage || []) {
      if (per != null && !u.adj && u.shot === row.id && u.g > 0) { grams += u.g; cost += u.g * per; }
    }
  }
  if (grams > 0) return cost / grams;
  const t = shotTime(row);
  return bagPricePerGram(bean, t == null ? null : bagOpenOn(bean, dayKey(t)));
}
// What one brew cost: its coffee's grams × the price of a gram, plus its milk (`milk`: the server's {cost, unpriced} of the shot, null without a drink).
// `parts` are [name, {currency: amount}]; a part without a price is named in `missing`, never counted as 0.
export function brewCost(row, bean, milk, currency = '') {
  const parts = [], missing = [], sums = {};
  const per = bean ? shotPricePerGram(row, bean) : null;
  if (per == null) missing.push('coffee'); else parts.push(['Coffee', { [String(bean.currency || currency).trim()]: per * shotDose(row, bean) }]);
  if (milk) {
    const own = Object.entries(milk.cost || {}).map(([c, v]) => [c || currency, v]);
    if (own.length) parts.push(['Milk', Object.fromEntries(own)]);
    if (milk.unpriced) missing.push('milk');
  }
  for (const [, amounts] of parts) for (const [c, v] of Object.entries(amounts)) sums[c] = (sums[c] || 0) + v;
  return { sums, parts, missing };
}
const mondayOf = t => { const d = startOfDay(t); return addDays(d, -((new Date(d).getDay() + 6) % 7)); };

// The coffee bought for the shots, week by week (Monday first, local time): only shots whose coffee is in the
// library with a price count (the others are counted apart, `unpriced`). One currency is summed: the most used
// one (a coffee's own currency, else `currency`, the one in Settings); shots in another are counted apart too.
// `days`: the time range (at least `minWeeks` weeks are shown); Infinity: from the first shot (at most `maxWeeks`).
// `since`: the weeks from this moment on stay even with no shot in them (Usage: the first milk drink, so both charts show the same weeks).
// A week also has the grams of its shots without a price (`unpricedShots`, `unpricedGrams`: the coffee drunk).
// Returns {weeks: [{t, total, shots, grams, unpricedShots, unpricedGrams, byCoffee: {name: {cost, shots, grams}}}],
// coffees (by cost, biggest first), total, shots, grams, unpriced, unpricedGrams, otherCurrency, assumedCurrency, currency}.
export function weeklySpend(rows, beans, { now = Date.now(), days = Infinity, currency = '', since = Infinity, minWeeks = 4, maxWeeks = 104 } = {}) {
  const all = [];
  for (const r of rows) {
    const t = shotTime(r);
    if (t == null || t > now + DAY_MS) continue;
    const bean = beanForShot(r, beans), per = shotPricePerGram(r, bean);
    const grams = shotDose(r, bean);
    all.push({ t, priced: per != null, name: bean?.name, grams, cost: per == null ? 0 : grams * per,
      currency: String(bean?.currency || currency || '').trim() });
  }
  const priced = all.filter(s => s.priced);
  // the most used currency named; a price with none (no currency on the coffee, none in Settings) is taken as that one
  const counts = new Map();
  priced.filter(s => s.currency).forEach(s => counts.set(s.currency, (counts.get(s.currency) || 0) + 1));
  const cur = [...counts].sort((a, b) => b[1] - a[1])[0]?.[0] ?? (currency || '');
  const lastMonday = mondayOf(now);
  // the weeks shown: from the week the range's first day falls in (the same first day as filterShots), else from
  // the first shot; whole weeks, so the first one may start a few days before the range
  const weeksFrom = t => Math.round((lastMonday - mondayOf(t)) / (7 * DAY_MS)) + 1;
  let n = Number.isFinite(days) ? weeksFrom(startOfDay(addDays(now, -(days - 1))))
    : all.length || Number.isFinite(since) ? weeksFrom(Math.min(since, ...all.map(s => s.t))) : minWeeks;
  n = Math.max(minWeeks, Math.min(maxWeeks, n));
  const from = addDays(lastMonday, -(n - 1) * 7);
  const shown = all.filter(s => s.t >= from);
  const kept = shown.filter(s => s.priced && (s.currency === cur || !s.currency));
  const unpriced = shown.filter(s => !s.priced).length;
  const otherCurrency = shown.filter(s => s.priced && s.currency && s.currency !== cur).length;
  const assumedCurrency = cur ? shown.filter(s => s.priced && !s.currency).length : 0;
  const weeks = Array.from({ length: n }, (_, i) => ({ t: addDays(lastMonday, -(n - 1 - i) * 7), total: 0, shots: 0, grams: 0, unpricedShots: 0, unpricedGrams: 0, byCoffee: {} }));
  const weekOf = t => n - 1 - Math.round((lastMonday - mondayOf(t)) / (7 * DAY_MS));
  const totals = new Map();
  let total = 0, count = 0, grams = 0;
  for (const s of kept) {
    const i = weekOf(s.t);
    if (i < 0 || i >= n) continue;
    const w = weeks[i], c = (w.byCoffee[s.name] ||= { cost: 0, shots: 0, grams: 0 });
    c.cost += s.cost; c.shots++; c.grams += s.grams;
    w.total += s.cost; w.shots++; w.grams += s.grams;
    totals.set(s.name, (totals.get(s.name) || 0) + s.cost);
    total += s.cost; count++; grams += s.grams;
  }
  // the coffee of the shots without a price: no cost, but grams all the same (the coffee drunk, week by week)
  let unpricedGrams = 0;
  for (const s of shown.filter(x => !x.priced)) {
    const i = weekOf(s.t);
    if (i < 0 || i >= n) continue;
    weeks[i].unpricedShots++; weeks[i].unpricedGrams += s.grams; unpricedGrams += s.grams;
  }
  // no empty weeks before the first one with a shot or `since` (at least `minWeeks` stay)
  const keep = Number.isFinite(since) ? mondayOf(since) : Infinity;
  while (weeks.length > minWeeks && !weeks[0].shots && !weeks[0].unpricedShots && weeks[0].t < keep) weeks.shift();
  const coffees = [...totals].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([name]) => name);
  return { weeks, coffees, total, shots: count, grams, unpriced, unpricedGrams, otherCurrency, assumedCurrency, currency: cur };
}

// The milk of the same weeks: `log` is summary.weeks of GET /api/milk (only the weeks with milk), `weeks` those of weeklySpend.
// A carton without a currency counts in `currency` (Settings). Returns {weeks: [{t, ml, count, cost: {currency: {amount, drinks}}}],
// ml, count, unpriced, drinks: [{name, count, ml}] (most first), cost: [{currency, amount, drinks}] (the most used first)}.
export function milkUse(log, weeks, currency = '') {
  const byWeek = new Map(log.map(w => [w.week, w])), kinds = {}, cost = {};
  const out = { ml: 0, count: 0, unpriced: 0 };
  const shown = weeks.map(({ t }) => {
    const w = byWeek.get(dayKey(t)), paid = {};
    if (!w) return { t, ml: 0, count: 0, cost: paid };
    out.ml += w.ml; out.count += w.count; out.unpriced += w.unpriced;
    for (const [name, k] of Object.entries(w.drinks)) {
      const kind = (kinds[name] ||= { name, count: 0, ml: 0 });
      kind.count += k.count; kind.ml += k.ml;
    }
    for (const [cur, c] of Object.entries(w.cost)) {
      for (const sum of [paid, cost]) {
        const slot = (sum[cur || currency] ||= { amount: 0, drinks: 0 });
        slot.amount += c.amount; slot.drinks += c.drinks;
      }
    }
    return { t, ml: w.ml, count: w.count, cost: paid };
  });
  return { ...out, weeks: shown, drinks: Object.values(kinds).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name)),
    cost: Object.entries(cost).map(([cur, c]) => ({ currency: cur, ...c })).sort((a, b) => b.drinks - a.drinks) };
}

// Shots per local day: Map(dayKey -> {count, perfect}).
export function perDay(rows) {
  const days = new Map();
  for (const r of rows) {
    const t = shotTime(r);
    if (t == null) continue;
    const k = dayKey(t), d = days.get(k) || { count: 0, perfect: 0 };
    d.count++; if (isPerfect(r)) d.perfect++;
    days.set(k, d);
  }
  return days;
}

// What was brewed each local day: Map(dayKey -> [[coffee name, shots], ...], the most brewed first; '' = no coffee noted).
export function dayCoffees(rows, beans) {
  const days = new Map();
  for (const r of rows) {
    const t = shotTime(r);
    if (t == null) continue;
    const k = dayKey(t), name = coffeeName(r, beans).trim(), m = days.get(k) || new Map();
    m.set(name, (m.get(name) || 0) + 1);
    days.set(k, m);
  }
  return new Map([...days].map(([k, m]) => [k, [...m].sort((a, b) => b[1] - a[1])]));
}

// The coffee year: `weeks` columns (Monday first) ending with this week; each cell {key, t, count, perfect, future};
// months: the column where each month starts.
export function coffeeYear(rows, { now = Date.now(), weeks = 53 } = {}) {
  const days = perDay(rows);
  const today = startOfDay(now);
  const monday = addDays(today, -((new Date(today).getDay() + 6) % 7));
  const first = addDays(monday, -(weeks - 1) * 7);
  const cols = [], months = [];
  let max = 0, lastMonth = null;
  for (let w = 0; w < weeks; w++) {
    const col = [];
    for (let d = 0; d < 7; d++) {
      const t = addDays(first, w * 7 + d), k = dayKey(t), v = days.get(k) || { count: 0, perfect: 0 };
      max = Math.max(max, v.count);
      col.push({ key: k, t, count: v.count, perfect: v.perfect, future: t > today });
    }
    const month = new Date(col[0].t).getMonth();
    if (month !== lastMonth) { months.push({ col: w, label: new Date(col[0].t).toLocaleDateString('en-GB', { month: 'short' }) }); lastMonth = month; }
    cols.push(col);
  }
  return { cols, months, max };
}

// Streaks of days with a shot (the current one counts from yesterday when today has none yet),
// the busiest day and the perfect (5-star) shots.
export function streaks(rows, { now = Date.now() } = {}) {
  const days = perDay(rows);
  const today = startOfDay(now);
  const start = days.has(dayKey(today)) ? today : addDays(today, -1);
  let current = 0;
  while (days.has(dayKey(addDays(start, -current)))) current++;
  const sorted = [...days.keys()].sort();
  let longest = { days: 0, from: null, to: null }, runFrom = null, prev = null, run = 0;
  for (const k of sorted) {
    const t = Date.parse(`${k}T12:00:00`);
    run = prev != null && Math.round((t - prev) / DAY_MS) === 1 ? run + 1 : 1;
    if (run === 1) runFrom = k;
    if (run > longest.days) longest = { days: run, from: runFrom, to: k };
    prev = t;
  }
  let busiest = null;
  for (const [k, v] of days) if (!busiest || v.count > busiest.count || v.count === busiest.count && k > busiest.key) busiest = { key: k, count: v.count };
  const perfect = rows.filter(isPerfect).length;
  return { current, longest, busiest, perfect, perfectShare: rows.length ? perfect / rows.length : null };
}

// A local day key as "9 July" (en-GB, like the rest of the app).
export const dayLabel = k => (k ? new Date(`${k}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }) : '');

/**
 * The y range of the score trend (scores 0 to 100): it follows the data, in multiples of 10, at least 20 wide and never past 0..100 (no data: the whole range).
 * When every shot scores 100 the old fixed 60..100 range drew one flat line at the top; this one gives the axis 80..100 so that a dip would show.
 */
export function scoreRange(values) {
  const v = (values ?? []).filter(x => typeof x === 'number' && Number.isFinite(x));
  if (!v.length) return [0, 100];
  let lo = Math.max(0, Math.floor((Math.min(...v) - 5) / 10) * 10), hi = Math.min(100, Math.ceil((Math.max(...v) + 5) / 10) * 10);
  if (hi - lo < 20) { if (hi >= 100) lo = Math.max(0, hi - 20); else hi = Math.min(100, lo + 20); }
  return [lo, hi];
}
