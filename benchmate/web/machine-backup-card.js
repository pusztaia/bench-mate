// @ts-check
// Diagnose -> Update and backup: the texts and markup of the machine backup (1.5.28), as pure functions the page (backup-page.js) draws and tests/run-machine-backup.mjs checks.
import { esc } from './util.js';

const STATUS = {
  new: ['new', 'Not on the machine'],
  same: ['same', 'The machine has it, the same'],
  different: ['different', 'The machine has one with this name, different'],
};

export function bytes(n) {
  const v = Number(n) || 0;
  if (v >= 1048576) return `${(v / 1048576).toFixed(1)} MB`;
  if (v >= 1024) return `${Math.round(v / 1024)} kB`;
  return `${v} B`;
}

export function when(iso, now = new Date()) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const day = d.toDateString() === now.toDateString() ? 'Today' : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  return `${day} ${d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`;
}

export function countsLine(c = {}) {
  const parts = [`${c.profiles ?? 0} profile${c.profiles === 1 ? '' : 's'}`, `${c.settings ?? 0} settings`];
  if (c.machine_profiles) parts.push(`${c.machine_profiles} machine profile${c.machine_profiles === 1 ? '' : 's'}`);
  parts.push(`${c.shots ?? 0} shot${c.shots === 1 ? '' : 's'}`);
  return parts.join(' · ');
}

/** The list of backups, newest first. */
export function backupsHtml(data, now = new Date()) {
  const rows = data?.backups || [];
  if (!rows.length) return '<p class="mb-none">No backup yet. Make one before a firmware update: it keeps the machine\'s profiles and settings, and the shots BenchMate has synced.</p>';
  return `<ul class="mb-list">${rows.map(b => `<li class="mb-item${b.broken ? ' mb-broken' : ''}" data-name="${esc(b.name)}">`
    + `<div class="mb-main"><b>${esc(when(b.created_at_utc, now) || b.name)}</b><span class="mb-sub">${b.broken ? 'This file cannot be read.' : esc(countsLine(b.counts))} · ${esc(bytes(b.size_bytes))}</span>`
    + (b.warnings?.length ? `<span class="mb-warn">${b.warnings.map(esc).join(' ')}</span>` : '') + '</div>'
    + `<div class="mb-acts"><a class="btn small" href="/api/machine-backup/download/${encodeURIComponent(b.name)}" download>Download</a>`
    + (b.broken ? '' : `<button class="btn small" type="button" data-act="restore" data-name="${esc(b.name)}">Restore…</button>`)
    + `<button class="btn small" type="button" data-act="delete" data-name="${esc(b.name)}" aria-label="Delete this backup">Delete</button></div></li>`).join('')}</ul>`;
}

const value = v => (v === null || v === undefined || v === '' ? '–' : String(typeof v === 'boolean' ? (v ? 'on' : 'off') : v));

/** The restore plan as a form: what to write, each part with its checkbox (the new things on, the rest off). */
export function planHtml(plan) {
  const m = plan.manifest || {};
  const profiles = (plan.profiles || []).map(p => {
    const [cls, text] = STATUS[p.status] || STATUS.new;
    return `<label class="mb-row"><input type="checkbox" data-part="profile" data-id="${esc(p.id)}"${p.status === 'new' ? ' checked' : ''}> <span>${esc(p.label)}</span>`
      + `<span class="mb-tag mb-${cls}">${esc(text)}</span>${p.status === 'different' ? `<label class="mb-sub-opt"><input type="checkbox" data-part="overwrite" data-id="${esc(p.id)}"> replace the machine's one</label>` : ''}</label>`;
  }).join('') || '<p class="mb-none">No profile in this backup.</p>';
  const groups = (plan.groups || []).map(g => {
    const n = g.changes?.length || 0;
    return `<div class="mb-group"><label class="mb-row"><input type="checkbox" data-part="group" data-id="${esc(g.id)}"${n ? ' checked' : ''}${g.in_backup ? '' : ' disabled'}> <span><b>${esc(g.label)}</b> `
      + `<span class="mb-sub">${g.in_backup ? (n ? `${n} differ${n === 1 ? 's' : ''} from the machine now` : 'the machine already has these values') : 'nothing in this backup'}</span></span></label>`
      + (n ? `<details class="mb-changes"><summary>Show what changes</summary><table><tbody>${g.changes.map(c => `<tr><th>${esc(c.key)}</th><td>${esc(value(c.now))}</td><td aria-hidden="true">→</td><td>${esc(value(c.backup))}</td></tr>`).join('')}</tbody></table></details>` : '')
      + '</div>';
  }).join('');
  const machineProfiles = (plan.machine_profiles || []).length
    ? `<h4>Machine profiles</h4>${plan.machine_profiles.map(p => `<label class="mb-row"><input type="checkbox" data-part="machine_profile" data-id="${esc(p.id)}"${p.status === 'new' ? ' checked' : ''}> <span>${esc(p.name)}</span>`
      + `<span class="mb-tag mb-${(STATUS[p.status] || STATUS.new)[0]}">${esc((STATUS[p.status] || STATUS.new)[1])}</span></label>`).join('')}` : '';
  const n = plan.notes || {};
  const notes = `<h4>Shot notes</h4><label class="mb-row"><input type="checkbox" data-part="notes"${n.on_machine ? ' checked' : ' disabled'}> <span>${n.on_machine ? `Write the notes of ${n.on_machine} shot${n.on_machine === 1 ? '' : 's'} that are on the machine` : 'No shot of the backup is on the machine'}</span>`
    + `<span class="mb-sub">${n.in_backup ?? 0} notes in the backup; a note the machine already has is never replaced</span></label>`;
  const s = plan.shots || {};
  const reset = Number.isFinite(s.machine_next_id) && Number.isFinite(s.backup_next_id) && s.machine_next_id < s.backup_next_id;
  const shots = `<h4>Shots</h4><p class="mb-sub">The ${s.archived ?? 0} shot logs in the backup cannot be written back (the machine has no way to take them). They stay in BenchMate's archive, where the Shot Viewer shows them as before.`
    + (reset ? ` <b>The machine's shot numbering restarted</b> (its next number is ${esc(s.machine_next_id)}, at the backup it was ${esc(s.backup_next_id)}): new shots would get numbers BenchMate has archived already. BenchMate stops syncing until you start a new numbering (Shot numbering, on this page), and never overwrites an archived shot.` : '') + '</p>';
  return `<div class="mb-plan"><h3>Restore ${esc(when(m.created_at_utc) || plan.name)}</h3>`
    + '<p class="mb-sub">Tick what to write to the GaggiMate. Nothing is written until you press the button below and confirm. The Wi-Fi, the access point and the Home Assistant password are never saved or restored.</p>'
    + `<h4>Profiles</h4>${profiles}<h4>Settings</h4>${groups}${machineProfiles}${notes}${shots}`
    + '<div class="mb-acts"><button class="btn primary" type="button" data-act="write">Write the chosen to the GaggiMate</button><button class="btn" type="button" data-act="cancel">Cancel</button></div></div>';
}

/** {profiles: [ids], overwrite: [ids], groups: [ids], machine_profiles: [ids], notes: bool} from the ticked boxes ({part, id, checked} each). */
export function selectionFrom(boxes) {
  const pick = part => boxes.filter(b => b.part === part && b.checked).map(b => b.id);
  const profiles = pick('profile');
  return { profiles, overwrite: pick('overwrite').filter(id => profiles.includes(id)), groups: pick('group'), machine_profiles: pick('machine_profile'), notes: boxes.some(b => b.part === 'notes' && b.checked) };
}

export function selectionCount(sel) {
  return (sel.profiles?.length || 0) + (sel.groups?.length || 0) + (sel.machine_profiles?.length || 0) + (sel.notes ? 1 : 0);
}

/** What the confirmation says it will write. */
export function confirmBody(sel) {
  const bits = [];
  if (sel.profiles?.length) bits.push(`${sel.profiles.length} profile${sel.profiles.length === 1 ? '' : 's'}${sel.overwrite?.length ? ` (${sel.overwrite.length} replacing one on the machine)` : ''}`);
  if (sel.groups?.length) bits.push(`${sel.groups.length} group${sel.groups.length === 1 ? '' : 's'} of settings`);
  if (sel.machine_profiles?.length) bits.push(`${sel.machine_profiles.length} machine profile${sel.machine_profiles.length === 1 ? '' : 's'}`);
  if (sel.notes) bits.push('the notes of the shots that are on the machine');
  return `This writes ${bits.join(', ')} to the GaggiMate. Do it with the machine idle, not during a shot.`;
}

export function resultsHtml(res) {
  const rows = res?.results || [];
  const bad = rows.filter(r => !r.ok).length;
  return `<div class="mb-results"><h3>${bad ? `${bad} of ${rows.length} did not go through` : 'Written to the GaggiMate'}</h3><ul>${rows.map(r => `<li class="${r.ok ? 'mb-ok' : 'mb-bad'}"><b>${esc(r.part)}</b> ${esc(r.item)}: ${esc(r.message || (r.ok ? 'done' : 'failed'))}</li>`).join('')}</ul></div>`;
}

const moving = n => n.to_move || [];
/** The shots already saved since the restart move to the new numbers (shot_renumber.py). */
function movedText(n) {
  const ids = moving(n), shift = Number(n.proposed_offset) - Number(n.offset || 0), many = ids.length > 1;
  const span = d => (many ? `#${ids[0] + d}–#${ids[ids.length - 1] + d}` : `#${ids[0] + d}`);
  return `${ids.length} shot${many ? 's' : ''} saved since the restart (${span(0)}) move${many ? '' : 's'} to ${span(shift)}, with the ratings, marks and the coffee and milk use. A copy of the changed files is kept in data/renumber-backup-${shift}. The pages and the Telegram bot go on showing the machine’s own numbers.`;
}

/** The shot numbering panel (Diagnose -> Update and backup): the state as one sentence, and for a restarted numbering the explanation with the button that starts a new one. */
export function numberingHtml(n) {
  if (!n) return '';
  const offset = Number(n.offset) || 0;
  const since = (n.epochs || []).length ? ` (since ${esc(when((n.epochs[n.epochs.length - 1] || {}).started_at_utc) || '')})` : '';
  const known = offset ? `<p class="mb-sub">BenchMate keeps its own shot numbers${since}: the machine's number plus ${esc(offset)}. The machine's #0 is #${esc(offset)} here, its #1 is #${esc(offset + 1)}. The pages and the Telegram bot show the machine’s own number.</p>` : '';
  if (!n.restarted) {
    return `<div class="mb-numbering"><h3>Shot numbering</h3><p>The machine's shot numbering continues: its next shot is #${esc(n.machine_next_id)} on the machine${offset ? `, #${esc(Number(n.machine_next_id) + offset)} here` : ''}.</p>${known}`
      + '<div class="mb-acts"><button class="btn small" type="button" data-act="check-numbering">Check again</button></div></div>';
  }
  const first = n.first_new_id;
  return `<div class="mb-numbering mb-restarted"><h3>Shot numbering restarted</h3>`
    + `<p>The machine counts its shots from the beginning again (a firmware update that erased its settings does this). ${n.clash_count ? `Its shot #${esc(Number(n.clashes[0]) - offset)} is not the #${esc(n.clashes[0])} BenchMate has archived${n.clash_count > 1 ? `, and ${esc(n.clash_count - 1)} more` : ''}. ` : `Its next shot would be #${esc(n.machine_next_id)}, below the #${esc(n.archive_max_id)} BenchMate has archived. `}`
    + (moving(n).length && !n.clash_count ? 'The shots since then are saved under their low numbers; the sync stops when they reach an archived number.</p>'
      : 'Until you decide, BenchMate does not sync shots, so no archived shot is overwritten.</p>')
    + (moving(n).length ? `<p>${esc(movedText(n))}</p>` : '')
    + `<p><b>Start a new numbering</b> keeps every archived shot as it is. From then on the machine's shots are saved here under the machine's number plus ${esc(n.proposed_offset)}: the first new shot is #${esc(first)}. `
    + 'The old shots are no longer on the machine, so BenchMate never reads, writes or deletes anything on the machine for them. Nothing is written to the machine.</p>'
    + `${known}<div class="mb-acts"><button class="btn primary" type="button" data-act="start-numbering" data-offset="${esc(n.proposed_offset)}">Start a new numbering</button><button class="btn small" type="button" data-act="check-numbering">Check again</button></div></div>`;
}

export function numberingConfirmBody(n) {
  return `The machine's shots will be saved here as #${n.first_new_id}, #${Number(n.first_new_id) + 1}, … (the machine's number plus ${n.proposed_offset}). ${moving(n).length ? `${movedText(n)} The older archived shots stay as they are` : 'The archived shots stay as they are'}, and nothing is written to the machine.`;
}
