// @ts-check
// Diagnose -> Health: how long the machine's display was powered on, awake and in standby, per day, week (from Monday) or month, in the browser's time zone.
// Reads this server's /api/uptime (data/uptime.json); it asks the machine for nothing.
import { esc, api } from './util.js';

const COUNT = { day: 14, week: 12, month: 12 };

/** Start of the period `back` periods before the one `now` is in (negative: after it). */
function startOf(unit, now, back) {
  const y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
  if (unit === 'month') return new Date(y, m - back, 1);
  if (unit === 'week') return new Date(y, m, d - (now.getDay() + 6) % 7 - 7 * back);
  return new Date(y, m, d - back);
}

function label(unit, d) {
  if (unit === 'month') return d.toLocaleDateString('en-GB', { month: 'short' });
  if (unit === 'week') return `${d.getDate()}/${d.getMonth() + 1}`;
  return String(d.getDate());
}

const PARTS = /** @type {const} */ ([['awake', 'awake', 1], ['standby', 'standby', 0], ['unknown', 'not known', null]]);

/** The last periods, oldest first: {label, seconds, awake, standby, unknown}; seconds is null for a period that ended before the first record. */
export function buckets(sessions, unit, now = new Date()) {
  const first = sessions.length ? sessions[0][0] * 1000 : Infinity;
  return Array.from({ length: COUNT[unit] }, (_, i) => {
    const back = COUNT[unit] - 1 - i, from = startOf(unit, now, back), a = from.getTime(), b = startOf(unit, now, back - 1).getTime();
    const sum = { awake: 0, standby: 0, unknown: 0 };
    for (const [s, e, state] of sessions) sum[state === 1 ? 'awake' : state === 0 ? 'standby' : 'unknown'] += Math.max(0, Math.min(e * 1000, b) - Math.max(s * 1000, a)) / 1000;
    return { label: label(unit, from), seconds: b <= first ? null : sum.awake + sum.standby + sum.unknown, ...sum };
  });
}

/** 9000 -> "2.5", 45000 -> "13". */
export const hours = s => (s < 36000 ? String(Math.round(s / 360) / 10) : String(Math.round(s / 3600)));

/** "2.5 h awake, 5 h standby" (and what is not known, when there is any). */
const split = x => PARTS.filter(([key]) => key !== 'unknown' || x.unknown >= 180).map(([key, word]) => `${hours(x[key])} h ${word}`).join(', ');

export function cardHtml(sessions, unit, now = new Date()) {
  if (!sessions.length) return '<p class="le-none">Nothing recorded yet: the time is counted while BenchMate is connected to the machine.</p>';
  const sums = [['day', 'Today'], ['week', 'This week'], ['month', 'This month']].map(([u, word]) => {
    const x = buckets(sessions, u, now)[COUNT[u] - 1];
    return `<p class="le-sum"><b>${word} ${hours(x.seconds || 0)} h</b>: ${split(x)}</p>`;
  }).join('');
  const list = buckets(sessions, unit, now), max = Math.max(1, ...list.map(x => x.seconds || 0));
  const alt = list.filter(x => x.seconds != null).map(x => `${x.label}: ${hours(x.seconds || 0)} h (${split(x)})`).join('; ');
  const bar = x => `<i style="height:${Math.round((x.seconds || 0) / max * 70)}px">${PARTS.map(([key]) => (x[key] ? `<b class="up-${key}" style="flex-grow:${Math.round(x[key])}"></b>` : '')).join('')}</i>`;
  return sums
    + `<div class="le-days" role="img" aria-label="${esc(`Hours per ${unit}: ${alt}`)}">${list.map(x => `<div><em>${x.seconds == null ? '–' : x.seconds ? hours(x.seconds) : ''}</em>${bar(x)}<span>${esc(x.label)}</span></div>`).join('')}</div>`
    + `<p class="up-key">${PARTS.map(([key, word]) => `<span><i class="up-${key}"></i>${word[0].toUpperCase()}${word.slice(1)}</span>`).join('')}</p>`
    + `<p class="le-hint">Hours powered on per ${unit}. Standby is the machine's standby mode. Recorded since ${esc(new Date(sessions[0][0] * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }))}.</p>`;
}

export async function mountUptime(host, tabs) {
  if (!host) return;
  let unit = 'day';
  const draw = async () => {
    try {
      host.innerHTML = cardHtml((await api('/api/uptime')).sessions, unit);
    } catch (err) {
      host.innerHTML = `<p class="le-sum">The uptime could not be read: ${esc(err.message)}</p>`;
    }
  };
  tabs?.addEventListener('click', ev => {
    const button = /** @type {HTMLElement} */ (ev.target).closest('button');
    if (!button) return;
    unit = button.dataset.unit || 'day';
    for (const b of tabs.querySelectorAll('button')) b.setAttribute('aria-selected', String(b === button));
    draw();
  });
  await draw();
}

if (typeof document !== 'undefined') mountUptime(document.getElementById('uptimeLog'), document.getElementById('uptimeUnit'));
