// @ts-check
// The coffees of the library on the flavour wheel (Knowledge -> Flavour wheel): which notes land where, how many coffees have a flavour, the families in order, and that in words.
// Pure: no DOM, no network (tests/run-flavor-coffees.mjs).
import { TREE, findNode, nameOf } from './flavor-wheel.js';
import { matchNotes } from './flavor-match.js';

const under = (id, top) => id === top || id.startsWith(`${top}/`);
const isOpen = b => (Array.isArray(b.bags) ? b.bags : []).some(g => g?.status === 'open');

/** The beans of /api/beans as the page shows them: [{ id, name, notes, matched, unmatched, open, bean }], the open ones first, then by name. */
export function coffeesOf(beans) {
  return (Array.isArray(beans) ? beans : []).filter(b => b && typeof b === 'object').map(b => {
    const notes = (Array.isArray(b.tasting_notes) ? b.tasting_notes : []).filter(n => typeof n === 'string' && n.trim());
    return { id: String(b.id ?? ''), name: String(b.name || 'Unnamed coffee'), notes, ...matchNotes(notes), open: isOpen(b), bean: b };
  }).sort((a, b) => Number(b.open) - Number(a.open) || a.name.localeCompare(b.name));
}
/** The coffees with a note on this wedge or inside it. */
export const coffeesWith = (coffees, id) => coffees.filter(c => c.matched.some(m => under(m.id, id)));
/** Map(id -> how many coffees have a note that lands exactly there): the numbers on the rim. */
export function noteCounts(coffees) {
  const out = new Map();
  for (const c of coffees) for (const m of c.matched) out.set(m.id, (out.get(m.id) || 0) + 1);
  return out;
}
/** [{ node, n }] of the nine families, the one with the most flavours first. */
export const familyCounts = coffees => TREE.map(node => ({ node, n: coffees.reduce((s, c) => s + c.matched.filter(m => under(m.id, node.id)).length, 0) })).sort((a, b) => b.n - a.n);
/** The ids that stay in colour for a picked wedge: itself, what is inside it and the way down to it. */
export function branchIds(id) {
  const out = new Set(), walk = n => { out.add(n.id); n.children.forEach(walk); }, node = findNode(id);
  if (!node) return out;
  walk(node);
  id.split('/').forEach((_, i, all) => out.add(all.slice(0, i + 1).join('/')));
  return out;
}

const WORD = { spices: 'spicy', other: 'chemical or papery' };   // the families whose name does not follow "is"
const word = (node, lang) => (lang === 'en' && WORD[node.id]) || nameOf(node, lang).toLowerCase();
const join = (list, last) => (list.length < 2 ? list.join('') : `${list.slice(0, -1).join(', ')}${last}${list.at(-1)}`);
const many = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;

/** What the wheel says about the whole library: { title, text }. */
export function librarySentence(coffees, lang = 'en') {
  const hu = lang === 'hu', fam = familyCounts(coffees), total = fam.reduce((s, f) => s + f.n, 0), noted = coffees.filter(c => c.matched.length).length;
  if (!total) return hu ? { title: 'Íztérkép', text: 'Ha egy kávénak vannak ízjegyei (Inventory → Beans), itt megjelennek a térképen.' }
    : { title: 'Flavour wheel', text: 'Give your coffees tasting notes on Inventory → Beans and they show up here.' };
  const top = fam.filter(f => f.n === fam[0].n), names = top.map(f => word(f.node, lang)), missing = fam.filter(f => !f.n && f.node.id !== 'other').map(f => word(f.node, lang));
  const gone = missing.length && missing.length <= 4 && noted > 1 ? missing : [];
  if (hu) return { title: `A kávéid fő íze: ${join(names, ' és ')}.`, text: `${noted} kávé ${total} ízéből ${top[0].n} ${top.length > 1 ? 'mindegyikből' : 'ilyen'}.${gone.length ? ` Még hiányzik: ${gone.join(', ')}.` : ''}` };
  const title = top.length > 1 ? `Your coffees are ${join(names, ' and ')} in equal parts.` : fam[0].n * 2 > total ? `Your coffees are mostly ${names[0]}.` : `Your coffees are ${names[0]} more than anything else.`;
  return { title, text: `${fam[0].n}${top.length > 1 ? ' each' : ''} of the ${many(total, 'flavour')} on your ${many(noted, 'coffee')}.${gone.length ? ` None is ${join(gone, ' or ')} yet.` : ''}` };
}
/** The same for one coffee. */
export function coffeeSentence(coffee, lang = 'en') {
  const hu = lang === 'hu', fams = [...new Set(coffee.matched.map(m => m.id.split('/')[0]))].map(id => word(/** @type {any} */ (findNode(id)), lang));
  const n = coffee.notes.length;
  if (!fams.length) return { title: hu ? `${coffee.name}: nincs a térképen.` : `${coffee.name} is not on the wheel.`, text: hu ? (n ? 'Egyik ízjegyét sem ismeri a térkép.' : 'Nincs ízjegye.') : (n ? 'The wheel knows none of its notes.' : 'It has no tasting notes.') };
  return { title: hu ? `${coffee.name}: ${fams.join(', ')}.` : `${coffee.name} is ${join(fams, ' and ')}.`, text: hu ? `${n} ízjegy van hozzá írva.` : `The roaster wrote ${many(n, 'flavour')} on it.` };
}
