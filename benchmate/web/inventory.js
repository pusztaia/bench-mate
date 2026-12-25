// @ts-check
/* The coffee library's stock rules (Beans page): bags, what is left, the bag in use, taking a dose, a manual
 * correction, freshness, and the brew recipe's ratio. Pure functions, no DOM or network: beans.html loads it as a
 * classic script (globalThis.GaggiMateInventory), tests/run-tests.mjs imports it.
 * The server takes a rated shot's dose with the same rules (shot_notes.record_usage); the cases both are tested
 * against are in tests/fixtures/inventory-cases.json.
 */
(function (/** @type {any} */ root, factory) {
  const inventory = factory();
  root.GaggiMateInventory = inventory;
  if (typeof module === 'object' && module.exports) module.exports = inventory;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const DAY = 86400000;
  const EMPTY_BELOW_G = 0.05;  // a bag with less left than this is empty; a dose short by less than this is complete

  const round1 = v => Math.round(v * 10) / 10;
  const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const stamp = now => now.toISOString().slice(0, 19) + 'Z';
  const startOfDay = now => new Date(now.toDateString());

  const used = bag => Math.max(0, (bag.usage || []).reduce((sum, u) => sum + (+u.g || 0), 0));
  const left = bag => bag.status === 'empty' ? 0 : Math.max(0, (+bag.weight_g || 0) - used(bag));
  const liveBags = bean => (bean.bags || []).filter(b => b.status !== 'empty');
  const activeBag = bean => liveBags(bean).find(b => b.status === 'open') || liveBags(bean)[0] || null;
  const stockLeft = bean => liveBags(bean).reduce((sum, b) => sum + left(b), 0);
  const stockTotal = bean => liveBags(bean).reduce((sum, b) => sum + (+b.weight_g || 0), 0);
  const hasBags = bean => (bean.bags || []).length > 0;
  const inStock = bean => hasBags(bean) ? stockLeft(bean) > 0 : true;  // a bean without bags is just a catalogue entry

  // The roast date shown and used for freshness: the bag in use, else the bean's own.
  const roastDate = bean => activeBag(bean)?.roast_date || bean.roast_date || '';
  function roastAgeDays(bean, now = new Date()) {
    const date = roastDate(bean);
    if (!date) return null;
    return Math.floor((/** @type {any} */ (startOfDay(now)) - /** @type {any} */ (new Date(date + 'T00:00:00'))) / DAY);
  }
  // The card's note on the waiting bags (the bag in use has the card's own date): " (9 and 21 d)", youngest first, a bag without a usable
  // (missing, invalid or future) roast date as "?" so the count of bags and of ages agree; '' when none waits.
  function waitingNote(bean, now = new Date()) {
    const inUse = activeBag(bean);
    const days = liveBags(bean).filter(b => b !== inUse).map(b => {
      const d = b.roast_date ? Math.floor((/** @type {any} */ (startOfDay(now)) - /** @type {any} */ (new Date(b.roast_date + 'T00:00:00'))) / DAY) : NaN;
      return d >= 0 ? d : '?';
    }).sort((a, b) => /** @type {any} */ ((a === '?')) - /** @type {any} */ ((b === '?')) || a - b);
    return days.length ? ` (${days.join(' and ')} d)` : '';
  }
  // Espresso rule of thumb: rest a week, best within ~5 weeks, fading after; not firmware data.
  function freshness(days) {
    if (days == null || days < 0) return null;
    if (days < 7) return { cls: 'info', text: `Resting · ${days} d` };
    if (days <= 35) return { cls: 'good', text: `Peak · ${days} d` };
    if (days <= 60) return { cls: 'warn', text: `Fading · ${days} d` };
    return { cls: 'warn', text: `Old · ${days} d` };  // old coffee is not a fault: amber like Fading, never red
  }

  const LANE_DAYS = 70;   // the freshness lane's scale, the same for every coffee, so two lanes compare at a glance
  // The same stages in a sentence, for the head of the lane; '' without a usable roast date.
  function freshText(days) {
    const plural = n => `${n} day${n === 1 ? '' : 's'}`;
    if (days == null || days < 0) return '';
    if (days < 7) return `Resting, ready in ${plural(7 - days)}`;
    if (days < 35) return `At peak for ${35 - days} more day${days === 34 ? '' : 's'}`;
    if (days === 35) return 'At peak, last day';
    if (days <= 60) return `Fading, ${plural(days - 35)} past its peak`;
    return `Past its best, ${days} days after roast`;
  }

  // Where a coffee stands in the list: hidden, open (a bag in use), waiting (unopened bags only), loose (no bags tracked), finished.
  function stockGroup(bean) {
    if (bean.enabled === false) return 'hidden';
    if (!hasBags(bean)) return 'loose';
    if (stockLeft(bean) <= 0) return 'finished';
    return activeBag(bean).status === 'open' ? 'open' : 'waiting';
  }

  // Take one dose: the open bag first, then the waiting bags in their order (each opened when reached); emptied bags
  // are marked empty. Returns a new bean; when the stock runs out the rest of the dose is simply not taken.
  function takeDose(bean, g, now = new Date()) {
    const copy = structuredClone(bean);
    let need = g;
    const bags = (copy.bags || []).filter(b => b.status !== 'empty').sort((a, b) => /** @type {any} */ ((b.status === 'open')) - /** @type {any} */ ((a.status === 'open')));
    for (const bag of bags) {
      if (need <= EMPTY_BELOW_G) break;
      if (bag.status === 'unopened') { bag.status = 'open'; bag.opened_at = bag.opened_at || isoDay(startOfDay(now)); }
      const take = Math.min(need, left(bag));
      if (take > 0) { (bag.usage = bag.usage || []).push({ at: stamp(now), g: round1(take) }); need -= take; }
      if (left(bag) <= EMPTY_BELOW_G) bag.status = 'empty';
    }
    return copy;
  }

  // The editor's "Used" column: a typed total is stored as one adjustment (possibly negative), so the history stays
  // additive. Returns whether a row was added (nothing under 0.1 g).
  function correctUsage(bag, total, now = new Date()) {
    const delta = round1((+total || 0) - used(bag));
    if (Math.abs(delta) < 0.1) return false;
    (bag.usage = bag.usage || []).push({ at: stamp(now), g: delta, adj: true });   // adj: a correction, not a dose taken
    return true;
  }

  // The ratio is written 1:2.25 ("2.25", "1/2.25" and a decimal comma are read too); null when it is not one.
  const parseRatio = v => {
    const m = String(v ?? '').trim().replace(',', '.').match(/^(?:1\s*[:/]\s*)?(\d+(?:\.\d+)?)$/);
    return m && +m[1] >= 0.5 && +m[1] <= 20 ? +m[1] : null;
  };
  const fmtRatio = r => Number.isFinite(+r) && +r > 0 ? `1:${(+r).toFixed(2)}` : '';

  // The brew recommendation in one line: 19 g → 42.8 g · 1:2.25 · 93 °C · 28 s
  function recipeText(brew) {
    const b = brew || {}, dose = +b.dose_g, ratio = +b.ratio;
    const out = +b.yield_g || (dose && ratio ? round1(dose * ratio) : 0);
    const parts = [];
    if (dose && out) parts.push(`${dose} g → ${out} g`);
    else if (dose) parts.push(`${dose} g`);
    if (ratio) parts.push(`1:${ratio.toFixed(2)}`);
    if (+b.temperature_c) parts.push(`${+b.temperature_c} °C`);
    if (+b.time_s) parts.push(`${+b.time_s} s`);
    return parts.join(' · ');
  }

  return {
    DAY, EMPTY_BELOW_G, round1, isoDay,
    used, left, liveBags, activeBag, stockLeft, stockTotal, hasBags, inStock,
    roastDate, roastAgeDays, waitingNote, freshness, freshText, LANE_DAYS, stockGroup,
    takeDose, correctUsage,
    parseRatio, fmtRatio, recipeText,
  };
});
