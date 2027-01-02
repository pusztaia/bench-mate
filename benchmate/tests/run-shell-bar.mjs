// ui/shell-bar.js: the app bar and the area switches rendered from one list. The classic script is evaluated in a vm with a tiny fake document.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const src = fs.readFileSync(new URL('../web/ui/shell-bar.js', import.meta.url), 'utf8');

function load(doc) {
  const ctx = { document: doc };
  ctx.window = ctx;
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return ctx;
}
const lib = load(undefined).gmShell;

assert.deepEqual([...lib.areas], ['dashboard', 'shots', 'profiles', 'inventory', 'knowledge', 'diagnose', 'info']);
const count = (s, re) => (s.match(re) || []).length;

for (const area of lib.areas) {
  const html = lib.barHtml(area);
  const nav = html.match(/<nav class="gm-nav" aria-label="Sections">[\s\S]*?<\/nav>/)[0];
  assert.equal(count(nav, /aria-current="page"/g), 1, `${area}: exactly one current tab`);
  assert.ok(html.includes('<img class="gm-brand-logo" src="icons/icon.svg"') && html.includes('Bench<span>Mate</span>'), `${area}: the brand`);
  assert.ok(html.includes('id="settingsBtn"') && html.includes('class="gm-bar-end"'), `${area}: the gear and the end block`);
  assert.equal(count(nav, /<a href=/g), 7, `${area}: seven areas`);
  assert.ok(!nav.includes('gm-wide-only'), `${area}: the phone's menu lists every area, Info too`);
  assert.ok(/<button type="button" class="gm-menu-settings">[\s\S]*?Settings/.test(nav), `${area}: Settings in the phone's menu`);
  assert.ok(/<button type="button" class="gm-icon-btn gm-menu-btn" aria-label="Menu" aria-expanded="false"/.test(html) && html.includes('ui.svg#menu'), `${area}: the menu button`);
  assert.equal(count(html, /aria-current="page"/g), 1, `${area}: the current tab`);
}
// the order and the destinations of the seven areas (Knowledge: the flavour wheel and Coffee water, out of Inventory)
assert.deepEqual([...lib.barHtml('shots').matchAll(/<nav class="gm-nav"[\s\S]*?<\/nav>/g)][0][0].match(/<a href="[^"]+"/g).map(a => a.slice(3)), ['href="index.html"', 'href="shot-viewer.html"', 'href="generator.html"', 'href="beans.html"', 'href="knowledge.html"', 'href="diagnose.html"', 'href="info.html"']);
assert.ok(/<a href="knowledge\.html" aria-current="page"><svg[\s\S]*?<span>Knowledge<\/span><\/a>/.test(lib.barHtml('knowledge')), 'the Knowledge tab: the book, current on its pages');
assert.ok(!/<a href="knowledge\.html" class="gm-wide-only"/.test(lib.barHtml('knowledge')), 'the Knowledge tab stays on a phone');
assert.ok(/<a href="shot-viewer\.html" aria-current="page">/.test(lib.barHtml('shots')) && /<a href="beans\.html" aria-current="page">/.test(lib.barHtml('inventory')));

assert.ok(lib.barHtml('knowledge').includes('icons/ui.svg#area-library') && lib.subnavHtml('inventory', 'milk').includes('icons/ui.svg#milk'), 'the pictograms come from the sprite');
// the switches
const inv = lib.subnavHtml('inventory', 'gear');
assert.equal(count(inv, /<a href=/g), 3, 'Beans, Milk, Gear (Knowledge is a top-bar tab)');
assert.ok(!inv.includes('knowledge.html') && !inv.includes('Knowledge'), 'no Knowledge in Inventory');
assert.ok(/<a href="gear\.html" class="gm-wide-only" aria-current="page">/.test(inv), 'Gear leaves the phone');
assert.equal(count(lib.subnavHtml('inventory', 'beans'), /aria-current="page"/g), 1);
const shots = lib.subnavHtml('shots', 'analysis');
assert.ok(/<a href="shot-analysis\.html" class="gm-wide-only" aria-current="page">Analysis<\/a>/.test(shots) && />Viewer<\/a>/.test(shots) && />Insights<\/a>/.test(shots) && /<a href="shot-usage\.html">Usage<\/a>/.test(shots));
assert.equal(lib.subnavHtml('nope', 'x'), '');
assert.equal(lib.subnavLabel('inventory'), 'Inventory');

// running the script on a page: it fills the header that stands right before it, adds the skip link, and fills the switches after parsing
let inserted = null, listener = null;
const header = { getAttribute: n => (n === 'data-area' ? 'inventory' : null), innerHTML: '', insertAdjacentHTML: (where, html) => { inserted = { where, html }; } };
const subnav = { _g: { 'data-subnav': 'inventory', 'data-current': 'milk' }, getAttribute(n) { return this._g[n]; }, innerHTML: '' };
load({ currentScript: { previousElementSibling: header }, readyState: 'loading', addEventListener: (ev, fn) => { if (ev === 'DOMContentLoaded') listener = fn; }, querySelectorAll: () => [subnav] });
assert.ok(header.innerHTML.includes('<nav class="gm-nav"') && /<a href="beans\.html" aria-current="page">/.test(header.innerHTML), 'the header is filled at once');
assert.deepEqual(inserted, { where: 'beforebegin', html: '<a class="gm-skip" href="#main">Skip to main content</a>' });
assert.equal(subnav.innerHTML, '', 'the switches wait for the parser');
listener();
assert.ok(/<a href="milk\.html" aria-current="page">/.test(subnav.innerHTML) && subnav.innerHTML.includes('>Gear</a>'), 'the switch is filled after parsing');
// a header without data-area is left alone
const plain = { getAttribute: () => null, innerHTML: 'x', insertAdjacentHTML() { throw new Error('no'); } };
load({ currentScript: { previousElementSibling: plain }, readyState: 'complete', querySelectorAll: () => [] });
assert.equal(plain.innerHTML, 'x');
console.log('shell-bar: ok');
