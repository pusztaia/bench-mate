// @ts-check
import { esc, icon } from '../util.js';
// The PID icon on a shot: the PID in effect when it was pulled, the heat-up before it (tuning data kept by the server) and the firmware it was pulled with. A small icon in the
// header; hover, focus or tap shows the details. Pure text building (pidDetails) plus a small DOM part.

const num = (v, digits = 1) => Number.isFinite(Number(v)) ? Number(v).toFixed(digits) : '–';
const day = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); };

/** The lines of the popover for `shot.pid` (from the server): [[label, value]]; [] when there is nothing to show. */
export function pidDetails(pid) {
  if (!pid) return [];
  const rows = [];
  if (pid.values) {
    rows.push(['Kp', num(pid.values.kp, 3)], ['Ki', num(pid.values.ki, 3)], ['Kd', num(pid.values.kd, 3)]);
    if (Number(pid.values.kf)) rows.push(['Kff', num(pid.values.kf, 3)]);
    const since = day(pid.seen_since_utc);
    rows.push(['In effect', pid.assumed ? `assumed: the first value seen${since ? ` (${since})` : ''}` : `since ${since}`]);
  }
  const h = pid.heatup;
  if (h) {
    rows.push(['Heat-up target', `${num(h.target_c)} °C from ${num(h.start_c)} °C`], ['Overshoot', `${num(h.overshoot_c)} °C (peak ${num(h.peak_c)} °C)`],
      ['Peak to stable', `${num(h.settle_s, 0)} s`], ['Heat-up total', `${num(h.total_s, 0)} s`]);
  } else if (pid.values) rows.push(['Heat-up', 'none kept before this shot']);
  return rows;
}

const NONE = 'No PID value was kept for this shot: BenchMate saw none before it was pulled.';
const ICON = icon('pid');

/** The PID's rows (or that none was kept), then the firmware the shot was pulled with ({display, controller}, null = not known); the controller's only when it is another one. */
function listHtml(pid, firmware) {
  const rows = pidDetails(pid);
  const fw = [['Firmware', firmware?.display || 'not known'], ...(firmware?.controller && firmware.controller !== firmware.display ? [['Controller firmware', firmware.controller]] : [])];
  return (rows.length ? '' : `<p class="pid-none">${NONE}</p>`) + '<dl>' + [...rows, ...fw].map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('') + '</dl>';
}
/** The popover under the icon. */
export const pidPopHtml = (pid, firmware) => '<b>PID</b>' + listHtml(pid, firmware);

/** Fill the icon button and its popover for a shot: icon = the button, pop = the popover box. A shot from a file has no PID record (icon hidden);
 *  a shot on this server always shows the icon, with a note when no PID value was kept for it. */
export function mountPid(icon, pop, pid, { local = false, firmware = null } = {}) {
  const rows = pidDetails(pid);
  icon.hidden = !!local;
  pop.hidden = true;
  icon.innerHTML = ICON;
  icon.classList.toggle('empty', !rows.length);
  if (local) return;
  pop.innerHTML = pidPopHtml(pid, firmware);
  icon.title = 'PID and firmware of this shot';
  icon.setAttribute('aria-label', rows.length ? `PID ${rows.slice(0, 3).map(r => r[1]).join(', ')}` : 'PID: nothing kept for this shot');
}

/** Wire the hover/focus/tap behaviour once. */
export function wirePid(icon, pop) {
  let pinned = false;
  const open = on => { pop.hidden = !on; icon.setAttribute('aria-expanded', String(on)); };
  icon.addEventListener('mouseenter', () => open(true));
  icon.addEventListener('mouseleave', () => { if (!pinned) open(false); });
  icon.addEventListener('focus', () => open(true));
  icon.addEventListener('blur', () => { if (!pinned) open(false); });
  icon.addEventListener('click', e => { e.stopPropagation(); pinned = !pinned; open(pinned || pop.hidden); if (!pinned) open(false); });
  document.addEventListener('click', e => { if (pinned && !pop.contains(e.target) && e.target !== icon) { pinned = false; open(false); } });
}

/** The PID tab of the Viewer's details: the same rows as the popover, as a list with room to read; a shot read from a file has no PID record. */
export function pidPanelHtml(pid, { local = false, firmware = null } = {}) {
  if (local) return '<p class="pid-none">A shot read from a file has no PID record: BenchMate keeps the PID only for the shots it saw on this server.</p>';
  return listHtml(pid, firmware) + (pidDetails(pid).length ? '<p class="vw-hint">The PID that was in effect when the shot was pulled, and the heat-up kept before it. BenchMate only reads and shows them; set the value on the machine.</p>' : '');
}

/** Fill the PID tab's box for a shot. */
export function mountPidPanel(box, pid, opts) { box.innerHTML = pidPanelHtml(pid, opts); }
