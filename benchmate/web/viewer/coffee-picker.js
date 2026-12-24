// @ts-check
// Choices as a sheet instead of a drop-down: the profile and shot-list filters, basket, puck screen, balance. The coffee choice is a sheet of rows (roaster, process, roast age; grams left), the last used coffee first.
// The stock rules are inventory.js's (globalThis.GaggiMateInventory); without it the rows are just names.
import { esc } from '../util.js';

const inv = () => globalThis.GaggiMateInventory;
const DOSE_G = 19;   // used for "low" when the coffee has no recipe dose of its own

/** When a dose was last taken from any bag (a manual correction does not count), '' when never. */
export const lastUsed = bean => (bean.bags || []).flatMap(b => b.usage || []).filter(u => !u.adj).reduce((max, u) => (u.at > max ? u.at : max), '');

/** { ready, usedUp }: each with the last used first, the never used after them by name. */
export function orderCoffees(library) {
  const sorted = [...library].sort((a, b) => lastUsed(b).localeCompare(lastUsed(a)) || String(a.name || a.id).localeCompare(String(b.name || b.id)));
  const has = b => (inv() ? inv().inStock(b) : true);
  return { ready: sorted.filter(has), usedUp: sorted.filter(b => !has(b)) };
}

/** What a row says: the second line, the grams left ('' for a coffee without bags) and whether less than two doses are left. */
export function coffeeFacts(bean, now = new Date()) {
  const i = inv(), stocked = i && i.hasBags(bean), left = stocked ? i.stockLeft(bean) : null;
  const fresh = i ? i.freshness(i.roastAgeDays(bean, now)) : null;
  return {
    line: [bean.roaster, bean.base_process || bean.process, fresh?.text].filter(Boolean).join(' · '),
    grams: stocked ? `${Math.round(left)} g` : '',
    low: stocked && left > 0 && left < 2 * (Number(bean.brew?.dose_g) || DOSE_G),
  };
}

function rowHtml(bean, chosen) {
  const f = coffeeFacts(bean), name = bean.name || bean.id, on = bean.id === chosen;
  return `<button type="button" class="cp-row" data-id="${esc(bean.id)}" aria-pressed="${on}" data-find="${esc(`${name} ${bean.roaster || ''}`.toLowerCase())}">
    <span><b>${esc(name)}</b><small>${esc(f.line)}</small></span><em>${esc(f.grams)}${f.low ? '<small>low</small>' : ''}</em><i aria-hidden="true">${on ? '✓' : ''}</i></button>`;
}

const head = title => `<div class="cp-head"><h3 id="cpTitle">${esc(title)}</h3><button type="button" class="gm-close cp-close" data-close aria-label="Close">✕</button></div>`;

/** Shows the filled sheet: a row hands its data-id to onPick; ✕ or a press outside picks nothing. */
function openSheet(dlg, onPick) {
  dlg.setAttribute('aria-labelledby', 'cpTitle');
  dlg.onclick = e => {
    const row = e.target.closest('[data-id]');
    if (row) { dlg.close(); onPick(row.dataset.id); } else if (e.target === dlg || e.target.closest('[data-close]')) dlg.close();
  };
  dlg.oninput = null;
  dlg.showModal();
}

const tick = on => `<i aria-hidden="true">${on ? '✓' : ''}</i>`;
const SEARCH_OVER = 6;
const searchBox = (n, label) => (n > SEARCH_OVER ? `<input class="cp-search" type="search" placeholder="${label}" aria-label="${label}">` : '');
function wireSearch(dlg) {
  dlg.oninput = e => {
    const q = e.target.value.trim().toLowerCase();
    dlg.querySelectorAll('.cp-row').forEach(r => { r.hidden = !r.dataset.find.includes(q); });
    const folded = dlg.querySelector('details');
    if (folded && q) folded.open = true;
  };
}

/** A list in the same sheet: options are [{ value, label, line?, right?, icon? }] (icon: ready markup, e.g. a pictogram). */
export function pickOption(dlg, title, options, chosen, onPick) {
  dlg.innerHTML = `${head(title)}${searchBox(options.length, 'Search')}<div class="cp-list">${options.map(o => `<button type="button" class="cp-row" data-id="${esc(o.value)}" aria-pressed="${o.value === chosen}" data-find="${esc(o.label.toLowerCase())}">
    ${o.icon ? `<span class="cp-ico" aria-hidden="true">${o.icon}</span>` : ''}<span><b>${esc(o.label)}</b>${o.line ? `<small>${esc(o.line)}</small>` : ''}</span><em>${esc(o.right || '')}</em>${tick(o.value === chosen)}</button>`).join('')}</div>`;
  openSheet(dlg, onPick);
  wireSearch(dlg);
}

/** 'last shot today' / '3 days ago' from a UTC time; '' without one. */
export function lastShotText(iso, now = new Date()) {
  if (!iso) return '';
  const days = Math.round((/** @type {any} */ (new Date(now.toDateString())) - /** @type {any} */ (new Date(new Date(iso).toDateString()))) / 86400000);
  return `last shot ${days <= 0 ? 'today' : days === 1 ? 'yesterday' : `${days} days ago`}`;
}

/** Shots counted by `pick(row)`: Map name -> { n, last }. */
export function shotFacts(rows, pick) {
  const facts = new Map();
  for (const r of rows) {
    const key = pick(r), f = facts.get(key) || { n: 0, last: '' }, at = String(r.timestamp_iso_utc || '');
    facts.set(key, { n: f.n + 1, last: at > f.last ? at : f.last });
  }
  return facts;
}

/** The last used first, the never used after them by name; the rows marked `top` stay above. */
export const recentFirst = options => [...options].sort((a, b) => /** @type {any} */ (!!b.top) - /** @type {any} */ (!!a.top)
  || String(b.last || '').localeCompare(String(a.last || '')) || (a.top ? 0 : a.label.localeCompare(b.label)));

export const sheetDialog = () => document.getElementById('cpSheet')
  || document.body.appendChild(Object.assign(document.createElement('dialog'), { id: 'cpSheet', className: 'cp-sheet' }));

/**
 * A <select> shown as a button that opens the sheet: the hidden select keeps the value and fires `change` as before.
 * rows() gives the options when the sheet opens; the button follows the menu when its options are rebuilt.
 */
export function sheetSelect(select, title, rows) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'cp-open';
  button.setAttribute('aria-haspopup', 'dialog');
  const show = () => {
    const text = rows().find(o => o.value === select.value)?.label ?? select.selectedOptions[0]?.textContent ?? '';
    button.textContent = text;
    button.setAttribute('aria-label', `${title}: ${text}`);
  };
  select.hidden = true;
  select.after(button);
  show();
  new MutationObserver(show).observe(select, { childList: true });
  // a value set by a script fires no event: the button follows it here; focus() on the hidden select goes to the button
  const value = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
  Object.defineProperty(select, 'value', { configurable: true, get: () => value.get.call(select), set: v => { value.set.call(select, v); show(); } });
  select.focus = o => button.focus(o);
  select.addEventListener('change', show);
  button.addEventListener('click', e => {
    e.preventDefault();
    pickOption(sheetDialog(), title, rows(), select.value, value => {
      select.value = value;
      for (const type of ['input', 'change']) select.dispatchEvent(new Event(type, { bubbles: true }));   // as a drop-down does
    });
  });
}

/** Every <select> under the roots, also one drawn later, becomes a sheet button; its title is the field's label. */
export function sheetSelects(...roots) {
  const title = s => s.getAttribute('aria-label') || (s.labels?.[0] && [...s.labels[0].childNodes].find(n => n.nodeType === 3 && n.textContent.trim())?.textContent.trim())
    || s.labels?.[0]?.textContent.trim() || 'Choose';
  const wrap = root => root.querySelectorAll('select:not([data-sheet])').forEach(s => {
    s.dataset.sheet = '';
    sheetSelect(s, title(s), () => [...s.options].map(o => ({ value: o.value, label: o.textContent })));
  });
  for (const root of roots) {
    wrap(root);
    new MutationObserver(() => wrap(root)).observe(root, { childList: true, subtree: true });
  }
}

export const PACK_SIZES = [200, 250, 500, 1000];   // grams: the usual bags

/** A bag weight in the sheet: the usual sizes, and a field for any other. */
export function pickWeight(dlg, title, chosen, onPick) {
  pickOption(dlg, title, PACK_SIZES.map(g => ({ value: String(g), label: `${g} g` })), chosen, onPick);
  const other = chosen && !PACK_SIZES.includes(Number(chosen)) ? chosen : '';
  dlg.querySelector('.cp-list').insertAdjacentHTML('beforeend', `<form class="cp-own"><input class="cp-search" type="number" inputmode="decimal" min="1" step="any" required placeholder="Other weight (g)" aria-label="Other weight (g)" value="${esc(other)}"><button type="submit" class="btn">OK</button></form>`);
  dlg.querySelector('.cp-own').onsubmit = e => { e.preventDefault(); dlg.close(); onPick(e.target.querySelector('input').value); };
}

/** Every weight field matching `selector` under the root, also one drawn later, becomes a button that opens pickWeight; the hidden field keeps the value. */
export function sheetWeights(root, selector, title) {
  const value = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  const wrap = () => [...root.querySelectorAll(selector)].filter(i => !('sheet' in i.dataset)).forEach(input => {   // (a :not() would bind to the last selector of a list only)
    input.dataset.sheet = '';
    const button = Object.assign(document.createElement('button'), { type: 'button', className: 'cp-open' });
    button.setAttribute('aria-haspopup', 'dialog');
    const show = () => {
      button.textContent = input.value ? `${input.value} g` : '–';
      button.setAttribute('aria-label', `${title}: ${button.textContent}`);
    };
    Object.defineProperty(input, 'value', { configurable: true, get: () => value.get.call(input), set: v => { value.set.call(input, v); show(); } });
    input.hidden = true;
    input.focus = o => button.focus(o);
    input.after(button);
    show();
    button.addEventListener('click', e => {
      e.preventDefault();
      pickWeight(sheetDialog(), title, input.value, v => {
        input.value = v;
        for (const type of ['input', 'change']) input.dispatchEvent(new Event(type, { bubbles: true }));
      });
    });
  });
  wrap();
  new MutationObserver(wrap).observe(root, { childList: true, subtree: true });
}

/** The two filters of the shot list (Viewer and Analysis): the shot count and the last shot of each profile and coffee. */
export function sheetFilters(profile, coffee, rows) {
  for (const [select, title, all, pick] of [[profile, 'Profile', 'All profiles', r => r.profile_name || 'Unknown profile'], [coffee, 'Coffee', 'All coffees', r => r.coffee || '(none)']]) {
    sheetSelect(select, title, () => {
      const facts = shotFacts(rows(), pick);
      return recentFirst([{ value: '', label: all, line: `${rows().length} shot${rows().length === 1 ? '' : 's'}`, top: true },
        ...[...facts].map(([name, f]) => ({ value: name, label: name === '(none)' ? 'No coffee noted' : name, line: lastShotText(f.last), right: String(f.n), last: f.last }))]);
    });
  }
}

/** Opens the sheet in `dlg`; onPick(id) gets the chosen coffee's id, '' for "Not from the library". Closing it picks nothing. */
export function pickCoffee(dlg, library, chosen, onPick) {
  const { ready, usedUp } = orderCoffees(library);
  dlg.innerHTML = `${head('Coffee')}
    ${searchBox(library.length, 'Search name or roaster')}
    <div class="cp-list">${ready.map(b => rowHtml(b, chosen)).join('')}
      ${usedUp.length ? `<details${usedUp.some(b => b.id === chosen) ? ' open' : ''}><summary class="btn">Used up (${usedUp.length})</summary>${usedUp.map(b => rowHtml(b, chosen)).join('')}</details>` : ''}
      <button type="button" class="btn cp-none" data-id="" aria-pressed="${!chosen}">Not from the library</button></div>`;
  openSheet(dlg, onPick);
  wireSearch(dlg);
}
