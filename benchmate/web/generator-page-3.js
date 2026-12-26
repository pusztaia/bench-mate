// @ts-check
// A proposal from Shots → Viewer (Explain this shot): the AI's numeric changes applied to a copy of the shot's profile and
// opened in the editor. Nothing is saved or sent here; Save / Save & send are the editor's usual, confirmed paths.
import { applyProposal, describeChange } from './profile-proposal.js';

// "Update this profile on the GaggiMate": the machine's profile as it is now (read first) with the AI's changes, in the editor of a
// machine profile. Only when it is still the profile the AI was shown; saving is the editor's confirmed path (Save to GaggiMate).
async function openProposalUpdate(entry, seen) {
  if (!seen.id) throw new Error('this profile has no id on the machine: open a copy instead');
  const sync = await fetch('/api/sync/profiles', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  const synced = await sync.json().catch(() => ({}));
  if (!sync.ok) throw new Error(synced.error || `${sync.status} ${sync.statusText}`);
  const rows = await (await fetch('/api/profiles')).json();
  await loadMachineProfiles();
  const row = rows.find(x => x.id === seen.id);
  if (!row) throw new Error('the profile is no longer on the GaggiMate');
  const pr = await fetch(`/api/profiles/${encodeURIComponent(row.file)}`);
  const now = await pr.json().catch(() => ({}));
  if (!pr.ok) throw new Error(now.error || `${pr.status} ${pr.statusText}`);
  if (JSON.stringify(now.phases || []) !== JSON.stringify(seen.phases || [])) {
    setStatus('The profile on the GaggiMate has changed since the explanation: its phases may not match the proposal. Ask again in Shots → Viewer, or open the proposal as a copy.');
    return;
  }
  const result = applyProposal(now, entry.changes, { keepIdentity: true });
  if (!result.applied.length) { setStatus('None of the proposed changes applies to the profile as it is now.'); return; }
  const ghost = buildCurveFromJsonPhases(now.phases || []);
  showEditor(result.profile, { machine: { id: seen.id, label: now.label || row.label || seen.id }, proposal: { original: now, applied: result.applied, ghost, describe: describeChange } });
}

(async () => {
  if (new URLSearchParams(location.search).get('proposal') !== '1') return;
  let entry = null;
  try { entry = JSON.parse(sessionStorage.getItem('gm-profile-proposal') || 'null'); sessionStorage.removeItem('gm-profile-proposal'); } catch { entry = null; }
  history.replaceState(null, '', location.pathname);  // a reload does not open it again
  if (!entry || typeof entry.file !== 'string' || !Array.isArray(entry.changes)) { setStatus('There is no proposal to open (it is passed on once; ask again in Shots → Viewer).'); return; }
  try {
    const r = await fetch(`/api/profiles/${encodeURIComponent(entry.file)}`);
    const original = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(original.error || `${r.status} ${r.statusText}`);
    if (entry.update) { await openProposalUpdate(entry, original); return; }
    const result = applyProposal(original, entry.changes);
    if (!result.applied.length) { setStatus('None of the proposed changes applies to the profile as it is now (it was changed since?).'); return; }
    const ghost = buildCurveFromJsonPhases(original.phases || []);
    showEditor(result.profile, { file: `${slugify(result.profile.label) || 'gaggimate-profile'}.json`, proposal: { original, applied: result.applied, ghost, describe: describeChange } });
  } catch (err) {
    setStatus(`The proposal could not be opened: ${err.message}`);
  }
})();
