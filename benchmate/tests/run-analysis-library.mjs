// The Analysis page's shot list (web/analysis-library.js): the lines of a row, the profile that dims the other rows, the dose / yield text.
import assert from 'node:assert/strict';
import { rowLines, otherProfile, doseYield } from '../web/analysis-library.js';

const row = { id: 316, file: 'shot-000316.json', profile_name: 'Kirinyaga PB B68', timestamp_iso_utc: '2026-11-05T05:54:38Z', duration_s: 37.34, final_weight_g: 42.66, rating: 4, tech_score: 91.2, coffee: 'Kenya Kirinyaga PB' };
const notes = { beanType: 'Kenya Kirinyaga PB', doseIn: '19', doseOut: '', grindSetting: '9', balanceTaste: 'balanced', ratio: '2.25' };

const l = rowLines(row, notes);
assert.equal(l.title, '#316 · Kirinyaga PB B68');
assert.match(l.line2, /37\.3 s · 42\.7 g$/);                         // date, duration, final weight
assert.equal(l.score, 91);
assert.equal(l.stars, '★★★★');
assert.equal(l.line3, 'Kenya Kirinyaga PB · 19 g → 42.7 g · grind 9');   // coffee, dose -> yield, grind: no taste, no ratio
assert.ok(!/balanced|2\.25|1:/.test(l.line3));

// what is not known is left out; nothing says "undefined"
assert.equal(rowLines({ ...row, coffee: '', rating: 0, tech_score: null }, {}).line3, '42.7 g out');
assert.equal(rowLines({ ...row, coffee: '', final_weight_g: null }, { doseIn: '18' }).line3, '');
assert.equal(rowLines({ ...row, coffee: '', final_weight_g: null }, { doseIn: '18', doseOut: '40' }).line3, '18 g → 40 g');
assert.equal(rowLines({ ...row, coffee: '' }, { beanType: 'Huila', grindSetting: '' }).line3, 'Huila · 42.7 g out');
assert.equal(rowLines({ ...row, rating: 0, tech_score: null }, null).stars, '');
assert.equal(rowLines({ ...row, tech_score: null }, null).score, null);
{ const w = rowLines({ id: 1, file: 'x' }, undefined); assert.ok(!/undefined|null|NaN/.test([w.title, w.line2, w.line3, w.stars].join('|'))); }
assert.equal(rowLines({ id: 1, file: 'x' }, undefined).title, '#1 · Unknown profile');

assert.equal(doseYield({ final_weight_g: 36.5 }, { doseIn: '18' }), '18 g → 36.5 g');
assert.equal(doseYield({ final_weight_g: 36.5 }, { doseIn: '18', doseOut: '38.1' }), '18 g → 38.1 g');   // the entered yield wins over the measured one
assert.equal(doseYield({}, {}), '');

// the profile of the chosen shot dims the others (same profile name stays bright; nothing chosen dims nothing)
assert.equal(otherProfile(row, 'Kirinyaga PB B68'), false);
assert.equal(otherProfile(row, 'Adaptive v2'), true);
assert.equal(otherProfile(row, ''), false);
assert.equal(otherProfile(row, undefined), false);
assert.equal(otherProfile({ id: 2 }, 'Adaptive v2'), true);          // a shot with no profile name is another profile than a named one

console.log('analysis-library ok');
