// The boiler model fitted to heat-ups (web/pid-model.js): the stretch chosen, the fit recovering known parameters, what is rejected and why,
// the summary statuses, and the SIMC numbers against hand-worked values.
import assert from 'node:assert/strict';
import { LIMITS, windowOf, fitWindow, modelAt, summarize, simcPid } from '../web/pid-model.js';

let seed = 7;
const noise = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 2;   // -1 .. 1, repeatable
/** One heat-up the way the app keeps it: 1 Hz rows [t, ct, tt, hp, pw, fl, pr]; the heater backs off (hp 40) near the target. */
function curve({ L = 3, k = 1.2, tau = 8, T0 = 25, target = 93, sd = 0.05, hpStart = 100, flow = 0, seconds = 120 } = {}) {
  const rows = [];
  let hp = hpStart;
  for (let t = 0; t <= seconds; t++) {
    const x = t - L, s = x <= 0 ? 0 : x - tau * (1 - Math.exp(-x / tau));
    const T = Math.min(T0 + k * s, target + 1);
    if (T >= target - 6) hp = 40;
    rows.push([t, Number((T + sd * noise()).toFixed(2)), target, hp, 0, flow, 0]);
  }
  return rows;
}
const rec = (over, i = 0) => ({ samples: curve(over), started_at_utc: `2026-11-0${1 + i}T07:00:00Z` });

// ---- the stretch
let w = windowOf(curve());
assert.ok(w.points && w.points.length > 40 && w.target === 93, 'a normal heat-up gives a stretch');
assert.equal(w.points[0].t, 0);
assert.ok(w.points[w.points.length - 1].y < 93 - LIMITS.nearTargetC + 3, 'it ends near target minus 8 °C, before the controller backs off');
assert.equal(windowOf(curve({ T0: 85 })).reason, 'a warm start');
assert.equal(windowOf(curve({ flow: 1 })).reason, 'the pump was on');
assert.equal(windowOf(curve({ hpStart: 50 })).reason, 'the heater never reached full power');
assert.equal(windowOf(curve({ seconds: 3 })).reason, 'too few samples');
// full power only after 8 s: not a clean step
const late = curve(); for (let i = 0; i < 8; i++) late[i][3] = 50;
assert.equal(windowOf(late).reason, 'the heater was not at full power from the start');
// the heater at full power but the temperature does not rise (a stuck sensor)
const stuck = curve({ k: 0.001, L: 1, tau: 1 });
assert.equal(windowOf(stuck).reason, 'too small a rise');
// garbage in, a reason out: nothing throws
for (const bad of [undefined, null, 'x', [], [[1, 2]], [[1, null, 93, 100], [2, 'a', 93, 100], [3, 30, 93, 100], [4, 31, 93, 100], [5, 32, 93, 100], [6, 33, 93, 100]]]) {
  assert.ok(typeof windowOf(bad).reason === 'string' || Array.isArray(windowOf(bad).points), `windowOf(${JSON.stringify(bad)})`);
}
assert.equal(windowOf(undefined).reason, 'too few samples');

// ---- the fit recovers what made the curve
const f = fitWindow(windowOf(curve({ L: 3, k: 1.2, tau: 8 })).points);
assert.ok(!f.reason, f.reason);
assert.ok(Math.abs(f.L - 3) < 1, `L ${f.L}`);
assert.ok(Math.abs(f.k - 1.2) / 1.2 < 0.1, `k ${f.k}`);
assert.ok(Math.abs(f.tau - 8) / 8 < 0.1, `tau ${f.tau}`);
assert.ok(f.rms < 0.2, `rms ${f.rms}`);
assert.ok(Math.abs(modelAt(f, 20) - (25 + 1.2 * (17 - 8 * (1 - Math.exp(-17 / 8))))) < 0.5, 'the model draws the curve');
// another boiler
const g = fitWindow(windowOf(curve({ L: 6, k: 0.8, tau: 15, T0: 20 })).points);
assert.ok(Math.abs(g.L - 6) < 1.2 && Math.abs(g.k - 0.8) / 0.8 < 0.12 && Math.abs(g.tau - 15) / 15 < 0.15, JSON.stringify(g));
// rejected: too noisy to follow, and a delay beyond the range
assert.match(fitWindow(windowOf(curve({ sd: 4 })).points).reason, /does not follow the curve/);
assert.match(fitWindow(windowOf(curve({ L: 13 })).points).reason, /edge of its range/);

// a record that starts after the heater was already on shows a delay shorter than the boiler's: refused, not turned into a PID
for (const L of [0.3, 0.9]) assert.match(fitWindow(windowOf(curve({ L })).points).reason, /edge of its range/, `L ${L} is under the floor`);
// the start check counts from the record's own start, not from the first row that has numbers
const nulled = curve(); for (let i = 0; i < 6; i++) nulled[i][3] = null;
assert.equal(windowOf(nulled).reason, 'the heater was not at full power from the start');
// a record the watcher saw only from partway (from_start false) is skipped with its reason; one without the field (older files) is used
const seen = summarize([{ ...rec({}, 0), from_start: false }, rec({}, 1), rec({}, 2), rec({}, 3)]);
assert.deepEqual([seen.used, seen.skipped], [3, [{ reason: 'the heat-up was seen only from partway', n: 1 }]]);
assert.equal(summarize([{ ...rec({}, 0), from_start: true }, rec({}, 1), rec({}, 2)]).used, 3);

// ---- the summary
let s = summarize([0, 1, 2, 3].map(i => rec({ L: 3 + i * 0.1, k: 1.2 + i * 0.03 }, i)));
assert.equal(s.status, 'ok');
assert.equal(s.used, 4);
assert.ok(Math.abs(s.L - 3.15) < 1 && Math.abs(s.k - 1.245) < 0.15 && Math.abs(s.tau - 8) < 1.5);
assert.ok(s.relK < 0.1 && s.rms < 0.3 && s.latest.points.length > 40);
assert.equal(summarize([rec({}, 0), rec({}, 1)]).status, 'few');
// four boilers that disagree about k: noisy
s = summarize([0.6, 1.2, 1.8, 2.4].map((k, i) => rec({ k }, i)));
assert.equal(s.status, 'noisy');
assert.ok(s.relK >= LIMITS.maxSpread);
// every heat-up a warm start: none, with the reason counted
s = summarize([rec({ T0: 85 }, 0), rec({ T0: 84 }, 1), rec({ flow: 1 }, 2)]);   // (the synthetic heater only starts at full power under target - 6)
assert.equal(s.status, 'none');
assert.deepEqual(s.skipped, [{ reason: 'a warm start', n: 2 }, { reason: 'the pump was on', n: 1 }]);
assert.equal(summarize([]).status, 'none');
assert.equal(summarize([{}, { samples: 'x' }, null]).status, 'none');   // damaged records are reasons, not errors
// good and skipped ones together
s = summarize([rec({}, 0), rec({ T0: 85 }, 1), rec({}, 2), rec({}, 3)]);
assert.equal(s.status, 'ok');
assert.deepEqual([s.used, s.skipped], [3, [{ reason: 'a warm start', n: 1 }]]);

// ---- SIMC, worked by hand
let p = simcPid({ L: 2, k: 2, tau: 5 });           // tauC 3, Kp 1000/(2*5) = 100, Ti 20, Ki 5, Kd 100*5 = 500
assert.deepEqual([p.kp, p.ki, p.kd, p.clamped], [100, 5, 500, []]);
p = simcPid({ L: 3, k: 1.2, tau: 8 });             // tauC 4.5, Kp 111.1, Ti 30, Ki 3.704, Kd 888.9 -> 800
assert.ok(Math.abs(p.kp - 111.11) < 0.01 && Math.abs(p.ki - 3.7037) < 0.001 && p.kd === 800);
assert.deepEqual(p.clamped, ['kd']);
assert.ok(Math.abs(p.raw.kd - 888.89) < 0.01);
assert.equal(simcPid({ L: 10, k: 0.1, tau: 5 }).kp, 300);          // 400 -> 300
assert.deepEqual(simcPid({ L: 10, k: 0.1, tau: 5 }).clamped, ['kp', 'kd']);   // Kd = 300 * 5 = 1500 -> 800: it follows the Kp that is suggested
assert.equal(simcPid({ L: 3, k: 10, tau: 20 }).kp, 20);            // 13.3 -> 20
assert.equal(simcPid({ L: 2, k: 2, tau: 0.1 }).kd, 50);            // 10 -> 50
console.log('PID model test passed.');
