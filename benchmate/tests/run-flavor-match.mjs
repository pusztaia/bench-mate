// The matcher (web/flavor-match.js): a tag finds its note, a group or family word finds its wedge, the longest name wins, a plural and an accent do not matter, the
// Hungarian names match too, what the wheel does not name goes to the nearest group, what matches nothing stays unmatched, and no word of the old wheel is lost.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { matchNotes, litIds, norm, key, indexKeys, conflictingKeys } from '../web/flavor-match.js';

// ---- the keys
assert.deepEqual(conflictingKeys(), [], 'no word names two branches');
const keys = indexKeys();
assert.equal(new Set(keys).size, keys.length, 'every name and alias is one entry only');
assert.ok(keys.every(k => k.length > 1));

// ---- normalising
assert.equal(norm('  Rosé & Jasmine! '), 'rose and jasmine');
assert.equal(key('Cherries'), 'cherry');
assert.equal(key('Citrus'), key('citrus'));
assert.equal(key('Szerecsendió'), key('SZERECSENDIO'), 'an accent and the case do not matter in Hungarian either');

// ---- matching
const one = s => matchNotes([s]).matched[0];
assert.deepEqual(one('Raspberry').path, ['Fruity', 'Berry', 'Raspberry']);
assert.equal(one('Raspberry').id, 'fruity/berry/raspberry');
assert.equal(one('Raspberry').level, 3);
assert.equal(one('blueberry jam').id, 'fruity/berry/blueberry');                  // an alias on a note
assert.equal(one('Dark choc').id, 'nutty-cocoa/cocoa/dark-chocolate');            // an alias
assert.equal(one('cherries').id, 'fruity/other-fruit/cherry');                    // a plural
assert.equal(one('Rosé').id, 'floral/floral/rose');                               // an accent
assert.equal(one('dark chocolate and cherry').id, 'nutty-cocoa/cocoa/dark-chocolate');   // the longest name wins; a note gives one entry
assert.equal(one('green apple').id, 'fruity/other-fruit/apple');
assert.equal(one('citrus').id, 'fruity/citrus-fruit');                            // a group word
assert.equal(one('citrus').level, 2);
assert.equal(one('Floral').id, 'floral/floral');                                  // the family and its group share the word: the deepest
assert.equal(one('berries').id, 'fruity/berry');
assert.deepEqual(matchNotes(['tutti frutti', 'Café']).unmatched, ['tutti frutti', 'Café']);
assert.equal(matchNotes(['Raspberry', 'raspberries', 'RASPBERRY']).matched.length, 1);   // listed once
assert.deepEqual(matchNotes(['Raspberry', 'zzz', 'zzz']).unmatched, ['zzz']);              // an unmatched word once
assert.equal(matchNotes(['raspberry '.repeat(400)]).matched.length, 1);                    // a long string is cut, still works
for (const bad of [null, undefined, 'x', 5, {}, [1, null, {}, []]]) assert.deepEqual(matchNotes(bad), { matched: [], unmatched: [] });

// ---- notes the WCR does not name go to the nearest group, never to an invented note
for (const [word, id] of [['mango', 'fruity/other-fruit'], ['passion fruit', 'fruity/other-fruit'], ['lychee', 'fruity/other-fruit'], ['apricot', 'fruity/other-fruit'], ['plum', 'fruity/other-fruit'],
  ['Black currant', 'fruity/berry'], ['cranberry', 'fruity/berry'], ['bergamot', 'fruity/citrus-fruit'], ['hibiscus', 'floral/floral'], ['cacao nibs', 'nutty-cocoa/cocoa'], ['walnut', 'nutty-cocoa/nutty']]) {
  assert.equal(one(word).id, id, word);
  assert.equal(one(word).level, 2, `${word} is a group-level match`);
}
assert.equal(one('coriander').level, 1, 'with no spice group near, the family');

// ---- the words of the ASEAN Coffee Flavour Sphere that the wheel lacked (1.6.40), English and Hungarian
for (const [id, words] of [
  ['fruity/other-fruit', 'Langsat|langszat|Rambutan|rambután|Mangosteen|mangosztán|Pink Guava|rózsaszín guava|Guava|Longan|Nona|annóna|Avocado|avokádó|Soursop|tüskés annóna|Santol|Duku|Durian|durián|Nangka|jákagyümölcs|Cempedak|Chico|szapotilla|Monk Fruit|szerzetesgyümölcs|Starfruit'],
  ['fruity/berry', 'Goji Berry|gojibogyó|Mulberry|faeper'],
  ['floral/floral', 'Coffee Blossom|kávévirág|Lily|liliom|Chrysanthemum|krizantém|Osmanthus|oszmantusz|Frangipani|pluméria'],
  ['sweet/brown-sugar', 'Palm Sugar|pálmacukor|Sugarcane'],
  ['sweet/brown-sugar/caramelized', 'Salted Caramel|sós karamell'],
  ['sweet/sweet-aromatics', 'Butter|vaj'],
  ['nutty-cocoa/nutty', 'Macadamia|makadámdió|Pistachio|pisztácia'],
  ['spices', 'Spicy'],
  ['spices/brown-spice/anise', 'Star Anise|csillagánizs'],
  ['spices/brown-spice', 'Cardamom|kardamom|Ginseng|ginzeng'],
  ['spices/pungent', 'Red Chili|chili|csili'],
  ['green-vegetative/green-vegetative/herb-like', 'Rosemary|rozmaring|Thyme|kakukkfű|Lime Leaf|kaffirlime levél|Pandan|pandán|Basil|bazsalikom|Grass Jelly|fűzselé'],
  ['green-vegetative/green-vegetative', 'Cucumber|uborka|Capsicum|paprika|Tomato|paradicsom|Carrot|sárgarépa'],
  ['roasted/tobacco/tobacco', 'Tobacco Leaf|dohánylevél'],
  ['roasted/cereal/grain', 'Rice|rizs|Sesame|szezám|Corn|kukorica'],
  ['roasted/burnt', 'Baked|sült'],
  ['sour-fermented/sour/acetic-acid', 'Vinegar|ecet'],
  ['sour-fermented/alcohol-fermented', 'Spirits|párlat|Apple Cider|almabor'],
  ['other/papery-musty/woody', 'Pine|fenyő|Oak|tölgy'],
  ['other/papery-musty/musty-earthy', 'Muddy|iszapos'],
  ['other/papery-musty/musty-dusty', 'Carpet|szőnyeg'],
  ['other/papery-musty/stale', 'Staled'],
  ['other/papery-musty/moldy-damp', 'Moldy'],
]) for (const word of words.split('|')) assert.equal(one(word)?.id, id, word);
assert.equal(one('baked pear').id, 'fruity/other-fruit/pear', 'baked is a modifier: a note beats it');

// ---- the Hungarian names, with or without accents and in capitals
assert.equal(one('málna').id, 'fruity/berry/raspberry');
assert.equal(one('MALNA').id, 'fruity/berry/raspberry');
assert.equal(one('Szerecsendió').id, 'spices/brown-spice/nutmeg');
assert.equal(one('rózsa').id, 'floral/floral/rose');
assert.equal(one('Citrusfélék').id, 'fruity/citrus-fruit');
assert.equal(one('ROZSA').id, 'floral/floral/rose');

// ---- plurals ending in -es; a note beats a modifier word (a group or family word is the fallback for generic words)
assert.equal(one('peaches').id, 'fruity/other-fruit/peach');
assert.equal(one('Peaches & cream').id, 'fruity/other-fruit/peach');
assert.equal(one('mangoes').id, 'fruity/other-fruit');
assert.equal(one('ashes').id, 'roasted/burnt/ashy');
assert.equal(one('toasted almond').id, 'nutty-cocoa/nutty/almond');
assert.equal(one('roasted almonds').id, 'nutty-cocoa/nutty/almond');
assert.equal(one('floral honey').id, 'sweet/brown-sugar/honey');
assert.equal(one('sweet pea').id, 'green-vegetative/green-vegetative/peapod');
assert.equal(one('roasty').level, 1);                                              // alone, a family word still lights its family
assert.equal(one('molasses').id, 'sweet/brown-sugar/molasses');

// ---- a word that only sits inside a longer name of the wheel belongs to that name (pepper in green pepper, orange in orange blossom, fresh in fresh bread)
assert.equal(one('green pepper notes').id, 'green-vegetative/green-vegetative');
assert.equal(one('notes of orange blossom').id, 'floral/floral');
assert.notEqual(one('orange blossom honey').id, 'fruity/citrus-fruit/orange', 'orange is part of orange blossom');
assert.equal(one('fresh bread aroma').id, 'roasted/cereal');
assert.equal(one('roasted nuts').id, 'nutty-cocoa/nutty', 'a group beats a family word');

// ---- common Hungarian words, not only the formal names
for (const [word, id] of [['eper', 'fruity/berry/strawberry'], ['Mogyoró', 'nutty-cocoa/nutty/hazelnut'], ['bors', 'spices/pepper/pepper'], ['dió', 'nutty-cocoa/nutty'],
  ['szilva', 'fruity/other-fruit'], ['barack', 'fruity/other-fruit'], ['feketeribizli', 'fruity/berry'], ['tejcsokoládé', 'nutty-cocoa/cocoa/chocolate']]) assert.equal(one(word).id, id, word);

// ---- the lit ids: each matched id and its ancestors
const lit = litIds(matchNotes(['Raspberry', 'citrus', 'Floral']).matched);
assert.deepEqual([...lit].sort(), ['floral', 'floral/floral', 'fruity', 'fruity/berry', 'fruity/berry/raspberry', 'fruity/citrus-fruit']);
assert.equal(litIds([]).size, 0);

// ---- nothing of the old wheel is lost, and nothing moves to another node unseen: the fixture writes out where each of its 120 notes and their aliases lands (a person read the
// list); the few no node of the hierarchy is near stay unmatched on purpose (intentionally_unmatched)
const old = JSON.parse(fs.readFileSync(new URL('./fixtures/flavour-old-notes.json', import.meta.url), 'utf8'));
const gone = new Set(old.intentionally_unmatched.map(norm));
assert.equal(old.notes.length, 120);
let checked = 0;
for (const o of old.notes) for (const word of [o.note, ...o.aliases]) {
  const hit = one(word);
  assert.equal(hit ? hit.id : null, old.expected[word], `${word} moved`);
  if (gone.has(norm(word))) assert.equal(old.expected[word], null, `${word} was expected to stay unmatched`);
  else assert.ok(old.expected[word], `${word} lost its place on the wheel`);
  checked++;
}
assert.equal(Object.keys(old.expected).length, checked);
console.log('Flavour match test passed.');
