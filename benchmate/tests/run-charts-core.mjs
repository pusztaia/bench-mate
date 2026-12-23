// The chart kit's pure core (web/charts/core.js). The rule it guards: a chart draws the numbers it is given: no smoothing, no invented points, a gap is never a zero,
// and the only thinning (very long series, drawing only) keeps the first and the last point and a subset of the input.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { finite, esc, r1, niceTicks, linearScale, linePath, samplePath, nearestSample, phaseSpans, summarize } from '../web/charts/core.js';
import { niceTicks as niceTicksFromAnalysis } from '../web/analysis-chart.js';
import { normalizeShot } from '../web/shot-parser.js';
import { drawChart, tempChart, fullDomain } from '../web/viewer/chart.js';

// ---- helpers
assert.ok(finite(0) && finite(-1.5) && !finite(NaN) && !finite(null) && !finite('1') && !finite(Infinity));
assert.equal(esc('<a href="x">&\'</a>'), '&lt;a href=&quot;x&quot;&gt;&amp;&#39;&lt;/a&gt;');
assert.equal(esc(null), '');
assert.equal(r1(2.34), 2.3);
assert.equal(r1(2.36), 2.4);
assert.equal(niceTicksFromAnalysis, niceTicks, 'the Analysis module still offers the same function');

// ---- ticks
assert.deepEqual(niceTicks(0, 10, 5), [0, 2.5, 5, 7.5, 10]);
assert.deepEqual(niceTicks(0, 40, 5), [0, 10, 20, 30, 40]);
assert.deepEqual(niceTicks(93, 95, 3), [93, 94, 95]);
assert.deepEqual(niceTicks(NaN, 3), []);
assert.deepEqual(niceTicks(5, 5), [5, 5.25, 5.5, 5.75, 6], 'a flat range is widened to one unit and still gives ticks');
assert.ok(niceTicks(-3, 3).includes(0) && !niceTicks(-3, 3).some(v => Object.is(v, -0)), 'no negative zero');

// ---- scale
const s = linearScale(0, 10, 100, 200);
assert.equal(s(0), 100); assert.equal(s(10), 200); assert.equal(s(5), 150);
assert.equal(linearScale(3, 3, 0, 10)(3), 0, 'a flat domain does not divide by zero');
assert.equal(linearScale(0, 10, 200, 100)(10), 100, 'a reversed range (y axes)');

// ---- the polyline: every point is the sample's own, straight segments, gaps stay gaps
const X = t => 40 + t * 20, Y = v => 300 - v * 10;
const pts = [[0, 0], [0.5, 1.25], [1, null], [1.5, NaN], [2, 3.333], [2.5, undefined], [3, 9.9]];
const one = linePath(pts, X, Y);
assert.equal(one.total, 4, 'only finite values count');
assert.deepEqual(one.kept, [[0, 0], [0.5, 1.25], [2, 3.333], [3, 9.9]], 'no gap is filled, no zero is invented');
assert.equal(one.d, 'M40,300 L50,287.5 L80,266.7 L100,201', 'exact path: the point through the scales, rounded to 0.1 px');
assert.equal(one.decimated, false);
assert.ok(/^M[\d.]+,[\d.]+( L[\d.]+,[\d.]+)*$/.test(one.d), 'straight segments only (no curves, no smoothing)');
assert.equal(linePath([[0, 1]], X, Y).d, '', 'one point is no line');
assert.equal(linePath([[0, null], [1, NaN]], X, Y).total, 0);
assert.equal(samplePath([{ time_s: 0, v: 0 }, { time_s: 1, v: 2 }], s => s.v, X, Y), 'M40,300 L60,280');

// thinning of a long series: first and last kept, a subset in order, at most ceil(n/k)+1 points, only above maxPoints
const long = Array.from({ length: 2000 }, (_, i) => [i / 10, Math.sin(i / 37) * 5 + 5]);
const thin = linePath(long, X, Y, { maxPoints: 900 });
assert.equal(thin.decimated, true); assert.equal(thin.total, 2000);
assert.deepEqual(thin.kept[0], long[0]); assert.deepEqual(thin.kept.at(-1), long.at(-1));
assert.ok(thin.kept.length <= Math.ceil(2000 / Math.ceil(2000 / 900)) + 1 && thin.kept.length > 600, 'about every third point');
assert.ok(thin.kept.every(p => long.includes(p)) && thin.kept.every((p, i) => !i || p[0] > thin.kept[i - 1][0]), 'a subset of the input, in time order');
const exact = linePath(long.slice(0, 900), X, Y, { maxPoints: 900 });
assert.equal(exact.decimated, false); assert.equal(exact.kept.length, 900, 'up to the limit every point is drawn');

// ---- differential: the kit gives byte for byte what the two charts used to draw (reference copies of the old code)
const oldPath = limit => (samples, get, x, y) => {
  const p = samples.map(s => [s.time_s, get(s)]).filter(q => Number.isFinite(q[1]) && typeof q[1] === 'number');
  if (p.length < 2) return '';
  const k = Math.ceil(p.length / limit), kept = p.filter((_, i) => i % k === 0 || i === p.length - 1);
  return kept.map((q, i) => `${i ? 'L' : 'M'}${Math.round(x(q[0]) * 10) / 10},${Math.round(y(q[1]) * 10) / 10}`).join(' ');
};
let seed = 12345;
const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
for (const [limit, oldFn] of [[900, oldPath(900)], [700, oldPath(700)]]) {
  for (const n of [0, 1, 2, 7, 150, 699, 700, 701, 900, 901, 1800, 2501]) {
    const samples = Array.from({ length: n }, (_, i) => ({ time_s: i * 0.25, v: rnd() < 0.05 ? NaN : rnd() * 12 }));
    assert.equal(samplePath(samples, q => q.v, X, Y, limit), oldFn(samples, q => q.v, X, Y), `limit ${limit}, ${n} samples`);
  }
}

// ---- nearest sample and phase spans
const sm = [{ time_s: 0 }, { time_s: 1 }, { time_s: 2 }, { time_s: 3 }];
assert.equal(nearestSample(sm, 1.4), sm[1]); assert.equal(nearestSample(sm, 1.5), sm[1], 'a tie takes the earlier sample'); assert.equal(nearestSample(sm, 9), sm[3]); assert.equal(nearestSample(sm, -4), sm[0]);
assert.deepEqual(phaseSpans([{ time_s: 5, phase_name: 'B' }, { time_s: 0, phase_name: '' }, { time_s: NaN }], 12), [{ index: 0, name: 'Phase 1', t0: 0, t1: 5 }, { index: 1, name: 'B', t0: 5, t1: 12 }]);
assert.deepEqual(phaseSpans(undefined, 3), []);

// ---- the summary in words: never a zero for a missing curve
const demo = [{ time_s: 0, p: 0.3, w: NaN }, { time_s: 10, p: 8.96, w: NaN }, { time_s: 20.04, p: 5.2, w: NaN }];
const text = summarize(demo, [{ label: 'Pressure', unit: 'bar', get: q => q.p }, { label: 'Weight', unit: 'g', get: q => q.w }]);
assert.equal(text, '3 samples over 20 s. Pressure: max 9 bar, last 5.2 bar.');
assert.ok(!text.includes('Weight'), 'a curve without a value is left out, not reported as 0');
assert.equal(summarize([], []), 'No data.');

// ---- end to end on the real shot: the Viewer's curves ARE the samples (all of them, at the scaled position)
const shot = normalizeShot(JSON.parse(readFileSync(new URL('./fixtures/shot-000257.json', import.meta.url), 'utf8')));
const chart = drawChart(shot, { width: 900, height: 340 });
const samples = shot.samples.filter(q => finite(q.time_s));
const tempFig = tempChart(shot, { width: 900, height: 200 });
const pointsOf = (svg, key) => (svg.match(new RegExp(`data-series="${key}" d="([^"]+)"`)) || [])[1]?.split(' ').map(p => p.slice(1).split(',').map(Number));
const check = (svg, key, scale, get) => {
  const got = pointsOf(svg, key);
  const want = samples.filter(q => finite(get(q)));
  assert.equal(got.length, want.length, `${key}: one path point per finite sample (${want.length})`);
  want.forEach((q, i) => {
    assert.equal(got[i][0], r1(chart.scales.x(q.time_s)), `${key} #${i}: x is the sample's time`);
    assert.equal(got[i][1], r1(scale(get(q))), `${key} #${i}: y is the sample's value`);
  });
};
check(chart.svg, 'pressure', chart.scales.flat, q => q.pressure_bar);
check(chart.svg, 'flow', chart.scales.flat, q => q.pump_flow_ml_s);
check(chart.svg, 'pressure_target', chart.scales.flat, q => q.target_pressure_bar);
check(tempFig.svg, 'temperature', tempFig.scales.temp, q => q.temperature_c) ;
assert.ok(fullDomain(shot)[1] > 30);
// the chart says its numbers in words (screen readers)
assert.ok(/aria-label="Shot chart: pressure, flow and weight over time\. 160 samples over [\d.]+ s\. Pressure \(measured\): max [\d.]+ bar, last [\d.]+ bar\./.test(chart.svg), 'the main chart label carries a summary');
assert.ok(/aria-label="Temperature over time\. 160 samples/.test(tempFig.svg));
console.log('charts-core: ok');
