// Diagnose -> Health and the week dots of Cleaning (web/health-view.js): each check at its part, the verdict, what is worth doing, escaping. Run by tests/run_all.py.
import assert from 'node:assert/strict';
import { partsOf, worstPart, wayHtml, partHtml, restHtml, verdictOf, todosOf, todosHtml, dipsSvg, sourceWord, weeksHtml } from '../web/health-view.js';

const NOW = Date.parse('2026-12-20T12:00:00Z');
const item = (key, severity, over = {}) => ({ key, label: key, score: 90, severity, status: 'Fine', detail: `about ${key}`, source: 'shot history', ...over });
const report = items => ({ score: 90, severity: 'good', items, tested: items.filter(x => x.score != null).length, total: items.length, historyShots: 12 });
const all = report([item('connection', 'good', { source: 'live /ws' }), item('temperature', 'good', { figure: ['+0.10', '°C off'], lows: [-1, -2, -0.5] }), item('pressure', 'good', { source: '/ws evt:status', figure: ['+0.02', 'bar at rest'] }),
  item('flow', 'good'), item('scale', 'good'), item('bbw', 'warning'), item('firmware', 'info', { latest: '1.11.0' }), item('link', 'info', { score: null, detail: 'Not <b>told</b>.' })]);
const cleaning = (over = {}) => ({ source: 'machine', backflush: { last_utc: '2026-12-10T08:00:00Z', shots_since: 12, due: false, ...over }, descaling: null });

// the parts, in the order the water meets them
let parts = partsOf(all, cleaning());
assert.deepEqual(parts.map(p => p.id), ['pump', 'sensor', 'boiler', 'group', 'scale']);
assert.equal(parts[4].level, 'warning', 'the worse of the two checks at the scale leads');
assert.equal(worstPart(parts), 'scale');
assert.equal(worstPart(partsOf(null, null)), 'boiler', 'nothing measured: the boiler, no part is called bad');
assert.equal(partsOf(null, null)[0].word, 'Not checked yet');
assert.equal(partsOf(all, null)[3].level, 'none', 'the cleaning could not be read: the group is not called clean');
assert.equal(partsOf(all, cleaning({ due: true }))[3].level, 'warning');
assert.equal(partsOf(all, cleaning({ due: null }))[3].word, 'No schedule set', 'a machine without a schedule is not called clean or due');
assert.equal((wayHtml(parts, 'boiler').match(/aria-pressed="true"/g) || []).length, 1);
assert.match(partHtml(parts[2], 400), /<svg class="dg-plot"/);
assert.match(partHtml(parts[2], 400), /class="btn gm-wide-only"[^>]*data-go="pid"/, 'no PID button on a phone');
assert.equal(dipsSvg([-1], 400), '', 'one shot is no chart');
assert.equal(sourceWord('live /ws'), 'Measured now'); assert.equal(sourceWord('/ws evt:status'), 'Measured now'); assert.equal(sourceWord('shot history'), 'From your shots');

// the rest, and the reasons, escaped
const rest = restHtml(all);
assert.match(rest, /Not measured \(1\)/); assert.match(rest, /Not &lt;b&gt;told/); assert.doesNotMatch(rest, /about temperature/, 'a check that stands at a part is not listed twice');

// the verdict
assert.equal(verdictOf(null).score, '–');
assert.equal(verdictOf(all).title, 'One part needs a look'); assert.match(verdictOf(all).text, /Look at: bbw\./);
assert.equal(verdictOf(report([item('flow', 'good')])).title, 'Your machine is in good health');
const offline = report([item('connection', 'critical', { score: 0, detail: 'No route.' })]);
assert.equal(verdictOf(offline).score, '–', 'a machine that does not answer has no score'); assert.equal(verdictOf(offline).text, 'No route.');

// worth doing
const names = (s, now = NOW) => todosOf(s, now).map(t => t.title);
assert.deepEqual(names({}), [], 'nothing known: nothing advised');
assert.deepEqual(names({ report: all, cleaning: cleaning(), backups: [{}] }), ['Update the firmware']);
assert.deepEqual(names({ cleaning: cleaning({ due: true }), backups: [] }), ['Backflush', 'Back up the machine']);
assert.deepEqual(names({ cleaning: cleaning({ due: null }) }), [], 'no schedule: ten days is not yet two weeks');
assert.deepEqual(names({ cleaning: cleaning({ due: null }) }, NOW + 5 * 86400000), ['Backflush']);
assert.match(todosHtml([]), /Nothing right now/);

// the week dots: only the shots after the last backflush, no backflush runs, no deleted ones
const at = (iso, over = {}) => ({ timestamp_iso_utc: iso, profile_name: 'Turbo', ...over });
const weeks = weeksHtml([at('2026-12-09T09:00:00Z'), at('2026-12-11T09:00:00Z'), at('2026-12-12T09:00:00Z', { deleted: true }), at('2026-12-15T09:00:00Z'), at('2026-12-16T09:00:00Z'), at('2026-12-16T10:00:00Z', { profile_id: 'flush' })], '2026-12-10T08:00:00Z');
assert.equal((weeks.match(/<i><\/i>/g) || []).length, 3); assert.equal((weeks.match(/cl-week"/g) || []).length, 2);
assert.equal(weeksHtml([at('2026-12-11T09:00:00Z')], null), '');
console.log('health view: ok');
