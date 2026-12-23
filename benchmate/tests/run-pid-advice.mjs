// The rule-based PID advice (web/pid-advice.js): every rule row of the spec, "not enough data", the saturated heater, grouping, ignored data.
import assert from 'node:assert/strict';
import { THRESHOLDS, adviseFrom, canonPid, isCoolDown } from '../web/pid-advice.js';

const PID = '58.397,1.027,249.055,0.83';
const PID_NO_FF = '58.397,1.027,249.055,0';
const heat = (over = {}) => ({ pid: PID, target_c: 93, start_c: 85, from_start: true, overshoot_c: 0.5, settle_s: 20, total_s: 300,
  hp_avg: 60, hp_max: 100, hp_saturated_s: 90, rest: { sd: 0.1, p2p: 0.4, mean_error: 0, hp_avg: 25, n: 118 }, ...over });
const shot = (main = {}, over = {}) => ({ pid: PID, pid_changed: false, heater: { hp_avg: 40, hp_max: 80, hp_saturated_s: 0 },
  figures: { target_c: 93, since_prev_s: 600, main: { mean_error: 0, sd: 0.2, max_drop: 1, recover_s: 5, ...main } }, ...over });
const many = (n, make) => Array.from({ length: n }, () => make());
const base = () => ({ pid: PID, heatups: many(4, heat), shots: many(4, () => shot()) });

// nothing out of range
let a = adviseFrom(base());
assert.equal(a.status, 'no_change');
assert.equal(a.coefficient, null);
assert.ok(a.reason.length > 0);

// overshoot -> lower Kp
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ overshoot_c: 2.4 })) });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kp', 'down']);
assert.ok(a.step_pct >= 10 && a.step_pct <= 15 && /2\.4/.test(a.reason) && a.check.length > 0);
// the medians decide: one wild heat-up does not
a = adviseFrom({ ...base(), heatups: [heat(), heat(), heat(), heat({ overshoot_c: 4 })] });
assert.equal(a.status, 'no_change');
// a heat-up from cold is full power by nature: saturation never blocks the overshoot rule
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ overshoot_c: 2.4, hp_saturated_s: 280, total_s: 300 })) });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kp', 'down']);

// cool-downs (steam back to brew: the start is above the target) have no overshoot by construction: they do not hide a real one
const coolDown = () => heat({ start_c: 136, target_c: 94, overshoot_c: 0, settle_s: 0 });
const coldStart = () => heat({ start_c: 20, target_c: 94, overshoot_c: 2.5, settle_s: 170 });
a = adviseFrom({ ...base(), heatups: [...many(4, coolDown), ...many(3, coldStart)] });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kp', 'down'], 'the three cold starts decide, not the four cool-downs');
assert.ok(a.observations.some(o => /4 cool-down/.test(o)), a.observations.join(' | '));
a = adviseFrom({ ...base(), heatups: many(5, coolDown) });
assert.equal(a.status, 'no_data', 'only cool-downs are not enough heat-ups');
assert.ok(isCoolDown(coolDown()) && !isCoolDown(coldStart()) && !isCoolDown(heat({ start_c: 93.5, target_c: 93 })) && !isCoolDown({ target_c: 93 }));

// small overshoot but a long settle -> raise Kd
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ overshoot_c: 0.6, settle_s: 90 })) });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kd', 'up']);

// ripple at rest with the heater not saturated -> lower Kp
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ rest: { sd: 0.5, p2p: 1.6, mean_error: 0, hp_avg: 40, n: 118 } })) });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kp', 'down']);
// the same ripple with the heater at its limit at rest is not the PID's doing
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ rest: { sd: 0.5, p2p: 1.6, mean_error: 0, hp_avg: 97, n: 118 } })) });
assert.equal(a.status, 'no_change');

// the temperature sits below the target at rest -> raise Ki; above -> lower it
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ rest: { sd: 0.1, p2p: 0.4, mean_error: -0.8, hp_avg: 30, n: 118 } })) });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'ki', 'up']);
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ rest: { sd: 0.1, p2p: 0.4, mean_error: 0.9, hp_avg: 30, n: 118 } })) });
assert.deepEqual([a.coefficient, a.direction], ['ki', 'down']);
// ... or in the shots' main phase
a = adviseFrom({ ...base(), shots: many(4, () => shot({ mean_error: -0.7 })) });
assert.deepEqual([a.coefficient, a.direction], ['ki', 'up']);

// a dip in the shots with the heater not saturated -> raise Kff
a = adviseFrom({ ...base(), shots: many(4, () => shot({ max_drop: 4.2 }, { heater: { hp_avg: 50, hp_max: 70, hp_saturated_s: 0 } })) });
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kff', 'up']);
a = adviseFrom({ ...base(), shots: many(4, () => shot({ recover_s: 40 }, { heater: { hp_avg: 50, hp_max: 70, hp_saturated_s: 2 } })) });
assert.deepEqual([a.coefficient, a.direction], ['kff', 'up']);
// the same dip with the heater at full power for 25 s -> no PID advice
a = adviseFrom({ ...base(), shots: many(4, () => shot({ max_drop: 4.2 }, { heater: { hp_avg: 90, hp_max: 100, hp_saturated_s: 25 } })) });
assert.deepEqual([a.status, a.coefficient], ['saturated', null]);
assert.ok(/limit/i.test(a.reason));
// a dip with no heater record (shots from before collection): advice with the caveat
a = adviseFrom({ ...base(), shots: many(4, () => shot({ max_drop: 4.2 }, { heater: null })) });
assert.deepEqual([a.coefficient, a.direction], ['kff', 'up']);
assert.ok(/heater power unknown/i.test(a.check));

// not enough data: two heat-ups say how many more are needed
a = adviseFrom({ pid: PID, heatups: many(2, heat), shots: [] });
assert.equal(a.status, 'no_data');
assert.ok(a.missing.some(m => /1 more heat-up/.test(m)));
a = adviseFrom({ pid: PID, heatups: [], shots: [] });
assert.equal(a.status, 'no_data');
assert.ok(a.missing.some(m => /3 more heat-up/.test(m)));
assert.equal(adviseFrom({}).status, 'no_data');                        // empty input, no throw
assert.equal(adviseFrom({ pid: PID, heatups: null, shots: undefined }).status, 'no_data');

// fewer than 3 warm shots: the shot rules are skipped, and it says so
a = adviseFrom({ ...base(), shots: many(2, () => shot({ max_drop: 6 })) });
assert.equal(a.status, 'no_change');
assert.ok(a.observations.some(o => /shot rules skipped/i.test(o)));

// grouping: cold-start shots (long gap since the previous shot) are kept apart from the warm ones
a = adviseFrom({ ...base(), shots: [...many(4, () => shot()), ...many(5, () => shot({ max_drop: 6 }, { figures: { target_c: 93, since_prev_s: 7200, main: { mean_error: 0, sd: 0.2, max_drop: 6, recover_s: 30 } } }))] });
assert.equal(a.status, 'no_change');
// ... and so are heat-ups from a cold machine: the warm ones decide when there are enough of them
a = adviseFrom({ ...base(), heatups: [...many(3, heat), ...many(5, () => heat({ start_c: 20, overshoot_c: 4 }))] });
assert.equal(a.status, 'no_change');
// only cold ones: they are used, with a note
a = adviseFrom({ ...base(), heatups: many(4, () => heat({ start_c: 20, overshoot_c: 4 })) });
assert.equal(a.coefficient, 'kp');
assert.ok(a.observations.some(o => /cold/i.test(o)));

// rows of another PID are ignored; so are shots during which the PID changed
a = adviseFrom({ ...base(), heatups: [...many(4, heat), ...many(10, () => heat({ pid: '70,1,250,0', overshoot_c: 5 }))] });
assert.equal(a.status, 'no_change');
a = adviseFrom({ ...base(), shots: [...many(4, () => shot()), ...many(10, () => shot({ max_drop: 6 }, { pid_changed: true }))] });
assert.equal(a.status, 'no_change');
assert.equal(canonPid('58.397, 1.027, 249.055, 0.0'), canonPid(PID_NO_FF));
assert.equal(canonPid('nonsense'), null);

// no heater data at all: the advice still works from temperatures and says so
const bare = h => { const { hp_avg, hp_max, hp_saturated_s, ...rest } = h; return { ...rest, rest: { ...h.rest, hp_avg: null } }; };
a = adviseFrom({ pid: PID, heatups: many(4, () => bare(heat({ overshoot_c: 2.4 }))), shots: many(4, () => shot({}, { heater: null })) });
assert.equal(a.coefficient, 'kp');
assert.ok(a.observations.some(o => /no heater data/i.test(o)));


// Kff is the flow feed-forward, in output units per watt: 1000 / the heater's watts. 0 switches it off, so a percentage step from 0 means nothing.
const dipShots = (pid = PID) => many(4, () => shot({ max_drop: 4.2 }, { pid, heater: { hp_avg: 50, hp_max: 70, hp_saturated_s: 0 } }));
const noFf = () => ({ pid: PID_NO_FF, heatups: many(4, () => heat({ pid: PID_NO_FF })), shots: dipShots(PID_NO_FF) });
a = adviseFrom({ ...noFf(), heaterW: 1200 });
assert.deepEqual([a.status, a.coefficient, a.direction, a.value], ['ok', 'kff', 'set', 0.83]);
assert.ok(/Kff is 0/.test(a.reason) && /1000 \/ 1200/.test(a.reason) && /feed-forward is off/.test(a.reason));
assert.equal(a.step_pct, null);
a = adviseFrom({ ...noFf(), heaterW: null });                                   // the watts are not known: say what is needed
assert.deepEqual([a.coefficient, a.direction, a.value], ['kff', 'set', null]);
assert.ok(/heater/i.test(a.reason) && /watts/i.test(a.reason));
a = adviseFrom({ ...noFf() });
assert.deepEqual([a.coefficient, a.direction, a.value], ['kff', 'set', null]);
assert.ok(a.observations.some(o => /Kff is 0/.test(o)));
// a Kff far from 1000 / watts is set to it only when the shots dip; shots that hold the temperature leave it alone and a line says so
const FAR = '58.397,1.027,249.055,0.4';
const far = shots => ({ ...base(), pid: FAR, heatups: many(4, () => heat({ pid: FAR })), shots, heaterW: 1200 });
a = adviseFrom(far(many(4, () => shot({ max_drop: 4.2 }, { pid: FAR }))));
assert.deepEqual([a.coefficient, a.direction, a.value], ['kff', 'set', 0.83]);
assert.ok(/0\.4/.test(a.reason) && /dips 4\.2/.test(a.reason) && /1000 \/ 1200/.test(a.reason));
a = adviseFrom(far(many(4, () => shot({}, { pid: FAR }))));                         // dip 1 °C, back in 5 s: it holds
assert.equal(a.status, 'no_change');
assert.equal(a.coefficient, null);
assert.ok(a.observations.some(o => /Kff is 0\.4, not 1000 \/ 1200 W = 0\.83, but the shots hold the temperature \(dip 1 °C, back in 5 s\): no change needed/.test(o)), a.observations.join('|'));
a = adviseFrom(far([]));                                                          // no shots to tell: a line, no change
assert.equal(a.status, 'no_change');
assert.ok(a.observations.some(o => /too few shots to tell whether that matters/.test(o)), a.observations.join('|'));
// one that matches is left (a dip then raises it a little)
a = adviseFrom({ ...base(), heaterW: 1200 });                                    // Kff 0.83 matches 1000 / 1200: nothing to say
assert.equal(a.status, 'no_change');
a = adviseFrom({ ...base(), shots: dipShots(), heaterW: 1200 });                  // it matches and the dip stays: a small raise (the firmware's constants are estimates)
assert.deepEqual([a.coefficient, a.direction, a.step_pct], ['kff', 'up', 10]);
a = adviseFrom({ ...base(), shots: dipShots(), heaterW: 1150 });                  // within 20 % of the physical value counts as a match
assert.deepEqual([a.coefficient, a.direction], ['kff', 'up']);
// a heater at its limit still says so first, with Kff 0 too
a = adviseFrom({ ...noFf(), shots: many(4, () => shot({ max_drop: 4.2 }, { pid: PID_NO_FF, heater: { hp_avg: 90, hp_max: 100, hp_saturated_s: 25 } })), heaterW: 1200 });
assert.equal(a.status, 'saturated');
// a dip at the pump start drags the shots' mean error down: that is the feed-forward's business, not the integral's
a = adviseFrom({ ...noFf(), shots: many(4, () => shot({ max_drop: 4.2, mean_error: -2.4 }, { pid: PID_NO_FF, heater: { hp_avg: 50, hp_max: 70, hp_saturated_s: 0 } })), heaterW: 1200 });
assert.deepEqual([a.coefficient, a.direction], ['kff', 'set']);
// ... while a mean error without a dip is still Ki's
a = adviseFrom({ ...base(), shots: many(4, () => shot({ mean_error: -0.9 })) });
assert.deepEqual([a.coefficient, a.direction], ['ki', 'up']);
// the other coefficients from 0: a percentage step does nothing, so it says to switch it on with a small value
a = adviseFrom({ pid: '58.397,0,249.055,0.83', heatups: many(4, () => heat({ pid: '58.397,0,249.055,0.83', rest: { sd: 0.1, p2p: 0.4, mean_error: -0.8, hp_avg: 30, n: 118 } })), shots: [] });
assert.deepEqual([a.coefficient, a.direction, a.value, a.step_pct], ['ki', 'set', null, null]);
assert.ok(/Ki is 0/.test(a.reason));
// the Kff of the PID string is read as the fourth value; a three-value string means 0
assert.equal(canonPid('58.397,1.027,249.055').split(',')[3], '0');
assert.equal(adviseFrom({ pid: '58.397,1.027,249.055', heatups: many(4, () => heat({ pid: '58.397,1.027,249.055' })), shots: dipShots('58.397,1.027,249.055'), heaterW: 1200 }).coefficient, 'kff');

// the thresholds are one object
assert.equal(THRESHOLDS.minHeatups, 3);
assert.ok(Object.isFrozen(THRESHOLDS) === false || typeof THRESHOLDS.overshootC === 'number');

console.log('pid-advice ok');
