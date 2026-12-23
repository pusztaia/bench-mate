// The machine backup card (web/machine-backup-card.js): the list, the restore plan, what is ticked by default, the selection, the confirmation text, the results, escaping.
import assert from 'node:assert/strict';
import { bytes, countsLine, backupsHtml, planHtml, selectionFrom, selectionCount, confirmBody, resultsHtml, numberingHtml, numberingConfirmBody } from '../web/machine-backup-card.js';

assert.equal(bytes(500), '500 B');
assert.equal(bytes(2048), '2 kB');
assert.equal(bytes(3 * 1048576), '3.0 MB');
assert.equal(countsLine({ profiles: 1, settings: 80, machine_profiles: 2, shots: 1 }), '1 profile · 80 settings · 2 machine profiles · 1 shot');
assert.equal(countsLine({ profiles: 0, settings: 5, shots: 12 }), '0 profiles · 5 settings · 12 shots');

// the list
assert.match(backupsHtml({ backups: [] }), /No backup yet/);
const list = backupsHtml({ backups: [{ name: 'machine-backup-20261118-101500.zip', created_at_utc: '2026-11-18T10:15:00Z', size_bytes: 2 * 1048576, counts: { profiles: 3, settings: 90, shots: 40 }, warnings: ['No archive.'] },
  { name: 'machine-backup-20261117-101500.zip', broken: true, size_bytes: 10 }] }, new Date('2026-11-18T12:00:00Z'));
assert.match(list, /3 profiles · 90 settings · 40 shots · 2\.0 MB/);
assert.match(list, /href="\/api\/machine-backup\/download\/machine-backup-20261118-101500\.zip"/);
assert.match(list, /data-act="restore" data-name="machine-backup-20261118-101500\.zip"/);
assert.equal((list.match(/data-act="restore"/g) || []).length, 1, 'a broken backup has no Restore');
assert.match(list, /This file cannot be read/);
assert.match(list, /No archive\./);

// the plan: new things ticked, the same ones not, a different one only with its overwrite choice, a group only when it differs
const plan = {
  name: 'machine-backup-20261118-101500.zip', manifest: { created_at_utc: '2026-11-18T10:15:00Z' },
  profiles: [{ id: 'a', label: 'Kenya', status: 'new' }, { id: 'b', label: 'Same', status: 'same' }, { id: 'c', label: 'Other <b>', status: 'different' }],
  groups: [{ id: 'tuning', label: 'PID and pump', in_backup: 4, changes: [{ key: 'pid', now: '1,1,1,1', backup: '30,0.2,340,0.2' }] },
    { id: 'display', label: 'Display and lights', in_backup: 5, changes: [] }, { id: 'integrations', label: 'Integrations', in_backup: 0, changes: [] }],
  machine_profiles: [{ id: 'mp1', name: 'My E24', status: 'new' }],
  notes: { in_backup: 40, on_machine: 3, ids: [1, 2, 3] },
  shots: { archived: 40, machine_now: 1, machine_next_id: 2, backup_next_id: 41 },
};
const html = planHtml(plan);
assert.match(html, /<input type="checkbox" data-part="profile" data-id="a" checked>/);
assert.doesNotMatch(html, /data-part="profile" data-id="b" checked/);
assert.doesNotMatch(html, /data-part="profile" data-id="c" checked/);
assert.match(html, /data-part="overwrite" data-id="c"/);
assert.doesNotMatch(html, /data-part="overwrite" data-id="a"/);
assert.match(html, /data-part="group" data-id="tuning" checked/);
assert.doesNotMatch(html, /data-part="group" data-id="display" checked/);
assert.match(html, /data-part="group" data-id="integrations" disabled/);
assert.match(html, /<th>pid<\/th><td>1,1,1,1<\/td><td aria-hidden="true">→<\/td><td>30,0\.2,340,0\.2<\/td>/);
assert.match(html, /data-part="machine_profile" data-id="mp1" checked/);
assert.match(html, /data-part="notes" checked/);
assert.match(html, /Write the notes of 3 shots/);
assert.match(html, /shot numbering restarted/);
assert.match(html, /never saved or restored/);
assert.ok(!html.includes('Other <b>'), 'a profile name is escaped');
assert.doesNotMatch(planHtml({ ...plan, shots: { archived: 2, machine_next_id: 50, backup_next_id: 41 } }), /numbering restarted/, 'the numbering warning only when it went back');
assert.match(planHtml({ ...plan, notes: { in_backup: 2, on_machine: 0 } }), /data-part="notes" disabled/);

// the selection from the boxes
const sel = selectionFrom([
  { part: 'profile', id: 'a', checked: true }, { part: 'profile', id: 'c', checked: true }, { part: 'profile', id: 'b', checked: false },
  { part: 'overwrite', id: 'c', checked: true }, { part: 'overwrite', id: 'zz', checked: true },
  { part: 'group', id: 'tuning', checked: true }, { part: 'group', id: 'display', checked: false },
  { part: 'machine_profile', id: 'mp1', checked: true }, { part: 'notes', id: undefined, checked: true }]);
assert.deepEqual(sel, { profiles: ['a', 'c'], overwrite: ['c'], groups: ['tuning'], machine_profiles: ['mp1'], notes: true }, 'an overwrite of a profile that is not ticked is dropped');
assert.equal(selectionCount(sel), 5);
assert.equal(selectionCount(selectionFrom([])), 0);
assert.match(confirmBody(sel), /2 profiles \(1 replacing one on the machine\), 1 group of settings, 1 machine profile, the notes of the shots that are on the machine to the GaggiMate/);
assert.match(confirmBody({ profiles: ['a'], overwrite: [], groups: [], machine_profiles: [], notes: false }), /^This writes 1 profile to the GaggiMate\./);

// the results
const ok = resultsHtml({ ok: true, results: [{ part: 'profile', item: 'Kenya', ok: true, message: 'written' }] });
assert.match(ok, /Written to the GaggiMate/);
const bad = resultsHtml({ ok: false, results: [{ part: 'settings', item: 'PID <i>', ok: false, message: 'Invalid pid' }, { part: 'profile', item: 'K', ok: true, message: 'written' }] });
assert.match(bad, /1 of 2 did not go through/);
assert.ok(!bad.includes('<i>'), 'escaped');
console.log('machine backup card: ok');

// the shot numbering panel
assert.equal(numberingHtml(null), '');
const okN = numberingHtml({ restarted: false, offset: 0, machine_next_id: 347, epochs: [] });
assert.match(okN, /The machine's shot numbering continues: its next shot is #347 on the machine\./);
assert.doesNotMatch(okN, /start-numbering/);
const keptN = numberingHtml({ restarted: false, offset: 400, machine_next_id: 5, epochs: [{ started_at_utc: '2026-11-18T10:00:00Z' }] });
assert.match(keptN, /#5 on the machine, #405 here/);
assert.match(keptN, /The machine's #0 is #400 here, its #1 is #401\./);
const restartedN = { restarted: true, offset: 0, machine_next_id: 2, archive_max_id: 346, clashes: [1], clash_count: 3, proposed_offset: 400, first_new_id: 400, epochs: [] };
const rs = numberingHtml(restartedN);
assert.match(rs, /Shot numbering restarted/);
assert.match(rs, /Its shot #1 is not the #1 BenchMate has archived, and 2 more\./);
assert.match(rs, /data-act="start-numbering" data-offset="400"/);
assert.match(rs, /the first new shot is #400/);
assert.match(rs, /Nothing is written to the machine/);
assert.match(numberingHtml({ ...restartedN, clashes: [], clash_count: 0 }), /Its next shot would be #2, below the #346 BenchMate has archived\./, 'a machine with no shot yet');
assert.match(numberingConfirmBody(restartedN), /#400, #401, … \(the machine's number plus 400\)\. The archived shots stay as they are, and nothing is written to the machine\./);
// (1.5.89) the shots saved since the restart move along
const late = { ...restartedN, clashes: [], clash_count: 0, to_move: [0, 1, 8] };
assert.match(numberingHtml(late), /saved under their low numbers/);
assert.match(numberingHtml(late), /3 shots saved since the restart \(#0–#8\) move to #400–#408, with the ratings/);
assert.match(numberingHtml(late), /renumber-backup-400/);
assert.doesNotMatch(numberingHtml(late), /does not sync shots/);
assert.match(numberingConfirmBody(late), /3 shots saved since the restart \(#0–#8\) move to #400–#408.*The older archived shots stay as they are, and nothing is written to the machine\./);
assert.doesNotMatch(rs, /saved since the restart/);
console.log('machine backup numbering: ok');
