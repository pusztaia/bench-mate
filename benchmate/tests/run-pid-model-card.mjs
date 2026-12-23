// The "Model from your heat-ups" card (web/pid-model-card.js): each phase and status says its one thing, the table shows now / model / change,
// a coefficient of 0 gives no percent, a clamped value is marked, and nothing from the data reaches the page unescaped.
import assert from 'node:assert/strict';
import { summarize } from '../web/pid-model.js';
import { modelCardHtml } from '../web/pid-model-card.js';

let seed = 3;
const noise = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5) * 2;
function curve({ L = 3, k = 1.2, tau = 8, T0 = 25, target = 93, flow = 0 } = {}) {
  const rows = []; let hp = 100;
  for (let t = 0; t <= 120; t++) {
    const x = t - L, s = x <= 0 ? 0 : x - tau * (1 - Math.exp(-x / tau)), T = Math.min(T0 + k * s, target + 1);
    if (T >= target - 6) hp = 40;
    rows.push([t, Number((T + 0.05 * noise()).toFixed(2)), target, hp, 0, flow, 0]);
  }
  return rows;
}
const rec = (over, i) => ({ samples: curve(over), started_at_utc: `2026-11-0${1 + i}T07:00:00Z` });
const PID = '58.397,1.027,249.055,0.83';

// the phases that are not a result
assert.match(modelCardHtml({ phase: 'loading', nowPid: PID }), /Reading the heat-up curves/);
assert.match(modelCardHtml({ phase: 'error', error: 'boom <b>', nowPid: PID }), /could not be read: boom &lt;b&gt;/);
assert.equal(modelCardHtml({ phase: 'idle', nowPid: PID }), '');

// ok: the three numbers, the count, the error, the chart, the table
const ok = summarize([0, 1, 2, 3].map(i => rec({ L: 3 + i * 0.1, k: 1.2 + i * 0.03 }, i)));
let html = modelCardHtml({ phase: 'done', summary: ok, nowPid: PID });
assert.match(html, /id="pidModel"/);
assert.match(html, /Model from your heat-ups/);
assert.match(html, /L <b>3\.\d s<\/b>/);
assert.match(html, /4 heat-ups used/);
assert.match(html, /<svg class="pid-model-chart"[\s\S]*<path class="meas"[\s\S]*<path class="model"/);
assert.match(html, /<th scope="row">Kp<\/th><td>58\.4<\/td><td>\d+(\.\d)?<\/td><td>\+\d+ %<\/td>/);   // now 58.4 -> the model's, in percent
assert.match(html, /<th scope="row">Kd<\/th><td>249<\/td><td>800 \(limit\)<\/td>/);                       // the clamped one is marked
assert.match(html, /compare it with the PID the machine's autotune sets/);
assert.match(html, /Nothing is written to the machine/);

// a coefficient of 0 in use: no percent, no Infinity
html = modelCardHtml({ phase: 'done', summary: ok, nowPid: '58.397,1.027,0,0' });
assert.match(html, /<th scope="row">Kd<\/th><td>0<\/td><td>800 \(limit\)<\/td><td>–<\/td>/);
assert.ok(!/Infinity|NaN/.test(html));
// no PID in use: the model's PID is shown alone
html = modelCardHtml({ phase: 'done', summary: ok, nowPid: '' });
assert.ok(/<th scope="row">Kp<\/th><td>–<\/td>/.test(html) && !/Infinity|NaN/.test(html));

// few / noisy / none: the numbers (or the reasons) but no PID table
const few = summarize([rec({}, 0), rec({}, 1)]);
html = modelCardHtml({ phase: 'done', summary: few, nowPid: PID });
assert.match(html, /2 heat-ups used/);
assert.match(html, /needs 1 more heat-up from a cold start/);
assert.ok(!/<table/.test(html));
const noisy = summarize([0.6, 1.2, 1.8, 2.4].map((k, i) => rec({ k }, i)));
html = modelCardHtml({ phase: 'done', summary: noisy, nowPid: PID });
assert.match(html, /the heat-ups disagree/);
assert.ok(!/<table/.test(html));
const none = summarize([rec({ T0: 85 }, 0), rec({ T0: 84 }, 1), rec({ flow: 1 }, 2)]);
html = modelCardHtml({ phase: 'done', summary: none, nowPid: PID });
assert.match(html, /No heat-up from a cold start could be used yet/);
assert.match(html, /2 × a warm start/);
assert.match(html, /1 × the pump was on/);
assert.ok(!/<table|<svg/.test(html));
// no curves kept at all
html = modelCardHtml({ phase: 'done', summary: summarize([]), nowPid: PID });
assert.match(html, /No heat-up curves are kept yet/);
// the skipped ones are said under a result too, in one line
html = modelCardHtml({ phase: 'done', summary: summarize([rec({}, 0), rec({ T0: 85 }, 1), rec({}, 2), rec({}, 3)]), nowPid: PID });
assert.match(html, /3 heat-ups used, 1 skipped: 1 × a warm start/);
console.log('PID model card test passed.');
