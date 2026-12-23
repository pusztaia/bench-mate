// Coffee water recipes and the suggestion for a coffee (web/water-recipes.js). Pure.
import assert from 'node:assert/strict';
import { RECIPES, recipe, salts, suggestWater } from '../web/water-recipes.js';

// the grams of the guide's table (5 L of distilled water)
const grams = Object.fromEntries(RECIPES.map(r => [r.id, [r.gh, r.kh, r.epsom, r.soda]]));
assert.deepEqual(grams, { A: [70, 30, 0.86, 0.25], B: [75, 35, 0.92, 0.29], C: [70, 40, 0.86, 0.34], D: [70, 50, 0.86, 0.42] });
assert.deepEqual(salts(70, 40), { epsom: 0.86, soda: 0.34 });
assert.equal(recipe('C').name, 'Balanced');
assert.equal(recipe('Z'), null);

const pick = b => suggestWater(b).id;
// the guide's own pairings
assert.equal(pick({ base_process: 'Washed', roast_level: 1, tasting_notes: ['Hibiscus', 'Rosehip', 'Black tea'] }), 'A');
assert.equal(pick({ base_process: 'Natural', fermentation: 'None', tasting_notes: ['Cantaloupe melon', 'Apple', 'Blackcurrant'] }), 'B');
assert.equal(pick({ base_process: 'Washed', tasting_notes: ['Blackberry', 'Cream', 'Pomelo'] }), 'A');   // a citrus note on a washed coffee
assert.equal(pick({ base_process: 'Natural', fermentation: 'Anaerobic', tasting_notes: ['Blueberry jam', 'Mango', 'Caramel'] }), 'D');
assert.equal(pick({ base_process: 'Natural', fermentation: 'Carbonic maceration', tasting_notes: [] }), 'D');
assert.equal(pick({ base_process: 'Natural', tasting_notes: ['Sangria', 'Baked apple', 'Clove'] }), 'D', 'winey notes alone');
// a darker roast, nothing known, or nothing that asks for more: the balanced water
assert.equal(pick({ base_process: 'Washed', roast_level: 5, tasting_notes: ['Floral'] }), 'C');
assert.equal(pick({ base_process: 'Natural', roast_level: 4, fermentation: 'None', tasting_notes: ['Berry'] }), 'C');
assert.equal(pick({}), 'C');
assert.equal(pick({ base_process: 'Honey', tasting_notes: ['Chocolate', 'Nuts'] }), 'C');
assert.equal(pick({ base_process: 'Natural', tasting_notes: ['Chocolate'] }), 'C', 'a natural without fruit notes');
assert.equal(pick({ base_process: 'Washed', tasting_notes: ['Fruity'] }), 'C', 'washed without a clarity note');
// every answer names a real recipe, a reason and (for a pick that has one) an alternative that exists
for (const b of [{}, { base_process: 'Washed', tasting_notes: ['tea'] }, { fermentation: 'Anaerobic' }, { roast_level: 5 }, { base_process: 'Natural', tasting_notes: ['peach'] }]) {
  const s = suggestWater(b);
  assert.ok(recipe(s.id) && s.why.length > 10 && (s.alt === null || recipe(s.alt)), JSON.stringify(s));
}
// missing or odd input never throws
assert.doesNotThrow(() => suggestWater(undefined));
assert.doesNotThrow(() => suggestWater({ tasting_notes: [null, 5, 'x'], roast_level: null, fermentation: null }));
console.log('water recipes ok');
