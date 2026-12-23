// The shot editor's coffee sheet (web/viewer/coffee-picker.js): the order, the used-up ones, what a row says.
import assert from 'node:assert/strict';
import '../web/inventory.js';
import { coffeeFacts, lastShotText, lastUsed, orderCoffees, recentFirst, shotFacts } from '../web/viewer/coffee-picker.js';

const bag = (g, usage = [], o = {}) => ({ weight_g: g, status: 'open', usage, ...o });
const at = d => ({ at: `2026-12-${d}T08:00:00Z`, g: 18 });
const library = [
  { id: 'b', name: 'B never used', bags: [bag(250)] },
  { id: 'a', name: 'A never used' },
  { id: 'old', name: 'Old', bags: [bag(250, [at('01')])] },
  { id: 'new', name: 'New', bags: [bag(250, [at('12'), { ...at('13'), g: 1, adj: true }])] },
  { id: 'gone', name: 'Gone', bags: [bag(18, [at('13')], { status: 'empty' })] },
];
assert.equal(lastUsed(library[3]), '2026-12-12T08:00:00Z', 'a manual correction is not a use');
const { ready, usedUp } = orderCoffees(library);
assert.deepEqual(ready.map(b => b.id), ['new', 'old', 'a', 'b']);
assert.deepEqual(usedUp.map(b => b.id), ['gone']);

const now = new Date('2026-12-13T12:00:00');
assert.deepEqual(coffeeFacts({ roaster: 'R', process: 'washed', bags: [bag(50, [at('12')], { roast_date: '2026-12-01' })] }, now),
  { line: 'R · washed · Peak · 12 d', grams: '32 g', low: true });
assert.deepEqual(coffeeFacts({ name: 'catalogue only' }, now), { line: '', grams: '', low: false });
// the profile and filter rows
const facts = shotFacts([{ p: 'x', timestamp_iso_utc: '2026-12-13T08:00:00Z' }, { p: 'x', timestamp_iso_utc: '2026-12-01T08:00:00Z' }], r => r.p);
assert.deepEqual(facts.get('x'), { n: 2, last: '2026-12-13T08:00:00Z' });
assert.equal(lastShotText('2026-12-10T12:00:00', now), 'last shot 3 days ago');
assert.equal(lastShotText('', now), '');
assert.deepEqual(recentFirst([{ label: 'b' }, { label: 'a' }, { label: 'used', last: '2026' }, { label: 'All', top: true }]).map(o => o.label), ['All', 'used', 'a', 'b']);
console.log('coffee picker ok');
