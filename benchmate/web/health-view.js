// @ts-check
// Diagnose -> Health: the markup of the machine health check, as pure functions (machine.js draws them, tests/run-health-view.mjs checks them).
// Each check stands at the part it measures, in the order the water meets them: pump, pressure sensor, boiler, group, scale; the electronics are a list under them.
// "Worth doing" collects what the page knows: the last backflush, the machine backups and a newer firmware. Nothing here asks or writes anything.
import { esc } from './util.js';

const DAY_MS = 86400000;
const BACKFLUSH_DAYS = 14;   // the firmware's own default interval, used only when the machine reports no cleaning schedule
const RANK = { none: 0, good: 1, info: 2, warning: 3, critical: 4 };
const PARTS = [
  { id: 'pump', icon: 'gauge', name: 'Pump', keys: ['flow'] },
  { id: 'sensor', icon: 'drop', name: 'Pressure sensor', keys: ['pressure'] },
  { id: 'boiler', icon: 'thermometer', name: 'Boiler', keys: ['temperature'], go: 'pid', goLabel: 'Open PID' },
  { id: 'group', icon: 'faucet', name: 'Group', keys: [], go: 'cleaning', goLabel: 'Open Cleaning' },
  { id: 'scale', icon: 'scale', name: 'Scale', keys: ['scale', 'bbw'] },
];
const ON_THE_WAY = PARTS.flatMap(p => p.keys);
const icon = n => `<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#${n}"/></svg>`;
const dayOf = iso => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
const shots = n => `${n} shot${n === 1 ? '' : 's'}`;
const level = x => (x.score == null ? 'none' : x.severity);
/** Where a figure comes from: read from the machine during the check, or worked out from the synced shots. */
export const sourceWord = source => (/^(live )?\/ws /.test(String(source || '') + ' ') ? 'Measured now' : 'From your shots');

const backflushDue = (b, now) => (b.due == null ? !b.last_utc || now - Date.parse(b.last_utc) >= BACKFLUSH_DAYS * DAY_MS : b.due);
const sinceText = b => (b.last_utc ? `${shots(b.shots_since)} since the last one, on ${dayOf(b.last_utc)}.` : `None recorded yet, ${shots(b.shots_since)} synced.`);

/** The five parts with their state: { id, icon, name, level, word, figure: [value, unit] | null, lines: [{ text, source }], lows, go, goLabel }. */
export function partsOf(report, cleaning) {
  return PARTS.map(p => {
    if (p.id === 'group') {
      const b = cleaning?.backflush;
      if (!b) return { ...p, level: 'none', word: 'Not known', figure: null, lines: [{ text: 'When the machine was last backflushed could not be read.', source: '' }] };
      const word = b.due == null ? (b.last_utc ? 'No schedule set' : 'No backflush yet') : b.due ? 'Backflush due' : 'Clean';
      return { ...p, level: b.due == null ? 'none' : b.due ? 'warning' : 'good', word, figure: [String(b.shots_since), b.shots_since === 1 ? 'shot' : 'shots'],
        lines: [{ text: `Backflush: ${sinceText(b)}${b.due == null ? ' The machine reports no cleaning schedule, so BenchMate cannot say whether it is due.' : ''}`, source: cleaning.source === 'machine' ? 'live /ws' : 'shot history' }] };
    }
    const items = (report?.items || []).filter(x => p.keys.includes(x.key));
    if (!items.length) return { ...p, level: 'none', word: report ? 'Not measured' : 'Not checked yet', figure: null, lines: [] };
    const worst = items.reduce((a, b) => (RANK[level(b)] > RANK[level(a)] ? b : a));   // the first one unless another is worse
    return { ...p, level: level(worst), word: worst.status, figure: items[0].figure || null, lows: items[0].lows,
      lines: items.map(x => ({ text: `${x === items[0] ? '' : `${x.label}: `}${x.detail}${x.note ? ` ${x.note}` : ''}`, source: x.source })) };
  });
}

/** The part shown at first: the worst one, the boiler when all are equally fine. */
export function worstPart(parts) {
  return parts.reduce((a, b) => (RANK[b.level] > Math.max(RANK[a.level], RANK.good) ? b : a), parts.find(p => p.id === 'boiler') || parts[0]).id;
}

export function wayHtml(parts, selected) {
  return parts.map(p => `<button class="way-stop" type="button" data-part="${p.id}" aria-pressed="${p.id === selected}"><span class="way-pic">${icon(p.icon)}</span><b>${p.name}</b>`
    + `<span class="way-fig">${p.figure ? `${esc(p.figure[0])} <small>${esc(p.figure[1])}</small>` : '–'}</span><span class="hv-word" data-level="${esc(p.level)}">${esc(p.word)}</span></button>`).join('');
}

/** How far the lowest temperature of each shot fell from that shot's target (°C); '' without two shots. lows = [low - target, ...], oldest first. */
export function dipsSvg(lows, width = 460) {
  const v = (lows || []).filter(Number.isFinite);
  if (v.length < 2) return '';
  const W = Math.max(240, Math.round(width)), H = 150, L = 38, T = 22, B = 30, top = Math.max(0.5, ...v), bottom = Math.min(-2, ...v), step = Math.max(1, Math.ceil(-bottom / 3));
  const y = d => T + (top - d) / (top - bottom) * (H - T - B), x = i => L + 8 + i * (W - L - 16) / (v.length - 1);
  let grid = '';
  for (let d = -step; d >= bottom; d -= step) grid += `<line class="grid" x1="${L}" x2="${W}" y1="${y(d).toFixed(1)}" y2="${y(d).toFixed(1)}"/><text x="0" y="${(y(d) + 4).toFixed(1)}">−${-d} °C</text>`;
  return `<svg class="dg-plot" viewBox="0 0 ${W} ${H}" role="img" aria-label="The lowest temperature of the last ${v.length} shots against their target, from ${Math.min(...v).toFixed(1)} to ${Math.max(...v).toFixed(1)} °C">${grid}`
    + v.map((d, i) => `<line class="dip" x1="${x(i).toFixed(1)}" x2="${x(i).toFixed(1)}" y1="${y(0).toFixed(1)}" y2="${y(d).toFixed(1)}"/>`).join('')
    + `<line class="target" x1="${L}" x2="${W}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/><text x="${L}" y="${(y(0) - 7).toFixed(1)}">Target</text>`
    + v.map((d, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(d).toFixed(1)}" r="5"/>`).join('')
    + `<text x="${L}" y="${H - 4}">Lowest in each of the last ${v.length} shots</text></svg>`;
}

export function partHtml(part, width) {
  const plot = dipsSvg(part.lows, width);
  const lines = part.lines.length ? part.lines : [{ text: 'Press Check machine health to measure it.', source: '' }];
  return `<div${plot ? '' : ' class="only"'}><h3>${part.name}</h3>${lines.map(l => `<p>${esc(l.text)}</p>`).join('')}${lines[0].source ? `<p class="dg-dim">${sourceWord(lines[0].source)}</p>` : ''}`
    + `${part.go ? `<div class="dg-acts"><button class="btn${part.go === 'pid' ? ' gm-wide-only' : ''}" type="button" data-noicon data-go="${part.go}">${part.goLabel}</button></div>` : ''}</div>${plot}`;
}

/** The checks that belong to no part of the water's way: the ones with a result, and the ones the machine did not answer, folded with the reason. */
export function restHtml(report) {
  const rest = (report?.items || []).filter(x => !ON_THE_WAY.includes(x.key)), done = rest.filter(x => x.score != null), not = rest.filter(x => x.score == null);
  return (done.length ? `<dl class="hv-rest">${done.map(x => `<div><dt>${esc(x.label)}</dt><dd><span class="hv-word" data-level="${esc(x.severity)}">${esc(x.status)}</span><span class="dg-dim">${esc(x.detail)}</span></dd></div>`).join('')}</dl>` : '')
    + (not.length ? `<details class="dg-fold"><summary>Not measured (${not.length})</summary><div>${not.map(x => `<p class="dg-dim"><b>${esc(x.label)}:</b> ${esc(x.detail)}</p>`).join('')}<p class="dg-dim">They do not lower the score.</p></div></details>` : '');
}

/** The verdict: { score, title, text }. */
export function verdictOf(report) {
  if (!report) return { score: '–', title: 'Machine health', text: 'The check reads the machine for 8 seconds and looks at your recent shots. It never starts the pump or the heater.' };
  if (report.items.some(x => x.key === 'connection' && x.severity === 'critical')) return { score: '–', title: 'The GaggiMate does not answer', text: report.items.find(x => x.key === 'connection').detail };
  const bad = report.items.filter(x => x.score != null && (x.severity === 'warning' || x.severity === 'critical')).map(x => x.label);
  const title = bad.length ? `${bad.length === 1 ? 'One part needs' : `${bad.length} parts need`} a look` : report.severity === 'good' ? 'Your machine is in good health' : 'Your machine is mostly fine';
  return { score: report.score ?? '–', title, text: `Out of 100, from ${report.tested} of ${report.total} checks, your last ${shots(report.historyShots)} and 8 seconds of live data. ${bad.length ? `Look at: ${bad.join(', ')}.` : 'No warnings.'}` };
}

/** What is worth doing now: [{ icon, title, text, go, label }]. backups = the list of /api/machine-backup, null while it is not known. */
export function todosOf({ report = null, cleaning = null, backups = null }, now = Date.now()) {
  const list = [], b = cleaning?.backflush, d = cleaning?.descaling, fw = (report?.items || []).find(x => x.key === 'firmware');
  if (b && backflushDue(b, now)) list.push({ icon: 'backflush', title: 'Backflush', text: sinceText(b), go: 'cleaning', label: 'Open Cleaning' });
  if (d?.due) list.push({ icon: 'faucet', title: 'Descale', text: sinceText(d), go: 'cleaning', label: 'Open Cleaning' });
  if (backups && !backups.length) list.push({ icon: 'history', title: 'Back up the machine', text: 'There is no backup yet. A firmware update can erase the profiles and settings.', go: 'update', label: 'Back up' });
  if (fw?.latest) list.push({ icon: 'download', title: 'Update the firmware', text: `${fw.latest} is out.`, go: 'update', label: 'See the update' });
  return list;
}

export function todosHtml(todos) {
  if (!todos.length) return '<p class="dg-dim">Nothing right now.</p>';
  return `<ul class="hv-todo">${todos.map(t => `<li>${icon(t.icon)}<div><b>${esc(t.title)}</b><p>${esc(t.text)}</p></div><button class="btn" type="button" data-noicon data-go="${t.go}">${esc(t.label)}</button></li>`).join('')}</ul>`;
}

const WEEKS = 12;
/** Cleaning: the shots since the last backflush, a dot each, a row per week (from its Monday). rows = /api/shots; '' when no backflush is recorded. */
export function weeksHtml(rows, lastUtc) {
  if (!lastUtc) return '';
  const last = Date.parse(lastUtc), flush = r => r.profile_id === 'flush' || /backflush/i.test(r.profile_name || ''), count = new Map();
  for (const r of Array.isArray(rows) ? rows : []) {
    const d = new Date(r.timestamp_iso_utc);
    if (r.deleted || flush(r) || !(d.getTime() > last)) continue;
    const monday = new Date(d.getFullYear(), d.getMonth(), d.getDate() - (d.getDay() + 6) % 7).getTime();
    count.set(monday, (count.get(monday) || 0) + 1);
  }
  const weeks = [...count].sort((a, b) => a[0] - b[0]);
  if (!weeks.length) return '';
  return `<div class="cl-weeks">${weeks.slice(-WEEKS).map(([t, n]) => `<div class="cl-week"><span>${new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}</span><div aria-hidden="true">${'<i></i>'.repeat(n)}</div><span>${n}</span></div>`).join('')}</div>`
    + `<p class="dg-dim">Each dot is a shot synced to BenchMate; the date is the Monday of that week.${weeks.length > WEEKS ? ` Only the last ${WEEKS} weeks are drawn.` : ''}</p>`;
}
