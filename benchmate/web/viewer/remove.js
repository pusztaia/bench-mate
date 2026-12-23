// @ts-check
// Deleting shots (one or several): always asked; the GaggiMate's own history loses them too only when "Also delete on the GaggiMate" is
// ticked AND a second question is answered yes (req:history:delete is a write to the machine).
import { post } from '../util.js';

/** rows = library rows of shots kept on the server. Resolves to the server's answer, or null when nothing was deleted. */
export async function deleteShots(rows, { confirm, report, store }) {
  const items = rows.filter(r => !r.local).map(r => ({ id: r.id, ts: r.timestamp_iso_utc || '' }));
  if (!items.length) return null;
  const one = items.length === 1, label = one ? `shot #${(globalThis.gmShotNo?.(items[0].id) ?? items[0].id)}` : `${items.length} shots`;
  const ok = await confirm({
    title: `Delete ${label}?`,
    body: one ? `#${(globalThis.gmShotNo?.(items[0].id) ?? items[0].id)}: the curves, the rating and notes and the AI explanation are removed from this server, and a later sync does not bring them back. The coffee and milk already counted stay counted.`
      : `${items.length} shots: the curves, ratings, notes and AI explanations are removed from this server, and a later sync does not bring them back. The coffee and milk already counted stay counted.`,
    extra: '<label class="gm-check"><input type="checkbox" id="gmDelMachine"> Also delete on the GaggiMate: the machine\'s own history loses it too</label>',
    warning: 'This cannot be undone here.', confirm: 'Delete', cancel: 'Cancel', danger: true,
  });
  if (!ok) return null;
  const machine = !!document.getElementById('gmDelMachine')?.checked;
  if (machine) {
    const sure = await confirm({
      title: `Delete ${label} on the GaggiMate too?`,
      body: 'This sends a delete to the machine itself: its own shot history loses these shots and they cannot be fetched again.',
      confirm: 'Delete on the GaggiMate', cancel: 'Cancel', danger: true,
    });
    if (!sure) return null;
  }
  try {
    const answer = await post('/api/shots/delete', { shots: items, machine });
    const gone = new Set(answer.removed ?? []);
    store.drop(rows.filter(r => gone.has(r.id)).map(r => r.key));
    const bad = (answer.errors ?? []).length;
    report(bad ? `Deleted ${gone.size}; ${bad} could not be deleted: ${answer.errors.map(e => `#${(globalThis.gmShotNo?.(e.id) ?? e.id)} ${e.error}`).join('; ')}` : `Deleted ${gone.size} shot${gone.size === 1 ? '' : 's'}${machine ? ' (also on the GaggiMate)' : ''}.`, !!bad);
    return answer;
  } catch (err) {
    report(`Could not delete: ${err.message}`, true);
    return null;
  }
}
