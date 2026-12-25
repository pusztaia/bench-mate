// web/shots/shot-table.js: the Shots list view (columns per width, sorting, table and cards, ticks) and the shot view's bar.
import assert from 'node:assert/strict';
import { widthClass, COLUMNS, SORTS, sortNote, sortRows, nextSort, listHtml, shotBarHtml, neighbours, tick, shotListHtml, shotName, shotFigures, signatureHtml } from '../web/shots/shot-table.js';

const R = (o) => ({ key: o.file, file: o.file, id: o.id, profile_name: 'Lever', coffee: 'Kirinyaga', timestamp_iso_utc: o.ts, duration_s: o.d, final_weight_g: o.w,
  dose_g: o.dose ?? null, grind: o.grind ?? null, balance: o.bal ?? null, taste: o.taste ?? null, rating: o.r ?? 0, tech_score: o.s ?? null, ...o.extra });
const rows = [
  R({ file: 'a', id: 1, ts: '2026-11-01T08:00:00Z', d: 30, w: 36, dose: 18, grind: '8.5', r: 5, s: 90 }),
  R({ file: 'b', id: 2, ts: '2026-11-02T08:00:00Z', d: 28, w: 40, dose: 18, grind: '9', r: 3, s: 95, bal: 'sour', taste: 'jam <b>x</b>' }),
  R({ file: 'c', id: 3, ts: '2026-11-03T08:00:00Z', d: 35, w: 38, r: 0, s: null }),
];

// width classes and columns
assert.equal(widthClass(1180), 'wide'); assert.equal(widthClass(1179), 'mid'); assert.equal(widthClass(761), 'mid'); assert.equal(widthClass(760), 'phone');
assert.deepEqual(COLUMNS.wide.map(c => c.label), ['#', 'Date', 'Profile', 'Coffee', 'Time', 'Dose → yield', 'Ratio', 'Grind', 'Taste', 'Score', '★', '♥']);
assert.deepEqual(COLUMNS.mid.map(c => c.label), ['#', 'Date', 'Profile · coffee', 'Time', 'Yield', 'Ratio', '★ ♥']);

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

// the wide table: headings, cells, escaping, missing values, the current row, ticks and pins, favourites, dimming
const wide = listHtml(rows, { cls: 'wide', sort: 'score', dir: 'desc', current: 'b', favorites: new Set(['a']) });
assert.ok(wide.startsWith('<table class="st st-wide"'));
assert.equal((wide.match(/<tr class="st-row/g) || []).length, 3);
assert.ok(wide.includes('aria-sort="descending"') && /<th[^>]*aria-sort="descending"[^>]*><button type="button" class="st-sort" data-sort="score"/.test(wide));
assert.ok(wide.includes('data-key="b"') && /<tr class="st-row"[^>]*data-key="b"[^>]*aria-current="true"/.test(wide));
assert.ok(wide.includes('1:2.00') && wide.includes('18 → 36.0 g') && wide.includes('8.5'), 'ratio, dose → yield, grind');
assert.ok(wide.includes('sour · jam &lt;b&gt;x&lt;/b&gt;') && !wide.includes('<b>x</b>'), 'taste, escaped');
assert.ok(wide.includes('>–<'), 'a missing value is –');
assert.ok(/data-key="a"[\s\S]*?♥/.test(wide.split('data-key="b"')[0]), 'the favourite heart');
assert.equal((wide.match(/ data-score>/g) || []).length, rows.length, 'every row marks its score cell: a new score is written into it, the list is not rebuilt');
const ticks = listHtml(rows, { cls: 'wide', sort: 'newest', dir: 'desc', ticks: true, ticked: new Set(['a']), pins: new Set(['c']), dim: r => r.id === 2 });
assert.equal((ticks.match(/class="st-tick"/g) || []).length, 3);
assert.ok(/class="st-tick" data-key="a"[^>]*checked/.test(ticks));
assert.equal((ticks.match(/<td class="st-tickcell"><label class="st-tickhit"><input type="checkbox" class="st-tick"/g) || []).length, 3, 'the box in its 44 px label');
assert.ok(/<li class="st-card[^>]*><label class="st-tickhit"><input/.test(listHtml(rows, { cls: 'phone', ticks: true, ticked: new Set() })), 'a card: the box in its label');
assert.ok(/class="st-pin" data-key="c" aria-pressed="true"/.test(ticks) && /class="st-pin" data-key="a" aria-pressed="false"/.test(ticks));
assert.ok(/<tr class="st-row dim"[^>]*data-key="b"/.test(ticks));
// the symbol headings have spoken names (the symbols stay visible)
assert.ok(/<button type="button" class="st-sort" data-sort="rating" aria-label="Rating">★<\/button>/.test(wide), 'the ★ heading is "Rating"');
assert.ok(/<th scope="col" class=""><span aria-hidden="true">♥<\/span><span class="sr-only">Favourite<\/span><\/th>/.test(wide), 'the ♥ heading is "Favourite"');
// mid: seven columns, the coffee under the profile; phone: cards
const mid = listHtml(rows, { cls: 'mid', sort: 'newest', dir: 'desc' });
assert.ok(/data-sort="rating" aria-label="Rating and favourite">★ ♥<\/button>/.test(mid), 'the "★ ♥" heading');
assert.ok(/data-sort="rating" aria-label="Rating and favourite">★ ♥ ▼<\/button>/.test(listHtml(rows, { cls: 'mid', sort: 'rating', dir: 'desc' })), 'sorted: the th has aria-sort, the name stays');
assert.equal((mid.match(/<th /g) || []).length, 7);
assert.ok(mid.includes('<small>Kirinyaga</small>'));
const cards = listHtml(rows, { cls: 'phone', sort: 'newest', dir: 'desc' });
assert.ok(cards.startsWith('<ul class="st-cards"') && (cards.match(/<li class="st-card/g) || []).length === 3);
assert.ok(cards.includes('#3 · Lever') && cards.includes('Kirinyaga · ') && cards.includes('35.0 s'));
// a local file row (no server fields) and an empty list
const local = listHtml([{ key: 'local:x', file: 'x.json', id: '?', profile_name: 'Unknown profile', timestamp_iso_utc: '', duration_s: 0, final_weight_g: null, rating: 0, local: true }], { cls: 'wide', sort: 'newest', dir: 'desc' });
assert.ok(local.includes('data-key="local:x"') && local.includes('class="st-file"'), 'a local file is listed and marked');
const remote = listHtml([{ ...rows[0] }], { cls: 'wide', sort: 'newest', dir: 'desc' });
assert.ok(!remote.includes('class="st-file"'), 'a server shot has no file marker');
assert.ok(listHtml([], { cls: 'wide', sort: 'newest', dir: 'desc' }).includes('No shot matches.'));

// the shot bar and the neighbours
const bar = shotBarHtml({ title: '#2 · <Lever>', prev: 'a', next: null });
assert.ok(/class="[^"]*\bst-back\b/.test(bar) && bar.includes('‹ List') && bar.includes('&lt;Lever&gt;'));
assert.ok(/class="[^"]*\bst-prev\b[^"]*"[^>]*data-key="a"/.test(bar) && /class="[^"]*\bst-next\b[^"]*"[^>]*disabled/.test(bar));
assert.deepEqual(neighbours(['a', 'b', 'c'], 'b'), { prev: 'a', next: 'c' });
assert.deepEqual(neighbours(['a', 'b', 'c'], 'a'), { prev: null, next: 'b' });
assert.deepEqual(neighbours(['a', 'b', 'c'], 'zz'), { prev: null, next: 'a' }, 'a shot outside the filter: next is the first listed');

// Compare ticks: at most 4
let t = tick(new Set(), 'a', 4); assert.ok(t.ticked.has('a') && !t.refused);
t = tick(new Set(['a', 'b', 'c', 'd']), 'e', 4); assert.ok(t.refused && !t.ticked.has('e') && t.ticked.size === 4);
t = tick(new Set(['a', 'b', 'c', 'd']), 'a', 4); assert.ok(!t.refused && !t.ticked.has('a'), 'unticking always works');
// every sort key has a readable label (the phone's menu); a sort with no heading at this width is said after the count, one with a heading is not
assert.deepEqual(SORTS, [['newest', 'Newest'], ['profile', 'Profile'], ['coffee', 'Coffee'], ['time', 'Time'], ['yield', 'Yield'], ['ratio', 'Ratio'], ['grind', 'Grind'], ['score', 'Score'], ['rating', 'Rating']]);
for (const [k] of SORTS) assert.ok(sortRows(rows, k, nextSort('', 'desc', k).dir).length === 3, k);
assert.equal(sortNote('mid', 'grind', 'asc'), ' · by grind ▲');
assert.equal(sortNote('mid', 'score', 'desc'), ' · by score ▼');
assert.equal(sortNote('mid', 'coffee', 'asc'), ' · by coffee ▲');
assert.equal(sortNote('mid', 'time', 'desc'), '', 'a heading shows it');
assert.equal(sortNote('wide', 'grind', 'asc'), '');
assert.equal(sortNote('wide', 'newest', 'desc'), '');
assert.equal(sortNote('phone', 'grind', 'asc'), '', 'the phone: the menu shows it');
// a missing or invalid timestamp is missing in the newest sort: last both ways
const undated = [...rows, R({ file: 'x', id: 9, ts: '', d: 30, w: 36 }), R({ file: 'y', id: 8, ts: 'not a date', d: 30, w: 36 })];
assert.deepEqual(sortRows(undated, 'newest', 'desc').map(r => r.id).slice(0, 3), [3, 2, 1]);
assert.deepEqual(sortRows(undated, 'newest', 'asc').map(r => r.id).slice(0, 3), [1, 2, 3], 'undated last also ascending');
// the mid "★ ♥" cell: an unrated favourite is only ♥, unrated and no favourite –
const sf = (r, favs) => listHtml([R({ file: 'f', id: 7, ts: '2026-11-01T08:00:00Z', d: 30, w: 36, r })], { cls: 'mid', sort: 'newest', dir: 'desc', favorites: new Set(favs) }).match(/<td class="">((?:(?!<td).)*)<\/td><\/tr>/)[1];
assert.equal(sf(0, ['f']), '<span class="st-fav" title="Favourite">♥</span>');
assert.equal(sf(0, []), '–');
assert.equal(sf(2, ['f']), '★★ <span class="st-fav" title="Favourite">♥</span>');
assert.equal(sf(2, []), '★★');
// a test shot (row.test): the flask mark (an SVG in the ♥'s line style, no emoji) in the same cell, also unrated; and on the phone card
const testRow = { ...R({ file: 'f', id: 7, ts: '2026-11-01T08:00:00Z', d: 30, w: 36, r: 0 }), test: true };
const tf = favs => listHtml([testRow], { cls: 'mid', sort: 'newest', dir: 'desc', favorites: new Set(favs) }).match(/<td class="">((?:(?!<td).)*)<\/td><\/tr>/)[1];
assert.match(tf([]), /^<span class="st-test" title="Test shot" role="img" aria-label="Test shot"><svg class="gm-icon gm-icon-s"[^>]*><use href="icons\/ui\.svg#flask"\/><\/svg><\/span>$/);
assert.ok(!tf([]).includes('🧪'), 'no emoji');
assert.ok(tf(['f']).startsWith('<span class="st-fav" title="Favourite">♥</span> <span class="st-test"'));
assert.ok(listHtml([testRow], { cls: 'phone' }).includes('class="st-test"'), 'the phone card shows it');
// a test shot shows none of its note's details (coffee, dose, ratio, grind, taste) on any width; the measured yield stays; the data is not changed
const noted = { ...R({ file: 't', id: 8, ts: '2026-11-02T08:00:00Z', d: 30, w: 36, dose: 18, grind: '8.5', bal: 'sour', taste: 'jam', r: 0 }), test: true };
for (const cls of ['wide', 'mid', 'phone']) {
  const h = listHtml([noted], { cls, sort: 'newest', dir: 'desc' });
  for (const gone of ['Kirinyaga', '18 →', '1:2.00', '8.5', 'sour', 'jam']) assert.ok(!h.includes(gone), `${cls}: ${gone} hidden for a test shot`);
  assert.ok(h.includes('36.0 g'), `${cls}: the measured yield stays`);
  assert.ok(listHtml([{ ...noted, test: false }], { cls, sort: 'newest', dir: 'desc' }).includes('Kirinyaga'), `${cls}: unmarked, the details are back`);
}
assert.equal(noted.coffee, 'Kirinyaga', 'the row itself is not changed');
// the phone card's local-file marker
assert.ok(listHtml([{ key: 'local:x', file: 'x.json', id: '?', profile_name: 'P', timestamp_iso_utc: '', local: true }], { cls: 'phone' }).includes('class="st-file"'), 'a local card is marked');
assert.ok(!listHtml([rows[0]], { cls: 'phone' }).includes('class="st-file"'), 'a server card is not');
// one table for groups (Analysis' Pinned / All shots): one thead, a caption row per group (an empty group has none), cards get a caption li
const grouped = listHtml([], { cls: 'wide', sort: 'newest', dir: 'desc', ticks: true, ticked: new Set(), pins: new Set(['c']), groups: [{ caption: 'Pinned', rows: [rows[2]] }, { caption: 'All shots', rows: rows.slice(0, 2) }] });
assert.equal((grouped.match(/<table/g) || []).length, 1); assert.equal((grouped.match(/<thead/g) || []).length, 1);
assert.ok(grouped.includes('<tr class="st-group"><th scope="rowgroup" colspan="14">Pinned</th></tr>'), 'the caption spans the 12 columns, the tick and the pin');
assert.deepEqual([...grouped.matchAll(/st-group"><th[^>]*>([^<]+)|data-key="(\w)" tabindex/g)].map(m => m[1] || m[2]), ['Pinned', 'c', 'All shots', 'a', 'b']);
assert.ok(!listHtml([], { cls: 'mid', groups: [{ caption: 'Pinned', rows: [rows[0]] }, { caption: 'All shots', rows: [] }] }).includes('All shots'), 'an empty group has no caption');
assert.ok(listHtml([], { cls: 'mid', groups: [{ caption: 'Pinned', rows: [rows[0]] }] }).includes('colspan="7"'));
const gcards = listHtml([], { cls: 'phone', groups: [{ caption: 'Pinned', rows: [rows[2]] }, { caption: 'All shots', rows: rows.slice(0, 2) }] });
assert.equal((gcards.match(/<ul/g) || []).length, 1);
assert.ok(gcards.startsWith('<ul class="st-cards"><li class="st-group">Pinned</li><li class="st-card'));
assert.ok(listHtml([], { cls: 'wide', groups: [{ caption: 'Pinned', rows: [] }] }).includes('No shot matches.'));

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
assert.ok(!shotListHtml([{ ...rows[0], test: true }], { sort: 'newest' }).includes('Kirinyaga'), 'a test shows no coffee');
assert.deepEqual(shotName({ profile_name: 'Huila · Lever', coffee: 'Huila' }), { title: 'Huila', sub: 'Lever' });
assert.deepEqual(shotName({ profile_name: 'Lever', coffee: '' }), { title: 'Lever', sub: '' });
assert.ok(!signatureHtml({}).includes('path'), 'no curve: an empty box');
assert.deepEqual(shotFigures({ score: 79.6, duration_s: 30, yield_g: '36', dose_g: '18', grind: '' }).map(f => f.value), ['80', '30.0', '36.0', '1:2.00', '–']);
assert.deepEqual(shotFigures({}).map(f => f.value), ['–', '–', '–', '–', '–']);
console.log('shot-table: ok');
