// @ts-check
// The flavour wheel as inline SVG (a sunburst of flavor-data.js): every wedge in its family's colour, the matched ones outlined, a zoom into a family or a group.
// Pure: it returns a string; the page draws it. Colours are classes (flavor-wheel.css, tokens in theme.css). Angles are degrees clockwise from the top.
import { FLAVOURS } from './flavor-data.js';
import { key } from './flavor-match.js';
import { esc } from './util.js';

const R_OUT = 96, FONT = 7, T_IN = 26, T_OUT = 66;   // inside: the rings below the last are T_IN thick, the last (the notes) T_OUT, so every note's name fits along its spoke

function nodeOf(item, fam, level, kids) {
  const children = kids.map(k => nodeOf(k.item, fam, level + 1, k.kids));
  return { id: item.id, name: item.name, nameHu: item.nameHu || '', aliases: item.aliases || [], c: item.c || 0, ink: item.ink || '', fam, level, children, leaves: children.length ? children.reduce((a, c) => a + c.leaves, 0) : 1 };
}
export const TREE = FLAVOURS.map((f, i) => nodeOf(f, i + 1, 1, f.groups.map(g => ({ item: g, kids: g.notes.map(n => ({ item: n, kids: [] })) }))));

export function findNode(id, tree = TREE) {
  for (const n of tree) { if (n.id === id) return n; const hit = findNode(id, n.children); if (hit) return hit; }
  return null;
}
export const hasChildren = (id, tree = TREE) => (findNode(id, tree)?.children.length || 0) > 0;
/** A node's name in the chosen language ('en' | 'hu'); the English one when the Hungarian is missing. */
export const nameOf = (node, lang = 'en') => (lang === 'hu' && node.nameHu) || node.name;
/** Ids of the nodes whose English or Hungarian name contains the query (normalised like a tasting note); nothing for fewer than two characters. */
export function searchNodes(query, tree = TREE) {
  const q = key(String(query ?? '').slice(0, 80));
  if (q.length < 2) return [];
  const out = [], walk = nodes => { for (const n of nodes) { if (key(n.name).includes(q) || (n.nameHu && key(n.nameHu).includes(q))) out.push(n.id); walk(n.children); } };
  walk(tree);
  return out;
}
/** [{ id, name }] from the whole wheel down to the zoomed node (an unknown id gives the whole wheel); the names in the chosen language. */
export function crumbs(focus, tree = TREE, lang = 'en') {
  const out = [{ id: '', name: lang === 'hu' ? 'Mind' : 'All' }];
  const walk = (nodes, trail) => { for (const n of nodes) { if (n.id === focus) return [...trail, n]; const hit = walk(n.children, [...trail, n]); if (hit) return hit; } return null; };
  for (const n of (focus ? walk(tree, []) : null) || []) out.push({ id: n.id, name: nameOf(n, lang) });
  return out;
}
const depthBelow = nodes => (nodes.some(n => n.children.length) ? 1 + depthBelow(nodes.flatMap(n => n.children)) : 1);

/** { rings, wedges: [{ id, name, fam, ring, a0, a1, leaves, level }] } for the whole wheel (focus null) or the subtree of a family or a group. */
export function wheelGeometry(focus = null, tree = TREE) {
  const node = focus ? findNode(focus, tree) : null;
  const first = node ? node.children : tree;
  const rings = first.length ? depthBelow(first) : 1;
  const wedges = [];
  const lay = (nodes, ring, a0, a1) => {
    const total = nodes.reduce((s, n) => s + n.leaves, 0) || 1;
    let a = a0;
    for (const n of nodes) {
      const b = a + (a1 - a0) * n.leaves / total;
      wedges.push({ id: n.id, name: n.name, nameHu: n.nameHu, c: n.c, ink: n.ink, fam: n.fam, ring, a0: a, a1: b, leaves: n.leaves, level: n.level, leaf: !n.children.length });
      if (n.children.length) lay(n.children, ring + 1, a, b);
      a = b;
    }
  };
  lay(first, 0, 0, 360);
  return { rings, wedges };
}

const f1 = n => (Math.round(n * 100) / 100).toString();
const pt = (r, deg) => [r * Math.sin(deg * Math.PI / 180), -r * Math.cos(deg * Math.PI / 180)];
function sector(r0, r1, a0, a1) {
  const b1 = Math.min(a1, a0 + 359.99), large = b1 - a0 > 180 ? 1 : 0;
  const [x0, y0] = pt(r1, a0), [x1, y1] = pt(r1, b1), [x2, y2] = pt(r0, b1), [x3, y3] = pt(r0, a0);
  return `M${f1(x0)} ${f1(y0)}A${r1} ${r1} 0 ${large} 1 ${f1(x1)} ${f1(y1)}L${f1(x2)} ${f1(y2)}A${r0} ${r0} 0 ${large} 0 ${f1(x3)} ${f1(y3)}Z`;
}
/** The CSS custom property that holds a wedge's colour (theme.css): its own for a group or a note, the family's for a family. */
export const toneVar = n => (n.c ? `--gm-fn-${n.c}` : `--gm-flavor-${n.fam}`);
/** Where the numbers on the rim stand: [{ id, n, a }] by angle, each at the middle of its wedge, pushed apart until none covers another (gap: the least angle between two). */
export function rimMarks(counts, gap, tree = TREE) {
  const { wedges } = wheelGeometry(null, tree), at = new Map(wedges.map(w => [w.id, (w.a0 + w.a1) / 2]));
  const out = [...counts].filter(([id]) => at.has(id)).map(([id, n]) => ({ id, n, a: at.get(id) })).sort((x, y) => x.a - y.a);
  const least = Math.min(gap, 360 / Math.max(out.length, 1));   // more numbers than places: as far apart as the rim allows
  for (let round = 0; round < 200; round++) {
    let moved = false;
    out.forEach((m, i) => {
      const next = out[(i + 1) % out.length], away = next.a - m.a + (i + 1 === out.length ? 360 : 0);   // the last one's neighbour is the first
      if (out.length > 1 && away < least - 0.01) { const d = (least - away) / 2; m.a -= d; next.a += d; moved = true; }
    });
    if (!moved) break;
  }
  return out;
}
const inkClass = n => (n.ink ? (n.ink === 'l' ? 'fw-il' : 'fw-id') : `fw-i${n.fam}`);
const pathNames = (id, tree, lang) => crumbs(id, tree, lang).slice(1).map(c => c.name).join(' › ');

/** How a name sits in its wedge: along the spoke or along the arc, in one line or two, the size that fits (FONT at most). { fs, lines, mode } */
function fitLabel(name, th, arc) {
  const words = name.split(' '), cut = Math.ceil(words.length / 2), variants = [[name]];
  if (name.includes(' / ')) variants.push(name.split(' / '));
  if (words.length > 1) variants.push([words.slice(0, cut).join(' '), words.slice(cut).join(' ')]);
  let best = null;
  for (const lines of variants) {
    const len = Math.max(...lines.map(l => l.length), 1), n = lines.length;
    for (const [mode, fs] of [['radial', Math.min(FONT, (th - 3) / (len * 0.56), arc / (1.05 * n * 1.1))], ['tangent', Math.min(FONT, (arc - 3) / (len * 0.56), th / (1.05 * n * 1.1))]]) {
      const score = /** @type {any} */ (fs) + (mode === 'radial' ? 0.5 : 0) - (n > 1 ? 0.3 : 0);   // along the spoke and one line are preferred when they are nearly as big
      if (!best || score > best.score) best = { fs, lines, mode, score };
    }
  }
  return best;
}

/** The wheel as an <svg> string, drawn as a spotlight: everything idle grey, what matched (lit) in its family's colour, the family and group above a match tinted.
 *  lit: ids that matched; pick: one id to emphasise; labels: 'full' | 'none' (the small wheel); interactive: wedges are buttons. With nothing lit the whole wheel is in colour.
 *  The centre of the full wheel says how many notes matched; the lit notes of the whole wheel are named outside the circle with a short leader line.
 *  inside: the outer ring is thick and every wedge carries its name (the Lexicon page; a long one in two lines or along the arc), so nothing is named outside the circle;
 *  a group that only stands for its one note of the same name is not drawn: the note takes its place, and every note is a button.
 *  marks: Map(id -> number), numbers on the rim outside the circle (markR: the size of one); then the centre stays empty for the page's own text.
 *  dimRest: the whole wheel stays in colour; what matched (lit) and the way down to the pick keep their colour and the rest steps back (class fw-dim on the svg, fw-on on the wedge). */
export function wheelSvg({ focus = null, lit = new Set(), pick = '', labels = 'full', interactive = true, size = null, tree = TREE, lang = 'en', inside = false, dimRest = false, marks = null, markR = 5.6 } = {}) {
  const { rings, wedges } = wheelGeometry(focus, tree);
  const zoomed = !!(focus && findNode(focus, tree));
  const full = labels === 'full', hole = full ? 30 : 13, deep = full && inside && rings >= 2, t = (R_OUT - hole) / rings;
  const radii = ring => { const r0 = deep ? hole + ring * T_IN : hole + ring * t; return [r0, r0 + (deep ? (ring === rings - 1 ? T_OUT : T_IN) : t)]; };
  const rOut = deep ? hole + (rings - 1) * T_IN + T_OUT : R_OUT;
  const gapA = full ? 0.35 : 0.2, gapR = full ? 0.8 : 0.5;   // air between the wedges (degrees, units)
  const chain = new Set();   // dimRest: the pick and the ids above it
  if (dimRest && pick) { const ps = pick.split('/'); ps.forEach((_, i) => chain.add(ps.slice(0, i + 1).join('/'))); }
  const keep = id => lit.has(id) || chain.has(id);
  const anyLit = lit.size > 0, partOf = id => { for (const l of lit) if (l.startsWith(id + '/')) return true; return false; };
  const text = [], last = { left: -1e9, right: -1e9 };
  const mergedGroup = new Set(), mergedFrom = new Map();   // inside: a group with one note of its own name gives its place to the note (note id -> group id)
  if (deep) (function walk(ns) { for (const n of ns) { if (n.children.length === 1 && n.children[0].name === n.name && !n.children[0].children.length) { mergedGroup.add(n.id); mergedFrom.set(n.children[0].id, n.id); } walk(n.children); } })(zoomed ? findNode(focus, tree).children : tree);
  const matchedNotes = wedges.filter(w => w.leaf && lit.has(w.id)).length;
  const paths = wedges.map(w => {
    if (mergedGroup.has(w.id)) return '';
    const [r0, r1] = [mergedFrom.has(w.id) ? radii(w.ring - 1)[0] : radii(w.ring)[0], radii(w.ring)[1]], th = r1 - r0, mid = (w.a0 + w.a1) / 2, on = lit.has(w.id), part = !on && partOf(w.id);
    if (full) {
      const name = String(nameOf(w, lang) ?? '');
      if (w.ring === rings - 1 && !zoomed && rings === 3 && !deep) {   // the whole wheel: a matched note is named outside the circle, on a leader line
        if (on) {
          const left = mid > 180, side = left ? 'left' : 'right', [x0, y0] = pt(R_OUT + 1.5, mid), [x1, y1] = pt(R_OUT + 7, mid);
          if (Math.abs(y1 - last[side]) >= 8.5) {
            last[side] = y1;
            text.push(`<path class="fw-lead fw-f${w.fam}" d="M${f1(x0)} ${f1(y0)}L${f1(x1)} ${f1(y1)}"/>`);
            text.push(`<text class="fw-label out" x="${f1(x1 + (left ? -2 : 2))}" y="${f1(y1)}" text-anchor="${left ? 'end' : 'start'}" dominant-baseline="central">${esc(name)}</text>`);
          }
        }
      } else {   // inside its wedge, along the spoke, when it fits
        const arc = (r0 + r1) / 2 * (w.a1 - w.a0) * Math.PI / 180, cls = `fw-label${dimRest ? ` on ${inkClass(w)}${keep(w.id) ? ' fw-on' : ''}` : !anyLit || on ? ` on ${inkClass(w)}` : ' idle'}`;
        if (deep) {
          /** @type {any} */ const fit = fitLabel(name, th, arc);
          if (fit && fit.fs >= 3.6) {
            const [x, y] = pt((r0 + r1) / 2, mid), n = fit.lines.length;
            const rot = fit.mode === 'radial' ? (mid > 180 ? mid + 90 : mid - 90) : (mid > 90 && mid < 270 ? mid + 180 : mid);
            const body = n === 1 ? esc(fit.lines[0]) : fit.lines.map((l, i) => `<tspan x="0" dy="${i === 0 ? f1(-(n - 1) * 0.55) : '1.1'}em">${esc(l)}</tspan>`).join('');
            text.push(`<text class="${cls}" data-for="${esc(w.id)}"${fit.fs < FONT ? ` style="font-size:${f1(fit.fs)}px"` : ''} transform="translate(${f1(x)} ${f1(y)}) rotate(${f1(rot)})" text-anchor="middle" dominant-baseline="central">${body}</text>`);
          }
        } else if (name.length * FONT * 0.56 <= th - 3 && arc >= FONT * 1.05) {   // inside its wedge, along the spoke, when it fits
          const [x, y] = pt((r0 + r1) / 2, mid), rot = mid > 180 ? mid + 90 : mid - 90;
          text.push(`<text class="${cls}" data-for="${esc(w.id)}" transform="translate(${f1(x)} ${f1(y)}) rotate(${f1(rot)})" text-anchor="middle" dominant-baseline="central">${esc(name)}</text>`);
        }
      }
    }
    const state = dimRest || !anyLit || on ? `fw-f${w.fam}` : part ? `fw-f${w.fam} fw-part` : 'fw-idle';
    const cls = `fw-c ${state}${on ? ' fw-lit' : ''}${dimRest && keep(w.id) ? ' fw-on' : ''}${pick === w.id && !dimRest ? ' fw-pick' : ''}`;
    // a wedge with something under it is a button (Tab, Enter, Space zoom); a note has nothing to zoom into, so it is only named
    const a11y = !interactive ? '' : w.leaf && !deep ? ` role="img" aria-label="${esc(pathNames(w.id, tree, lang))}"` : ` role="button" tabindex="0" aria-label="${esc(pathNames(w.id, tree, lang))}"`;
    const da = Math.min(gapA, (w.a1 - w.a0) / 4);
    return `<path class="${cls}" style="--c:var(${toneVar(w)})" data-id="${esc(w.id)}" d="${sector(r0 + gapR, r1 - gapR, w.a0 + da, w.a1 - da)}"${a11y}/>`;
  });
  // the picked wedge is drawn last, so its outline is not covered by a neighbour
  const order = [...paths.keys()].sort((a, b) => (/\bfw-pick\b/.test(paths[a]) ? 1 : 0) - (/\bfw-pick\b/.test(paths[b]) ? 1 : 0));
  const centre = full && anyLit && !marks ? `<text class="fw-count" y="-3" text-anchor="middle" dominant-baseline="central">${matchedNotes}</text><text class="fw-count-l" y="8" text-anchor="middle" dominant-baseline="central">${matchedNotes === 1 ? 'note matched' : 'notes matched'}</text>` : '';
  const named = full && !zoomed && rings === 3 && !deep, padX = marks ? 2 * markR + 4 : named ? 56 : 4, padY = marks ? padX : named ? 12 : 4;   // the named wheel: room at the sides for the names, little above and below
  const rim = rOut + markR + 2.5;
  const numbers = !marks ? '' : rimMarks(marks, (2 * markR + 0.8) / rim * 180 / Math.PI, tree).map(m => { const [x, y] = pt(rim, m.a); return `<g class="fw-mark${anyLit && !lit.has(m.id) ? ' off' : ''}" transform="translate(${f1(x)} ${f1(y)})"><circle r="${markR}"/><text text-anchor="middle" dominant-baseline="central"${markR > 7 ? ' style="font-size:12px"' : ''}>${esc(m.n)}</text></g>`; }).join('');
  const dim = size ? ` width="${size}" height="${size}"` : '';
  const aria = interactive ? 'role="group" aria-label="Flavour wheel"' : 'aria-hidden="true" focusable="false"';
  return `<svg class="fw${dimRest && (anyLit || pick) ? ' fw-dim' : ''}" viewBox="${-(rOut + padX)} ${-(rOut + padY)} ${2 * (rOut + padX)} ${2 * (rOut + padY)}"${dim} ${aria}>${order.map(i => paths[i]).join('')}${text.join('')}${numbers}${centre}</svg>`;
}
