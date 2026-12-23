// The per-shot holding figures the PID advice reads (web/pid-figures.js): water, target, how the temperature held after the pump started.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normalizeShot } from '../web/shot-parser.js';
import { shotFigures, sinceShots } from '../web/pid-figures.js';

const fixture = normalizeShot(JSON.parse(readFileSync(new URL('./fixtures/shot-000257.json', import.meta.url), 'utf8')));
const make = (samples, header = {}) => normalizeShot({ format: {}, shot: { id: 1, timestamp_iso_utc: '2026-11-05T08:00:00Z', ...header }, samples });
const sample = (t, temp, target = 93, flow = 4, phase = 'Main') => ({ time_s: t, temperature_c: temp, target_temperature_c: target, pump_flow_ml_s: flow, phase_name: phase });

// the fixture shot
const f = shotFigures(fixture);
assert.equal(f.target_c, 94.5);
assert.ok(Math.abs(f.water_ml - 86.9) <= 1, `water ${f.water_ml}`);
assert.ok(f.flow_avg > 1 && f.flow_avg < 10, `flow ${f.flow_avg}`);
assert.equal(f.since_prev_s, null);
assert.ok(f.water_by_phase.length >= 3 && f.water_by_phase.every(p => typeof p.name === 'string' && p.ml >= 0));
assert.ok(Math.abs(f.water_by_phase.reduce((s, p) => s + p.ml, 0) - f.water_ml) <= 0.2, 'the phases add up to the total');
assert.ok(f.main.max_drop >= 0 && f.main.max_drop <= 1 && f.main.sd >= 0 && Math.abs(f.main.mean_error) <= 0.2, JSON.stringify(f.main));
assert.equal(f.main.recover_s, 0);                                   // never more than 1 °C off: back at once

// a dip: 93 -> 89.5 at 10 s, stays down, 92.5 at 25 s
const dip = [];
for (let t = 0; t <= 40; t++) dip.push(sample(t, t < 10 ? 93 - 0.35 * t : t < 25 ? 89.5 : 92.5));
const d = shotFigures(make(dip));
assert.equal(d.main.max_drop, 3.5);
assert.equal(d.main.recover_s, 15);
assert.ok(d.main.mean_error < 0 && d.main.sd > 0);
assert.equal(d.target_c, 93);

// a shot that never recovers
const stuck = [];
for (let t = 0; t <= 30; t++) stuck.push(sample(t, t < 5 ? 93 : 89));
assert.equal(shotFigures(make(stuck)).main.recover_s, null);
assert.equal(shotFigures(make(stuck)).main.max_drop, 4);

// a temperature above the target is no drop; the main phase starts when the pump reaches 1 ml/s (a warm-up before it is left out)
const warm = [sample(0, 80, 93, 0), sample(1, 80, 93, 0.5), ...Array.from({ length: 20 }, (_, i) => sample(2 + i, 94, 93, 5))];
const w = shotFigures(make(warm));
assert.equal(w.main.max_drop, 0);
assert.equal(w.main.mean_error, 1);

// edge cases: one sample, NaN values, no flow at all: nulls, never NaN, never a throw
const one = shotFigures(make([sample(0, 93)]));
assert.deepEqual([one.water_ml, one.flow_avg, one.main.mean_error, one.main.sd, one.main.max_drop, one.main.recover_s], [null, null, null, null, null, null]);
assert.deepEqual(one.water_by_phase, []);
const nan = shotFigures(make([sample(0, NaN, NaN, NaN), sample(1, NaN, NaN, NaN), sample(2, NaN, NaN, NaN)]));
assert.ok(!JSON.stringify(nan).includes('NaN') && nan.target_c === null && nan.main.mean_error === null, JSON.stringify(nan));
const dry = shotFigures(make(Array.from({ length: 10 }, (_, t) => sample(t, 93, 93, 0))));
assert.equal(dry.water_ml, 0);
assert.equal(dry.main.mean_error, null);                             // the pump never ran: there is no main phase
assert.equal(shotFigures(null).target_c, null);

// the time since the previous shot ended
const rows = [
  { file: 'c.json', timestamp_iso_utc: '2026-11-05T10:00:00Z', duration_s: 30 },
  { file: 'a.json', timestamp_iso_utc: '2026-11-05T08:00:00Z', duration_s: 30 },
  { file: 'b.json', timestamp_iso_utc: '2026-11-05T08:10:00Z', duration_s: 60 },
  { file: 'bad.json', timestamp_iso_utc: 'nonsense', duration_s: 30 },
];
const gaps = sinceShots(rows);
assert.equal(gaps.get('a.json'), null);
assert.equal(gaps.get('b.json'), 570);                               // 08:00:30 -> 08:10:00
assert.equal(gaps.get('c.json'), 6540);                              // 08:11:00 -> 10:00:00
assert.equal(gaps.get('bad.json'), null);
assert.equal(sinceShots([]).size, 0);

console.log('pid-figures ok');
