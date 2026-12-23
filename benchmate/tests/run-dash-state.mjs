// The Dashboard's state model (web/dash-state.js): one state from the polled status, the last shot, which recorded shot it was. Pure: nothing is sent or changed.
import assert from 'node:assert/strict';
import { dashState, trackShot, postShotModel, matchShotRow, STATE_LABEL } from '../web/dash-state.js';

const brew = (over = {}) => ({ m: 1, ct: 93.1, tt: 93, sys: { s: 'ready' }, ...over });

// ---- the state
assert.deepEqual(dashState(null, null), { id: 'offline', label: 'Offline', detail: 'No live status from the machine. The controls wait until it answers; nothing is queued.', tone: 'crit' });
assert.equal(dashState(undefined).id, 'offline');
assert.equal(dashState('nope').id, 'offline');

assert.deepEqual(dashState({ m: 0, ct: 41.234, tt: 0 }), { id: 'standby', label: 'Standby', detail: '41.2 °C', tone: 'neutral' }, 'no target in standby: no "of 0"');
assert.equal(dashState({ m: 2, ct: 138, tt: 140 }).id, 'steam'); assert.equal(dashState({ m: 2, ct: 138, tt: 140 }).detail, '138.0 °C of 140.0 °C');
assert.equal(dashState({ m: 3 }).id, 'water'); assert.equal(dashState({ m: 3 }).detail, '', 'no temperature, no figure (never a zero)');
assert.equal(dashState({ m: 4, ct: 30 }).label, 'Grinding');
assert.equal(dashState({ m: 9, ct: 30 }).label, 'Mode 9');

const running = brew({ process: { a: true, s: 'brew', e: 12340, l: 'Gentle Ramp' } });
assert.deepEqual(dashState(running, null), { id: 'brewing', label: 'Brewing', detail: 'Gentle Ramp · 12.3 s', tone: 'info' });
assert.equal(dashState(brew({ process: { a: true, s: 'infusion', e: 0 } })).detail, 'Infusion', 'no time yet: no "0.0 s"');
assert.equal(dashState(brew({ m: 2, process: { a: true, s: 'steam', e: 5000 } })).id, 'steam', 'a steam process is not a shot');

assert.equal(dashState(brew({ sys: { s: 'updating' } })).id, 'notready');
assert.equal(dashState(brew({ sys: { s: 'updating' } })).tone, 'warn');

const heat = { band_c: 2, hold_s: 10, stable: false, stable_s: null };
assert.deepEqual(dashState(brew({ ct: 80.4, tt: 93 }), heat), { id: 'heating', label: 'Heating', detail: '80.4 °C of 93.0 °C', tone: 'warn' });
assert.equal(dashState(brew({ ct: 92.4, tt: 93 }), { ...heat, stable_s: 4 }).id, 'settling');
assert.equal(dashState(brew({ ct: 92.4, tt: 93 }), { ...heat, stable_s: 4 }).detail, 'Stable for 4.0 of 10.0 s');
assert.deepEqual(dashState(brew({ ct: 93.1, tt: 93 }), { ...heat, stable: true }), { id: 'ready', label: 'Ready', detail: 'Temperature stable at 93.0 °C', tone: 'good' });
assert.equal(dashState(brew({ ct: 85, tt: 93 }), null).id, 'heating', 'without a heat-up verdict the band is 2 °C');
assert.equal(dashState(brew({ ct: 92, tt: 93 }), null).id, 'settling');
for (const id of ['offline', 'standby', 'heating', 'settling', 'ready', 'brewing', 'steam', 'water', 'grind', 'notready']) assert.ok(STATE_LABEL[id], id);

// ---- following the shots
let t = trackShot(null, brew(), 1000);
assert.deepEqual(t, { running: false, startedAt: null, last: null, ended: null }, 'idle: nothing to say');
t = trackShot(t, running, 2000);
assert.equal(t.running, true); assert.equal(t.startedAt, 2000); assert.deepEqual(t.last, { elapsed_s: 12.34, weight_g: null, profile: '' });
t = trackShot(t, { ...running, cw: 18.2, p: 'Huila lever', process: { ...running.process, e: 31400 } }, 33000);
assert.equal(t.startedAt, 2000, 'the start stays'); assert.deepEqual(t.last, { elapsed_s: 31.4, weight_g: 18.2, profile: 'Huila lever' });
t = trackShot(t, { ...running, cw: undefined, bw: undefined, process: { ...running.process, e: 38600 } }, 40000);
assert.equal(t.last.weight_g, 18.2, 'a missing weight keeps the last one, never zero');
const offline = trackShot(t, null, 41000);
assert.equal(offline, t, 'no status: nothing changes (a dropped link is not a finished shot)');
t = trackShot(t, brew(), 42000);
assert.equal(t.running, false); assert.equal(t.ended.endedAt, 42000); assert.equal(t.ended.startedAt, 2000); assert.equal(t.ended.elapsed_s, 38.6);
const kept = trackShot(t, brew(), 42000 + 9 * 60 * 1000);
assert.ok(kept.ended, 'kept for ten minutes');
assert.equal(trackShot(t, brew(), 42000 + 10 * 60 * 1000 + 1).ended, null, 'then it goes');
assert.equal(trackShot(t, running, 50000).ended, null, 'a new shot clears the old card');

// ---- the card
const ended = { elapsed_s: 31.44, weight_g: 38.62, profile: 'Huila lever', startedAt: 0, endedAt: 1000 };
assert.deepEqual(postShotModel(ended, null), { profile: 'Huila lever', figures: [{ label: 'Time', value: '31.4', unit: 's' }, { label: 'Yield', value: '38.6', unit: 'g' }], shotId: null });
const withRow = postShotModel(ended, { id: 257, tech_score: 99.6, profile_name: 'x' });
assert.equal(withRow.shotId, 257); assert.deepEqual(withRow.figures.at(-1), { label: 'Technical score', value: '100', unit: '', calculated: true });
const noFigures = postShotModel({ elapsed_s: null, weight_g: null, profile: '' }, { id: 5, tech_score: null, profile_name: 'From the list' });
assert.deepEqual(noFigures.figures, [{ label: 'Time', value: '–', unit: '' }, { label: 'Yield', value: '–', unit: '' }], 'missing is a dash, an unscored shot has no score');
assert.equal(noFigures.profile, 'From the list');
assert.equal(postShotModel(null, null), null);

// ---- which recorded shot it was
const now = Date.parse('2026-11-12T08:00:00Z');
const rows = [
  { id: 255, duration_s: 31.0, timestamp_iso_utc: '2026-11-12T07:00:00Z' },
  { id: 257, duration_s: 31.9, timestamp_iso_utc: '2026-11-12T07:59:10Z' },
  { id: 256, duration_s: 31.2, timestamp_iso_utc: '2026-11-12T07:30:00Z' },
  { id: 250, duration_s: 20.0, timestamp_iso_utc: '2026-11-12T07:59:30Z' },
  { id: 100, duration_s: 31.4, timestamp_iso_utc: '2026-10-01T07:59:30Z' },
];
const watched = { elapsed_s: 31.4, endedAt: now };
assert.equal(matchShotRow(rows, watched).id, 257, 'the newest recent shot of about the same length');
assert.equal(matchShotRow(rows, { ...watched, elapsed_s: 20.5 }).id, 250);
assert.equal(matchShotRow(rows, { ...watched, elapsed_s: 90 }), null);
assert.equal(matchShotRow([], watched), null); assert.equal(matchShotRow(null, watched), null); assert.equal(matchShotRow(rows, { endedAt: now }), null);
assert.equal(matchShotRow(rows, { ...watched, endedAt: Date.parse('2026-11-30T00:00:00Z') }), null, 'nothing older than an hour counts');
console.log('dash-state: ok');
