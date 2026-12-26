// @ts-check
// Diagnose -> Update and backup (1.5.28): back up the GaggiMate's profiles and settings (and keep BenchMate's shot archive with them) before a firmware update, and put them back after it.
// Making a backup only reads the machine. Restore is the only thing here that writes to it: it shows what would change, takes the choice item by item, asks once more,
// and sends `confirm: true` with it (the server refuses a restore without it). The texts and markup are in machine-backup-card.js.
import { api, post, esc } from './util.js';
import { backupsHtml, planHtml, selectionFrom, selectionCount, confirmBody, resultsHtml, countsLine, when, numberingHtml, numberingConfirmBody } from './machine-backup-card.js';

const $ = id => document.getElementById(id);
let busy = false;
let numbering = null;   // the last answer of /api/shot-numbering
let numberingChecked = false;

function status(text, kind = '') {
  const el = $('backupStatus');
  el.textContent = text;
  el.className = `machine-status ${kind}`.trim();
}

// The shot numbering of the machine (shot_epoch.py): one small read of the machine's shot index when the tab is opened; the button writes nothing to the machine.
async function checkNumbering() {
  numberingChecked = true;
  $('backupNumbering').innerHTML = '<p class="mb-sub">Checking the shot numbering of the machine…</p>';
  try {
    numbering = await api('/api/shot-numbering');
    $('backupNumbering').innerHTML = numberingHtml(numbering);
  } catch (err) {
    numbering = null;
    $('backupNumbering').innerHTML = `<p class="mb-sub">The shot numbering could not be checked: ${esc(err.message)}</p><div class="mb-acts"><button class="btn small" type="button" data-act="check-numbering">Check again</button></div>`;
  }
}

async function startNumbering() {
  if (!numbering?.restarted) return;
  if (!await window.gmConfirm({ title: 'Start a new numbering?', body: numberingConfirmBody(numbering), confirm: 'Start new numbering' })) return;
  status('Starting the new numbering…');
  try {
    const res = await post('/api/shot-numbering/start', { confirm: true });
    status(`New numbering started: the machine's number plus ${res.offset}${res.moved ? `, ${res.moved} shot(s) moved` : ''}. Syncing the machine's shots…`);
    try { await post('/api/sync', {}); status('New numbering started, and the shots of the machine are synced.', 'good'); }
    catch (err) { status(`New numbering started, but the sync failed: ${err.message}`, 'bad'); }
  } catch (err) {
    status(`The numbering was not changed: ${err.message}`, 'bad');
  }
  await checkNumbering();
}

async function load() {
  try {
    const data = await api('/api/machine-backup'), newest = data.backups?.find(b => !b.broken);
    $('backupList').innerHTML = backupsHtml(data);
    // a backup of the last day: the first step is done, and Update is the filled button
    const fresh = !!newest && Date.now() - Date.parse(newest.created_at_utc) < 86400000;
    $('stepBackup').classList.toggle('ok', fresh);
    $('backupMake').classList.toggle('primary', !fresh);
    $('fwUpdate').classList.toggle('primary', fresh);
    window.gmDiagnoseSum?.('update', newest ? `Last backup: ${when(newest.created_at_utc)}.` : 'There is no backup yet.');
    document.dispatchEvent(new CustomEvent('gm-diagnose-facts', { detail: { backups: data.backups || [] } }));   // Worth doing on Health (machine.js)
  } catch (err) {
    $('backupList').innerHTML = '';
    status(`The backups could not be listed: ${err.message}`, 'bad');
  }
}

async function make() {
  if (busy) return;
  busy = true;
  const btn = $('backupMake');
  btn.disabled = true;
  try {
    let note = '';
    if ($('backupSync').checked) {
      status('Syncing the newest shots from the machine…');
      try { await post('/api/sync', {}); } catch (err) { note = ` The shots could not be synced first (${err.message}); the backup has the ones BenchMate already had.`; }
    }
    status('Reading the machine…');
    const made = await post('/api/machine-backup', {});
    status(`Backup made: ${countsLine(made.counts)}.${note}${(made.warnings || []).length ? ` ${made.warnings.join(' ')}` : ''}`, 'good');
    await load();
  } catch (err) {
    status(`The backup was not made: ${err.message}`, 'bad');
  } finally {
    busy = false;
    btn.disabled = false;
  }
}

async function plan(name) {
  status('Reading the machine to compare it with the backup…');
  $('backupPlan').innerHTML = '';
  try {
    const p = await post('/api/machine-backup/plan', { name });
    $('backupPlan').innerHTML = planHtml(p);
    $('backupPlan').dataset.name = name;
    status('');
    $('backupPlan').scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (err) {
    status(`The backup could not be compared with the machine: ${err.message}`, 'bad');
  }
}

async function write() {
  const root = $('backupPlan');
  const boxes = [...root.querySelectorAll('input[data-part]')].map(b => ({ part: b.dataset.part, id: b.dataset.id, checked: b.checked && !b.disabled }));
  const selection = selectionFrom(boxes);
  if (!selectionCount(selection)) { status('Nothing is ticked.', 'bad'); return; }
  if (!await window.gmConfirm({ title: 'Write to the GaggiMate?', body: confirmBody(selection), confirm: 'Write to GaggiMate',
    warning: 'Profiles and settings on the machine that are in your selection are changed. Nothing else is touched.' })) return;
  const btn = root.querySelector('[data-act="write"]');
  if (btn) btn.disabled = true;
  status('Writing to the machine…');
  try {
    const res = await post('/api/machine-backup/restore', { name: root.dataset.name, confirm: true, selection });
    root.innerHTML = resultsHtml(res);
    status(res.ok ? 'Done.' : 'Some parts did not go through, see the list.', res.ok ? 'good' : 'bad');
  } catch (err) {
    status(`Some parts may already be written: compare again before you retry: ${err.message}`, 'bad');
    if (btn) btn.disabled = false;
  }
}

async function remove(name) {
  if (!await window.gmConfirm({ title: 'Delete this backup?', body: 'The file is removed from BenchMate. The machine is not touched.', confirm: 'Delete', danger: true })) return;
  try {
    await api(`/api/machine-backup/${encodeURIComponent(name)}`, { method: 'DELETE' });
    await load();
  } catch (err) {
    status(`Not deleted: ${err.message}`, 'bad');
  }
}

if (typeof document !== 'undefined' && $('update')) {
  $('backupMake').addEventListener('click', make);
  $('backupList').addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    if (b.dataset.act === 'restore') plan(b.dataset.name);
    else if (b.dataset.act === 'delete') remove(b.dataset.name);
  });
  $('backupNumbering').addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (b?.dataset.act === 'check-numbering') checkNumbering();
    else if (b?.dataset.act === 'start-numbering') startNumbering();
  });
  // when the tab becomes visible (clicked, by the keyboard, by #update, or remembered): read the numbering once
  const sees = () => { if (!$('update').hidden && !numberingChecked) checkNumbering(); };
  new MutationObserver(sees).observe($('update'), { attributes: true, attributeFilter: ['hidden'] });
  $('backupPlan').addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (b?.dataset.act === 'write') write();
    else if (b?.dataset.act === 'cancel') { $('backupPlan').innerHTML = ''; status(''); }
  });
  load();
  sees();
}
