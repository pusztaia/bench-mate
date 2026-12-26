// @ts-check
// Coffee water from distilled water and two salts (Epsom salt for GH, baking soda for KH): the four recipes of the coffee-profiles guide
// (docs/brewing/kaveviz-5l-epsom-bikarbonat.md) and a rule that suggests one for a coffee. A taste suggestion, not a rule and not a machine specification. Pure.

export const LITRES = 5;
export const EPSOM_PER_GH = 0.01225;   // g of MgSO4·7H2O per 5 L for each ppm of GH
export const SODA_PER_KH = 0.0084;     // g of NaHCO3 per 5 L for each ppm of KH

/** Grams of the two salts for 5 L of distilled water, to two decimals. */
export function salts(gh, kh) {
  return { epsom: Math.round(gh * EPSOM_PER_GH * 100) / 100, soda: Math.round(kh * SODA_PER_KH * 100) / 100 };
}

const R = (id, name, gh, kh, aim, fits) => ({ id, name, gh, kh, aim, fits, ...salts(gh, kh) });
export const RECIPES = [
  R('A', 'Clarity', 70, 30, 'clean, tea-like, floral, citrus; bright acids', 'light washed coffees: Kenya, Ethiopia, floral and tea-like'),
  R('B', 'Juicy', 75, 35, 'juicy, sweet, intense fruit with the acids still distinct', 'clean naturals: berry, melon, stone fruit'),
  R('C', 'Balanced', 70, 40, 'sweetness, acidity and body in balance', 'the default: any espresso, and the first dial-in of a new coffee'),
  R('D', 'Round', 70, 50, 'rounder acidity; tames a dominant winey or fermented note', 'anaerobic, jammy, winey coffees'),
];
export const recipe = id => RECIPES.find(r => r.id === id) || null;

export const KH_STEP = 5, KH_FROM = 25, KH_TO = 55;   // one step of the fine-tuning, and how far it goes
/**
 * What to weigh for `litres` of distilled water: { gh, kh, epsom, soda, off }, grams unrounded. shift: ppm of KH added to the recipe.
 * off: how far (in %) a scale that shows 0.01 g can be from the baking soda.
 */
export function mix(id, shift = 0, litres = LITRES) {
  const r = recipe(id) || RECIPES[2], kh = Math.min(KH_TO, Math.max(KH_FROM, r.kh + shift)), part = litres / LITRES;
  const epsom = r.gh * EPSOM_PER_GH * part, soda = kh * SODA_PER_KH * part;
  return { id: r.id, name: r.name, gh: r.gh, kh, epsom, soda, off: 0.005 / soda * 100 };
}

const has = (notes, words) => notes.some(n => words.some(w => n.includes(w)));
const FERMENTY = ['wine', 'winey', 'sangria', 'jam', 'jammy', 'ferment', 'boozy', 'rum', 'liqueur'];
const CLARITY = ['floral', 'flower', 'jasmine', 'tea', 'bergamot', 'hibiscus', 'rosehip', 'rose hip', 'citrus', 'lemon', 'lime', 'grapefruit', 'pomelo', 'orange blossom', 'elderflower'];
const FRUITY = ['berry', 'berries', 'blueberry', 'strawberry', 'raspberry', 'blackcurrant', 'currant', 'melon', 'peach', 'apricot', 'plum', 'cherry', 'tropical', 'mango', 'pineapple', 'apple', 'grape', 'juicy'];

/**
 * The water suggested for a coffee: { id, why, alt } (alt is the recipe to try if the first one disappoints, or null).
 * bean: { base_process: 'Washed'|'Natural'|'Honey'|null, fermentation: string|null, roast_level: 0..5|null (Ultra Light..Dark), tasting_notes: [string] }.
 */
export function suggestWater(bean = {}) {
  const notes = (bean.tasting_notes || []).map(n => String(n).toLowerCase());
  const base = bean.base_process || '', ferm = String(bean.fermentation || '').toLowerCase();
  const roast = bean.roast_level;
  const fermented = (ferm && ferm !== 'none') || has(notes, FERMENTY);
  if (fermented) return { id: 'D', why: ferm && ferm !== 'none' ? `${ferm} fermentation: a rounder acidity keeps the fermented note in check` : 'winey or jammy notes: a rounder acidity keeps them in check', alt: 'C' };
  if (roast != null && roast >= 4) return { id: 'C', why: 'a darker roast: the balanced water is the safe choice', alt: 'D' };
  if (base === 'Washed' && has(notes, CLARITY)) return { id: 'A', why: 'washed with floral, tea or citrus notes: low alkalinity keeps them bright', alt: 'C' };
  if (base === 'Natural' && has(notes, FRUITY)) return { id: 'B', why: 'a clean natural with fruity notes: a little more hardness for juicy fruit', alt: 'C' };
  return { id: 'C', why: base || notes.length ? 'nothing here asks for more than the balanced water' : 'not enough is known about this coffee: the balanced water is the starting point', alt: null };
}
