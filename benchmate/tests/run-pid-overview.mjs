// Diagnose -> PID, the top of the view (web/pid-overview.js): the curves laid over each other, one row per PID, which PID is compared. Run by tests/run_all.py.
import assert from 'node:assert/strict';
import { ROWS, pidName, alignCurve, pidEntries, comparedWith, heatSvg, heatKeyHtml, pidRowsHtml } from '../web/pid-overview.js';

const curve = (target = 93, from = 60) => ({ target_c: target, columns: ['t_s', 'ct', 'hp'], samples: Array.from({ length: 80 }, (_, i) => [i, Math.min(target + 2, from + i), 100]) });
const up = (pid, day, over = {}) => ({ pid, started_at_utc: `2026-12-${String(day).padStart(2, '0')}T08:00:00Z`, start_c: 25, target_c: 93, overshoot_c: 2, settle_s: 100, ...over });
const A = '58.4,1,249,0.21', B = '22.7,0.2,145,0.22', C = '30,0.3,150,0.2';

// a curve starts at 0 s, 12 °C under its own target
const a = alignCurve(curve());
assert.equal(a[0][0], 0); assert.equal(a[0][1], -12);
assert.equal(alignCurve(curve(93, 90)), null, 'a start from above that line cannot be laid over the others');
assert.equal(alignCurve(null), null); assert.equal(alignCurve({ target_c: 93, columns: ['x'], samples: [] }), null);

// one entry per PID: the machine's own first; medians; the newest heat-up that has a curve
const ups = [up(A, 1, { overshoot_c: 1 }), up(A, 2, { overshoot_c: 9 }), up(A, 3, { overshoot_c: 2 }), up(C, 4), up(B, 5, { overshoot_c: null })];
const curves = new Map([[ups[0].started_at_utc, curve()], [ups[1].started_at_utc, curve()], [ups[4].started_at_utc, curve()]]);
const entries = pidEntries(ups, curves, B);
assert.deepEqual(entries.map(e => e.now), [true, false, false]);
const old = entries.find(e => e.n === 3);
assert.equal(old.overshoot, 2, 'the median, not the mean'); assert.equal(old.last.heatup, ups[1]);
assert.equal(comparedWith(entries, ''), old, 'the PID with the most heat-ups that has a curve');
assert.equal(comparedWith(entries, entries.find(e => e.n === 1 && !e.now).pid), old, 'a PID without a curve cannot be compared');
assert.equal(comparedWith([], ''), null);

const svg = heatSvg(entries[0], old, 600);
assert.equal((svg.match(/<path/g) || []).length, 2); assert.match(svg, /overshoot|unknown °C over the target/);
assert.equal(heatSvg(null, null), '');
assert.match(heatKeyHtml(null, null), /no curve/);

const rows = pidRowsHtml(entries, old);
assert.match(rows, /On the machine now/); assert.equal((rows.match(/<button/g) || []).length, 1, 'only a PID with a curve is a button'); assert.match(rows, /aria-pressed="true"/); assert.match(rows, /no curve kept/);
assert.doesNotMatch(pidRowsHtml(pidEntries([up('<img>,1,2,3', 1)], new Map(), B), null), /<img/);
const many = Array.from({ length: ROWS + 3 }, (_, i) => up(`${10 + i},1,1,0`, i + 1));
assert.equal((pidRowsHtml(pidEntries(many, new Map(), ''), null).match(/class="pid-row"/g) || []).length, ROWS);
assert.equal(pidName('58.4,1.027,249.33,0.21'), '58.4 / 1.03 / 249 / 0.21');
console.log('PID overview: ok');
