// The shared shot navigator bar (web/shots/navigator.js): the ids both pages' scripts look for, the sort values the library module understands, and the Viewer-only chips.
import assert from 'node:assert/strict';
import { navigatorHtml, mountNavigator, SORTS, headActionsHtml, wireHeadActions, setSyncBusy } from '../web/shots/navigator.js';

const ids = html => [...html.matchAll(/id="(\w+)"/g)].map(m => m[1]);
const base = ['libSearch', 'libSort', 'libProfile', 'libCoffee', 'libCount', 'libUnrated'];
assert.deepEqual(ids(navigatorHtml()), base, 'Analysis: the six elements its script reads, in reading order');
assert.deepEqual(ids(navigatorHtml({ select: true, help: true })), [...base, 'helpBtn', 'selectBtn'], 'Viewer: plus the ? and Select chips');
assert.deepEqual(ids(navigatorHtml({ select: true })), [...base, 'selectBtn']);
assert.deepEqual(ids(navigatorHtml({ help: true })), [...base, 'helpBtn']);
assert.deepEqual(ids(navigatorHtml({ tests: true, select: true, help: true })), [...base, 'libTests', 'helpBtn', 'selectBtn'], 'Viewer: the Tests chip beside Unrated');
assert.ok(/id="libTests" class="chip" type="button" aria-pressed="false"/.test(navigatorHtml({ tests: true })));
{ const host = { attrs: new Set(['data-tests', 'data-select']), hasAttribute(a) { return this.attrs.has(a); }, innerHTML: '' };
  assert.ok(mountNavigator(host).innerHTML.includes('id="libTests"'), 'data-tests on the host asks for the chip'); }

// the phone's sort menu offers every sort key of the table's headings (shots/shot-table.js), with readable labels
assert.deepEqual(SORTS.map(s => s[0]), ['newest', 'profile', 'coffee', 'time', 'yield', 'ratio', 'grind', 'score', 'rating']);
assert.deepEqual(SORTS.map(s => s[1]), ['Newest', 'Profile', 'Coffee', 'Time', 'Yield', 'Ratio', 'Grind', 'Execution', 'Rating']);
const html = navigatorHtml({ select: true, help: true });
for (const [v, l] of SORTS) assert.ok(html.includes(`<option value="${v}">${l}</option>`), v);
assert.ok(html.includes('type="search"') && html.includes('aria-label="Search shots"') && html.includes('placeholder="Search profile, coffee, #id"'));
assert.ok(/id="libUnrated" class="chip" type="button" aria-pressed="false"/.test(html) && /id="selectBtn" class="chip" type="button" aria-pressed="false"/.test(html));
assert.ok(html.includes('aria-label="Show the shots of one profile"') && html.includes('aria-label="Show the shots of one coffee"') && html.includes('aria-label="Sort shots"'));
assert.ok(!/<script|onclick=/i.test(html), 'markup only');

// mounting reads the data attributes
const host = (attrs = []) => ({ hasAttribute: n => attrs.includes(n), innerHTML: '' });
const a = host(), b = host(['data-select', 'data-help']);
assert.equal(mountNavigator(a), a); assert.equal(mountNavigator(b), b);
assert.ok(!a.innerHTML.includes('selectBtn') && !a.innerHTML.includes('helpBtn'));
assert.ok(b.innerHTML.includes('selectBtn') && b.innerHTML.includes('helpBtn'));
// the head actions (2026-11-27): the Sync icon and, on the Viewer, the More menu
const ha = headActionsHtml({ files: true });
assert.ok(ha.includes('id="syncBtn"') && ha.includes('aria-label="Sync with GaggiMate"') && ha.includes('class="btn st-sync"'));
assert.ok(ha.includes('<details class="st-more">') && ha.includes('id="openFiles"') && ha.includes('id="openFolder"'));
assert.ok(!headActionsHtml({ files: false }).includes('openFiles'), 'Analysis: no file menu');
// a click on a menu button closes the menu
const menu = { open: true, addEventListener: (t, f) => f({ target: { closest: q => q === '.st-menu button' ? {} : null } }) };
wireHeadActions({ querySelector: q => q === '.st-more' ? menu : null });
assert.equal(menu.open, false, 'Open files / Open folder close the menu');
// a click on the ⋯ summary itself keeps the menu open (the <details> toggles it; only a menu button closes it here)
const menu2 = { open: true, addEventListener: (t, f) => f({ target: { closest: () => null } }) };
wireHeadActions({ querySelector: q => q === '.st-more' ? menu2 : null });
assert.equal(menu2.open, true, 'the summary does not close the menu');
wireHeadActions({ querySelector: () => null });   // Analysis: no menu, nothing to wire
// the Sync button while a sync runs: the icon button spins (busy, aria-busy), its SVG untouched; an old text button says Syncing… and gets its text back
const fakeButton = (icon, text) => { const cls = new Set(icon ? ['btn', 'st-sync'] : ['btn']), attrs = new Map();
  return { cls, attrs, textContent: text, disabled: false, dataset: {}, classList: { contains: c => cls.has(c), add: c => cls.add(c), remove: c => cls.delete(c) },
    setAttribute: (k, v) => attrs.set(k, v), removeAttribute: k => attrs.delete(k) }; };
const ib = fakeButton(true, '<svg/>');
setSyncBusy(ib, true);
assert.ok(ib.disabled && ib.cls.has('busy') && ib.attrs.get('aria-busy') === 'true' && ib.textContent === '<svg/>');
setSyncBusy(ib, false);
assert.ok(!ib.disabled && !ib.cls.has('busy') && !ib.attrs.has('aria-busy') && ib.textContent === '<svg/>');
const tb = fakeButton(false, 'Sync with GaggiMate');
setSyncBusy(tb, true);
assert.ok(tb.disabled && tb.textContent === 'Syncing…' && !tb.cls.has('busy'));
setSyncBusy(tb, false);
assert.ok(!tb.disabled && tb.textContent === 'Sync with GaggiMate');
console.log('navigator: ok');
