// @ts-check
// The "Last flushes" card of Diagnose -> PID: one row per flush or backflush (newest first) with the PID in effect and how the boiler recovered:
// the dip under the target, the seconds until it was back within 1 °C and until it stayed there, the overshoot after it and the seconds the heater ran at full power. Pure HTML
// builder (styles are the heat-up card's, diagnose.css .pid-heat*); the page keeps the open state. Read only: nothing here is written to the machine.
import { pidShort } from './pid-heatups-card.js';
import { esc } from './util.js';

export const FLUSHES_SHOWN = 20;
const fin = v => typeof v === 'number' && Number.isFinite(v);
const num = (v, d = 1, unit = '') => (fin(v) ? `${v.toFixed(d)}${unit}` : '–');

function row(f, when) {
  const pid = pidShort(f.pid);
  return `<tr><th scope="row">${esc(when ? when(f.started_at_utc) : f.started_at_utc)}</th>`
    + `<td${pid ? ` title="${esc(pid.full)}"` : ''}>${esc(pid?.short || '–')}</td>`
    + `<td>${num(f.duration_s, 0, ' s')}</td><td>${num(f.drop_c, 1, ' °C')}</td><td>${num(f.recover_s, 0, ' s')}</td><td>${num(f.settle_s, 0, ' s')}</td>`
    + `<td>${num(f.overshoot_c, 1, ' °C')}</td><td>${num(f.hp_saturated_s, 0, ' s')}</td></tr>`;
}

/** { flushes (oldest first, as flushes.json), open, when(iso) } -> the card's HTML. */
export function flushesCardHtml(ctx) {
  const rows = (ctx.flushes || []).slice(-FLUSHES_SHOWN).reverse();
  const head = `<details class="pid-heat" id="pidFlushes"${ctx.open ? ' open' : ''}><summary>${rows.length === 1 ? 'Last flush' : `Last ${rows.length ? `${rows.length} ` : ''}flushes`}</summary>`;
  if (!rows.length) return `${head}<p class="pid-note">No flush is kept yet: one is counted each time a flush or a backflush of at least 3 s is followed by the boiler coming back to its target while BenchMate is running.</p></details>`;
  return `${head}<div class="pid-table-wrap"><table class="pid-table"><thead><tr><th>Started</th><th title="Kp · Ki · Kd in effect">PID</th><th title="How long the flush ran">Flush</th>`
    + '<th title="How far the temperature fell under the target">Dip</th><th title="From the end of the flush until the temperature first came back within 1 °C of the target">Back in</th><th title="From the end of the flush until the temperature was within 1 °C of the target and stayed there; – when it overshot and had not settled in 2 minutes">Settled</th>'
    + '<th title="Above the target in the 2 minutes after it was back">Overshoot</th><th title="Seconds the heater ran at full power, flush and recovery together">Full power</th></tr></thead><tbody>'
    + `${rows.map(f => row(f, ctx.when)).join('')}</tbody></table></div>`
    + '<p class="pid-note">Newest first. A flush or backflush that was cut short (a shot, another mode, no recovery in 5 minutes) is not kept. Nothing here is written to the machine.</p></details>';
}
