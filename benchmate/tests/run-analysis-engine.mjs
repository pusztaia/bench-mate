import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normalizeShot } from '../web/shot-parser.js';
import { chartSvg, chartPoint, trendSvg, niceTicks } from '../web/analysis-chart.js';
import { phaseMetrics, COLUMNS, PRESETS, formatCell, compareShots, aggregateStats } from '../web/analysis-engine.js';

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
// ---- columns and presets
for (const keys of Object.values(PRESETS)) for (const k of keys) assert.ok(COLUMNS[k], k);
assert.deepEqual(Object.keys(PRESETS), ['overview', 'pressure', 'flow', 'temperature', 'all']);
assert.equal(formatCell('pressure_avg', { pressure_avg: NaN }), '–');
assert.equal(formatCell('pressure_avg', { pressure_avg: null }), '–');
assert.equal(formatCell('duration_s', { duration_s: 39.856 }), '39.9');
assert.equal(formatCell('name', { name: 'Tea Wetting' }), 'Tea Wetting');

// ---- compare
const a = { file: 'a.json', shot, total: m.total };
const b = { file: 'b.json', shot, total: { ...m.total, duration_s: m.total.duration_s + 2, pressure_avg: m.total.pressure_avg + 0.5 } };
const cmp = compareShots([a, b]);
const dur = cmp.rows.find(r => r.key === 'duration_s');
assert.deepEqual(dur.diffs.map(d => d === null ? null : Math.round(d * 10) / 10), [null, 2]);
// the ground coffee and the grind (from the shots' notes) come first, only when a shot has them; the grind may be text
assert.equal(cmp.rows[0].key, 'duration_s', 'no notes: no dose / grind rows');
const withNotes = compareShots([{ ...a, notes: { doseIn: '19', grindSetting: '21' } }, { ...b, notes: { doseIn: '18,5', grindSetting: '20.5' } }]);
assert.deepEqual(withNotes.rows.slice(0, 2).map(r => r.key), ['dose_in', 'grind']);
assert.deepEqual(withNotes.rows[0].values, [19, 18.5]);
assert.deepEqual(withNotes.rows[0].diffs, [null, -0.5]);
assert.deepEqual(withNotes.rows[1].texts, ['21', '20.5']);
assert.deepEqual(withNotes.rows[1].diffs, [null, -0.5]);
const textual = compareShots([{ ...a, notes: { grindSetting: 'M' } }, { ...b, notes: { grindSetting: '2.3' } }]);
assert.deepEqual(textual.rows.map(r => r.key).slice(0, 1), ['grind'], 'only the grind is known');
assert.deepEqual(textual.rows[0].texts, ['M', '2.3']);
assert.deepEqual(textual.rows[0].diffs, [null, null], 'no difference with a text value');
assert.deepEqual(compareShots([{ ...a, notes: { doseIn: '19' } }, b]).rows[0].values, [19, null], 'a shot without the figure shows a dash');
assert.equal(cmp.reference, 0);
assert.throws(() => compareShots([a]), /at least two/);
assert.throws(() => compareShots([a, a]), /same shot/);
assert.throws(() => compareShots([a, b, { ...b, file: 'c.json' }, { ...b, file: 'd.json' }, { ...b, file: 'e.json' }]), /at most four/);

// ---- statistics
const now = Date.parse('2026-11-05T12:00:00Z');
const rows = [
  { file: '1', timestamp_iso_utc: '2026-11-04T08:00:00Z', profile_id: 'p1', profile_name: 'Alpha', duration_s: 30, final_weight_g: 36, rating: 4, tech_score: 80, notes: { doseIn: '18' } },
  { file: '2', timestamp_iso_utc: '2026-11-03T08:00:00Z', profile_id: 'p1', profile_name: 'Alpha renamed', duration_s: 34, final_weight_g: 40, rating: 0, tech_score: 70, notes: {} },
  { file: '3', timestamp_iso_utc: '2026-06-01T08:00:00Z', profile_id: 'p2', profile_name: 'Beta', duration_s: 28, final_weight_g: 30, rating: 5, tech_score: null, notes: {} },
  { file: '4', timestamp_iso_utc: '2026-11-04T09:00:00Z', profile_id: 'p1', profile_name: 'Alpha', duration_s: 20, final_weight_g: 10, rating: 3, tech_score: 60, notes: {}, deleted: true },
];
const all = aggregateStats(rows, { periodDays: null, now });
assert.deepEqual(all.groups.map(g => [g.key, g.count]), [['p1', 2], ['p2', 1]]);   // grouped by id, the deleted shot is left out
const p1 = all.groups[0];
assert.equal(p1.duration.avg, 32); assert.equal(p1.ratio.n, 1); assert.equal(p1.ratio.avg, 2);
assert.equal(p1.rating.n, 1);                                                       // an unrated shot (0) is not an average of zero
assert.equal(p1.score.min, 70);
assert.equal(p1.duration.sd, 2);
assert.deepEqual(all.groups[1].score, { avg: null, sd: null, min: null, max: null, n: 0 });   // no score: dashes, not NaN
const recent = aggregateStats(rows, { periodDays: 30, now });
assert.deepEqual(recent.groups.map(g => g.key), ['p1']);
const one = aggregateStats([rows[0]], { periodDays: null, now });
assert.equal(one.groups[0].duration.sd, 0);                                         // a single shot: spread 0, no division by zero
const empty = aggregateStats([], { periodDays: 30, now });
assert.deepEqual(empty.groups, []); assert.deepEqual(empty.trend('duration'), []);
assert.deepEqual(all.trend('duration').map(p => p.value), [28, 34, 30]);            // oldest first
const onlyP1 = aggregateStats(rows, { periodDays: null, profileKey: 'p1', now });
assert.deepEqual(onlyP1.groups.map(g => g.key), ['p1']);
assert.deepEqual(onlyP1.trend('duration').map(p => p.value), [34, 30]);
assert.deepEqual(all.trend('nonsense'), []);
console.log('Analysis engine tests passed.');
// ---- charts
const noScaleSvg = chartSvg([{ label: 'x', shot: noScale }], {});
const wPath = noScaleSvg.match(/data-series="weight" d="([^"]+)"/)[1];
assert.ok(new Set(wPath.split(' ').map(t => t.split(',')[1])).size > 3, 'the weight curve is not flat without a scale');

const single = [{ label: '#257', shot }];
const svg = chartSvg(single, { width: 900, height: 340 });
for (const key of ['pressure', 'flow', 'temperature', 'weight']) assert.ok(svg.includes(`data-series="${key}"`), key);
assert.equal((svg.match(/class="band"/g) || []).length, raw.phase_transitions.length);          // one band per phase
assert.ok(svg.includes('class="stop"'));                                                          // the stop mark (target_volumetric)
assert.ok(!chartSvg(single, { hidden: ['flow'] }).includes('data-series="flow"'));
assert.ok(chartSvg(single, { hidden: ['flow'] }).includes('data-series="pressure"'));
assert.ok(!/#[0-9a-fA-F]{3,6}/.test(svg), 'colours are --gm-* variables only');
const two = chartSvg([{ label: 'A', shot }, { label: 'B', shot }], { metric: 'pressure_bar' });
const strokes = [...two.matchAll(/<path data-series="(\d)"[^>]*stroke="([^"]+)"/g)].map(m => m[2]);
assert.equal(strokes.length, 2); assert.notEqual(strokes[0], strokes[1]);
for (const bad of [[], [{ label: 'x', shot: normalizeShot({ ...raw, samples: raw.samples.slice(0, 1) }) }]]) {
  const e = chartSvg(bad, {});
  assert.ok(e.includes('No data') && !e.includes('<path'), e);
}
const pt = chartPoint(single, { width: 900 }, 450);
assert.ok(pt.t > 0 && pt.t <= raw.samples.at(-1).time_s && pt.values.length === 4, JSON.stringify(pt));
assert.equal(chartPoint(single, { width: 900, hidden: ['weight'] }, 450).values.length, 3);
assert.equal(chartPoint([], {}, 10), null);
assert.deepEqual(niceTicks(0, 10, 5), [0, 2.5, 5, 7.5, 10]);
assert.deepEqual(niceTicks(NaN, 5), []);
const tr = trendSvg([{ t: 1, value: 30 }, { t: 2, value: 34 }, { t: 3, value: 28 }], { unit: 's' });
assert.ok(tr.includes('<path') && (tr.match(/<circle/g) || []).length === 3);
assert.ok(trendSvg([{ t: 1, value: 30 }]).includes('<circle') && !trendSvg([{ t: 1, value: 30 }]).includes('<path'));   // one point: a dot
assert.ok(trendSvg([]).includes('No shots in this period'));
assert.ok(!/NaN/.test(trendSvg([{ t: 5, value: 7 }, { t: 5, value: 7 }])));                       // same time and value twice: no NaN on screen
console.log('Analysis chart tests passed.');

