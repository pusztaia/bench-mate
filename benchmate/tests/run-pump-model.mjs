// The pump flow model (web/pump-model.js) and its card (web/pump-model-card.js): the two forms of the machine's string, the most the pump gives at a
// pressure, the scale-against-model comparison of recent shots, the simulator's limit sentence.
import assert from 'node:assert/strict';
import { parseCoeffs, fullFlow, curve, compareShot, compareShots, limitNote, periods } from '../web/pump-model.js';
import { pumpCardHtml, historyHtml } from '../web/pump-model-card.js';

const near = (a, b, e = 1e-3) => assert.ok(Math.abs(a - b) <= e, `${a} is not ${b}`);

// the firmware's default "10.205,5.521": a line through the flow at 1 bar and at 9 bar
const two = parseCoeffs('10.205,5.521');
assert.equal(two.form, 'two');
near(two.oneBar, 10.205); near(two.nineBar, 5.521);
near(two.poly[2], -0.5855, 1e-4); near(two.poly[3], 10.79, 1e-3);          // the same numbers as the firmware's own default polynomial
assert.deepEqual(two.poly.slice(0, 2), [0, 0]);
// the four-value form is a cubic of the pressure
const four = parseCoeffs('0,0,-0.5854,10.79');
assert.equal(four.form, 'four'); near(four.oneBar, 10.2046, 1e-3); near(four.nineBar, 5.5214, 1e-3);
const cubic = parseCoeffs('0.01,-0.1,-0.5,10');
near(cubic.nineBar, 0.01 * 729 - 0.1 * 81 - 0.5 * 9 + 10, 1e-9);
for (const bad of ['', '10', '1,2,3', '1,2,3,4,5', 'a,b', '1,,2', null, undefined, 5]) assert.equal(parseCoeffs(bad), null, String(bad));
assert.equal(fullFlow([0, 0, -1, 2], 5), 0, 'never below 0');

// the curve for drawing: 0 to 12 bar, falling for a normal pump
const c = curve(two.poly);
assert.equal(c[0].bar, 0); assert.equal(c.at(-1).bar, 12); assert.ok(c[0].flow > c.at(-1).flow);

// a shot with the scale connected: ratio = what the scale saw / what the pump was said to give
const shot = (ratio, n = 20) => ({ samples: Array.from({ length: n }, (_, i) => ({ time_s: 10 + i, scale_weight_g: 4 + i, pressure_bar: 6, pump_flow_ml_s: 2, scale_flow_ml_s: 2 * ratio })) });
near(compareShot(shot(0.8)).ratio, 0.8); assert.equal(compareShot(shot(1, 5)), null, 'too few samples');
assert.equal(compareShot({ samples: [{ scale_weight_g: 1, pressure_bar: 6, pump_flow_ml_s: 2, scale_flow_ml_s: 2 }] }), null);
assert.equal(compareShot({ samples: Array.from({ length: 30 }, () => ({ scale_weight_g: NaN, pressure_bar: 6, pump_flow_ml_s: 2, scale_flow_ml_s: 2 })) }), null, 'no scale weight: nothing to compare');

assert.equal(compareShots([shot(1), shot(1)]).status, 'few');
assert.equal(compareShots([shot(1), shot(1.03), shot(0.97)]).status, 'ok');
const low = compareShots([shot(0.8), shot(0.78), shot(0.82)]);
assert.equal(low.status, 'low'); assert.match(low.text, /20 % less/); assert.match(low.text, /Calibration/);
const high = compareShots([shot(1.3), shot(1.25), shot(1.2)]);
assert.equal(high.status, 'high'); assert.match(high.text, /more water/);
assert.equal(compareShots(null).status, 'few');

// the simulator's sentence: only when the water asked for is more than the pump gives there
assert.equal(limitNote(two.poly, 1, 2), '');
assert.match(limitNote(two.poly, 9, 6), /at most 5\.5 ml\/s at 9 bar/);

// the card
const pump = { coeffs: '10.205,5.521', reported: true, machine_error: null };
assert.equal(pumpCardHtml({ phase: 'idle' }), '');
assert.match(pumpCardHtml({ phase: 'loading' }), /Reading the machine/);
assert.match(pumpCardHtml({ phase: 'done', error: 'boom' }), /could not be read: boom/);
assert.match(pumpCardHtml({ phase: 'done', pump: { ...pump, machine_error: 'the machine is off' } }), /the machine is off/);
assert.match(pumpCardHtml({ phase: 'done', pump: { reported: false, coeffs: null } }), /does not report/);
assert.match(pumpCardHtml({ phase: 'done', pump: { reported: true, coeffs: null } }), /cannot read/);
const html = pumpCardHtml({ phase: 'done', pump, shots: [shot(1), shot(1.02), shot(0.99)] });
assert.match(html, /10\.2 ml\/s/); assert.match(html, /5\.5 ml\/s/); assert.match(html, /<svg class="pid-pump-chart"/);
assert.match(html, /data-status="ok"/); assert.match(html, /Read only/);
assert.match(pumpCardHtml({ phase: 'done', pump, shots: [] }), /data-status="few"/);
assert.ok(!/<script|onerror/i.test(pumpCardHtml({ phase: 'done', pump: { reported: true, coeffs: '10.205,5.521', machine_error: '<script>x</script>' } })), 'the machine\'s words are escaped');
// the history: a period per value, the shots made under it, newest first
const hist = [{ coeffs: '10.205,5.521', seen_at_utc: '2026-11-01T06:00:00Z' }, { coeffs: '9.8,5.9', seen_at_utc: '2026-11-10T06:00:00Z' }, { coeffs: 'rubbish', seen_at_utc: '2026-11-12T06:00:00Z' }];
const at = (iso, s) => ({ timestamp_iso_utc: iso, shot: s });
const entries = [at('2026-10-30T07:00:00Z', shot(1)), at('2026-11-02T07:00:00Z', shot(1)), at('2026-11-03T07:00:00Z', shot(1.02)), at('2026-11-04T07:00:00Z', shot(0.99)),
  at('2026-11-11T07:00:00Z', shot(0.8)), at('2026-11-12T07:00:00Z', null), at('not a time', shot(1))];
const per = periods(hist, entries);
assert.equal(per.length, 2, 'an unreadable value is left out');
assert.equal(per[0].coeffs, '9.8,5.9'); assert.ok(per[0].current && !per[0].first);
assert.equal(per[1].coeffs, '10.205,5.521'); assert.ok(per[1].first && !per[1].current);
assert.equal(per[1].shots, 4, 'a shot from before the first value belongs to the first period');   // 30 Oct, 2, 3, 4 Nov
assert.equal(per[1].status, 'ok'); assert.equal(per[1].withScale, 4);
assert.equal(per[0].shots, 2); assert.equal(per[0].status, 'few', 'one shot with a scale is too few');
assert.equal(periods([], entries).length, 0); assert.equal(periods(hist, null).length, 2);
const lowEntries = Array.from({ length: 4 }, (_, i) => at(`2026-11-1${i}T08:00:00Z`, shot(0.8)));
assert.equal(periods([{ coeffs: '9.8,5.9', seen_at_utc: '2026-11-09T06:00:00Z' }], lowEntries)[0].status, 'low');

const html2 = historyHtml({ open: true, phase: 'done', rows: hist, entries, loaded: 7, total: 7 });
assert.match(html2, /<details class="pid-pump-hist" id="pidPumpHistory" open>/); assert.match(html2, /History of this value \(2\)/);
assert.match(html2, /first seen/); assert.match(html2, /now/); assert.match(html2, /9\.8/); assert.match(html2, /too few with a scale \(1 of 2\)/); assert.match(html2, /agrees/);
assert.match(html2, /newest 7 shots are counted/);
assert.match(historyHtml({ open: false, phase: 'loading', rows: hist, entries: [], loaded: 3, total: 50 }), /Reading the recent shots \(3 of 50\)/);
assert.match(historyHtml({ open: true, phase: 'done', rows: hist, entries: [], error: 'boom' }), /could not be read: boom/);
assert.match(historyHtml({ rows: [] }), /Nothing recorded yet/); assert.ok(!/ open>/.test(historyHtml({ rows: [] })));
assert.ok(!/<script/i.test(historyHtml({ open: true, phase: 'done', rows: [{ coeffs: '10.205,5.521', seen_at_utc: '<script>' }], entries: [], error: '<script>x</script>' })), 'escaped');
assert.match(pumpCardHtml({ phase: 'done', pump, shots: [], history: { rows: hist, phase: 'idle', entries: null } }), /id="pidPumpHistory"/);
console.log('pump flow model: ok');
