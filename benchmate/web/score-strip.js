// @ts-check
// The strip that tells how a shot went: its technical score (a lamp and a number, worked out by this app's diagnosis, not measured), the machine / puck sub-scores and the one change to try next
// (a recommendation). Shared by Shots -> Analysis (above the shot) and Shots -> Viewer (the result card above the chart). Pure: a string in the end (tests/run-score-strip.mjs).
// d = { score: number | null, tooShort: bool, notScored: string, sub: string, action: string }, exactly what the diagnosis gives; nothing is computed here.

/** The lamp of a score: good from 85, warning from 65, critical below; no score, a neutral line colour. */
import { esc } from './util.js';
export const scoreLamp = score => (score == null ? 'var(--gm-line-strong)' : score >= 85 ? 'var(--gm-good)' : score >= 65 ? 'var(--gm-warn)' : 'var(--gm-crit)');

/**
 * opts.openHref   a link "Open in Viewer →" (the Analysis strip)
 * opts.details    a "Details" button (data-act="details") that the Viewer wires to its Diagnosis card
 * opts.tags       provenance tags: the score is "calculated", the next change is "recommended" (the Viewer's result card)
 */
export function scoreStripHtml(d, opts = {}) {
  const title = d.tooShort ? 'Too short to evaluate' : d.notScored ? 'Not scored: a utility run' : 'Technical score: this app’s diagnosis, as in the Viewer';
  const next = d.tooShort ? 'Too short to evaluate' : d.notScored ? 'Not scored: a utility run' : d.action;
  const calc = opts.tags && d.score != null ? '<span class="gm-tag" data-kind="calculated">calculated</span>' : '';
  const rec = opts.tags && next && !d.tooShort && !d.notScored ? '<span class="gm-tag" data-kind="recommended">recommended</span>' : '';
  return `<span class="sc-shot"><span class="sc-label">Technical</span><span class="sc-score" title="${esc(title)}"><i style="--lamp:${scoreLamp(d.score)}"></i>${d.score == null ? '–' : d.score}</span>${calc}${d.sub ? `<span class="sc-sub">${esc(d.sub)}</span>` : ''}</span>`
    + (next ? `<span class="sc-next" title="${esc(next)}">${rec}<b>Next:</b> ${esc(next)}</span>` : '<span class="sc-next"></span>')
    + (opts.openHref ? `<a class="sc-open" href="${esc(opts.openHref)}">Open in Viewer →</a>` : '')
    + (opts.details ? '<button type="button" class="gm-btn gm-btn--sm sc-details" data-act="details">Details</button>' : '');
}
