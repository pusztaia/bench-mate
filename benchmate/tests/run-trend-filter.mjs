// The Trends card's choices (web/trend-filter.js): the "Last N" list in order, the profiles to filter by, which shots the trend shows and which the library loads for it.
import assert from 'node:assert/strict';
import { TREND_LIMITS, limitValue, limitFrom, profileChoices, pickTrendShots, rowsToLoad } from '../web/trend-filter.js';

assert.deepEqual(TREND_LIMITS.map(l => l[0]), ['10', '20', '40', 'all'], 'in order: 10, 20, 40, all');
assert.deepEqual(TREND_LIMITS.map(l => l[1]), ['Last 10', 'Last 20', 'Last 40', 'All']);
assert.equal(limitValue(Infinity), 'all'); assert.equal(limitValue(20), '20');
assert.equal(limitFrom('all'), Infinity); assert.equal(limitFrom('40'), 40); assert.equal(limitFrom('junk'), 20);

const row = (id, profile, t, extra = {}) => ({ file: `shot-${id}.json`, id, profile_name: profile, timestamp_iso_utc: t, ...extra });
const rows = [row(1, 'Modern Sweet', '2026-11-01T08:00:00Z'), row(2, 'Kirinyaga', '2026-11-02T08:00:00Z'), row(3, 'Modern Sweet', '2026-11-03T08:00:00Z'), row(4, 'Modern Sweet', '2026-11-04T08:00:00Z', { deleted: true }),
  row(5, 'Ethiopia Scale V2', '2026-11-05T08:00:00Z'), row(6, null, '2026-11-06T08:00:00Z'), row(7, 'Modern Sweet', '2026-11-07T08:00:00Z')];
assert.deepEqual(profileChoices(rows, []), [{ name: 'Ethiopia Scale V2', count: 1 }, { name: 'Kirinyaga', count: 1 }, { name: 'Modern Sweet', count: 3 }], 'alphabetical; a deleted shot and a shot with no profile are not counted');
assert.deepEqual(profileChoices([], [{ shot: { profile_name: 'Opened here' } }, { shot: {} }]), [{ name: 'Opened here', count: 1 }], 'a shot opened from a file is offered too');
assert.deepEqual(profileChoices(null, null), []);

const shot = (id, profile, t) => ({ shot: { id, profile_name: profile, timestamp_iso_utc: t } });
const shots = [shot(7, 'Modern Sweet', '2026-11-07T08:00:00Z'), shot(1, 'Modern Sweet', '2026-11-01T08:00:00Z'), shot(2, 'Kirinyaga', '2026-11-02T08:00:00Z'), shot(3, 'Modern Sweet', '2026-11-03T08:00:00Z')];
assert.deepEqual(pickTrendShots(shots, '', Infinity).map(s => s.shot.id), [1, 2, 3, 7], 'oldest first');
assert.deepEqual(pickTrendShots(shots, 'Modern Sweet', Infinity).map(s => s.shot.id), [1, 3, 7], 'one profile');
assert.deepEqual(pickTrendShots(shots, 'Modern Sweet', 2).map(s => s.shot.id), [3, 7], 'the newest two of that profile');
assert.deepEqual(pickTrendShots(shots, '', 10).map(s => s.shot.id), [1, 2, 3, 7]);
assert.deepEqual(pickTrendShots(shots, 'Nope', 10), []);
assert.deepEqual(pickTrendShots(null, '', 10), []);
assert.equal(shots[0].shot.id, 7, 'the input is not reordered');

assert.deepEqual(rowsToLoad(rows, '', 3).map(r => r.id), [5, 6, 7], 'the newest three, not the deleted one');
assert.deepEqual(rowsToLoad(rows, 'Modern Sweet', 2).map(r => r.id), [3, 7], 'of a profile: its newest two');
assert.deepEqual(rowsToLoad(rows, 'Modern Sweet', Infinity).map(r => r.id), [1, 3, 7]);
assert.deepEqual(rowsToLoad(undefined, '', 5), []);
console.log('Trend filter test passed.');
