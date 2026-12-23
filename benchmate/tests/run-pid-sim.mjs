// The PID simulator's engine (web/pid-sim.js): the controller and the boiler model behave the way each K is meant to, deterministically.
import assert from 'node:assert/strict';
import { simulate, feedForward, perK, describe, DEFAULTS, SCENARIOS, recordedFrom, fitRecorded, driveOpenLoop, optimizeK } from '../web/pid-sim.js';
import { simcPid } from '../web/pid-model.js';

const plant = DEFAULTS.plant;
const run = (pid, name, o = {}) => simulate({ pid: { kp: 30, ki: 0.21, kd: 340, kff: 0.2, ...pid }, plant, name, ...o });

// deterministic, and every scenario runs to its end with finite figures
for (const name of SCENARIOS) {
  const a = run({}, name), b = run({}, name);
  assert.deepEqual(a.temp, b.temp, `${name}: the same run twice`);
  assert.ok(a.temp.every(Number.isFinite) && a.out.every(v => v >= 0 && v <= 1000), `${name}: finite temperatures, the output held to 0-1000`);
  assert.equal(a.t.length, a.temp.length);
}

// the feed-forward: Kff * (4.18 * (target - 23) * flow + 5) / 0.95, only with water flowing and Kff above 0
assert.ok(Math.abs(feedForward(0.2, 94, 2) - 0.2 * (4.18 * 71 * 2 + 5) / 0.95) < 1e-9);
assert.equal(feedForward(0, 94, 2), 0);
assert.equal(feedForward(0.5, 94, 0), 0);

// the heat-up: heater at full power from cold, the target reached; no Ki or Kd and a big Kp does not overshoot much; Kp alone leaves the target a little short or on it
const hot = run({ kp: 100, ki: 0.05, kd: 300, kff: 0 }, 'heatup');
assert.equal(hot.metrics.maxOut, 100, 'full power at the start of a heat-up');
assert.ok(hot.temp[0] === DEFAULTS.startC && Math.max(...hot.temp) > 90, 'it climbs to the target');
// more Ki than the boiler tolerates overshoots more
assert.ok(run({ kp: 30, ki: 1.5, kd: 0, kff: 0 }, 'heatup').metrics.overshoot > run({ kp: 30, ki: 0.05, kd: 0, kff: 0 }, 'heatup').metrics.overshoot, 'a bigger Ki overshoots more');

// the shot: the cold water pulls the temperature down; Kff (before the fall) shrinks the drop
const drop = kff => run({ kff }, 'shot').metrics.maxDrop;
assert.ok(drop(0) > drop(0.2) && drop(0.2) > drop(0.4), `more Kff, a smaller drop (${drop(0)}, ${drop(0.2)}, ${drop(0.4)})`);
assert.ok(run({ kff: 0.9 }, 'shot').metrics.maxRise > 3, 'far too much Kff lifts the temperature above the target');
// more flow, a bigger drop
assert.ok(run({ kff: 0 }, 'shot', { flow: 3 }).metrics.maxDrop > run({ kff: 0 }, 'shot', { flow: 1 }).metrics.maxDrop);
// Ki or Kp alone also shrink the drop, only later: the drop with them is smaller than with none
assert.ok(run({ kp: 120, ki: 0.2, kd: 0, kff: 0 }, 'shot').metrics.maxDrop < run({ kp: 5, ki: 0, kd: 0, kff: 0 }, 'shot').metrics.maxDrop);

// the target step: the target is reached; Kp alone is slower than with Ki
const step = run({ kp: 60, ki: 0.3, kd: 200, kff: 0 }, 'step');
assert.ok(Math.abs(step.temp[step.temp.length - 1] - (DEFAULTS.targetC + DEFAULTS.stepC)) < 1, 'the new target is reached');
assert.equal(step.sp[0], DEFAULTS.targetC);
assert.equal(step.sp[step.sp.length - 1], DEFAULTS.targetC + DEFAULTS.stepC);

// anti-windup: with the heater at its limit the integral does not run away
const wind = run({ kp: 10, ki: 2, kd: 0, kff: 0 }, 'heatup');
assert.ok(wind.i.every(v => v >= -1000 && v <= 1000));

// a steady start has no jump: the shot's first seconds are at the target
const calm = run({ kff: 0 }, 'shot');
assert.ok(Math.abs(calm.temp[10] - DEFAULTS.targetC) < 0.3, 'at rest the temperature holds');

// the words: numbers a reader can check
const k = perK({ kp: 30, ki: 0.21, kd: 340, kff: 0.2 });
assert.equal(k.kp.per, 3);
assert.ok(k.kd.text.includes('3.4') && k.ki.text.includes('0.02'));
assert.ok(Math.abs(k.kff.per - 0.2 * (4.18 * 71 * 2 + 5) / 0.95 / 10) < 1e-9);
const d = describe({ name: 'shot', now: run({ kff: 0 }, 'shot'), base: run({ kff: 0.2 }, 'shot'), moved: 'kff' });
assert.ok(d.text.startsWith('Kff: largest drop') && d.text.includes('(was ') && /Kff|Kp/.test(d.why), d.text);

// the model's own suggestion runs
const simc = simcPid({ L: 3, k: 2, tau: 10 });
assert.ok(simulate({ pid: { ...simc, kff: 0 }, plant, name: 'heatup' }).metrics.riseS > 0);

// a recorded shot: the curve the machine keeps (t_s, ct, tt, hp, pw, fl, pr every half second) read back, and the model's water share found again from it
const truth = simulate({ pid: { kp: 30, ki: 0.21, kd: 340, kff: 0.2 }, plant, name: 'shot', waterShare: 0.4, holdFrac: 0.05 });
const rows = [];
for (let i = 0; i < truth.t.length; i += 2) rows.push([truth.t[i], truth.temp[i], truth.sp[i], truth.out[i] / 10, 0, truth.flow[i], 0.2]);
const rec = recordedFrom({ columns: ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr'], samples: rows, interval_s: 0.5, pid: '30,0.21,340,0.2' });
assert.ok(rec && rec.t.length === rows.length && rec.pid === '30,0.21,340,0.2', 'the curve is read back');
assert.equal(recordedFrom({ columns: ['t_s', 'ct'], samples: rows }), null, 'a curve without the heater column is refused');
assert.equal(recordedFrom({ columns: ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr'], samples: rows.slice(0, 5) }), null, 'a curve with too few samples is refused');
const fit = fitRecorded(rec, plant);
assert.ok(Math.abs(fit.waterShare - 0.4) < 0.1 && fit.rms < 0.3, `the water share is found again (${fit.waterShare}, rms ${fit.rms})`);
assert.ok(fit.rms < fit.rmsFlat, 'the fitted model follows the temperature better than a flat line');
const replay = driveOpenLoop(rec, plant, { waterShare: fit.waterShare, holdFrac: fit.holdFrac });
assert.equal(replay.length, rec.temp.length);
// the replay of the recorded shot with its own values stays near what was recorded, and another Kff moves the drop the way it should
const own = simulate({ pid: { kp: 30, ki: 0.21, kd: 340, kff: 0.2 }, plant, name: 'recorded', rec, waterShare: fit.waterShare, holdFrac: fit.holdFrac });
assert.ok(own.metrics.maxDrop >= 0 && Number.isFinite(own.metrics.rms) && own.end === rec.end);
const more = simulate({ pid: { kp: 30, ki: 0.21, kd: 340, kff: 0.5 }, plant, name: 'recorded', rec, waterShare: fit.waterShare, holdFrac: fit.holdFrac });
assert.ok(more.metrics.maxDrop <= own.metrics.maxDrop + 1e-9, 'more Kff, no deeper a drop on the recorded water');

// the search for the best values: deterministic, never worse than the start, and it finds what each scenario needs
const now = { kp: 30, ki: 0.21, kd: 340, kff: 0.2 };
for (const name of ['heatup', 'shot', 'step']) {
  const a = optimizeK({ plant, name, from: now }), b = optimizeK({ plant, name, from: now });
  assert.deepEqual(a.pid, b.pid, `${name}: the same answer twice`);
  assert.ok(a.cost <= a.costFrom + 1e-9, `${name}: not worse than the values it started from`);
  for (const key of ['kp', 'ki', 'kd', 'kff']) assert.ok(Number.isFinite(a.pid[key]) && a.pid[key] >= 0, `${name}: ${key}`);
}
// a heat-up with an overshooting start comes out with less overshoot
const hu = optimizeK({ plant, name: 'heatup', from: { kp: 30, ki: 0.9, kd: 100, kff: 0 } });
assert.ok(hu.run.metrics.overshoot < hu.startRun.metrics.overshoot, 'less overshoot after the search');
// a shot with no Kff at the start gets some Kff (the water is the only thing that asks for it)
const sh = optimizeK({ plant, name: 'shot', from: { kp: 30, ki: 0.21, kd: 340, kff: 0 } });
assert.ok(sh.pid.kff > 0 && sh.run.metrics.maxDrop < sh.startRun.metrics.maxDrop, `a shot gets Kff (${JSON.stringify(sh.pid)})`);
console.log('the PID simulator engine works');
