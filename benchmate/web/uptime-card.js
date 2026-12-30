// @ts-check
// Diagnose -> Health: how long the machine's display was powered on (standby counts), per day, week (from Monday) or month, in the browser's time zone.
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

/** The last periods, oldest first: {label, seconds}; seconds is null for a period that ended before the first record. */
export function buckets(sessions, unit, now = new Date()) {
  const first = sessions.length ? sessions[0][0] * 1000 : Infinity;
  return Array.from({ length: COUNT[unit] }, (_, i) => {
    const back = COUNT[unit] - 1 - i, from = startOf(unit, now, back), a = from.getTime(), b = startOf(unit, now, back - 1).getTime();
    const ms = sessions.reduce((sum, [s, e]) => sum + Math.max(0, Math.min(e * 1000, b) - Math.max(s * 1000, a)), 0);
    return { label: label(unit, from), seconds: b <= first ? null : ms / 1000 };
  });
}

/** 9000 -> "2.5", 45000 -> "13". */
export const hours = s => (s < 36000 ? String(Math.round(s / 360) / 10) : String(Math.round(s / 3600)));

export function cardHtml(sessions, unit, now = new Date()) {
  if (!sessions.length) return '<p class="le-none">Nothing recorded yet: the time is counted while BenchMate is connected to the machine.</p>';
  const [day, week, month] = ['day', 'week', 'month'].map(u => hours(buckets(sessions, u, now)[COUNT[u] - 1].seconds || 0));
  const list = buckets(sessions, unit, now), max = Math.max(1, ...list.map(x => x.seconds || 0));
  const alt = list.filter(x => x.seconds != null).map(x => `${x.label}: ${hours(x.seconds || 0)} h`).join(', ');
  return `<p class="le-sum">Today ${day} h · this week ${week} h · this month ${month} h</p>`
    + `<div class="le-days" role="img" aria-label="${esc(`Hours per ${unit}: ${alt}`)}">${list.map(x => `<div><em>${x.seconds == null ? '–' : x.seconds ? hours(x.seconds) : ''}</em><i style="height:${Math.round((x.seconds || 0) / max * 70)}px"></i><span>${esc(x.label)}</span></div>`).join('')}</div>`
    + `<p class="le-hint">Hours powered on per ${unit}, standby included. Recorded since ${esc(new Date(sessions[0][0] * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }))}.</p>`;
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
