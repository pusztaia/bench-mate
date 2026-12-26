// @ts-check
// The sync with the machine (read only): one job of the server, which reads the profiles, then the shots, with the progress bar. Only this button contacts the GaggiMate.
import { api } from '../util.js';
import { setSyncBusy } from '../shots/navigator.js';

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

/** els: { button, status, box, label, pct, bar, current, counts }; onDone() runs after a successful sync (the list is reloaded there). */
export function createSync(els, { available, onDone }) {
  const setStatus = (msg, error = false) => { els.status.textContent = msg; els.status.style.color = error ? 'var(--gm-crit)' : 'var(--gm-muted)'; };
  const setOffline = tip => { els.status.replaceChildren(window.gmOfflineIcon ? window.gmOfflineIcon(tip) : document.createTextNode(tip)); els.status.style.color = ''; };

  function render(progress) {
    const name = progress?.state || 'idle';
    if (name === 'idle') { els.box.classList.add('hidden'); return; }
    els.box.classList.remove('hidden', 'done', 'failed');
    if (name === 'done') els.box.classList.add('done');
    if (name === 'failed') els.box.classList.add('failed');
    const total = Number(progress?.total) || 0, processed = Number(progress?.processed) || 0;
    const pct = Number.isFinite(Number(progress?.percent)) ? Number(progress.percent) : (total ? processed / total * 100 : 0);
    const safe = Math.max(0, Math.min(100, pct));
    els.bar.style.width = `${safe}%`;
    els.pct.textContent = `${safe.toFixed(safe < 10 && safe !== 0 ? 1 : 0)}%`;
    els.box.querySelector('[role="progressbar"]')?.setAttribute('aria-valuenow', String(Math.round(safe)));
    els.label.textContent = progress?.phase === 'downloading' ? `Checking shots ${processed} / ${total}` : progress?.phase === 'finalizing' ? 'Finishing…'
      : name === 'done' ? `Sync complete · ${total} shots checked` : name === 'failed' ? 'Sync failed' : 'Preparing sync…';
    const current = progress?.current_id;
    els.current.textContent = current != null ? `Current shot #${String((globalThis.gmShotNo?.(current) ?? current)).padStart(6, '0')}` : (progress?.phase === 'index' ? 'Reading GaggiMate shot index…' : '');
    els.counts.textContent = `New ${Number(progress?.created) || 0} · Existing ${Number(progress?.skipped) || 0} · Errors ${Number(progress?.errors_count) || 0}`;
  }

  async function waitForDone() {
    for (;;) {
      const progress = await api('/api/archive/progress');
      render(progress);
      if (progress.state === 'done') return progress;
      if (progress.state === 'failed') throw Object.assign(new Error(progress.error || 'sync failed'), { kind: progress.error_kind });
      if (progress.state === 'idle') throw new Error('the sync stopped (the server may have restarted)');   // it was started just now: idle means it is gone
      await sleep(250);
    }
  }

  els.button.addEventListener('click', async () => {
    if (!available()) { setStatus('Syncing needs the local server (server.py).', true); return; }
    setSyncBusy(els.button, true);
    try {
      setStatus('Syncing profiles and shots from the GaggiMate (read only)…');
      render({ state: 'starting', phase: 'index', processed: 0, total: 0, created: 0, skipped: 0, errors_count: 0, percent: 0 });
      const r = await fetch('/api/archive/sync/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ delay_ms: 200 }) });
      if (r.status !== 202 && r.status !== 409) throw new Error((await r.json().catch(() => ({}))).error || `${r.status} ${r.statusText}`);
      const progress = await waitForDone();   // 409: a sync is already running; wait for that one
      await onDone();
      const created = Number(progress.result?.created) || 0, errors = Number(progress.errors_count) || 0;
      setStatus(`Sync complete · ${created} new shot${created === 1 ? '' : 's'}${errors ? ` · ${errors} error${errors === 1 ? '' : 's'}` : ''}${progress.result?.profiles_error ? ' · the machine profiles could not be read' : ''}`);
    } catch (err) {
      if (err.kind === 'unreachable') { render({ state: 'idle' }); setOffline(`${err.message} Showing the shots already saved here.`); }
      else { try { render(await api('/api/archive/progress')); } catch { /* keep what is shown */ } setStatus(`Sync failed: ${err.message}`, true); }
    } finally {
      setSyncBusy(els.button, false);
    }
  });

  return { setStatus, setOffline, render };
}
