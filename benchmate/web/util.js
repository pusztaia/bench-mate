// @ts-check
// The helpers every page module needs (1.5.19): `esc` for text put into HTML, `api` for a request to this server. Each module had its own copy
// (27 of `esc`, 8 of `api`); one copy means a fix is made once. Pages that run as classic scripts (the inline scripts of beans, gear, milk and generator,
// shell.js) cannot import it and keep their own.

/** The text with & < > " ' made safe for an HTML text or an attribute value. null / undefined give ''. */
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/** How to read a sample's weight in this shot: the scale's when it read anything, else the machine's estimate. One choice per shot, as in the Viewer's
 *  chart: with a scale, the zero before the first drop is a real zero and the estimate must not fill it in. */
export const weightIn = samples => (samples.some(s => s.scale_weight_g > 0) ? s => s.scale_weight_g : s => s.estimated_weight_g);

/** A shot's firmware ({display, controller} from the server, null when not known) in words: one version when the display and the controller have the same. */
export const firmwareText = f => (!f ? '' : !f.controller || f.controller === f.display ? f.display : `${f.display}, controller ${f.controller}`);

const MACHINE_WARNINGS = { water: 'Water tank low', flush: 'Flush recommended', switch: 'Steam switch is on', scaleConnected: 'Scale not connected', scaleBattery: 'Scale battery low',
  temperature: 'Temperature not stable', backflush: 'Backflush due', descaling: 'Descaling due' };
/** A machine warning (`warn[].k` of evt:status) in the machine's own words (firmware, WarningManager.cpp; machine_control.py has the same list): the key names what is
 *  watched, not what is wrong, so `scaleConnected` means that the scale is NOT connected. A key of a newer firmware is shown as it is. */
export const machineWarning = key => MACHINE_WARNINGS[key] || String(key);

/** A request to this server. JSON answers are parsed, anything else is returned as text. A failure throws an Error whose message is the server's
 *  `error` text (else the HTTP status line), with `status` (the HTTP status) and `kind` (the server's `error_kind`, 'unreachable' when the machine is away). */
export async function api(path, options = {}) {
  const r = await fetch(path, options);
  const body = r.headers.get('content-type')?.includes('application/json') ? await r.json() : await r.text();
  if (!r.ok) {
    const obj = typeof body === 'object' && body;
    throw Object.assign(new Error(obj?.error ? obj.error : `${r.status} ${r.statusText}`), { status: r.status, kind: obj ? obj.error_kind : undefined });
  }
  return body;
}

/** A POST with a JSON body (the server accepts only application/json bodies). */
export const post = (path, body) => api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

/** An interface icon of icons/ui.svg as markup; cls: 'gm-icon-s', 'gm-icon-l' or a page's own class. */
export const icon = (name, cls = '') => `<svg class="gm-icon${cls ? ` ${cls}` : ''}" aria-hidden="true"><use href="icons/ui.svg#${name}"/></svg>`;
