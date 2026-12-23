// @ts-check
// The card that floats beside the pointer on a shot chart (Shot Viewer and Analysis): the time, the phase, why the phase ends, and the figures
// under the pointer, grouped, each with its small pictogram in the curve's colour. Pure HTML builders and one positioning helper; the page decides
// what goes in. Styles are in theme.css (.gm-ro*), colours are tokens only.
import { pictogram } from './viewer/icons.js';
import { esc } from './util.js';


/**
 * { title, subtitle, notice: { icon, label, detail } | null, groups: [[{ icon, color, label, value, unit }]] } -> the card's inner HTML.
 * A row without a value (null) is left out; a group with no rows is left out.
 */
export function readoutCardHtml({ title, subtitle = '', notice = null, groups = [] }) {
  const rows = group => group.filter(r => r.value !== null && r.value !== undefined && r.value !== '').map(r =>
    `<div class="gm-ro-row" style="--c:${esc(r.color || 'var(--gm-muted)')}"><span class="gm-ro-ic">${pictogram(r.icon, 18)}</span><span class="gm-ro-l">${esc(r.label)}:</span> <b>${esc(r.value)}</b>${r.unit ? ` ${esc(r.unit)}` : ''}</div>`).join('');
  const body = groups.map(rows).filter(Boolean).map(g => `<div class="gm-ro-group">${g}</div>`).join('');
  return `<div class="gm-ro-title">${esc(title)}</div>${subtitle ? `<div class="gm-ro-sub">${esc(subtitle)}</div>` : ''}`
    + (notice ? `<div class="gm-ro-notice"><span class="gm-ro-ic">${pictogram(notice.icon, 18)}</span><b>${esc(notice.label)}</b>${notice.detail ? ` <span>${esc(notice.detail)}</span>` : ''}</div>` : '')
    + body;
}

/**
 * Put the card (an absolutely positioned element inside `card.offsetParent`) beside the pointer: to its right, or to its left when there is no
 * room, and inside the parent vertically. `clientX/clientY` are the pointer's viewport coordinates.
 */
export function placeCard(card, clientX, clientY) {
  card.hidden = false;   // (a hidden element has no offsetParent)
  const host = card.offsetParent;
  if (!host) return;
  const box = host.getBoundingClientRect();
  const x = clientX - box.left, y = clientY - box.top, w = card.offsetWidth, h = card.offsetHeight, gap = 16;
  let left = x + gap;
  if (left + w > box.width - 4) left = x - w - gap;
  left = Math.max(4, Math.min(left, box.width - w - 4));
  let top = y - h / 2;
  top = Math.max(4, Math.min(top, box.height - h - 4));
  card.style.left = `${Math.round(left)}px`;
  card.style.top = `${Math.round(top)}px`;
}

export const hideCard = card => { card.hidden = true; card.innerHTML = ''; };
