// @ts-check
// Matches a coffee's free-text tasting notes to the flavour taxonomy (flavor-data.js). Pure: nothing is read, sent or written.
import { FLAVOURS } from './flavor-data.js';

const MAX_NOTE = 200;
export const norm = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, ' ').trim();
// a plural does not matter: cherries -> cherry, berries -> berry, hazelnuts -> hazelnut (the same cut on both sides of every comparison)
const stem = w => (w.length > 4 && w.endsWith('ies') ? `${w.slice(0, -3)}y`
  : w.length > 4 && /(ch|sh|ss|x|z|o)es$/.test(w) ? w.slice(0, -2)                       // peaches -> peach, mangoes -> mango, ashes -> ash
  : w.length > 3 && w.endsWith('s') && !w.endsWith('ss') ? w.slice(0, -1) : w);
export const key = s => norm(s).split(' ').filter(Boolean).map(stem).join(' ');

// every label of a node is a key: its English name, its Hungarian name and its aliases
function build(tree) {
  const raw = [];
  const add = (node, level, path) => { for (const label of [node.name, node.nameHu, ...(node.aliases || [])]) { const k = key(label); if (k) raw.push({ key: k, id: node.id, level, path }); } };
  for (const f of tree) {
    add(f, 1, [f.name]);
    for (const g of f.groups) {
      add(g, 2, [f.name, g.name]);
      for (const n of g.notes) add(n, 3, [f.name, g.name, n.name]);
    }
  }
  return raw;
}
// the same word on one branch (a family and its group both called Floral, a group that stands for its one note) belongs to the deepest node;
// the same word on two branches is a data error (conflictingKeys, which the data test requires to be empty)
const onOneChain = ids => { const s = [...ids].sort((a, b) => a.length - b.length); return s.every((id, i) => i === 0 || id.startsWith(`${s[i - 1]}/`)); };
const byKey = new Map();
for (const e of build(FLAVOURS)) { const list = byKey.get(e.key) || []; list.push(e); byKey.set(e.key, list); }
const ENTRIES = [...byKey.values()].map(list => list.reduce((a, b) => (b.id.length > a.id.length ? b : a)));
const BY_KEY = new Map(ENTRIES.map(e => [e.key, e]));
// inside a phrase a name that only sits inside a longer matching name is part of that name (pepper in green pepper, orange in orange blossom, fresh in fresh bread);
// of the rest a note (the longest name first) wins over a group or family word: 'toasted almond' is an almond, not 'roasted'; and a group word wins over a family word
const longest = list => [...list].sort((a, b) => b.key.length - a.key.length || b.level - a.level);
const deepest = list => [...list].sort((a, b) => b.level - a.level || b.key.length - a.key.length);

/** Every normalised name and alias of the taxonomy, once (the data test checks that none is on two branches). */
export const indexKeys = () => ENTRIES.map(e => e.key);
/** Words that name nodes on two different branches (a data error; empty when the data is sound). */
export const conflictingKeys = () => [...byKey].filter(([, list]) => !onOneChain(new Set(list.map(e => e.id)))).map(([k]) => k);

/** notes: the bean's tasting_notes. One note gives at most one entry; the same entry is listed once. level: 3 a note, 2 a group, 1 a family. */
export function matchNotes(notes) {
  const matched = [], unmatched = [], seen = new Set(), seenText = new Set();
  if (!Array.isArray(notes)) return { matched, unmatched };
  for (const raw of notes) {
    if (typeof raw !== 'string') continue;
    const text = key(raw.slice(0, MAX_NOTE));
    if (!text) continue;
    let hit = BY_KEY.get(text);
    if (!hit) {
      const padded = ` ${text} `, found = ENTRIES.filter(e => padded.includes(` ${e.key} `));
      const free = found.filter(e => !found.some(o => o.key !== e.key && ` ${o.key} `.includes(` ${e.key} `)));
      hit = longest(free.filter(e => e.level === 3))[0] || deepest(free)[0];
    }
    if (!hit) { if (!seenText.has(text)) { seenText.add(text); unmatched.push(raw); } continue; }
    if (seen.has(hit.id)) continue;
    seen.add(hit.id);
    matched.push({ note: raw, id: hit.id, level: hit.level, path: hit.path });
  }
  return { matched, unmatched };
}

/** The ids to light on the wheel: every matched id and all its ancestors. */
export function litIds(matched) {
  const lit = new Set();
  for (const m of matched || []) { const parts = String(m.id).split('/'); for (let i = 1; i <= parts.length; i++) lit.add(parts.slice(0, i).join('/')); }
  return lit;
}
