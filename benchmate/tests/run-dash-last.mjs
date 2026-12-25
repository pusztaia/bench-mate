// web/dash-last.js: which shot is the last one, its head and the Recent shots tiles (strings only; the panel in a browser: tests/check_dashboard.py).
import assert from 'node:assert/strict';
import { newestShots, lastHeadHtml, recentHtml } from '../web/dash-last.js';

const row = (id, ts, o = {}) => ({ id, file: `shot-${id}.json`, timestamp_iso_utc: ts, profile_name: 'Lever', coffee: 'Huila', duration_s: 30.04, final_weight_g: 36, dose_g: 18, grind: '8', tech_score: 91, ...o });
const rows = [row(1, '2026-12-01T08:00:00Z'), row(3, '2026-12-03T08:00:00Z'), row(2, '2026-12-02T08:00:00Z'), row(4, '2026-12-04T08:00:00Z', { deleted: true }), row(5, '')];
assert.deepEqual(newestShots(rows).map(r => r.id), [3, 2, 1], 'newest first, no deleted or undated shot');
assert.deepEqual(newestShots(null), []);
const head = lastHeadHtml(row(1, '2026-12-01T08:00:00Z', { coffee: '<b>x' }));
assert.ok(head.includes('&lt;b&gt;x') && head.includes('1:2.00') && head.includes('91') && head.includes('#1'));
const test = lastHeadHtml(row(1, '2026-12-01T08:00:00Z', { test: true }));
assert.ok(!test.includes('Huila') && !test.includes('1:2.00'), 'a test shot shows none of its note');
const tiles = recentHtml([row(2, '2026-12-02T08:00:00Z', { tech_score: null }), row(1, '2026-12-01T08:00:00Z', { tech_score: 50 })]);
assert.ok(tiles.includes('href="shot-viewer.html?shot=shot-2.json"') && tiles.includes('rt-score low') && tiles.includes('>–<') && tiles.includes('30.0 s'));
console.log('dash-last: ok');
