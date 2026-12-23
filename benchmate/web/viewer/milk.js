// @ts-check
// The milk drink row of a shot: the drink chips (a shot is two drinks), the milk brand choice and the question "open a new carton?".
// Kept here only, never written to the GaggiMate. One function posts and asks again on `needs_new_carton`.
import { api, post } from '../util.js';
import { esc, icon } from '../util.js';
import { sheetSelect } from './coffee-picker.js';

// the drinks as two-tone pictograms of icons/ui.svg (a cortado in its small glass, a cappuccino with its foam, a flat white with its latte-art heart; the
// preset id is 'flat-white' or 'flatwhite'); other drinks get the first letter.
const DRINKS = { cortado: 'cortado', cappuccino: 'cappuccino', 'flat-white': 'flat-white', flatwhite: 'flat-white' };
export const drinkIcon = p => DRINKS[p.id] ? icon(DRINKS[p.id], 'gm-icon-l') : `<span aria-hidden="true">${esc(String(p.name)[0] ?? '?')}</span>`;
const TITLE = (p, servings = 2) => `${servings} × ${p.name}: ${p.ml * servings} ml of milk. A shot is two drinks: tap one to take its milk (twice) from the inventory. Kept here only, not written to the GaggiMate.`;

/**
 * Post one drink for a shot ({ shot_id, shot_ts, drink, milk, ml }); when the milk would have to come from a sealed carton the server asks first,
 * and `ask({ name, remaining_ml, cartons })` decides (a carton id or true = open it, false = do not). Resolves to the server's answer, or null when the person said no
 * to a question that needed an answer.
 */
export async function setDrink(body, ask) {
  let answer = await post('/api/milk/shot', body);
  if (answer.needs_new_carton) {
    const pick = await ask(answer.needs_new_carton);   // false (go without), true (the first one) or the chosen carton's id
    answer = await post('/api/milk/shot', { ...body, open_new: !!pick, ...(typeof pick === 'string' ? { carton_id: pick } : {}) });
  }
  return answer;
}

/** els: { row, brand }; ask(info) -> Promise<boolean>; onChange() after a change. Returns { show(entry), current() }. @param {any} els @param {any} opts */
export function createMilk(els, { ask, onChange, report }) {
  const state = { entry: null, data: null, types: [] };
  const load = async () => {
    const [shots, stock] = await Promise.all([api('/api/milk/shots'), api('/api/milk').catch(() => null)]);   // no stock: the rows are just names
    state.data = shots;
    state.types = stock?.types ?? [];
  };
  // the brand choice as the sheet: the cartons under each name, the milk left at the right
  sheetSelect(els.brand, 'Milk', () => [...els.brand.options].map(o => {
    const t = state.types.find(x => x.name === o.value);
    return { value: o.value, label: o.textContent,
      line: !o.value ? 'The open carton first' : t ? [t.started && `${t.started} open`, t.full && `${t.full} sealed`].filter(Boolean).join(' · ') || 'No carton left' : '',
      right: t ? `${Math.round(t.left_ml)} ml` : '' };
  }));
  const keyOf = entry => `${entry.norm.shot.id}|${entry.norm.shot.timestamp_iso_utc || ''}`;
  const current = () => state.entry && state.data ? state.data.shots[keyOf(state.entry)] ?? null : null;

  function render() {
    const entry = state.entry, data = state.data;
    els.row.hidden = !entry || entry.row.local || !data;
    if (els.row.hidden) return;
    const now = current();
    els.row.innerHTML = data.presets.map(p => `<button type="button" class="vw-icon drink" data-drink="${esc(p.id)}" aria-label="${esc(p.name)}" title="${esc(TITLE(p))}" aria-pressed="${now?.drink === p.id}">${drinkIcon(p)}</button>`).join('');
    const keep = els.brand.value || now?.milk || '';
    els.brand.replaceChildren(new Option('Automatic', ''), ...data.brands.map(b => new Option(b, b)));
    els.brand.value = [...els.brand.options].some(o => o.value === keep) ? keep : '';
  }

  async function choose(drink, ml) {
    const entry = state.entry;
    if (!entry) return;
    const body = { shot_id: String(entry.norm.shot.id), shot_ts: entry.norm.shot.timestamp_iso_utc || '', drink, milk: els.brand.value || '' };
    if (ml !== undefined && ml !== '') body.ml = ml;
    try {
      await setDrink(body, ask);
      await load();
      render();
      onChange?.();
    } catch (err) { report?.(`Milk: ${err.message}`); }
  }
  els.row.addEventListener('click', e => {
    const b = e.target.closest('[data-drink]');
    if (!b) return;
    const now = current();
    choose(now?.drink === b.dataset.drink ? null : b.dataset.drink);
  });
  els.brand.addEventListener('change', () => { const now = current(); if (now?.drink) choose(now.drink); });

  return {
    async show(entry) {
      state.entry = entry;
      if (!entry || entry.row.local) { render(); return; }
      try { await load(); } catch { state.data = null; }
      if (state.entry === entry) render();
    },
    current,
    /** the milk typed in the Edit dialog: the shot's whole milk in ml (needs a drink on the shot) */
    setAmount: ml => choose(current()?.drink ?? null, ml),
  };
}
