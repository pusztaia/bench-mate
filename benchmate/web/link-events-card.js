// @ts-check
// Diagnose -> Health: the connection log (1.5.27). When the link to the machine went quiet, for how long, and whether the machine or BenchMate itself was held up,
// with the requests of those seconds. Reads this server's /api/link/events (kept in data/link-events.json); it asks the machine for nothing.
import { esc, api } from './util.js';

const KIND = {
  gap: e => e.cause === 'app'
    ? { title: `No data for ${e.seconds} s, while BenchMate itself was held up`, why: 'BenchMate\'s own process was paused at the same time (a CPU limit or a stall), so the machine may have sent its data on time.' }
    : { title: `The machine was silent for ${e.seconds} s`, why: 'BenchMate was running normally: the machine, its Wi-Fi or the network sent nothing.' },
  stale: e => ({ title: `Reconnected after ${e.seconds} s of silence`, why: 'The silence lasted so long that the link was closed and opened again.' }),
  drop: e => ({ title: 'The link closed by itself', why: e.detail || '' }),
  lag: e => ({ title: `BenchMate was held up for ${e.seconds} s`, why: 'Its own process was paused (a CPU limit or a stall), not the machine.' }),
};

/** "Controller link: Bluetooth −52 dBm, 152 ms (40 ms before), 3 frames resent while it was quiet" for an event that carries `link`; '' when it does not. */
export function linkLine(link) {
  if (!link) return '';
  const parts = [];
  if (link.link) parts.push({ ble: 'Bluetooth', uart: 'wired (UART)', none: 'not connected' }[link.link] || esc(link.link));
  if (Number.isFinite(link.rssi_dbm)) parts.push(`${link.rssi_dbm} dBm`);
  if (Number.isFinite(link.latency_ms)) parts.push(`${link.latency_ms} ms${Number.isFinite(link.latency_before_ms) && link.latency_before_ms !== link.latency_ms ? ` (${link.latency_before_ms} ms before)` : ''}`);
  if (Number.isFinite(link.resent) && link.resent > 0) parts.push(`${link.resent} frame${link.resent === 1 ? '' : 's'} resent while it was quiet`);
  return parts.length ? `Controller link: ${parts.join(', ')}` : '';
}

const REQUESTS = 'in: browsers asking BenchMate · out: BenchMate asking the machine · proxy: the machine\'s own interface through BenchMate';

/** "14:02:31" for today, "17 Nov 14:02" for another day. */
export function when(iso, now = new Date()) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  return d.toDateString() === now.toDateString() ? time : `${d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })} ${time.slice(0, 5)}`;
}

/** The summary sentence of the last 24 hours. */
export function summaryLine(s = {}, gapS = 3) {
  const gaps = s.gap || 0;
  if (!gaps && !s.stale && !s.drop && !s.lag) return `No silence of ${gapS} s or more in the last 24 hours.`;
  const parts = [];
  if (gaps) parts.push(`${gaps} silence${gaps === 1 ? '' : 's'} of ${gapS} s or more (${s.machine || 0} the machine's, ${s.app || 0} with BenchMate held up too), the longest ${s.longest_s} s`);
  if (s.stale) parts.push(`${s.stale} reconnect${s.stale === 1 ? '' : 's'} after a silence`);
  if (s.drop) parts.push(`${s.drop} link${s.drop === 1 ? '' : 's'} closed by itself`);
  if (s.lag) parts.push(`${s.lag} hold-up${s.lag === 1 ? '' : 's'} of BenchMate`);
  return `Last 24 hours: ${parts.join('; ')}.`;
}

/** One list item of an event. */
export function eventHtml(e, now = new Date()) {
  const make = KIND[e.kind];
  if (!make) return '';
  const { title, why } = make(e);
  const linkText = linkLine(e.link);
  const linkHtml = linkText ? `<div class="le-req" title="What the controller link reported (firmware 1.10.0): a weak Bluetooth link between the display and the controller is a common cause of silences">${esc(linkText)}</div>` : '';
  const reqs = (e.requests || []).length ? `<div class="le-req" title="${esc(REQUESTS)}">Asked at that time: ${e.requests.map(esc).join(', ')}</div>` : '';
  return `<li class="le-item le-${esc(e.kind)}${e.cause === 'app' ? ' le-app' : ''}"><time datetime="${esc(e.at)}">${esc(when(e.at, now))}</time>`
    + `<div><div class="le-title">${esc(title)}</div>${why ? `<div class="le-why">${esc(why)}</div>` : ''}${linkHtml}${reqs}</div></li>`;
}

export function cardHtml(data, now = new Date()) {
  const events = data?.events || [];
  return `<details class="le-card"><summary><b>Connection log</b><span class="le-sum">${esc(summaryLine(data?.summary, data?.gap_s))}</span></summary>`
    + (events.length ? `<ul class="le-list">${events.map(e => eventHtml(e, now)).join('')}</ul>` : '<p class="le-none">Nothing to show: the machine has not been silent for long since the log began.</p>')
    + `<p class="le-hint">A silence is counted from ${esc(data?.gap_s ?? 3)} s without a frame (the machine sends about two a second). It is marked as BenchMate's own when BenchMate's process was paused at the same time. Read only.</p>`
    + '<button class="btn small le-refresh" type="button">Refresh</button></details>';
}

export async function mountLinkEvents(host) {
  if (!host) return;
  const draw = async () => {
    const open = host.querySelector('details')?.open;
    try {
      host.innerHTML = cardHtml(await api('/api/link/events?limit=40'));
    } catch (err) {
      host.innerHTML = `<details class="le-card"><summary><b>Connection log</b><span class="le-sum">could not be read: ${esc(err.message)}</span></summary></details>`;
    }
    const details = host.querySelector('details');
    if (open && details) details.open = true;
    host.querySelector('.le-refresh')?.addEventListener('click', draw);
  };
  await draw();
}

if (typeof document !== 'undefined') mountLinkEvents(document.getElementById('linkLog'));
