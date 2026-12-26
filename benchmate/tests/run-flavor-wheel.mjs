// The wheel (web/flavor-wheel.js): the geometry adds up, a zoom makes the subtree the whole circle, the lit wedges are marked, the small wheel has no
// text, every wedge is reachable and named, and nothing from the data reaches the SVG unescaped.
import assert from 'node:assert/strict';
import { FLAVOURS } from '../web/flavor-data.js';
import { TREE, findNode, hasChildren, crumbs, wheelGeometry, wheelSvg, rimMarks, nameOf, searchNodes } from '../web/flavor-wheel.js';

const sum = (xs) => xs.reduce((a, b) => a + b, 0);
const span = w => w.a1 - w.a0;
const near = (a, b, m) => assert.ok(Math.abs(a - b) < 1e-6, `${m}: ${a} vs ${b}`);
const noteCount = FLAVOURS.flatMap(f => f.groups.flatMap(g => g.notes)).length;

// ---- the whole wheel: three rings, each adds up to a full circle, a parent is the sum of its children, every note once
const all = wheelGeometry(null);
assert.equal(all.rings, 3);
for (const ring of [0, 1, 2]) near(sum(all.wedges.filter(w => w.ring === ring).map(span)), 360, `ring ${ring}`);
assert.equal(all.wedges.filter(w => w.ring === 0).length, 9);
assert.equal(all.wedges.filter(w => w.ring === 2).length, noteCount);
const perNote = 360 / noteCount;
for (const w of all.wedges.filter(x => x.ring === 2)) near(span(w), perNote, w.id);
const fruity = all.wedges.find(w => w.id === 'fruity');
near(span(fruity), sum(all.wedges.filter(w => w.ring === 1 && w.id.startsWith('fruity/')).map(span)), 'a family is the sum of its groups');
const ids = all.wedges.map(w => w.id);
assert.equal(new Set(ids).size, ids.length);
assert.ok(all.wedges.every(w => w.a0 >= 0 && w.a1 <= 360 + 1e-9 && w.a1 > w.a0));
assert.ok(all.wedges.every(w => w.fam >= 1 && w.fam <= 9));

// ---- a zoom: a family -> its groups and notes fill the circle (two rings); a group -> its notes (one ring); an unknown id -> the whole wheel
const fam = wheelGeometry('fruity');
assert.equal(fam.rings, 2);
near(sum(fam.wedges.filter(w => w.ring === 0).map(span)), 360, 'zoomed ring 0');
assert.ok(fam.wedges.every(w => w.id.startsWith('fruity/')));
const grp = wheelGeometry('fruity/berry');
assert.equal(grp.rings, 1);
near(sum(grp.wedges.map(span)), 360, 'zoomed group');
assert.equal(wheelGeometry('nope').rings, 3);
assert.equal(wheelGeometry('nope').wedges.length, all.wedges.length);

// ---- the tree helpers
assert.equal(findNode('fruity/berry/raspberry').name, 'Raspberry');
assert.equal(findNode('nope'), null);
assert.equal(hasChildren('fruity'), true);
assert.equal(hasChildren('fruity/berry/raspberry'), false);
assert.deepEqual(crumbs(null).map(c => c.name), ['All']);
assert.deepEqual(crumbs('fruity/berry').map(c => c.name), ['All', 'Fruity', 'Berry']);
assert.deepEqual(crumbs('fruity/berry').map(c => c.id), ['', 'fruity', 'fruity/berry']);

// ---- the drawing
const lit = new Set(['fruity', 'fruity/berry', 'fruity/berry/raspberry']);
let svg = wheelSvg({ lit, labels: 'full' });
assert.match(svg, /^<svg class="fw"/);
assert.equal((svg.match(/<path [^>]*class="[^"]*\bfw-lit\b/g) || []).length, 3, 'only the lit wedges carry fw-lit');
assert.ok(!/NaN|undefined|Infinity/.test(svg));
assert.equal((svg.match(/<path [^>]*data-id=/g) || []).length, all.wedges.length);
assert.match(svg, /<text[^>]*>Raspberry<\/text>/, 'a lit note is named');
assert.ok(!/>Strawberry<\/text>/.test(svg), 'an unlit note is not named on the whole wheel');
assert.match(svg, /<path [^>]*data-id="fruity"[^>]*role="button"[^>]*tabindex="0"[^>]*aria-label="Fruity"/, 'a wedge with children is a button');
assert.ok(!/<path [^>]*data-id="fruity\/berry\/raspberry"[^>]*(role="button"|tabindex)/.test(svg), 'a note (nothing to zoom into) is not a tab stop');
assert.match(svg, /<path [^>]*data-id="fruity\/berry\/raspberry"[^>]*role="img"[^>]*aria-label="Fruity › Berry › Raspberry"/, 'but it is named');
assert.equal((svg.match(/tabindex="0"/g) || []).length, all.wedges.filter(w => w.level < 3).length, 'only the families and groups are tab stops');
// the small wheel: no text, not interactive
svg = wheelSvg({ lit, labels: 'none', interactive: false, size: 34 });
assert.ok(!/<text/.test(svg) && !/role="button"|tabindex/.test(svg));
assert.match(svg, /aria-hidden="true"/);
assert.match(svg, /width="34" height="34"/);
// the pick and a zoom
assert.match(wheelSvg({ pick: 'fruity/berry/raspberry' }), /fw-pick/);
assert.match(wheelSvg({ focus: 'fruity/berry' }), /<text[^>]*>Raspberry<\/text>/, 'a zoomed wheel names all its notes');

// ---- the spotlight: idle wedges grey, a match in its family colour, the family and group above it a tint; nothing lit = all in colour
svg = wheelSvg({ lit: new Set(['fruity', 'fruity/berry', 'fruity/berry/raspberry']) });
const classOf = id => svg.match(new RegExp('<path class="([^"]*)" style="[^"]*" data-id="' + id.replace(/\//g, '\/') + '"'))[1];
assert.match(classOf('fruity/berry/raspberry'), /fw-f2 fw-lit/);
assert.match(classOf('floral'), /fw-idle/, 'an unmatched family is idle');
assert.match(classOf('fruity/citrus-fruit'), /fw-idle/, 'an unmatched group is idle');
svg = wheelSvg({ lit: new Set(['fruity/berry/raspberry']) });
assert.match(classOf('fruity'), /fw-f2 fw-part/, 'the family above a match is tinted');
assert.match(classOf('fruity/berry'), /fw-f2 fw-part/, 'and its group');
assert.match(svg, /class="fw-count"[^>]*>1<\/text>.*note matched</, 'the centre counts the matched notes');
assert.match(svg, /class="fw-lead fw-f2"/, 'a matched note has a leader line');
assert.ok(!/fw-count/.test(wheelSvg({ lit: new Set(), labels: 'full' })), 'nothing matched: no count');
const plain = wheelSvg({ lit: new Set() });
assert.ok(!/fw-idle|fw-part/.test(plain) && /fw-f9/.test(plain), 'nothing matched: the whole wheel is in colour');
assert.ok(!/fw-count/.test(wheelSvg({ lit, labels: 'none', interactive: false })), 'the small wheel has no centre text');
assert.match(plain, /class="fw-label on fw-i[ld]"/, 'an inside label of a group or note carries the light or dark ink');
// every wedge has its own colour token: a family its --gm-flavor-N, a group or note its --gm-fn-N (generated into theme.css)
const tone = id => plain.match(new RegExp('style="--c:var\\((--gm-[a-z]+-\\d+)\\)" data-id="' + id.replace(/\//g, '\\/') + '"'))[1];
assert.equal(tone('fruity'), '--gm-flavor-2');
assert.match(tone('fruity/berry/raspberry'), /^--gm-fn-\d+$/);
assert.notEqual(tone('fruity/berry/raspberry'), tone('fruity/berry/blueberry'), 'two notes of one group have their own colours');

// ---- inside: the Library page's wheel has a thick outer ring that names every note (English and Hungarian) inside its wedge, and nothing outside the circle
for (const lang of ['en', 'hu']) {
  const deep = wheelSvg({ inside: true, lang }), named = new Set([...deep.matchAll(/<text class="fw-label[^>]*>([^<]*)</g)].map(m => m[1]));
  const notes = [];
  (function walk(ns) { for (const n of ns) { if (!n.children.length) notes.push(lang === 'hu' && n.nameHu ? n.nameHu : n.name); walk(n.children); } })(TREE);
  assert.equal(notes.length, 85);
  assert.deepEqual(notes.filter(n => !named.has(n)), [], `${lang}: every note is named inside the wheel`);
  assert.ok(!/fw-lead|fw-label out/.test(wheelSvg({ inside: true, lang, lit: new Set(['fruity/berry/raspberry']) })), 'no name outside the circle');
}
// every wedge that is drawn has a name on it; a group that only stands for its one note is not drawn, the note takes its place and is a button
for (const lang of ['en', 'hu']) {
  const deep = wheelSvg({ inside: true, lang }), drawn = [...deep.matchAll(/<path class="[^"]*" style="[^"]*" data-id="([^"]*)"/g)].map(m => m[1]), named = new Set([...deep.matchAll(/data-for="([^"]*)"/g)].map(m => m[1]));
  assert.deepEqual(drawn.filter(id => !named.has(id)), [], `${lang}: every drawn wedge has its name`);
  assert.ok(!drawn.includes('floral/black-tea') && drawn.includes('floral/black-tea/black-tea'), 'the one-note group Black Tea gives its place to its note');
  assert.ok(/<path [^>]*data-id="floral\/black-tea\/black-tea"[^>]*role="button" tabindex="0"/.test(deep), 'a note is a button on the thick wheel');
}
// dimRest: the whole wheel stays in colour, the lit ids and the way down to the pick keep it, the rest steps back
{
  const spot = wheelSvg({ inside: true, dimRest: true, lit: new Set(['fruity', 'fruity/berry', 'fruity/berry/raspberry']), pick: 'spices/brown-spice/nutmeg' });
  assert.match(spot, /^<svg class="fw fw-dim"/);
  assert.ok(!/fw-idle|fw-part|fw-pick/.test(spot), 'nothing is grey and there is no outline');
  const onIds = [...spot.matchAll(/<path class="([^"]*)" style="[^"]*" data-id="([^"]*)"/g)].filter(m => m[1].split(' ').includes('fw-on')).map(m => m[2]).sort();
  assert.deepEqual(onIds, ['fruity', 'fruity/berry', 'fruity/berry/raspberry', 'spices', 'spices/brown-spice', 'spices/brown-spice/nutmeg']);
  assert.ok(!/fw-dim/.test(wheelSvg({ inside: true, dimRest: true })), 'with nothing lit and no pick, nothing steps back');
}
assert.ok(/fw-label out/.test(wheelSvg({ lit: new Set(['fruity/berry/raspberry']) })), 'without inside, a matched note is still named outside (the Beans wheel)');

// ---- nothing from the data reaches the SVG unescaped
const hostile = [{ id: 'x', name: '<img src=x onerror=1>', fam: 1, level: 1, leaves: 1, children: [
  { id: 'x/y', name: '"><script>1</script>', fam: 1, level: 2, leaves: 1, children: [{ id: 'x/y/z', name: "'&<b>", fam: 1, level: 3, leaves: 1, children: [] }] }] }];
svg = wheelSvg({ tree: hostile, lit: new Set(['x', 'x/y', 'x/y/z']) });
assert.ok(!/<img|<script|<b>/.test(svg), svg.slice(0, 300));
assert.match(svg, /&lt;img/);
// ---- the language: the names are the node's own; Hungarian falls back to English; the root crumb and the screen-reader texts follow
assert.equal(nameOf(findNode('fruity/berry/raspberry'), 'hu'), 'Málna');
assert.equal(nameOf(findNode('fruity/berry/raspberry'), 'en'), 'Raspberry');
assert.equal(nameOf({ name: 'Only English', nameHu: '' }, 'hu'), 'Only English');
assert.deepEqual(crumbs('fruity/berry', undefined, 'hu').map(c => c.name), ['Mind', 'Gyümölcsös', 'Bogyósak']);
assert.deepEqual(crumbs('fruity/berry').map(c => c.name), ['All', 'Fruity', 'Berry'], 'English by default');
svg = wheelSvg({ lit: new Set(['fruity', 'fruity/berry', 'fruity/berry/raspberry']), lang: 'hu' });
assert.match(svg, /<text[^>]*>Málna<\/text>/, 'a lit note is named in Hungarian');
assert.ok(!/>Raspberry<\/text>/.test(svg));
assert.match(svg, /aria-label="Gyümölcsös › Bogyósak › Málna"/);
assert.match(wheelSvg({ lit: new Set(['fruity/berry/raspberry']), lang: 'en' }), /aria-label="Fruity › Berry › Raspberry"/);
assert.ok(findNode('fruity/berry/raspberry').nameHu === 'Málna' && Array.isArray(findNode('fruity/berry/raspberry').aliases), 'the tree carries the Hungarian name and the aliases');

// ---- searching the tree: English or Hungarian, accents and case do not matter; short or odd input finds nothing and breaks nothing
assert.ok(searchNodes('raspb').includes('fruity/berry/raspberry'));
assert.ok(searchNodes('MALNA').includes('fruity/berry/raspberry'));
assert.ok(searchNodes('rózsa').includes('floral/floral/rose'));
assert.deepEqual(searchNodes(''), []);
assert.deepEqual(searchNodes('a'), []);
for (const odd of ['(', '[', '*', '\\', '..', '%%', null, undefined, 5, 'x'.repeat(5000)]) assert.ok(Array.isArray(searchNodes(odd)));
assert.deepEqual(searchNodes('zzzzqq'), []);

// ---- the numbers on the rim (Knowledge): one per flavour, near its wedge, none over another, and the centre is left to the page
{
  const counts = new Map([['fruity/berry/raspberry', 3], ['fruity/berry/blueberry', 1], ['fruity/berry/blackberry', 2], ['floral/floral', 1], ['nope', 4]]), m = rimMarks(counts, 9);
  assert.equal(m.length, 4, 'an unknown id has no number');
  m.forEach((x, i) => { const next = m[(i + 1) % m.length]; assert.ok((next.a - x.a + 360) % 360 >= 8.9, `${x.id} is covered`); });
  const crowd = rimMarks(new Map(all.wedges.filter(w => w.ring === 2).map(w => [w.id, 1])), 9);
  assert.ok(crowd.every(x => Number.isFinite(x.a)), 'more numbers than places');
  assert.deepEqual(rimMarks(new Map(), 9), []);
  const drawn = wheelSvg({ inside: true, dimRest: true, marks: counts, lit: new Set(['fruity', 'fruity/berry', 'fruity/berry/raspberry']) });
  assert.equal((drawn.match(/class="fw-mark/g) || []).length, 4);
  assert.equal((drawn.match(/class="fw-mark off"/g) || []).length, 3, 'the numbers off the lit way step back');
  assert.ok(!/fw-count/.test(drawn));
}
console.log('Flavour wheel test passed.');
