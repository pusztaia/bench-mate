// The flush recovery on Diagnose -> PID: the card (web/pid-flushes-card.js), the advice rules (web/pid-advice.js) and the AI summary (web/pid-context.js).
import assert from 'node:assert/strict';
import { flushesCardHtml, FLUSHES_SHOWN } from '../web/pid-flushes-card.js';
import { THRESHOLDS, adviseFrom } from '../web/pid-advice.js';
import { pidContext, MAX_FLUSHES } from '../web/pid-context.js';

const PID = '58.397,1.027,249.055,0.83';
const flush = (over = {}) => ({ started_at_utc: '2026-12-24T09:00:00Z', pid: PID, duration_s: 10, target_c: 93, pre_c: 93, min_c: 88, drop_c: 5, recover_s: 30,
  overshoot_c: 0.4, hp_avg: 70, hp_saturated_s: 12, ...over });
const many = (n, make) => Array.from({ length: n }, (_, i) => make(i));
const heat = () => ({ pid: PID, target_c: 93, start_c: 85, overshoot_c: 0.5, settle_s: 20, total_s: 300, hp_avg: 60, hp_max: 100, hp_saturated_s: 90,
  rest: { sd: 0.1, p2p: 0.4, mean_error: 0, hp_avg: 25, n: 118 } });
const base = over => ({ pid: PID, heatups: many(4, heat), shots: [], flushes: many(4, () => flush()), ...over });

// the card: empty text, rows newest first, "Last flush" for one, at most FLUSHES_SHOWN, nothing unescaped
let html = flushesCardHtml({ flushes: [] });
assert.ok(/No flush is kept yet/.test(html) && html.includes('id="pidFlushes"') && !html.includes(' open'));
html = flushesCardHtml({ flushes: [flush()], open: true });
assert.ok(html.includes('Last flush<') && html.includes(' open') && html.includes('5.0 °C') && html.includes('30 s') && html.includes('0.4 °C') && html.includes('12 s'));
html = flushesCardHtml({ flushes: many(30, i => flush({ started_at_utc: `2026-12-24T09:${String(i).padStart(2, '0')}:00Z` })), when: iso => `at ${iso}` });
assert.equal((html.match(/<tr><th scope="row">/g) || []).length, FLUSHES_SHOWN);
assert.ok(html.indexOf('09:29:00Z') < html.indexOf('09:10:00Z'), 'newest first');
assert.ok(!flushesCardHtml({ flushes: [flush({ started_at_utc: '<b>x</b>' })] }).includes('<b>x</b>'));
assert.ok(flushesCardHtml({ flushes: [flush({ drop_c: null, recover_s: null })] }).includes('–'));

// the advice: nothing out of range -> no change, and the observation names the medians
let a = adviseFrom(base());
assert.equal(a.status, 'no_change');
assert.ok(a.observations.some(o => /After a flush the temperature dips 5 °C, is back in 30 s and overshoots 0\.4 °C \(median of 4 flushes\)/.test(o)), a.observations.join('|'));
// too few flushes: skipped, said so
a = adviseFrom(base({ flushes: many(2, () => flush({ recover_s: 200 })) }));
assert.equal(a.status, 'no_change');
assert.ok(a.observations.some(o => /Flush rules skipped: 2 flush/.test(o)));
// flushes under another PID do not count
a = adviseFrom(base({ flushes: many(4, () => flush({ pid: '60,1,250,0', recover_s: 200 })) }));
assert.equal(a.status, 'no_change');
// an overshoot after the recovery -> lower Ki
a = adviseFrom(base({ flushes: many(4, () => flush({ overshoot_c: 2.6 })) }));
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'ki', 'down']);
assert.ok(a.step_pct >= 10 && a.step_pct <= 15 && /2\.6/.test(a.reason) && a.check.length > 0);
// slow, the heater at full power for long -> saturated, no coefficient
a = adviseFrom(base({ flushes: many(4, () => flush({ recover_s: 120, hp_saturated_s: 90 })) }));
assert.deepEqual([a.status, a.coefficient], ['saturated', null]);
assert.ok(/at its limit/.test(a.reason));
// slow, the heater not at its limit -> more Kp
a = adviseFrom(base({ flushes: many(4, () => flush({ recover_s: 120, hp_saturated_s: 3 })) }));
assert.deepEqual([a.status, a.coefficient, a.direction], ['ok', 'kp', 'up']);
// a heat-up problem still wins over a flush problem
a = adviseFrom(base({ heatups: many(4, () => ({ ...heat(), overshoot_c: 2.4 })), flushes: many(4, () => flush({ overshoot_c: 3 })) }));
assert.deepEqual([a.coefficient, a.direction], ['kp', 'down']);
assert.equal(THRESHOLDS.minFlushes, 3);

// the AI summary: the newest MAX_FLUSHES under the current PID, relative times, no start times
const now = Date.parse('2026-12-24T10:00:00Z');
const ctx = pidContext({ pid: PID, since: '2026-12-01T00:00:00Z', now, heatups: [], flushes: [...many(15, i => flush({ started_at_utc: `2026-12-24T09:${String(i).padStart(2, '0')}:00Z` })), flush({ pid: '1,1,1,0' })], shots: [], observations: [] });
assert.equal(ctx.flushes.length, MAX_FLUSHES);
assert.deepEqual(Object.keys(ctx.flushes[0]).sort(), ['ago_s', 'back_in_s', 'dip_c', 'flush_s', 'hp_saturated_s', 'overshoot_c', 'settled_in_s']);
assert.ok(!JSON.stringify(ctx.flushes).includes('2026-12-24'));
assert.ok(ctx.flushes[0].ago_s > ctx.flushes[9].ago_s, 'oldest first');
assert.deepEqual(pidContext({ pid: PID, now, heatups: [], shots: [] }).flushes, []);

console.log('pid flushes ok');

// 1.6.15+: flushes that never stayed within 1 °C afterwards (settle_s present but null) are a sustained swing: lower Kp; old records (no settle_s) do not count
a = adviseFrom(base({ flushes: many(4, () => flush({ settle_s: null, overshoot_c: 1.0 })) }));
assert.equal(a.coefficient, 'kp'); assert.equal(a.direction, 'down');
assert.ok(/does not settle/.test(a.reason) && a.observations.some(o => /4 of 4 flushes did not stay within 1 °C/.test(o)), a.reason);
a = adviseFrom(base({ flushes: [flush({ settle_s: null }), flush({ settle_s: 40 }), flush({ settle_s: 45 }), flush({ settle_s: 38 })] }));
assert.equal(a.status, 'no_change');   // one in four: not a pattern
a = adviseFrom(base({ flushes: many(4, () => flush({ settle_s: null, overshoot_c: 2.6 })) }));
assert.equal(a.coefficient, 'ki');     // a strong overshoot is still the Ki rule, which comes first
console.log('pid flushes unsettled ok');
