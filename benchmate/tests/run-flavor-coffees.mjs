// The coffees on the flavour wheel (web/flavor-coffees.js): the order, the counts, the families and the sentences in English and Hungarian. Pure.
import assert from 'node:assert/strict';
import { coffeesOf, coffeesWith, noteCounts, familyCounts, branchIds, librarySentence, coffeeSentence } from '../web/flavor-coffees.js';

const beans = [
  { id: 2, name: 'Zeta', tasting_notes: ['Raspberry', 'citrus', 'tutti frutti'], bags: [{ status: 'open' }] },
  { id: 'a', name: 'Alpha', tasting_notes: ['Raspberry', 'honey'], bags: [{ status: 'empty' }] },
  { id: 'b', name: 'Beta', tasting_notes: [], bags: null },
];
const cs = coffeesOf(beans);
assert.deepEqual(cs.map(c => c.name), ['Zeta', 'Alpha', 'Beta'], 'the open one first, then by name');
assert.deepEqual(cs.map(c => c.id), ['2', 'a', 'b'], 'ids are text');
assert.deepEqual(cs[0].unmatched, ['tutti frutti']);
assert.deepEqual(coffeesWith(cs, 'fruity').map(c => c.name), ['Zeta', 'Alpha']);
assert.deepEqual(coffeesWith(cs, 'fruity/citrus-fruit').map(c => c.name), ['Zeta']);
assert.deepEqual(coffeesWith(cs, 'fruit'), [], 'a part of an id is not its parent');
assert.deepEqual([...noteCounts(cs)].sort(), [['fruity/berry/raspberry', 2], ['fruity/citrus-fruit', 1], ['sweet/brown-sugar/honey', 1]]);
assert.deepEqual(familyCounts(cs).slice(0, 3).map(f => [f.node.id, f.n]).slice(0, 2), [['fruity', 3], ['sweet', 1]]);
assert.equal(familyCounts(cs).length, 9);
assert.ok(['fruity', 'fruity/berry', 'fruity/berry/raspberry'].every(i => branchIds('fruity/berry').has(i)) && !branchIds('fruity/berry').has('fruity/citrus-fruit'));
assert.equal(branchIds('nope').size, 0);

assert.deepEqual(librarySentence(cs), { title: 'Your coffees are mostly fruity.', text: '3 of the 4 flavours on your 2 coffees.' });
assert.equal(librarySentence(cs, 'hu').title, 'A kávéid fő íze: gyümölcsös.');
assert.match(librarySentence(cs, 'hu').text, /^2 kávé 4 ízéből 3 ilyen\./);
assert.equal(librarySentence(coffeesOf([{ name: 'x', tasting_notes: ['honey'] }])).text, '1 of the 1 flavour on your 1 coffee.');
const even = coffeesOf([{ name: 'x', tasting_notes: ['honey', 'raspberry'] }]);
assert.match(librarySentence(even).title, /^Your coffees are (fruity and sweet|sweet and fruity) in equal parts\.$/);
assert.match(librarySentence(even).text, /^1 each of the 2 flavours/);
assert.match(librarySentence(coffeesOf([{ name: 'x', tasting_notes: ['honey', 'raspberry', 'blueberry', 'nutmeg', 'jasmine'] }])).title, /fruity more than anything else/);
assert.equal(librarySentence([]).title, 'Flavour wheel');
assert.match(librarySentence([]).text, /Inventory → Beans/);

assert.deepEqual(coffeeSentence(cs[0]), { title: 'Zeta is fruity.', text: 'The roaster wrote 3 flavours on it.' });
assert.equal(coffeeSentence(cs[1]).title, 'Alpha is fruity and sweet.');
assert.deepEqual(coffeeSentence(cs[2]), { title: 'Beta is not on the wheel.', text: 'It has no tasting notes.' });
assert.equal(coffeeSentence(cs[1], 'hu').title, 'Alpha: gyümölcsös, édes.');
for (const odd of [null, undefined, 'x', {}, [null, 5, {}, { tasting_notes: 'x', bags: 'y' }, { tasting_notes: [null, 5, ' '] }]]) {
  const o = coffeesOf(odd);
  assert.doesNotThrow(() => { librarySentence(o); librarySentence(o, 'hu'); o.forEach(c => coffeeSentence(c)); });
}
console.log('Flavour coffees test passed.');
