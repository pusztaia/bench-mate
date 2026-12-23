// The score strip (web/score-strip.js), shared by Analysis and the Viewer's result card: lamps, wording, escaping, and the Analysis markup unchanged byte for byte.
import assert from 'node:assert/strict';
import { scoreStripHtml, scoreLamp } from '../web/score-strip.js';

assert.equal(scoreLamp(100), 'var(--gm-good)'); assert.equal(scoreLamp(85), 'var(--gm-good)'); assert.equal(scoreLamp(84.9), 'var(--gm-warn)');
assert.equal(scoreLamp(65), 'var(--gm-warn)'); assert.equal(scoreLamp(64), 'var(--gm-crit)'); assert.equal(scoreLamp(0), 'var(--gm-crit)');
assert.equal(scoreLamp(null), 'var(--gm-line-strong)'); assert.equal(scoreLamp(undefined), 'var(--gm-line-strong)');

// the Analysis strip as it was written inline in analysis-page.js (reference copy of the old code)
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const oldAnalysis = (d, id) => {
  const lamp = d.score == null ? 'var(--gm-line-strong)' : d.score >= 85 ? 'var(--gm-good)' : d.score >= 65 ? 'var(--gm-warn)' : 'var(--gm-crit)';
  const title = d.tooShort ? 'Too short to evaluate' : d.notScored ? 'Not scored: a utility run' : 'Technical score: this app’s diagnosis, as in the Viewer';
  const next = d.tooShort ? 'Too short to evaluate' : d.notScored ? 'Not scored: a utility run' : d.action;
  return `<span class="sc-shot"><span class="sc-label">Technical</span><span class="sc-score" title="${esc(title)}"><i style="--lamp:${lamp}"></i>${d.score == null ? '–' : d.score}</span>${d.sub ? `<span class="sc-sub">${esc(d.sub)}</span>` : ''}</span>`
    + (next ? `<span class="sc-next" title="${esc(next)}"><b>Next:</b> ${esc(next)}</span>` : '<span class="sc-next"></span>')
    + `<a class="sc-open" href="shot-viewer.html?shot=${encodeURIComponent(id ?? '')}">Open in Viewer →</a>`;
};
const cases = [
  { score: 100, tooShort: false, notScored: '', sub: 'Machine 70/70 · Puck 29.7/30', action: 'Try one small step finer' },
  { score: 72, tooShort: false, notScored: '', sub: '', action: 'Shorten the pre-infusion <by> 1 s & "recheck"' },
  { score: 40, tooShort: false, notScored: '', sub: 'Machine 30/70 · Puck 10/30', action: '' },
  { score: null, tooShort: true, notScored: '', sub: '', action: 'ignored' },
  { score: null, tooShort: false, notScored: 'utility', sub: '', action: 'ignored' },
];
for (const d of cases) for (const id of [257, '', undefined, 'a b']) {
  assert.equal(scoreStripHtml(d, { openHref: `shot-viewer.html?shot=${encodeURIComponent(id ?? '')}` }), oldAnalysis(d, id), JSON.stringify(d));
}

// the Viewer's result card: tags and a Details button, no link
const card = scoreStripHtml(cases[0], { tags: true, details: true });
assert.ok(card.includes('<span class="gm-tag" data-kind="calculated">calculated</span>') && card.includes('<span class="gm-tag" data-kind="recommended">recommended</span>'));
assert.ok(card.includes('data-act="details">Details</button>') && !card.includes('sc-open'));
assert.ok(card.indexOf('calculated') < card.indexOf('sc-sub') && card.indexOf('recommended') < card.indexOf('<b>Next:</b>'), 'each tag sits by what it labels');
// no tags without a score or a recommendation; a utility run and a too-short shot carry none
assert.ok(!scoreStripHtml(cases[3], { tags: true }).includes('gm-tag') && !scoreStripHtml(cases[4], { tags: true }).includes('gm-tag'));
assert.ok(!scoreStripHtml(cases[2], { tags: true }).includes('recommended') && scoreStripHtml(cases[2], { tags: true }).includes('calculated'));
// text is never HTML
const evil = scoreStripHtml({ score: 50, sub: '<img src=x>', action: '<script>x</script>' }, { tags: true });
assert.ok(!evil.includes('<img') && !evil.includes('<script>'));
assert.ok(scoreStripHtml({ score: 50, action: 'a' }).includes('<span class="sc-sub">') === false, 'no sub-score: no empty span');
console.log('score-strip: ok');
