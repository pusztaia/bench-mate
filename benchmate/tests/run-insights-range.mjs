// The score trend's y range (web/insights-engine.js scoreRange): it follows the data instead of a fixed 60..100.
import assert from 'node:assert/strict';
import { scoreRange } from '../web/insights-engine.js';
assert.deepEqual(scoreRange([100, 100, 100]), [80, 100], 'all perfect: 80..100, so a dip would show');
assert.deepEqual(scoreRange([72, 95, 88]), [60, 100]);
assert.deepEqual(scoreRange([40, 100]), [30, 100]);
assert.deepEqual(scoreRange([20, 60, 100]), [10, 100], 'stars and technical scores together');
assert.deepEqual(scoreRange([0, 3]), [0, 20], 'never below 0, at least 20 wide');
assert.deepEqual(scoreRange([50]), [40, 60]);
assert.deepEqual(scoreRange([]), [0, 100]); assert.deepEqual(scoreRange(undefined), [0, 100]); assert.deepEqual(scoreRange([NaN, null]), [0, 100]);
for (const v of [[1, 99], [100], [0], [64.2, 66.1], [91, 99, 100]]) { const [lo, hi] = scoreRange(v); assert.ok(lo >= 0 && hi <= 100 && hi - lo >= 20 && lo % 10 === 0 && hi % 10 === 0 && Math.min(...v) >= lo && Math.max(...v) <= hi, JSON.stringify(v)); }
console.log('insights-range: ok');
