// The "What works" engine (web/bean-working.js): good shots = favourites, recipe windows, the age of the beans and the peak window.
import assert from 'node:assert/strict';
import { analyse, quantile, GOOD_MIN, BUCKET_MIN, PEAK_MARGIN } from '../web/bean-working.js';

const file = i => `shot-${String(i).padStart(6, '0')}.json`;
const row = (i, o = {}) => ({ file: file(i), timestamp_iso_utc: new Date(Date.UTC(2026, 9, 1 + i, 8)).toISOString(), duration_s: 28, final_weight_g: 36,
  notes: { doseIn: '18', doseOut: '36', grindSetting: '12' }, tech_score: 90, ...o });

assert.equal(quantile([1, 2, 3, 4, 5], 0.25), 2); assert.equal(quantile([16, 17, 18, 19, 20], 0.75), 19); assert.equal(quantile([], 0.5), null);

// counts; fewer than 3 favourites: not enough, the number that is there
{
  const rows = [row(0), row(1), row(2, { tech_score: null }), row(3, { tech_score: NaN })];
  const m = analyse(rows, [file(0), file(1)], []);
  assert.deepEqual(m.counts, { shots: 4, good: 2, scored: 2 });
  assert.deepEqual([m.recipe.enough, m.recipe.need, m.recipe.have, m.recipe.figures.length], [false, GOOD_MIN, 2, 0]);
}

// three favourites: the window is min-max; the latest shot is checked against it
{
  const doses = [17.5, 18, 18.5];
  const rows = doses.map((d, i) => row(i, { notes: { doseIn: String(d), doseOut: String(d * 2), grindSetting: String(10 + i) } }));
  const out = row(5, { notes: { doseIn: '19.5', doseOut: '39', grindSetting: '12' } });
  const m = analyse([...rows, out], rows.map(r => r.file), []);
  assert.ok(m.recipe.enough);
  const dose = m.recipe.figures.find(f => f.key === 'dose');
  assert.deepEqual([dose.good.lo, dose.good.hi, dose.good.n, dose.good.iqr], [17.5, 18.5, 3, false]);
  assert.deepEqual([dose.all.lo, dose.all.hi, dose.all.n], [17.5, 19.5, 4]);
  assert.deepEqual([dose.last, dose.inside], [19.5, false], 'the latest shot is outside');
  assert.equal(m.recipe.figures.find(f => f.key === 'ratio').good.lo, 2, 'ratio = yield / dose');
  assert.deepEqual([m.recipe.figures.find(f => f.key === 'grind').good.lo, m.recipe.figures.find(f => f.key === 'grind').good.hi], [10, 12]);
  const inside = analyse([...rows, row(5, { notes: { doseIn: '18', doseOut: '36', grindSetting: '11' } })], rows.map(r => r.file), []);
  assert.equal(inside.recipe.figures.find(f => f.key === 'dose').inside, true);
}

// five or more favourites: the middle half (25th to 75th percentile), so one odd shot does not widen the window
{
  const rows = [16, 17, 18, 19, 20].map((d, i) => row(i, { notes: { doseIn: String(d), doseOut: String(d * 2) } }));
  const dose = analyse(rows, rows.map(r => r.file), []).recipe.figures.find(f => f.key === 'dose');
  assert.deepEqual([dose.good.lo, dose.good.hi, dose.good.iqr], [17, 19, true]);
}

// the yield falls back to the measured weight; a figure with no value on any favourite is left out; grind words when they are not numbers
{
  const rows = [0, 1, 2].map(i => row(i, { notes: { doseIn: '18', grindSetting: 'fine' }, final_weight_g: 36 + i }));
  const m = analyse(rows, rows.map(r => r.file), []);
  assert.deepEqual([m.recipe.figures.find(f => f.key === 'yield').good.lo, m.recipe.figures.find(f => f.key === 'yield').good.hi], [36, 38]);
  assert.equal(m.recipe.figures.find(f => f.key === 'grind'), undefined);
  assert.deepEqual(m.recipe.grindWords, ['fine']);
}

// the age: from the latest roast date that is not after the shot; seven-day windows; a window needs 3 shots
{
  const rows = Array.from({ length: 28 }, (_, i) => row(i, { tech_score: [80, 95, 85, 70][Math.floor(i / 7)] }));
  const m = analyse(rows, [], ['2026-10-01']);
  assert.equal(m.age.aged, 28);
  assert.deepEqual(m.age.buckets.map(b => [b.from, b.to, b.n, b.meanScore]), [[0, 6, 7, 80], [7, 13, 7, 95], [14, 20, 7, 85], [21, 27, 7, 70]]);
  assert.deepEqual([m.age.note, m.age.peakFrom], ['peak', 7]);
  // two roast dates: the shot takes the later one that is not after it
  const two = analyse([row(21)], [], ['2026-10-01', '2026-10-20']);   // 22 Oct: 2 days after the 20th
  assert.deepEqual(two.age.buckets, []);                               // one shot is not a window ...
  assert.equal(two.age.aged, 1);                                       // ... but it has an age
  const rows2 = [21, 22, 23].map(i => row(i));
  assert.deepEqual(analyse(rows2, [], ['2026-10-01', '2026-10-20']).age.buckets.map(b => [b.from, b.n]), [[0, 3]]);
  // a flat curve is no peak
  const flat = analyse(Array.from({ length: 28 }, (_, i) => row(i, { tech_score: 90 })), [], ['2026-10-01']);
  assert.deepEqual([flat.age.note, flat.age.peakFrom], ['flat', null]);
  // the peak must beat the weakest window by PEAK_MARGIN
  const near = analyse(Array.from({ length: 28 }, (_, i) => row(i, { tech_score: 90 + (i < 7 ? PEAK_MARGIN - 1 : 0) })), [], ['2026-10-01']);
  assert.equal(near.age.peakFrom, null);
  // too few windows with enough scored shots
  const few = analyse(Array.from({ length: 14 }, (_, i) => row(i, { tech_score: 90 })), [], ['2026-10-01']);
  assert.equal(few.age.note, 'few');
  // a window with fewer than BUCKET_MIN shots is not shown
  const thin = analyse([...Array.from({ length: 7 }, (_, i) => row(i)), row(8), row(9)], [], ['2026-10-01']);
  assert.deepEqual(thin.age.buckets.map(b => b.from), [0]);
  assert.ok(BUCKET_MIN === 3);
  // the good share per window
  const g = analyse(Array.from({ length: 7 }, (_, i) => row(i)), [file(0), file(1)], ['2026-10-01']);
  assert.deepEqual([g.age.buckets[0].good, g.age.buckets[0].goodShare], [2, 2 / 7]);
}

// no roast date: no age at all; a shot before every roast date is left out; no times, NaN and empty input never throw
{
  assert.deepEqual(analyse([row(0), row(1), row(2)], [], []).age, { aged: 0, buckets: [], peakFrom: null, note: 'no-roast' });
  const early = analyse([row(0), row(1), row(2)], [], ['2026-11-30']);
  assert.equal(early.age.aged, 0, 'dated before the roast: no negative age');
  const odd = analyse([{ file: file(1) }, { file: file(2), timestamp_iso_utc: 'nope' }, row(3, { tech_score: 'x', notes: null, duration_s: 'a' })], [file(3)], ['2026-10-01']);
  assert.deepEqual(odd.counts, { shots: 1, good: 1, scored: 0 });
  const none = analyse([], [], []);
  assert.deepEqual([none.counts.shots, none.recipe.enough, none.age.note], [0, false, 'no-roast']);
  assert.doesNotThrow(() => analyse(undefined, undefined, undefined));
  // a coffee that HAS a roast date but no shots yet is not told to add a roast date
  assert.equal(analyse([], [], ['2026-10-01']).age.note, 'few');
  assert.equal(early.age.note, 'few', 'roast dates present, none usable for these shots');
}
console.log('bean-working engine: ok');
