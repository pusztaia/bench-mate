import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normalizeShot } from '../web/shot-parser.js';
import { CURVES, BAND_FROM, timeEnd, secondAt, xOf, frameSvg, stripSvg, trendSvg, dotsSvg, sparkSvg, sayFigure, figureOf } from '../web/analysis-chart.js';
import { phaseMetrics, compactShot, FIGURES, quantile, differences, headline, aggregateStats } from '../web/analysis-engine.js';

const raw = JSON.parse(readFileSync(new URL('./fixtures/shot-000257.json', import.meta.url), 'utf8'));
const shot = normalizeShot(raw);

// ---- phase metrics
const m = phaseMetrics(shot);
assert.equal(m.phases.length, raw.phase_transitions.length);                 // one row per phase
assert.ok(Math.abs(m.phases.reduce((a, p) => a + p.duration_s, 0) - m.total.duration_s) < 0.5);
assert.ok(m.phases.every(p => p.end_s >= p.start_s && p.pressure_max >= p.pressure_avg - 1e-9));
assert.equal(m.total.name, 'Shot');
assert.ok(m.total.pressure_max >= 3 && m.total.temp_avg > 80 && m.total.weight_gain_g > 30, JSON.stringify(m.total));
assert.deepEqual(phaseMetrics(normalizeShot({ ...raw, samples: raw.samples.slice(0, 1) })), { phases: [], total: null });
// a NaN reading is skipped, never averaged in
const holey = normalizeShot({ ...raw, samples: raw.samples.map((s, i) => i % 7 === 0 ? { ...s, pressure_bar: 'x' } : s) });
assert.ok(Number.isFinite(phaseMetrics(holey).total.pressure_avg));
// no phase transitions at all: the whole shot is one row
const flat = phaseMetrics(normalizeShot({ ...raw, phase_transitions: [] }));
assert.equal(flat.phases.length, 1);

// no scale: scale_weight_g is 0 on every sample, the machine's estimate is used (the curve and 'weight gained' are not flat zero)
const noScale = normalizeShot({ ...raw, samples: raw.samples.map(x => ({ ...x, scale_weight_g: 0 })) });
assert.ok(phaseMetrics(noScale).total.weight_gain_g > 0, 'the estimated weight stands in when there is no scale');
const scaled = compactShot(shot);   // with a scale its zero counts: the machine's estimate never fills in before the first drop
assert.equal(scaled.c.w[12], 0, 'nothing in the cup at 6 s');
assert.ok(scaled.drop_s > 8 && scaled.drop_s < 9, `the first gram at 8.4 s, not ${scaled.drop_s}`);
assert.ok(m.phases[1].weight_gain_g >= 0 && m.phases[1].weight_gain_g < 4, `the second phase gave ${m.phases[1].weight_gain_g} g`);
// ---- the shot made small: half-second steps, the weight never falls, the first gram
const small = compactShot(shot), last = raw.samples.at(-1).time_s;
for (const k of ['p', 'f', 'w', 't']) assert.equal(small.c[k].length, Math.floor(last * 2) + 1, k);
assert.ok(small.c.w.every((v, i, w) => v === null || !i || v >= (w[i - 1] ?? 0)));
const near = raw.samples.findLast(s => s.time_s <= 10.13);
assert.equal(small.c.p[20], Math.round(near.pressure_bar * 10) / 10, 'the reading at 10 s');
assert.ok(small.drop_s > 0 && raw.samples.filter(s => s.time_s < small.drop_s).every(s => s.scale_weight_g < 1));
assert.equal(small.total.pressure_max, m.total.pressure_max);
assert.deepEqual(compactShot({ samples: [] }), { c: { p: [], f: [], w: [], t: [] }, total: {}, phases: [], drop_s: null });
assert.equal(compactShot(holey).c.p.length, small.c.p.length);

// ---- the figures and what differed
assert.equal(quantile([4, null, 1, 3, 2], 0.5), 2.5); assert.equal(quantile([1, 2, 3, 4, 5], 0.25), 2); assert.equal(quantile([NaN, null], 0.5), null);
const S = (o, d = small) => ({ row: { file: o.file, duration_s: 30, final_weight_g: 36, dose_g: 18, grind: '8,5', rating: 0, tech_score: 90, ...o }, data: d });
const a = S({ file: 'a' }), b = S({ file: 'b', duration_s: 40, grind: 'M', dose_g: null }), rest = [28, 29, 31, 32].map((n, i) => S({ file: `r${i}`, duration_s: n }));
const val = (k, s) => FIGURES.find(f => f.key === k).get(s.row, s.data);
assert.deepEqual([val('ratio', a), val('grind', a), val('grind', b), val('ratio', b), val('rating', a), val('peak', S({}, undefined))], [2, 8.5, null, null, null, m.total.pressure_max]);
assert.equal(FIGURES.find(f => f.key === 'peak').get(a.row, undefined), null, 'not read yet: not known');
const diff = differences([a, b], [a, b, ...rest]);
assert.equal(diff[0].f.key, 'time', 'the biggest difference first');
assert.deepEqual(diff.find(o => o.f.key === 'dose').values, [18, null]);
assert.ok(!diff.some(o => o.f.key === 'rating'), 'a figure no picked shot has is left out');
assert.equal(differences([b], [a, b, ...rest])[0].f.key, 'time', 'one shot: against the usual');
assert.equal(headline([a, b], [a, b, ...rest]).title, 'Shot A ran 10.0\u00a0s shorter than shot B.');
assert.match(headline([a, b], [a, b]).note, /^About the same: in the cup, average temperature, peak pressure\.$|^About the same: /);
assert.equal(headline([a, S({ file: 'c' })], [a]).title, 'Shot A was almost the same as shot B.');
assert.match(headline([b], [a, b, ...rest]).title, /^Shot A ran 10\.0\u00a0s longer than the usual shot here\.$/);
assert.equal(headline([a], [a, b]).title, 'Shot A', 'two shots are not a usual');
assert.equal(headline([], []).title, 'Pick a shot');
assert.match(headline([a, b, rest[0]], [a, b]).note, /charts show all of them/);

// shots pulled with different firmware (firmware_log.py): said first; the same one, or one that is not known, says nothing
const on = (s, display, controller = display) => ({ ...s, row: { ...s.row, firmware: display && { display, controller } } });
assert.match(headline([on(a, 'v1.10.0'), on(b, 'v1.10.1')], [a, b]).note, /^Different firmware: A v1\.10\.0; B v1\.10\.1\. About the same: /);
assert.match(headline([on(a, 'v2'), on(b, 'v2', 'v1')], [a, b]).note, /^Different firmware: A v2; B v2, controller v1\./);
assert.match(headline([on(a, 'v1'), on(b, null), on(rest[0], 'v2')], [a, b]).note, /^Different firmware: A v1; C v2\./);
for (const pair of [[on(a, 'v1'), on(b, 'v1')], [on(a, 'v1'), b], [on(a, null), on(b, 'v1')], [a, b], [on(a, 'v1')]]) assert.doesNotMatch(headline(pair, [a, b, ...rest]).note, /firmware/);

// ---- the averages per profile
const now = Date.parse('2026-11-05T12:00:00Z');
const rows = [
  { file: '1', timestamp_iso_utc: '2026-11-04T08:00:00Z', profile_name: 'Alpha', duration_s: 30, final_weight_g: 36, rating: 4, tech_score: 80 },
  { file: '2', timestamp_iso_utc: '2026-11-03T08:00:00Z', profile_name: 'Alpha', duration_s: 34, final_weight_g: 40, rating: 0, tech_score: 70 },
  { file: '3', timestamp_iso_utc: '2026-06-01T08:00:00Z', profile_name: 'Beta', duration_s: 28, final_weight_g: 30, rating: 5, tech_score: null },
  { file: '4', timestamp_iso_utc: '2026-11-04T09:00:00Z', profile_name: 'Alpha', duration_s: 20, final_weight_g: 10, rating: 3, tech_score: 60, deleted: true },
];
const groups = aggregateStats(rows, { now });
assert.deepEqual(groups.map(g => [g.name, g.rows.map(r => r.file).join()]), [['Alpha', '2,1'], ['Beta', '3']]);   // the deleted shot is left out, oldest first
assert.deepEqual([groups[0].duration.avg, groups[0].duration.sd, groups[0].rating.n, groups[0].score.min], [32, 2, 1, 70]);   // an unrated shot (0) is not an average of zero
assert.deepEqual(groups[1].score, { avg: null, sd: null, min: null, max: null, n: 0 });   // no score: dashes, not NaN
assert.deepEqual(aggregateStats(rows, { periodDays: 30, now }).map(g => g.name), ['Alpha']);
assert.deepEqual(aggregateStats([], { now }), []);
console.log('Analysis engine tests passed.');

// ---- the drawings: colours are classes, nothing is NaN, a missing reading is a gap
const size = { width: 400, height: 190, tMax: timeEnd([small], []) };
assert.ok(size.tMax >= last && timeEnd([], []) === 11);
const five = Array.from({ length: BAND_FROM }, () => small);
for (const c of CURVES) {
  const svg = frameSvg(c, [small, small], five, size);
  assert.ok(svg.includes('class="an-band"') && svg.includes('an-line an-A') && svg.includes('an-line an-B') && !svg.includes('an-other') && !/NaN|#[0-9a-fA-F]{3,6}/.test(svg), c.key);
}
assert.ok(frameSvg(CURVES[0], [small], [small], size).includes('an-other'), 'few shots: a thin line each, no band');
const gap = { ...small, c: { ...small.c, p: [1, 2, null, 3, 4] } };
assert.equal(frameSvg(CURVES[0], [gap], [], size).match(/an-line an-A" d="([^"]+)"/)[1].match(/M/g).length, 2, 'a gap is not joined');
assert.ok(frameSvg(CURVES[1], [compactShot({ samples: [] })], [], size).includes('No pump flow was recorded.'));
assert.equal(secondAt(xOf(12.5, 400, 40), 400, 40), 12.5); assert.equal(secondAt(-50, 400, 40), 0); assert.equal(secondAt(999, 400, 40), 40);
const time = figureOf('time');
assert.ok(!/NaN/.test(stripSvg(time, [30, null], [30, 30, 30], 300)) && (stripSvg(time, [30, null], [30], 300).match(/an-mark/g) || []).length === 1);
assert.ok(!stripSvg(time, [null], [], 300).includes('circle'));
const tr = trendSvg(time, [{ at: '2026-11-01T08:00:00Z', v: 30, pick: -1 }, { at: '', v: null, pick: -1 }, { at: '2026-11-03T08:00:00Z', v: 34, pick: 0 }], 500);
assert.ok(tr.includes('an-mark an-A') && (tr.match(/an-dot/g) || []).length === 1 && !/NaN|Invalid/.test(tr));
assert.equal(trendSvg(time, [{ at: '', v: 30, pick: 0 }], 500), '');
assert.ok(dotsSvg([80, 90, 100, null], 90, 40, 300).includes('an-avg') && !dotsSvg([80, 90], 85, 40, 300).includes('an-avg'));
assert.ok(sparkSvg({ curve: { p: [0, 9, 6] } }, 9).includes('<path') && !sparkSvg({}, 9).includes('<path'));
assert.deepEqual([sayFigure(time, 30.04), sayFigure(figureOf('ratio'), 2.031), sayFigure(figureOf('grind'), 8.5), sayFigure(time, null)], [['30.0', 's'], ['1:2.03', ''], ['8.5', ''], ['–', '']]);
console.log('Analysis chart tests passed.');
