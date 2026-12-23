// Saved profiles grouped by coffee (web/profile-groups.js): the label is cut at " · " or " - " (the coffee, then the style); the same coffee is one
// group, the same style within it is one item whose older versions fold underneath; a label without a separator is a plain item. Pure.
import assert from 'node:assert/strict';
import { splitLabel, groupProfiles } from '../web/profile-groups.js';

assert.deepEqual(splitLabel('Costa Rica Finca San Calletano · Modern Sweet'), { coffee: 'Costa Rica Finca San Calletano', style: 'Modern Sweet' });
assert.deepEqual(splitLabel('Ethiopia Halo Beriti - Scale V2'), { coffee: 'Ethiopia Halo Beriti', style: 'Scale V2' });
assert.deepEqual(splitLabel('  Kenya   Kii AA  -  Scale V1 '), { coffee: 'Kenya Kii AA', style: 'Scale V1' });
assert.deepEqual(splitLabel('A · B - C'), { coffee: 'A', style: 'B - C' }, 'cut at the first separator only');
for (const plain of ['PID Calibration v2.1', 'Imp Manos Juntas 18.5g 43g g10 94.5C Scale', 'Ice-cold brew', ' · x', 'x · ', '', null, undefined]) assert.equal(splitLabel(plain).coffee, null, String(plain));
assert.equal(splitLabel('Ice-cold brew').style, 'Ice-cold brew', 'a hyphen without spaces is no separator');

const R = (file, label, modified_utc) => ({ file, label, modified_utc });
const rows = [
  R('pid.json', 'PID Calibration v2.1', '2026-11-06T21:34:00Z'),
  R('k1.json', 'Kenya Kainamui AA · Bloom & Decline', '2026-11-01T18:57:00Z'),
  R('cr-new.json', 'Costa Rica Finca San Calletano · Modern Sweet', '2026-10-31T10:55:00Z'),
  R('cr-old.json', 'costa rica finca san calletano · modern  sweet', '2026-10-31T08:38:00Z'),
  R('eth-bd.json', 'Ethiopia Halo Beriti · Bloom & Decline', '2026-10-17T08:44:00Z'),
  R('eth-v2.json', 'Ethiopia Halo Beriti - Scale V2', '2026-10-17T10:33:00Z'),
  R('eth-v2-old.json', 'Ethiopia Halo Beriti - Scale V2', '2026-10-07T19:57:00Z'),
  R('imp.json', 'Imp Manos Juntas 18.5g 43g g10 94.5C Scale', '2026-10-07T19:58:00Z'),
  R('nodate.json', 'Zeta · Plain', ''),
];
const g = groupProfiles(rows);
// the groups: the newest change first; a plain item is a group with no coffee
assert.deepEqual(g.map(x => x.coffee), [null, 'Kenya Kainamui AA', 'Costa Rica Finca San Calletano', 'Ethiopia Halo Beriti', null, 'Zeta']);
assert.deepEqual(g.map(x => x.items.length), [1, 1, 1, 2, 1, 1]);
const cr = g[2].items[0];
assert.equal(cr.label, 'Modern Sweet'); assert.equal(cr.versions.length, 2);
assert.deepEqual(cr.versions.map(v => v.file), ['cr-new.json', 'cr-old.json'], 'the newest version first');
const eth = g[3].items;
assert.deepEqual(eth.map(i => i.label), ['Scale V2', 'Bloom & Decline'], 'items: the newest first');
assert.equal(eth[0].versions.length, 2);
assert.equal(g[0].items[0].label, 'PID Calibration v2.1');                 // a plain item keeps its whole label
assert.equal(g[0].items[0].versions[0].file, 'pid.json');
assert.equal(g[5].items[0].versions[0].file, 'nodate.json', 'no time: last');
// every row is somewhere, once
const files = g.flatMap(x => x.items.flatMap(i => i.versions.map(v => v.file))).sort();
assert.deepEqual(files, rows.map(r => r.file).sort());
// the same plain label twice is one item with two versions
const dup = groupProfiles([R('a.json', 'Same', '2026-01-02T00:00:00Z'), R('b.json', 'Same', '2026-01-01T00:00:00Z')]);
assert.equal(dup.length, 1); assert.equal(dup[0].items[0].versions.length, 2);
// a row without a label falls back to its file name; nothing breaks on an empty list
assert.equal(groupProfiles([R('x.json', '', '')])[0].items[0].label, 'x.json');
assert.deepEqual(groupProfiles([]), []); assert.deepEqual(groupProfiles(null), []);
console.log('profile groups ok');
