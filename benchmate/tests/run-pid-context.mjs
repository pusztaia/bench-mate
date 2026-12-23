// What the PID "Ask AI" sends (web/pid-context.js): figures only, relative times, no names, notes, coffee, dates or addresses.
import assert from 'node:assert/strict';
import { pidContext, contextKey, ALLOWED_TOP } from '../web/pid-context.js';

const PID = '58.397,1.027,249.055,0';
const NOW = Date.parse('2026-11-05T12:00:00Z');
const heat = (i, over = {}) => ({ pid: PID, started_at_utc: `2026-11-05T0${i % 9}:00:00Z`, finished_at_utc: `2026-11-05T0${i % 9}:10:00Z`, mode: 1, target_c: 93, start_c: 85,
  peak_c: 94, overshoot_c: 1.1, settle_s: 25, total_s: 300, from_start: true, hp_avg: 60, hp_max: 100, hp_saturated_s: 90,
  rest: { sd: 0.1, p2p: 0.4, mean_error: 0, hp_avg: 25, n: 118 }, ...over });
const shot = i => ({ file: `shot-0002${i}.json`, id: 200 + i, profile_name: 'My Secret Profile', timestamp_iso_utc: `2026-11-05T0${i % 9}:30:00Z`, pid: PID, pid_changed: false,
  heater: { started_at_utc: '2026-11-05T05:30:00Z', hp_avg: 40, hp_max: 80, hp_saturated_s: 0, hp_at_min_temp: 50, min_ct: 91.5, duration_s: 30 },
  notes: { beanType: 'Kirinyaga', notes: 'sweet', rating: 5 }, host: '192.0.2.10',
  figures: { target_c: 93, flow_avg: 4.2, water_ml: 40, water_by_phase: [{ name: 'Black Tea Extraction', ml: 12 }, { name: 'Gentle Ramp', ml: 28 }], since_prev_s: 600,
    main: { mean_error: -0.1, sd: 0.3, max_drop: 1.2, recover_s: 4 } } });

const input = {
  pid: PID, since: '2026-11-01T06:00:00Z', now: NOW,
  heatups: Array.from({ length: 25 }, (_, i) => heat(i)),
  shots: Array.from({ length: 14 }, (_, i) => shot(i)),
  observations: ['Overshoot 1.1 °C and settle 25 s (median of 4 heat-ups).'],
  advice: { status: 'ok', coefficient: 'kp', direction: 'down', step_pct: 10, reason: 'The boiler overshoots the target by 2.4 °C.', check: 'x' },
};
const ctx = pidContext({ ...input, heaterW: 1200 });
const text = JSON.stringify(ctx);

// never sent: names, notes, coffee, ratings, milk, dates, files, ids, addresses
for (const word of ['profile', 'Secret', 'notes', 'bean', 'Kirinyaga', 'coffee', 'rating', 'milk', 'host', '192.', 'shot-0002', 'Tea Extraction', 'Gentle', 'file', 'timestamp'])
  assert.ok(!text.toLowerCase().includes(word.toLowerCase()), `"${word}" must not be sent`);
assert.ok(!/\d{4}-\d{2}-\d{2}/.test(text), 'no date');
assert.ok(!/"id"/.test(text), 'no shot ids');
// the shape: allowed top-level keys only, caps, relative times
assert.deepEqual(Object.keys(ctx).filter(k => !ALLOWED_TOP.includes(k)), []);
assert.equal(ctx.current_pid, PID);
assert.equal(ctx.heater_w, 1200);                                              // the heater's watts: a machine figure, sent with the PID
assert.equal(pidContext({ ...input, heaterW: 'x' }).heater_w, null);
assert.equal(pidContext(input).heater_w, null);
assert.equal(ctx.pid_since_s, 4 * 86400 + 6 * 3600);
const group = ctx.pids.find(p => p.pid === PID);
assert.equal(group.heatups.length, 20);
assert.equal(group.shots.length, 10);
assert.ok(group.heatups.every(h => Number.isFinite(h.ago_s) && h.ago_s >= 0 && h.rest && Number.isFinite(h.rest.p2p)));
assert.ok(group.shots.every(s => Number.isFinite(s.ago_s) && s.main && s.heater && Array.isArray(s.water_ml_by_phase) && s.water_ml_by_phase.every(Number.isFinite)));
assert.deepEqual(ctx.rule_advice, { status: 'ok', coefficient: 'kp', direction: 'down', step_pct: 10, value: null, reason: 'The boiler overshoots the target by 2.4 °C.' });
assert.deepEqual(ctx.observations, input.observations);
// the newest ones are kept, oldest first
assert.ok(group.shots[0].ago_s >= group.shots[9].ago_s);

// the key: stable for equal data and for a later "now"; changes with the data
assert.equal(contextKey(ctx), contextKey(pidContext({ ...input, heaterW: 1200, now: NOW + 3600 * 1000 })));
assert.notEqual(contextKey(ctx), contextKey(pidContext({ ...input, heaterW: 1200, heatups: input.heatups.slice(0, 3) })));
assert.match(contextKey(ctx), /^[0-9a-f]{8,}$/);

// other PID values come as their own group (heat-ups only), shots only of the current one; a shot during which the PID changed is left out
const other = pidContext({ ...input, heatups: [...input.heatups.slice(0, 2), heat(1, { pid: '70,1,250,0' })],
  shots: [shot(1), { ...shot(2), pid_changed: true }, { ...shot(3), pid: '70,1,250,0' }] });
assert.equal(other.pids.length, 2);
assert.equal(other.pids.find(p => p.pid === PID).shots.length, 1);
assert.equal(other.pids.find(p => p.pid === '70,1,250,0').shots.length, 0);

// empty and bad input: no throw, no NaN
const empty = pidContext({});
assert.deepEqual(empty.pids, []);
assert.ok(!JSON.stringify(pidContext({ pid: PID, heatups: [heat(1, { overshoot_c: NaN, rest: null })], shots: [{ ...shot(1), figures: null }], now: NOW })).includes('NaN'));

console.log('pid-context ok');
