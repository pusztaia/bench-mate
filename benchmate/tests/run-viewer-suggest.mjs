// The shot editor's starting values (web/viewer/notes.js): the yield from the measured weight, the coffee, ground coffee, grind and grinder RPM from the last earlier
// shot with the same profile.
import assert from 'node:assert/strict';
import { earlierSameProfile, suggestForm, noteForm, noteFacts } from '../web/viewer/notes.js';

const rows = [
  { file: 'a.json', id: 10, profile_id: 'p1', profile_name: 'Modern Sweet', timestamp_iso_utc: '2026-11-05T08:00:00Z' },
  { file: 'b.json', id: 11, profile_id: 'p2', profile_name: 'Other', timestamp_iso_utc: '2026-11-06T08:00:00Z' },
  { file: 'c.json', id: 12, profile_id: 'p1', profile_name: 'Modern Sweet', timestamp_iso_utc: '2026-11-07T08:00:00Z' },
  { file: 'd.json', id: 13, profile_id: 'p1', profile_name: 'Modern Sweet', timestamp_iso_utc: '2026-11-09T08:00:00Z' },   // the open shot
  { file: 'e.json', id: 14, profile_id: 'p1', profile_name: 'Modern Sweet', timestamp_iso_utc: '2026-11-10T08:00:00Z' },   // later: not an earlier shot
  { file: 'f.json', id: 15, profile_id: 'p1', timestamp_iso_utc: '2026-11-08T08:00:00Z', deleted: true },
  { file: 'g.json', id: 16, profile_id: 'p1', timestamp_iso_utc: '2026-11-08T09:00:00Z', local: true },
  { file: 'h.json', id: 17, profile_id: null, profile_name: 'Modern Sweet', timestamp_iso_utc: '2026-11-08T10:00:00Z' },   // no profile id: matched by name
];
const shot = { id: 13, profile_id: 'p1', profile_name: 'Modern Sweet', timestamp_iso_utc: '2026-11-09T08:00:00Z' };
assert.deepEqual(earlierSameProfile(rows, shot, 'd.json').map(r => r.file), ['h.json', 'c.json', 'a.json'], 'earlier, same profile, newest first; not itself, not later, not deleted, not a local file');
assert.deepEqual(earlierSameProfile(rows, { ...shot, profile_id: 'zz', profile_name: 'zz' }, 'd.json'), []);
assert.deepEqual(earlierSameProfile(null, shot, 'd.json'), []);
assert.deepEqual(earlierSameProfile(rows, { id: 1 }, 'd.json'), [], 'a shot with no time has no earlier shot');

const prev = noteForm({ bean_id: 'b1', beanType: 'Costa Rica Finca', doseIn: '18', grindSetting: '8', grindRpm: '1400', rating: 5, balanceTaste: 'sweet', notes: 'jam' });
// an empty note: the measured weight and the previous setup, never the rating, the balance or the tasting notes
const lib = new Set(['b1', 'b2']);
let r = suggestForm(noteForm({}), 36.34, prev, lib);
assert.equal(r.form.doseOut, '36.3');
assert.deepEqual([r.form.bean_id, r.form.beanType, r.form.doseIn, r.form.grindSetting, r.form.grindRpm], ['b1', 'Costa Rica Finca', '18', '8', '1400']);
assert.deepEqual([r.form.rating, r.form.balanceTaste, r.form.notes], [0, '', '']);
assert.deepEqual(r.fields, ['yield', 'coffee', 'ground coffee', 'grind', 'grinder RPM']);
// a coffee that is no longer in the library is not suggested (the editor could not show it)
r = suggestForm(noteForm({}), 36.3, prev, new Set(['other']));
assert.deepEqual(r.fields, ['yield', 'ground coffee', 'grind', 'grinder RPM']);
assert.equal(r.form.bean_id, '');
// what the shot already holds stays
r = suggestForm(noteForm({ doseOut: '40', doseIn: '19', beanType: 'Mine', bean_id: 'mine', grindSetting: '7', grindRpm: '1200' }), 36.3, prev);
assert.deepEqual([r.form.doseOut, r.form.doseIn, r.form.bean_id, r.form.grindSetting, r.form.grindRpm], ['40', '19', 'mine', '7', '1200']);
assert.deepEqual(r.fields, []);
// partly filled: only the gaps
r = suggestForm(noteForm({ doseIn: '19' }), NaN, prev);
assert.deepEqual([r.form.doseIn, r.form.doseOut, r.form.grindSetting], ['19', '', '8']);
assert.deepEqual(r.fields, ['coffee', 'grind', 'grinder RPM']);
// no previous shot, no measurement: nothing is invented
r = suggestForm(noteForm({}), undefined, null);
assert.deepEqual(r.fields, []);
assert.equal(r.form.doseOut, '');
assert.deepEqual(suggestForm(noteForm({}), 0, noteForm({ rating: 4, notes: 'x' })).fields, [], 'a previous note with no setup gives nothing');
// the basket and the puck screen of the note: in the form, on the card, never invented from the previous shot
const gearForm = noteForm({ rating: 4, basket: 'IMS B682', puckScreen: 'Decent 1.7' });
assert.equal(gearForm.basket, 'IMS B682'); assert.equal(gearForm.puckScreen, 'Decent 1.7');
assert.equal(noteForm({}).basket, ''); assert.equal(noteForm({}).puckScreen, '');
assert.deepEqual(noteFacts({ basket: 'IMS B682', puckScreen: 'Decent 1.7' }, NaN).filter(([k]) => ['Basket', 'Puck screen'].includes(k)), [['Basket', 'IMS B682'], ['Puck screen', 'Decent 1.7']]);
assert.equal(noteFacts({ rating: 3 }, NaN).some(([k]) => k === 'Basket' || k === 'Puck screen'), false, 'nothing saved: no line');
assert.deepEqual(suggestForm(noteForm({}), NaN, noteForm({ bean_id: 'b1', beanType: 'X', doseIn: '18', basket: 'Other', puckScreen: 'Other' }), new Set(['b1'])).form.basket, '', 'the gear is not taken from the previous shot');
console.log('Viewer editor suggestion test passed.');
