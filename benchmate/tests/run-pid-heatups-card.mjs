// The "Last 20 heat-ups" card (web/pid-heatups-card.js): the newest 20 first, one row each with the PID in effect, a row opens its curve (or says why
// there is none), cool-downs show no overshoot, and nothing from the data reaches the page unescaped.
import assert from 'node:assert/strict';
import { heatupsCardHtml, curveSvg, compareSvg, pidShort, HEATUPS_SHOWN, COMPARE_MAX } from '../web/pid-heatups-card.js';

const heat = (i, over = {}) => ({ started_at_utc: `2026-12-${String(1 + (i % 28)).padStart(2, '0')}T07:${String(i).padStart(2, '0')}:00Z`, target_c: 94, start_c: 25, overshoot_c: 0.8, settle_s: 40, total_s: 130,
  hp_saturated_s: 90, rest: { p2p: 1.4 }, pid: '58.397,1.027,249.055,0.83', ...over });
const many = Array.from({ length: 25 }, (_, i) => heat(i));
const when = iso => `W:${iso.slice(5, 16)}`;
const curve = (h, n = 60) => ({ columns: ['t_s', 'ct', 'tt', 'hp', 'pw', 'fl', 'pr'], target_c: 94, started_at_utc: h.started_at_utc,
  samples: Array.from({ length: n }, (_, t) => [t, 25 + t, 94, t < 50 ? 100 : 20, 0, 0, 0]) });

// the PID, short and in full
assert.deepEqual(pidShort('58.397,1.027,249.055,0.83'), { short: '58.4 · 1.03 · 249', full: 'Kp 58.4 · Ki 1.03 · Kd 249 · Kff 0.83' });
assert.equal(pidShort('nonsense'), null);
assert.equal(pidShort(null), null);

// nothing yet
let html = heatupsCardHtml({ heatups: [], curves: new Map(), phase: 'done' });
assert.match(html, /id="pidHeatups"/);
assert.match(html, /No heat-up is kept yet/);
assert.ok(!/<table/.test(html));

// the newest 20 of 25, newest first
html = heatupsCardHtml({ heatups: many, curves: new Map(), phase: 'done', when });
assert.equal(HEATUPS_SHOWN, 20);
assert.match(html, /<summary>Last 20 heat-ups<\/summary>/);
assert.equal((html.match(/data-heat="/g) || []).length, 20);
assert.ok(html.indexOf(esc(many[24].started_at_utc)) < html.indexOf(esc(many[5].started_at_utc)), 'newest first');
assert.ok(!html.includes(many[4].started_at_utc), 'the 5 oldest are left out');
assert.match(html, /<td title="Kp 58\.4 · Ki 1\.03 · Kd 249 · Kff 0\.83">58\.4 · 1\.03 · 249<\/td><td>25 → 94 °C<\/td><td>0\.8 °C<\/td><td>40 s<\/td><td>130 s<\/td><td>90 s<\/td><td>1\.4 °C<\/td>/);
assert.ok(!/aria-expanded="true"|pid-heat-curve/.test(html), 'closed: no curve');
assert.ok(!/ open>/.test(html.split('<summary>')[0]), 'folded until opened');
assert.match(heatupsCardHtml({ heatups: many, curves: new Map(), phase: 'done', open: true }), /<details class="pid-heat" id="pidHeatups" open>/);
assert.match(html, /Nothing here is written to the machine/);
assert.ok(!/Infinity|NaN|undefined/.test(html));
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }

// a row opened: its curve follows the row, and only that one
const h = many[24];
html = heatupsCardHtml({ heatups: many, curves: new Map([[h.started_at_utc, curve(h)]]), phase: 'done', selected: h.started_at_utc, when });
assert.equal((html.match(/pid-heat-curve/g) || []).length, 1);
assert.match(html, /aria-expanded="true"/);
assert.match(html, /<svg class="pid-heat-chart"[\s\S]*<path class="target"[\s\S]*<path class="meas"[\s\S]*<path class="heater"/);
assert.match(html, /W:12-25T07:24/);   // the page's own time format is used

// no curve: the reason depends on the phase
const none = phase => heatupsCardHtml({ heatups: many, curves: new Map(), phase, error: 'boom <b>', selected: h.started_at_utc });
assert.match(none('done'), /No curve is kept for this heat-up/);
assert.match(none('loading'), /Reading the heat-up curves/);
assert.match(none('error'), /could not be read: boom &lt;b&gt;/);
// a curve too short to draw
assert.match(heatupsCardHtml({ heatups: many, curves: new Map([[h.started_at_utc, curve(h, 1)]]), phase: 'done', selected: h.started_at_utc }), /too short to draw/);

// a cool-down (steam back to brew) has no overshoot, settle or full power to read
html = heatupsCardHtml({ heatups: [heat(1, { start_c: 120, target_c: 94, overshoot_c: 0, settle_s: 0, hp_saturated_s: 0 })], curves: new Map(), phase: 'done' });
assert.match(html, /cool-down/);
assert.match(html, /120 → 94 °C<\/td><td>–<\/td><td>–<\/td><td>130 s<\/td><td>–<\/td>/);

// missing numbers are a dash, never NaN; a PID that is no PID is a dash too
html = heatupsCardHtml({ heatups: [heat(2, { overshoot_c: null, settle_s: undefined, rest: undefined, pid: 'x' })], curves: new Map(), phase: 'done' });
assert.match(html, /<td>–<\/td><td>25 → 94 °C<\/td><td>–<\/td><td>–<\/td><td>130 s<\/td><td>90 s<\/td><td>–<\/td>/);
assert.ok(!/NaN|Infinity|undefined/.test(html));

// nothing from the data reaches the page unescaped
html = heatupsCardHtml({ heatups: [heat(3, { started_at_utc: '2026-12-01T07:00:00Z"><script>alert(1)</script>' })], curves: new Map(), phase: 'done' });
assert.ok(!/<script>/.test(html));

// the chart itself: a column order other than the default is read by name; no temperature column, no chart
const swapped = { columns: ['t_s', 'tt', 'ct', 'hp'], samples: [[0, 94, 25, 100], [10, 94, 40, 100], [20, 94, 60, 80]] };
assert.match(curveSvg(swapped), /aria-label="Temperature of the heat-up, 25 to 94 °C over 20 s/);
assert.equal(curveSvg({ columns: ['t_s', 'tt'], samples: [[0, 94], [1, 94]] }), null);
assert.equal(curveSvg(null), null);
assert.equal(curveSvg({ samples: [[0, 25, 94, 100]] }), null);
assert.ok(!/NaN/.test(curveSvg({ samples: [[0, 25, 94, 100], [0, 25, 94, 100]] })), 'a flat, zero-length curve does not divide by zero');

// comparing (1.6.9): a tick per row, the bar, the chart of the ticked ones with a colour each, the legend, the limit of four
html = heatupsCardHtml({ heatups: many, curves: new Map(), phase: 'done', when });
assert.equal((html.match(/data-cmp="/g) || []).length, 20);
assert.match(html, /data-cmp-open[^>]*disabled/);
assert.ok(!html.includes('id="pidCompare"') && !html.includes('data-cmp-clear'));
const ids = many.slice(-4).map(h => h.started_at_utc);
const curves = new Map(many.slice(-4).map(h => [h.started_at_utc, curve(h)]));
html = heatupsCardHtml({ heatups: many, curves, phase: 'done', when, compare: ids.slice(0, 2), comparing: true });
assert.match(html, /id="pidCompare"/);
assert.equal((html.match(/class="c\d meas"/g) || []).length, 2);
assert.equal((html.match(/class="c\d target"/g) || []).length, 2);
assert.equal((html.match(/class="c\d heater"/g) || []).length, 2);
assert.equal((html.match(/class="pid-cmp-sw c\d"/g) || []).length, 2);
assert.match(html, /data-cmp-clear/);
assert.match(html, /aria-expanded="true"/);
assert.ok(!/data-cmp="[^"]*"[^>]*disabled/.test(html), 'two ticked: nothing is locked');
html = heatupsCardHtml({ heatups: many, curves, phase: 'done', when, compare: ids, comparing: true });
assert.equal(COMPARE_MAX, 4);
assert.equal((html.match(/class="c\d meas"/g) || []).length, 4);
assert.equal((html.match(/data-cmp="[^"]*"(?![^>]*checked)[^>]*disabled/g) || []).length, 16, 'four ticked: the other sixteen are locked');
// not comparing yet (one ticked, or the panel closed): no chart; the order of the legend is the order of the ticks
assert.ok(!heatupsCardHtml({ heatups: many, curves, phase: 'done', when, compare: ids.slice(0, 1), comparing: true }).includes('id="pidCompare"'));
assert.ok(!heatupsCardHtml({ heatups: many, curves, phase: 'done', when, compare: ids, comparing: false }).includes('id="pidCompare"'));
html = heatupsCardHtml({ heatups: many, curves, phase: 'done', when, compare: [ids[1], ids[0]], comparing: true });
assert.ok(html.indexOf('class="pid-cmp-sw c1"') < html.indexOf(`W:${ids[1].slice(5, 16)}`) && html.indexOf(`W:${ids[1].slice(5, 16)}`) < html.indexOf(`W:${ids[0].slice(5, 16)}`), 'tick order');
// a ticked heat-up without a curve is named, the others are drawn; none drawable: the sentence
const partial = new Map([[ids[0], curves.get(ids[0])]]);
html = heatupsCardHtml({ heatups: many, curves: partial, phase: 'done', when, compare: ids.slice(0, 2), comparing: true });
assert.equal((html.match(/class="c\d meas"/g) || []).length, 1);
assert.match(html, /no curve kept/);
html = heatupsCardHtml({ heatups: many, curves: new Map(), phase: 'done', when, compare: ids.slice(0, 2), comparing: true });
assert.match(html, /None of the ticked heat-ups has a curve/);
assert.equal(compareSvg([{ n: 1, rec: undefined }]), null);
assert.ok(compareSvg([{ n: 1, rec: curve(many[0]) }, { n: 2, rec: curve(many[1], 121) }]).includes('120 s'), 'the axis is the longest one');
console.log('PID heat-ups card test passed.');
