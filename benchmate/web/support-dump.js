// @ts-check
// Diagnose -> Health: the machine's crash dump (1.5.31). When the controller or the display firmware crashes, the machine keeps a core dump; the GaggiMate project asks for it in a bug report.
// *Fetch the crash dump* reads it from the machine (a read only request) and keeps a copy in BenchMate (data/support/), so the next crash does not overwrite it. Nothing is written to the machine.
// The markup is a pure function (tests/run-support-dump.mjs).
import { esc, api, post } from './util.js';

export function bytes(n) {
  const v = Number(n) || 0;
  return v >= 1048576 ? `${(v / 1048576).toFixed(1)} MB` : v >= 1024 ? `${Math.round(v / 1024)} kB` : `${v} B`;
}

export function when(iso, now = new Date()) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const day = d.toDateString() === now.toDateString() ? 'Today' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  return `${day} ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`;
}

/** The card: what it is, the button, and the kept dumps (newest first) with Download and Delete. */
export function dumpsHtml(data, now = new Date()) {
  const rows = data?.dumps || [];
  const list = rows.length
    ? `<ul class="sd-list">${rows.map(d => `<li class="sd-item" data-name="${esc(d.name)}"><span><b>${esc(when(d.saved_at_utc, now) || d.name)}</b> <span class="sd-sub">${esc(bytes(d.size_bytes))}</span></span>`
      + `<span class="sd-acts"><a class="btn small" href="/api/machine/core-dumps/download/${encodeURIComponent(d.name)}" download>Download</a>`
      + `<button class="btn small" type="button" data-act="delete" data-name="${esc(d.name)}" aria-label="Delete this crash dump">Delete</button></span></li>`).join('')}</ul>`
    : '<p class="sd-sub">No crash dump kept here yet.</p>';
  return '<details class="sd-card"><summary><b>Crash dump</b><span class="sd-sum">'
    + `${rows.length ? `${rows.length} kept here` : 'what the machine keeps after a crash'}</span></summary>`
    + '<p class="sd-sub">When the machine\'s firmware crashes and restarts, it keeps a core dump. The GaggiMate project asks for it in a bug report. This reads it from the machine (nothing is written there) and keeps a copy here.</p>'
    + `<div class="sd-make"><button class="btn small" type="button" data-act="fetch">Fetch the crash dump</button></div><div class="sd-status" role="status" aria-live="polite"></div>${list}</details>`;
}

export async function mountSupportDump(host) {
  if (!host) return;
  let open = false;
  const draw = async (message = '', kind = '') => {
    open = host.querySelector('details')?.open ?? open;
    let data = { dumps: [] };
    try { data = await api('/api/machine/core-dumps'); } catch (err) { message = message || `The kept dumps could not be listed: ${err.message}`; kind = kind || 'bad'; }
    host.innerHTML = dumpsHtml(data);
    const details = host.querySelector('details');
    if (open || message) details.open = true;
    const st = host.querySelector('.sd-status');
    st.textContent = message;
    st.className = `sd-status ${kind}`.trim();
  };
  host.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    if (b.dataset.act === 'fetch') {
      b.disabled = true;
      try {
        const res = await post('/api/machine/core-dump', {});
        await draw(res.available ? `Kept: ${bytes(res.size_bytes)}. Download it to attach it to a bug report.` : res.message, res.available ? 'good' : '');
      } catch (err) {
        await draw(`The crash dump could not be read: ${err.message}`, 'bad');
      }
    } else if (b.dataset.act === 'delete') {
      if (!await window.gmConfirm({ title: 'Delete this crash dump?', body: 'The copy is removed from BenchMate. The machine is not touched.', confirm: 'Delete', danger: true })) return;
      try { await api(`/api/machine/core-dumps/${encodeURIComponent(b.dataset.name)}`, { method: 'DELETE' }); await draw(); } catch (err) { await draw(`Not deleted: ${err.message}`, 'bad'); }
    }
  });
  await draw();
}

if (typeof document !== 'undefined') mountSupportDump(document.getElementById('supportDump'));
