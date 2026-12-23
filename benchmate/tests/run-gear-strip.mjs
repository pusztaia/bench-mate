// The gear strip (web/gear-strip.js): which items are "in use", in what order, escaped, and nothing when there is nothing.
import assert from 'node:assert/strict';
import { gearInUse, gearStripHtml } from '../web/gear-strip.js';

const store = { items: [
  { id: 'g1', kind: 'grinder', name: 'DF64 v2' }, { id: 'b1', kind: 'basket', name: 'IMS B682' }, { id: 'b2', kind: 'basket', name: 'IMS B702' },
  { id: 's1', kind: 'screen', name: 'DS58.5' }, { id: 'sc1', kind: 'scale', name: 'Themis <Ultra>' },
], active: { scale: 'sc1', grinder: 'g1', basket: 'b2', screen: 'gone' } };
const list = gearInUse(store);
assert.deepEqual(list.map(g => g.kind), ['grinder', 'basket', 'scale'], 'a fixed order; an unknown id and a kind with none in use are left out');
assert.equal(list[1].name, 'IMS B702', 'the active basket, not the first');
assert.deepEqual(gearInUse(null), []); assert.deepEqual(gearInUse({}), []); assert.deepEqual(gearInUse({ items: 'x', active: 3 }), []);
assert.deepEqual(gearInUse({ items: [{ id: 'g', kind: 'grinder', name: '  ' }], active: { grinder: 'g' } }), [], 'a nameless item is not shown');
const html = gearStripHtml(list);
assert.ok(html.includes('In use') && html.includes('href="gear.html"') && html.includes('DF64 v2') && html.includes('Themis &lt;Ultra&gt;') && !html.includes('<Ultra>'), 'text is never HTML');
assert.equal(gearStripHtml([]), '');
console.log('gear-strip: ok');
