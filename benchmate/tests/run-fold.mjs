// The fold helpers (web/fold.js): the pure parts. The DOM part is looked at in a browser by tests/check_folds.py.
import assert from 'node:assert/strict';
import { resolveOpen, currentAnchor } from '../web/fold.js';

// the remembered state wins over the page's default; nothing remembered means the default
assert.equal(resolveOpen(null, true), true);
assert.equal(resolveOpen(null, false), false);
assert.equal(resolveOpen(undefined, false), false);
assert.equal(resolveOpen(false, true), false);
assert.equal(resolveOpen(true, false), true);

// the section being read is the last one whose top has reached the line under the anchor bar
const tops = (...t) => t.map((top, i) => ({ id: 'abcd'[i], top }));
assert.equal(currentAnchor(tops(300, 700, 900, 1200), 100), 'a');          // none reached the line yet: the first one
assert.equal(currentAnchor(tops(-400, 80, 500, 900), 100), 'b');
assert.equal(currentAnchor(tops(-900, -500, 90, 700), 100), 'c');
assert.equal(currentAnchor(tops(-900, -500, -300, -10), 100), 'd');
// a section that is not shown (a card the page has not drawn yet) is never the current one
assert.equal(currentAnchor(tops(-400, null, 50, 800), 100), 'c');
assert.equal(currentAnchor(tops(null, 20, 600, 900), 100), 'b');
assert.equal(currentAnchor(tops(null, null), 100), null);
assert.equal(currentAnchor([], 100), null);
// two sections in one row (the same top): the first one is the one being read
assert.equal(currentAnchor(tops(50, 50, 700), 100), 'a');
assert.equal(currentAnchor(tops(-200, 50, 50), 100), 'b');
console.log('Fold test passed.');
