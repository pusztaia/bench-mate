// The connection log card (web/link-events-card.js): the summary sentence, the time, an event's text for each kind, escaping, the empty card.
import assert from 'node:assert/strict';
import { when, summaryLine, eventHtml, cardHtml, daysHtml, linkLine } from '../web/link-events-card.js';

const now = new Date('2026-11-18T12:00:00');
assert.equal(summaryLine({ gap: 0, stale: 0, drop: 0, lag: 0 }, 3), 'No silence of 3 s or more in the last 24 hours.');
assert.match(summaryLine({ gap: 2, machine: 1, app: 1, longest_s: 5.6, stale: 1, drop: 0, lag: 3 }, 3), /2 silences of 3 s or more \(1 the machine's, 1 with BenchMate held up too\), the longest 5.6 s; 1 reconnect after a silence; 3 hold-ups of BenchMate/);
assert.equal(when('not a date', now), '');
assert.match(when('2026-11-18T09:05:07', now), /^09:05:07$/, 'today: the time with seconds');
assert.match(when('2026-11-17T09:05:07', now), /^17 Nov 09:05$/, 'another day: the date and hh:mm');

const machine = eventHtml({ at: '2026-11-18T11:00:00', kind: 'gap', seconds: 5.6, cause: 'machine', requests: ['3× in /api/shots/*', '1× out /api/settings'] }, now);
assert.match(machine, /The machine was silent for 5.6 s/);
assert.match(machine, /BenchMate was running normally/);
assert.match(machine, /Asked at that time: 3× in \/api\/shots\/\*, 1× out \/api\/settings/);
const app = eventHtml({ at: '2026-11-18T11:00:00', kind: 'gap', seconds: 4, cause: 'app' }, now);
assert.match(app, /No data for 4 s, while BenchMate itself was held up/);
assert.ok(app.includes('le-app'));
assert.doesNotMatch(app, /Asked at that time/);
assert.match(eventHtml({ at: '2026-11-18T11:00:00', kind: 'stale', seconds: 10 }, now), /Reconnected after 10 s of silence/);
assert.match(eventHtml({ at: '2026-11-18T11:00:00', kind: 'drop', detail: 'OSError at machine_ws.py:319' }, now), /closed by itself[\s\S]*OSError at machine_ws.py:319/);
assert.match(eventHtml({ at: '2026-11-18T11:00:00', kind: 'lag', seconds: 1.4 }, now), /held up for 1.4 s/);
assert.equal(eventHtml({ at: '2026-11-18T11:00:00', kind: 'something-new' }, now), '', 'an unknown kind is left out');
// nothing from the log is put into the page unescaped
const evil = eventHtml({ at: '2026-11-18T11:00:00', kind: 'drop', detail: '<img src=x onerror=alert(1)>', requests: ['<b>x</b>'] }, now);
assert.ok(!evil.includes('<img') && !evil.includes('<b>x'), evil);
// the card
const empty = cardHtml({ events: [], summary: { gap: 0 }, gap_s: 3 }, now);
assert.match(empty, /Nothing to show/);
assert.match(empty, /No silence of 3 s or more/);
const full = cardHtml({ events: [{ at: '2026-11-18T11:00:00', kind: 'gap', seconds: 5, cause: 'machine' }], summary: { gap: 1, machine: 1, app: 0, longest_s: 5 }, gap_s: 3 }, now);
assert.match(full, /<ul class="le-list">/);
assert.match(full, /le-refresh/);
// a bar per day, the last 14; a lag is no interruption; a full log does not claim a quiet day it no longer covers
const noon = new Date(2026, 11, 20, 12), ev = (d, kind = 'gap') => ({ at: new Date(2026, 11, d, 9).toISOString(), kind });
const days = daysHtml([ev(20), ev(20), ev(18), ev(18, 'lag'), ev(1)], noon);
assert.equal((days.match(/<i /g) || []).length, 14); assert.match(days, /3 interruptions in the last 14 days, 2 today/); assert.equal(daysHtml([], noon), '');
assert.match(daysHtml(Array.from({ length: 300 }, () => ev(19)), noon), /<em>–<\/em>/);
console.log('link-events card: ok');

// the controller link of firmware 1.10.0 next to an event
assert.equal(linkLine(null), '');
assert.equal(linkLine({}), '');
assert.equal(linkLine({ link: 'ble', rssi_dbm: -52, latency_ms: 152, latency_before_ms: 40, resent: 3 }), 'Controller link: Bluetooth, -52 dBm, 152 ms (40 ms before), 3 frames resent while it was quiet');
assert.equal(linkLine({ link: 'uart', latency_ms: 3, latency_before_ms: 3, resent: 0 }), 'Controller link: wired (UART), 3 ms', 'nothing is said about zero resends or an unchanged latency');
assert.equal(linkLine({ link: 'none' }), 'Controller link: not connected');
const withLink = eventHtml({ at: '2026-11-18T11:00:00', kind: 'gap', seconds: 5.6, cause: 'machine', link: { link: 'ble', rssi_dbm: -81, latency_ms: 480, resent: 9 } }, now);
assert.match(withLink, /Controller link: Bluetooth, -81 dBm, 480 ms, 9 frames resent while it was quiet/);
assert.doesNotMatch(eventHtml({ at: '2026-11-18T11:00:00', kind: 'gap', seconds: 5, cause: 'machine' }, now), /Controller link/, 'an event without link data shows no line');
const evilLink = eventHtml({ at: '2026-11-18T11:00:00', kind: 'drop', detail: 'x', link: { link: '<b>x</b>' } }, now);
assert.ok(!evilLink.includes('<b>x'), 'the link text is escaped');
console.log('link-events card link line: ok');
