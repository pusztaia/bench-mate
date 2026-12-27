// web/shots/shot-table.js: the Shots list view (columns per width, sorting, table and cards, ticks) and the shot view's bar.
import assert from 'node:assert/strict';
import { SORTS, sortRows, nextSort, tickAreaClick, shotBarHtml, neighbours, shotListHtml, shotName, shotFigures, signatureHtml } from '../web/shots/shot-table.js';

const R = (o) => ({ key: o.file, file: o.file, id: o.id, profile_name: 'Lever', coffee: 'Kirinyaga', timestamp_iso_utc: o.ts, duration_s: o.d, final_weight_g: o.w,
  dose_g: o.dose ?? null, grind: o.grind ?? null, balance: o.bal ?? null, taste: o.taste ?? null, rating: o.r ?? 0, tech_score: o.s ?? null, ...o.extra });
const rows = [
  R({ file: 'a', id: 1, ts: '2026-11-01T08:00:00Z', d: 30, w: 36, dose: 18, grind: '8.5', r: 5, s: 90 }),
  R({ file: 'b', id: 2, ts: '2026-11-02T08:00:00Z', d: 28, w: 40, dose: 18, grind: '9', r: 3, s: 95, bal: 'sour', taste: 'jam <b>x</b>' }),
  R({ file: 'c', id: 3, ts: '2026-11-03T08:00:00Z', d: 35, w: 38, r: 0, s: null }),
];

// sorting: newest by default, a numeric column descending, a text column ascending, ties by newest, nulls last either way
assert.deepEqual(sortRows(rows, 'newest', 'desc').map(r => r.id), [3, 2, 1]);
assert.deepEqual(sortRows(rows, 'newest', 'asc').map(r => r.id), [1, 2, 3]);
assert.deepEqual(sortRows(rows, 'score', 'desc').map(r => r.id), [2, 1, 3]);
assert.deepEqual(sortRows(rows, 'score', 'asc').map(r => r.id), [1, 2, 3], 'a missing score stays last');
assert.deepEqual(sortRows(rows, 'ratio', 'desc').map(r => r.id), [2, 1, 3]);
assert.deepEqual(sortRows(rows, 'grind', 'asc').map(r => r.id), [1, 2, 3]);
assert.deepEqual(sortRows(rows, 'nope', 'desc').map(r => r.id), [3, 2, 1], 'an unknown sort is newest');
assert.notEqual(sortRows(rows, 'newest', 'desc'), rows, 'a new array');
assert.deepEqual(nextSort('score', 'desc', 'score'), { sort: 'score', dir: 'asc' }, 'the same heading reverses');
assert.deepEqual(nextSort('score', 'asc', 'profile'), { sort: 'profile', dir: 'asc' }, 'a text column starts ascending');
assert.deepEqual(nextSort('profile', 'asc', 'time'), { sort: 'time', dir: 'desc' }, 'a number starts descending');

// the shot bar and the neighbours
const bar = shotBarHtml({ title: '#2 · <Lever>', prev: 'a', next: null });
assert.ok(/class="[^"]*\bst-back\b/.test(bar) && bar.includes('‹ List') && bar.includes('&lt;Lever&gt;'));
assert.ok(/class="[^"]*\bst-prev\b[^"]*"[^>]*data-key="a"/.test(bar) && /class="[^"]*\bst-next\b[^"]*"[^>]*disabled/.test(bar));
assert.deepEqual(neighbours(['a', 'b', 'c'], 'b'), { prev: 'a', next: 'c' });
assert.deepEqual(neighbours(['a', 'b', 'c'], 'a'), { prev: null, next: 'b' });
assert.deepEqual(neighbours(['a', 'b', 'c'], 'zz'), { prev: null, next: 'a' }, 'a shot outside the filter: next is the first listed');

// every sort key has a readable label (the phone's menu)
assert.deepEqual(SORTS, [['newest', 'Newest'], ['profile', 'Profile'], ['coffee', 'Coffee'], ['time', 'Time'], ['yield', 'Yield'], ['ratio', 'Ratio'], ['grind', 'Grind'], ['score', 'Execution'], ['rating', 'Rating']]);
for (const [k] of SORTS) assert.ok(sortRows(rows, k, nextSort('', 'desc', k).dir).length === 3, k);
// a missing or invalid timestamp is missing in the newest sort: last both ways
const undated = [...rows, R({ file: 'x', id: 9, ts: '', d: 30, w: 36 }), R({ file: 'y', id: 8, ts: 'not a date', d: 30, w: 36 })];
assert.deepEqual(sortRows(undated, 'newest', 'desc').map(r => r.id).slice(0, 3), [3, 2, 1]);
assert.deepEqual(sortRows(undated, 'newest', 'asc').map(r => r.id).slice(0, 3), [1, 2, 3], 'undated last also ascending');
// the Viewer's list (1.6.17): a heading per run of the same coffee and profile, only while sorted by date; escaped, the low score marked, a shape per row
const same = [...rows.map(r => ({ ...r, curve: { p: [0, 9], w: [0, 36] } })), { ...rows[0], key: 'd', file: 'd', id: 4, coffee: '<i>', tech_score: 60 }];
const byDate = shotListHtml(same, { sort: 'newest', current: 'b', favorites: new Set(['a']) });
assert.equal((byDate.match(/class="st-head"/g) || []).length, 2);
assert.ok(byDate.includes('3 shots') && byDate.includes('1 shot<') && byDate.includes('&lt;i&gt;') && !byDate.includes('<i>'));
assert.ok(/data-key="b" tabindex="0" aria-current="true"/.test(byDate) && byDate.includes('30.0 s, 36.0 g') && byDate.includes('grind 8.5, 1:2.00') && byDate.includes('not rated'));
assert.ok(byDate.includes('<b data-score class="low">60</b>') && (byDate.match(/class="sig-p"/g) || []).length === 3);
const byScore = shotListHtml(same, { sort: 'score', ticks: true, ticked: new Set(['b']) });
assert.ok(!byScore.includes('st-head') && byScore.includes('Kirinyaga, ') && (byScore.match(/st-tickhit/g) || []).length === 4, 'any other order: the coffee is in the row');
assert.ok(shotListHtml([], { sort: 'newest' }).includes('No shot matches.'));
assert.ok(shotListHtml([], { sort: 'newest', empty: true }).includes('Sync with the GaggiMate'), 'no shot at all: what to do');
assert.ok(!shotListHtml([{ ...rows[0], test: true }], { sort: 'newest' }).includes('Kirinyaga'), 'a test shows no coffee');
// a test shot (row.test): the flask mark (an SVG, no emoji) also unrated, none of its note's details, the measured yield stays, the row itself is not changed; a local file is marked
const noted = { ...R({ file: 't', id: 8, ts: '2026-11-02T08:00:00Z', d: 30, w: 36, dose: 18, grind: '8.5', bal: 'sour', taste: 'jam', r: 0 }), test: true }, asTest = shotListHtml([noted], { sort: 'score' });
assert.match(asTest, /<span class="st-test" title="Test shot" role="img" aria-label="Test shot"><svg class="gm-icon gm-icon-s"[^>]*><use href="icons\/ui\.svg#flask"\/><\/svg><\/span>/);
for (const gone of ['Kirinyaga', '1:2.00', '8.5', 'sour', 'jam', '🧪']) assert.ok(!asTest.includes(gone), `${gone} hidden for a test shot`);
assert.ok(asTest.includes('36.0 g') && noted.coffee === 'Kirinyaga');
assert.ok(shotListHtml([{ key: 'local:x', file: 'x.json', id: '?', profile_name: 'P', timestamp_iso_utc: '', local: true }], { sort: 'newest' }).includes('class="st-file"') && !shotListHtml([rows[0]], { sort: 'newest' }).includes('class="st-file"'));
// a click beside the box in its label ticks (the label does it) and does not open the shot
const at = (...hits) => ({ closest: s => hits.includes(s) || null });
assert.ok(tickAreaClick(at('.st-tickhit')) && !tickAreaClick(at('.st-tickhit', '.st-tick')) && !tickAreaClick(at()));
assert.deepEqual(shotName({ profile_name: 'Huila · Lever', coffee: 'Huila' }), { title: 'Huila', sub: 'Lever' });
assert.deepEqual(shotName({ profile_name: 'Lever', coffee: '' }), { title: 'Lever', sub: '' });
assert.ok(!signatureHtml({}).includes('path'), 'no curve: an empty box');
assert.deepEqual(shotFigures({ score: 79.6, duration_s: 30, yield_g: '36', dose_g: '18', grind: '' }).map(f => f.value), ['80', '30.0', '36.0', '1:2.00', '–']);
assert.deepEqual(shotFigures({}).map(f => f.value), ['–', '–', '–', '–', '–']);
console.log('shot-table: ok');
