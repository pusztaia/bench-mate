// @ts-check
// The gear in use (Inventory -> Gear), shown as one read-only line where it matters: the Shot Viewer's header and the Profiles page's scale step (1.5, phase 6).
// Reads /api/equipment (the same read the Gear page makes); nothing is written, nothing is sent to the machine.
import { esc } from './util.js';
const LABEL = { grinder: 'Grinder', basket: 'Basket', screen: 'Puck screen', scale: 'Scale' };
const ORDER = ['grinder', 'basket', 'screen', 'scale'];

/** The active item of every kind, in a fixed order: [{ kind, label, name }]. Unknown ids and kinds without an active item are left out. */
export function gearInUse(store) {
  const items = Array.isArray(store?.items) ? store.items : [], active = store?.active && typeof store.active === 'object' ? store.active : {};
  return ORDER.flatMap(kind => {
    const item = items.find(i => i && i.kind === kind && i.id === active[kind]);
    return item && String(item.name || '').trim() ? [{ kind, label: LABEL[kind], name: String(item.name).trim() }] : [];
  });
}


/** The line's markup: "In use: Grinder DF64 v2 · Basket …", each name a link to the Gear page; '' when nothing is in use. */
export function gearStripHtml(list) {
  if (!list.length) return '';
  return `<span class="gs-lead">In use</span>${list.map(g => `<a class="gs-item" href="gear.html" title="${esc(g.label)}: open Inventory → Gear"><span class="gs-kind">${esc(g.label)}</span> ${esc(g.name)}</a>`).join('')}`;
}

/** Fills `host` (an element) from the server; the host stays hidden when there is nothing to show or the server cannot say. */
export async function mountGearStrip(host) {
  if (!host) return;
  try {
    const r = await fetch('/api/equipment', { cache: 'no-store' });
    if (!r.ok) throw new Error(/** @type {any} */ (r.status));
    const html = gearStripHtml(gearInUse(await r.json()));
    host.innerHTML = html;
    host.hidden = !html;
  } catch { host.hidden = true; }
}
