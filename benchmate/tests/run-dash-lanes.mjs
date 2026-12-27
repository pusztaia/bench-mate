// The Dashboard chart in three lanes (web/dash-lanes.js): pressure and flow, temperature, weight, each with its own scale; the live number is the lane's header
// (a button that hides the curve); targets are dashed in the lane of their curve; a crosshair marks one moment in all lanes. Pure: strings in, strings out.
import assert from 'node:assert/strict';
import { LANES, laneScale, laneSvg, timeAxisSvg, headHtml, valuesAt, fmtVal, nearestIndex } from '../web/dash-lanes.js';

const P = (t, o = {}) => ({ t, ct: 93, tt: 93, pr: 0.2, pt: NaN, fl: 0, tf: NaN, cw: 0, wt: NaN, run: 0, ...o });
const shotPoints = [P(0), P(1000, { run: 1, pr: 6, pt: 9, fl: 1.5, tf: 2, cw: 0, wt: 36, ct: 92.5 }), P(2000, { run: 1, pr: 8.8, pt: 9, fl: 2, tf: 2, cw: 4.2, wt: 36, ct: 92 }),
  P(3000, { run: 1, pr: 9, pt: 9, fl: 2.2, tf: 2, cw: 11.8, wt: 36, ct: 91.6 })];
const ALL = new Set(['ct', 'pr', 'fl', 'cw']);

// ---- the lanes
assert.deepEqual(LANES.map(l => l.id), ['pf', 'temp', 'w']);
assert.deepEqual(LANES[0].series.map(s => s.key), ['pr', 'fl']);
assert.deepEqual(LANES.map(l => l.series.map(s => s.target)), [['pt', 'tf'], ['tt'], ['wt']]);

// ---- scales: one per lane, round numbers
const pf = laneScale(LANES[0], shotPoints, ALL, 200);
assert.equal(pf.lo, 0); assert.ok(pf.hi >= 10 && pf.ticks.includes(0) && pf.ticks.at(-1) === pf.hi, JSON.stringify(pf));
const idlePf = laneScale(LANES[0], [P(0), P(1000)], ALL, 200);
assert.equal(idlePf.hi, 2, 'an idle machine: a 0-2 scale, not a 0-12 one'); assert.deepEqual(idlePf.ticks, [0, 0.5, 1, 1.5, 2]);
assert.equal(laneScale(LANES[0], [P(0, { pr: 5.2 })], ALL, 200).hi, 6, 'the scale follows the data: 5.2 bar -> 0-6');
assert.equal(laneScale(LANES[0], [P(0, { pr: 6, pt: 9 })], ALL, 200).hi, 12, 'a 9 bar target -> 0-12');
assert.equal(laneScale(LANES[0], [P(0), P(1, { pr: 0.2, fl: 0.8 })], ALL, 200).hi, 2);
assert.deepEqual(laneScale(LANES[0], [P(0)], ALL, 60).ticks, [0, 1, 2], 'a short lane: three labels');
// a very short lane (a narrow card): only its lowest and highest value are labelled, so the labels never sit on each other
assert.deepEqual(laneScale(LANES[2], [P(0)], ALL, 30).ticks, [0, 10]);
assert.deepEqual(laneScale(LANES[0], [P(0)], ALL, 30).ticks, [0, 2]);
const shortTemp = laneScale(LANES[1], shotPoints, ALL, 30); assert.equal(shortTemp.ticks.length, 2); assert.deepEqual(shortTemp.ticks, [shortTemp.lo, shortTemp.hi]);
const tp = laneScale(LANES[1], shotPoints, ALL, 120);
assert.ok(tp.lo <= 91.6 && tp.hi >= 93 && tp.ticks.length === 5 && tp.ticks.every(Number.isFinite), JSON.stringify(tp));
assert.ok(laneScale(LANES[1], shotPoints, ALL, 60).ticks.length === 3, 'a short lane: fewer labels');
const w = laneScale(LANES[2], shotPoints, ALL, 90);
assert.equal(w.lo, 0); assert.equal(w.hi, 50); assert.deepEqual(w.ticks, [0, 25, 50]);
assert.deepEqual(laneScale(LANES[2], [P(0)], ALL, 90), { lo: 0, hi: 10, ticks: [0, 5, 10] }, 'no weight yet: 0-10 g');
assert.equal(laneScale(LANES[2], [P(0, { cw: 18 })], ALL, 90).hi, 25, '18 g -> 0-25');
assert.equal(laneScale(LANES[2], [P(0, { cw: 61 })], ALL, 90).hi, 75, 'a heavier cup widens the scale to a round value');
assert.equal(laneScale(LANES[2], [P(0, { cw: 10, wt: 80 })], ALL, 90).hi, 100, 'the weight target is on the scale');
assert.ok(laneScale(LANES[0], [P(0, { pr: 14 })], ALL, 200).hi >= 14);
assert.equal(laneScale(LANES[0], [P(0, { pr: -3 })], ALL, 200).lo, 0, 'never negative bar');

// ---- the lane's drawing
const x = t => 50 + (t / 3000) * 800;
const ctx = (laneIdx, extra = {}) => ({ lane: LANES[laneIdx], points: shotPoints, shown: ALL, scale: laneScale(LANES[laneIdx], shotPoints, ALL, 150), x, W: 900, H: 170, L: 50, R: 50, T: 6, B: 6, ...extra });
const svg = laneSvg(ctx(0));
assert.equal((svg.match(/<path /g) || []).length, 4, 'two curves and their two targets');
assert.equal((svg.match(/stroke-dasharray/g) || []).length, 2, 'the targets are dashed');
assert.ok(svg.includes('var(--gm-pressure)') && svg.includes('var(--gm-flow)') && !svg.includes('var(--gm-temp)'));
assert.ok(svg.includes('<circle'), 'the end of each line');
assert.ok(svg.includes('var(--gm-accent-soft)'), 'the span the shot ran');
assert.equal((svg.match(/<line /g) || []).length, laneScale(LANES[0], shotPoints, ALL, 150).ticks.length, 'a grid line at every label');
assert.ok(!laneSvg(ctx(0, { shown: new Set(['ct', 'cw', 'fl']) })).includes('var(--gm-pressure)'), 'a hidden curve and its target are gone');
const noRun = laneSvg(ctx(0, { points: shotPoints.map(p => ({ ...p, run: 0 })) }));
assert.ok(!noRun.includes('var(--gm-accent-soft)'));
assert.equal((laneSvg(ctx(2)).match(/<path /g) || []).length, 2, 'weight and its target');
assert.equal((laneSvg(ctx(1)).match(/<path /g) || []).length, 3, 'temperature, its target and the stable band');
assert.ok(laneSvg(ctx(1)).includes('class="stable-band"') && !laneSvg(ctx(0)).includes('stable-band'), 'the stable band is in the temperature lane only');
// a gap (NaN) breaks a line, it does not draw to 0
const gap = laneSvg(ctx(2, { points: [P(0, { cw: 1 }), P(1000, { cw: NaN }), P(2000, { cw: 3 })] }));
assert.ok(!gap.includes('NaN'));
// a cursor: one vertical line and a dot on each curve
const cur = laneSvg(ctx(0, { cursor: 2000 }));
assert.ok(cur.includes('class="cursor"') && (cur.match(/<circle/g) || []).length === 2 + 2, cur);
assert.ok(!svg.includes('class="cursor"'));
// the labels of the scale sit at the left, in the lane's colour
assert.ok(laneSvg(ctx(1)).includes('text-anchor="end"') && laneSvg(ctx(1)).includes('var(--gm-temp)'));
// the time axis is drawn once, in the last lane
assert.ok(!svg.includes('now'));
const ax = timeAxisSvg({ t0: 0, t1: 3000, x, H: 170, focus: true });
assert.ok(ax.includes('>now<') && ax.includes('0 s'), ax);
const axIdle = timeAxisSvg({ t0: 0, t1: 90000, x: t => 50 + t / 90000 * 800, H: 170, focus: false });
assert.ok(axIdle.includes('−') && axIdle.includes('now'));

// ---- the header: live numbers, a button per curve
const vals = valuesAt(shotPoints, 3000);
assert.deepEqual([vals.pr, vals.fl, vals.ct, vals.cw, vals.tt, vals.wt], [9, 2.2, 91.6, 11.8, 93, 36]);
assert.equal(valuesAt(shotPoints, 1100).pr, 6, 'the nearest sample');
assert.equal(nearestIndex(shotPoints, -500), 0); assert.equal(nearestIndex(shotPoints, 99999), 3); assert.equal(nearestIndex([], 5), -1);
assert.equal(fmtVal(8.84), '8.8'); assert.equal(fmtVal(NaN), '–'); assert.equal(fmtVal(undefined), '–');
const head = headHtml(LANES[0], vals, ALL);
assert.equal((head.match(/<button /g) || []).length, 2);
assert.ok(head.includes('data-series="pr"') && head.includes('data-series="fl"') && head.includes('aria-pressed="true"'));
assert.ok(head.includes('>9.0<') && head.includes('>2.2<') && head.includes('bar') && head.includes('ml/s'));
assert.ok(headHtml(LANES[0], vals, new Set(['fl'])).includes('aria-pressed="false"'), 'a hidden curve says so');
const tHead = headHtml(LANES[1], vals, ALL);
assert.ok(tHead.includes('<i>target </i>93.0'), tHead);
assert.ok(headHtml(LANES[2], vals, ALL).includes('<i>target </i>36'));
assert.ok(!headHtml(LANES[2], valuesAt([P(0)], 0), ALL).includes('target'), 'no target, no note');
assert.ok(!headHtml(LANES[1], vals, new Set(['pr'])).includes('target'), 'a hidden curve has no target note');
assert.ok(headHtml(LANES[0], valuesAt([P(0, { pr: NaN })], 0), ALL).includes('>–<'), 'no value: a dash');
console.log('dash lanes ok');
