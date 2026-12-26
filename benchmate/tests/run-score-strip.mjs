// The score strip (web/score-strip.js), the Viewer's result card: lamps, wording, escaping.
import assert from 'node:assert/strict';
import { scoreStripHtml, scoreLamp } from '../web/score-strip.js';

assert.equal(scoreLamp(100), 'var(--gm-good)'); assert.equal(scoreLamp(85), 'var(--gm-good)'); assert.equal(scoreLamp(84.9), 'var(--gm-warn)');
assert.equal(scoreLamp(65), 'var(--gm-warn)'); assert.equal(scoreLamp(64), 'var(--gm-crit)'); assert.equal(scoreLamp(0), 'var(--gm-crit)');
assert.equal(scoreLamp(null), 'var(--gm-line-strong)'); assert.equal(scoreLamp(undefined), 'var(--gm-line-strong)');

const cases = [
  { score: 100, tooShort: false, notScored: '', sub: 'Machine 70/70 · Puck 29.7/30', action: 'Try one small step finer' },
  { score: 72, tooShort: false, notScored: '', sub: '', action: 'Shorten the pre-infusion <by> 1 s & "recheck"' },
  { score: 40, tooShort: false, notScored: '', sub: 'Machine 30/70 · Puck 10/30', action: '' },
  { score: null, tooShort: true, notScored: '', sub: '', action: 'ignored' },
  { score: null, tooShort: false, notScored: 'utility', sub: '', action: 'ignored' },
];
const plain = cases.map(d => scoreStripHtml(d));
assert.ok(plain[0].includes('--lamp:var(--gm-good)') && plain[0].includes('Machine 70/70 · Puck 29.7/30') && plain[0].includes('<b>Next:</b> Try one small step finer'));
assert.ok(plain[1].includes('&lt;by&gt;') && plain[1].includes('&quot;recheck&quot;') && !plain[2].includes('<b>Next:</b>'));
assert.ok(plain[3].includes('Too short to evaluate') && plain[4].includes('Not scored: a utility run') && !plain.join('').includes('ignored'));

// the Viewer's result card: tags and a Details button
const card = scoreStripHtml(cases[0], { tags: true, details: true });
assert.ok(card.includes('<span class="gm-tag" data-kind="calculated">calculated</span>') && card.includes('<span class="gm-tag" data-kind="recommended">recommended</span>'));
assert.ok(card.includes('data-act="details">Details</button>'));
assert.ok(card.indexOf('calculated') < card.indexOf('sc-sub') && card.indexOf('recommended') < card.indexOf('<b>Next:</b>'), 'each tag sits by what it labels');
// no tags without a score or a recommendation; a utility run and a too-short shot carry none
assert.ok(!scoreStripHtml(cases[3], { tags: true }).includes('gm-tag') && !scoreStripHtml(cases[4], { tags: true }).includes('gm-tag'));
assert.ok(!scoreStripHtml(cases[2], { tags: true }).includes('recommended') && scoreStripHtml(cases[2], { tags: true }).includes('calculated'));
// text is never HTML
const evil = scoreStripHtml({ score: 50, sub: '<img src=x>', action: '<script>x</script>' }, { tags: true });
assert.ok(!evil.includes('<img') && !evil.includes('<script>'));
assert.ok(scoreStripHtml({ score: 50, action: 'a' }).includes('<span class="sc-sub">') === false, 'no sub-score: no empty span');
console.log('score-strip: ok');
