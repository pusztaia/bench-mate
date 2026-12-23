// @ts-check
/* Beans -> Import -> Read with Gemini: the rule-based draft (the page reader, bean_import.extract_bean) and Gemini's
 * draft (bean_ai.py) side by side, field by field, and the bean made from the user's choices. Pure functions, no DOM
 * or network: beans.html loads it as a classic script (globalThis.GaggiMateBeanMerge), tests/run-tests.mjs imports it.
 * A field is one or more bean keys that belong together (the process with its base process and fermentation, the
 * roast with its level and use, the origins with the species); a choice takes all of them from one side.
 */
(function (/** @type {any} */ root, factory) {
  const merge = factory();
  root.GaggiMateBeanMerge = merge;
  if (typeof module === 'object' && module.exports) module.exports = merge;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const ROAST_LABELS = ['Ultra Light', 'Light', 'Medium-Light', 'Medium', 'Medium-Dark', 'Dark'];
  const num = v => (typeof v === 'number' && isFinite(v) ? String(+v.toFixed(2)) : '');

  // what a row shows is what is compared: every key of the field is in its text (a base process, a roast level or a
  // species that differs is a difference the user sees and chooses)
  function originsText(b) {
    const countries = (b.origins || []).map(o => (o.percent != null ? `${o.country} ${num(o.percent)}%` : o.country)).join(', ');
    return [countries, b.species || ''].filter(Boolean).join(' · ');
  }
  function processText(b) {
    const base = b.base_process ? `${b.base_process}${b.fermentation && b.fermentation !== 'None' ? ` + ${b.fermentation}` : ''}` : '';
    return [b.process, base ? `base: ${base}` : ''].filter(Boolean).join(' · ');
  }
  function roastText(b) {
    const level = Number.isInteger(b.roast_level) ? ROAST_LABELS[b.roast_level] : '';
    return [b.roast, level ? `level: ${level}` : '', b.roast_profile ? `for ${b.roast_profile}` : ''].filter(Boolean).join(' · ');
  }
  function altitudeText(b) {
    if (b.altitude) return b.altitude;
    const lo = b.altitude_min_m, hi = b.altitude_max_m;
    if (lo == null && hi == null) return '';
    return lo != null && hi != null && lo !== hi ? `${num(lo)}–${num(hi)} m` : `${num(lo ?? hi)} m`;
  }
  function brewText(b) {
    const r = b.brew || {};
    const yieldG = r.yield_g ?? (r.dose_g != null && r.ratio != null ? r.dose_g * r.ratio : null);
    return [r.dose_g != null ? `${num(r.dose_g)} g${yieldG != null ? ` → ${num(yieldG)} g` : ''}` : '',
      r.ratio != null ? `1:${num(r.ratio)}` : '', r.temperature_c != null ? `${num(r.temperature_c)} °C` : '',
      r.time_s != null ? `${num(r.time_s)} s` : '', r.note || ''].filter(Boolean).join(' · ');
  }

  // [key, label, the bean keys taken together, how it is shown]
  const FIELDS = [
    ['name', 'Name', ['name'], b => b.name || ''],
    ['roaster', 'Roaster', ['roaster'], b => b.roaster || ''],
    ['origins', 'Origin', ['origins', 'species'], originsText],
    ['region', 'Region', ['region'], b => b.region || ''],
    ['farm', 'Farm', ['farm'], b => b.farm || ''],
    ['producer', 'Producer', ['producer'], b => b.producer || ''],
    ['altitude', 'Altitude', ['altitude', 'altitude_min_m', 'altitude_max_m'], altitudeText],
    ['variety', 'Variety', ['variety'], b => b.variety || ''],
    ['process', 'Process', ['process', 'base_process', 'fermentation'], processText],
    ['roast', 'Roast', ['roast', 'roast_level', 'roast_profile'], roastText],
    ['tasting_notes', 'Tasting notes', ['tasting_notes'], b => (b.tasting_notes || []).join(', ')],
    ['harvest', 'Harvest', ['harvest'], b => b.harvest || ''],
    ['importer', 'Importer', ['importer'], b => b.importer || ''],
    ['certification', 'Certification', ['certification'], b => b.certification || ''],
    ['roast_date', 'Roast date', ['roast_date'], b => b.roast_date || ''],
    ['pack_weight_g', 'Pack', ['pack_weight_g'], b => (b.pack_weight_g != null ? `${num(b.pack_weight_g)} g` : '')],
    ['price', 'Price', ['price', 'currency'], b => (b.price != null ? `${num(b.price)} ${b.currency || ''}`.trim() : '')],
    ['brew', 'Recipe', ['brew'], brewText],
    ['score', 'Score', ['score'], b => (b.score != null ? num(b.score) : '')],
    ['description', 'Description', ['description'], b => b.description || ''],
  ].map((/** @type {any} */ [key, label, keys, show]) => ({ key, label, keys, show }));

  const empty = v => v == null || v === '' || (Array.isArray(v) ? !v.length
    : typeof v === 'object' && Object.values(v).every(empty));  // a recipe with nothing in it is empty too
  const same = (a, b) => a.replace(/\s+/g, ' ').trim().toLowerCase() === b.replace(/\s+/g, ' ').trim().toLowerCase();

  const has = (b, f) => f.keys.some(k => !empty(b[k]));
  const blank = v => (Array.isArray(v) ? [] : typeof v === 'string' ? '' : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).map(k => [k, blank(v[k])])) : null);
  /** The field as it would be if Gemini's is taken: its own value, and each companion Gemini has (species, base
   *  process, roast level…), else the first side's companion. Gemini found nothing for the field: all of it emptied. */
  function aiView(f, pageBean, aiBean) {
    const v = {};
    const found = has(aiBean, f);
    f.keys.forEach((k, i) => {
      if (!found) v[k] = blank(pageBean[k]);
      else v[k] = i === 0 || !empty(aiBean[k]) ? aiBean[k] ?? null : pageBean[k] ?? null;
    });
    return v;
  }

  // Gemini found the field with a web search (bean_ai.py marks it 'gemini-search'), not on the page or the saved coffee
  const fromWeb = (aiBean, key) => !!(aiBean && aiBean.sources && aiBean.sources[key] === 'gemini-search');

  /** One row per field either side has: {key, label, page, ai, state, web} — state 'same' (the same text, case and
   *  spaces aside), 'page' (only the first side has it: Gemini found nothing), 'ai' (only Gemini) or 'differ'. `ai` is
   *  the field as taking Gemini's would make it (aiView); `web`: Gemini's value came from a web search. */
  function compare(pageBean, aiBean) {
    const rows = [];
    pageBean = pageBean || {}; aiBean = aiBean || {};
    for (const f of FIELDS) {
      const pageHas = has(pageBean, f), aiHas = has(aiBean, f);
      if (!pageHas && !aiHas) continue;
      const page = f.show(pageBean), ai = aiHas ? f.show(aiView(f, pageBean, aiBean)) : '';
      const state = same(page, ai) ? 'same' : !pageHas ? 'ai' : !aiHas ? 'page' : 'differ';
      rows.push({ key: f.key, label: f.label, page, ai, state, web: aiHas && fromWeb(aiBean, f.key) });
    }
    return rows;
  }

  /** Which side a row takes: the user's choice wherever the two are not the same — where they differ (default
   *  `fallback`: the page reader's on import, Gemini's on a re-read, which is asked for to get the coffee in English),
   *  where only Gemini found the field (default take it; 'page' leaves it empty) and where Gemini found nothing (default
   *  keep the first side's; 'ai' empties it). The same in both: the first side's. */
  function pick(row, choices, fallback = 'page') {
    const c = (choices || {})[row.key];
    if (row.state === 'ai') return c === 'page' ? 'page' : 'ai';
    if (row.state === 'page') return c === 'ai' ? 'ai' : 'page';
    if (row.state === 'differ') return c === 'ai' || c === 'page' ? c : fallback;
    return 'page';
  }

  /** The draft to check and save: the first side's bean with the fields taken from Gemini as the rows showed them
   *  (aiView: all their keys), marked 'gemini' in sources ('gemini-search' when found by a web search). Neither input
   *  is changed. */
  function merge(pageBean, aiBean, choices, fallback = 'page') {
    const out = JSON.parse(JSON.stringify(pageBean || {}));
    out.sources = { ...(out.sources || {}) };
    for (const row of compare(pageBean, aiBean)) {
      if (pick(row, choices, fallback) !== 'ai') continue;
      const f = FIELDS.find(x => x.key === row.key);
      Object.assign(out, JSON.parse(JSON.stringify(aiView(f, pageBean || {}, aiBean || {}))));
      out.sources[row.key] = row.web ? 'gemini-search' : 'gemini';
    }
    if (!out.url && aiBean && aiBean.url) out.url = aiBean.url;
    return out;
  }

  return { FIELDS, ROAST_LABELS, compare, pick, merge };
});
