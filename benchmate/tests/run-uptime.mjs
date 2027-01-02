// The display uptime card (web/uptime-card.js): sessions split at local midnight, Monday weeks, months, the empty card.
import assert from 'node:assert/strict';
import { buckets, hours, cardHtml } from '../web/uptime-card.js';

const at = (...a) => new Date(...a).getTime() / 1000;
const now = new Date(2026, 11, 30, 12);                                   // a Wednesday
const sessions = [[at(2026, 10, 30, 23), at(2026, 11, 1, 1), null], [at(2026, 11, 27, 23), at(2026, 11, 28, 2), 0], [at(2026, 11, 30, 8), at(2026, 11, 30, 10), 1], [at(2026, 11, 30, 10), at(2026, 11, 30, 10, 30), 0]];

const days = buckets(sessions, 'day', now);
assert.equal(days.length, 14);
assert.deepEqual(days.slice(-4).map(d => [d.label, d.seconds]), [['27', 3600], ['28', 7200], ['29', 0], ['30', 9000]], 'split at midnight');
assert.deepEqual(buckets(sessions, 'week', now).slice(-2).map(w => [w.label, w.seconds]), [['21/12', 3600], ['28/12', 16200]], 'weeks start on Monday');
const months = buckets(sessions, 'month', now);
assert.deepEqual(months.slice(-2).map(m => [m.label, m.seconds]), [['Nov', 3600], ['Dec', 3600 + 10800 + 9000]]);
assert.equal(months[0].seconds, null, 'before the first record: not a zero');
assert.equal(hours(9000), '2.5');
assert.equal(hours(45000), '13');
assert.deepEqual([days.at(-1).awake, days.at(-1).standby, days.at(-1).unknown], [7200, 1800, 0]);
assert.match(cardHtml(sessions, 'day', now), /Today 2\.5 h<\/b>: 2 h awake, 0\.5 h standby</);
assert.match(cardHtml(sessions, 'day', now), /This month 6\.5 h<\/b>: 2 h awake, 3\.5 h standby, 1 h not known</);
assert.match(cardHtml([], 'day', now), /Nothing recorded yet/);
console.log('ok');
