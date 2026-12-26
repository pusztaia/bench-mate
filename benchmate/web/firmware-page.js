// @ts-check
// Diagnose -> Update and backup (1.5.73): what the GaggiMate runs, its update channel and the machine's own over-the-air update.
// Reading writes nothing. The channel switch asks once and the update asks twice before they post their confirmation; the server refuses both
// without it, refuses the update during a shot or a running update, and makes a machine backup first (backend/firmware_update.py).
// The machine drops the connection and restarts while it updates: the tab keeps asking and says "Reconnecting…" until it answers again.
import { api, post, esc } from './util.js';

const $ = id => document.getElementById(id);
const PHASES = { 1: 'Installing the display firmware', 2: 'Installing the display files', 3: 'Installing the controller firmware', 4: 'Finished', 5: 'Failed' };
let state = null;      // the last GET /api/machine/firmware
let loaded = false;
let watching = null;   // {target, since}: an update in progress, polled until the machine runs the new version

function status(text, kind = '') {
  const el = $('fwStatus');
  el.textContent = text;
  el.className = `machine-status ${kind}`.trim();
}

// The machine names its own versions with a 'v' (v1.10.0-11-g459b16fc) and the newest without it (1.10.0-11-g459b16fc).
const bare = v => String(v || '').replace(/^v/, '');
// A nightly names itself as git describe does (v1.10.0-20-g5d3ea768). When the machine runs one and the newest it reports is a plain release number,
// it could not read the nightly release from GitHub (the release is missing there) and kept the value of its last check on the other channel.
const BUILD = /-\d+-g[0-9a-f]+/;
const newestUnknown = (s, v) => s.channel === 'nightly' && BUILD.test(v.display || '') && !!v.latest && !BUILD.test(v.latest);
// esp_reset_reason(): why the display restarted last
const RESETS = { 1: 'power on', 2: 'reset pin', 3: 'software restart', 4: 'crash', 5: 'watchdog', 6: 'watchdog', 7: 'watchdog', 8: 'deep sleep', 9: 'brownout', 10: 'SDIO' };
const upFor = s => { const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return d ? `${d} d ${h} h` : h ? `${h} h ${m} min` : `${m} min`; };
// what the machine tells about its display, only when it does (an older firmware sends none of it)
function displayFacts(i = {}) {
  const list = [];
  if (Number.isFinite(i.uptime_s)) list.push(['Display uptime', upFor(i.uptime_s)]);
  if (Number.isFinite(i.reset_reason)) list.push(['Last restart', RESETS[i.reset_reason] || `code ${i.reset_reason}`]);
  if (i.ip) list.push(['Display address', i.ip]);
  if (i.ap) list.push(['Access point', i.ap]);
  return list.map(([k, v]) => fact(k, v)).join('');
}
const fact = (k, v) => `<div><dt>${esc(k)}</dt><dd>${esc(v || '–')}</dd></div>`;

function render(s) {
  state = s;
  const v = s.versions || {};
  const unknown = newestUnknown(s, v);
  const behind = unknown ? {} : s.behind || {};   // an update to a version nobody knows is not offered
  $('fwFacts').innerHTML = fact('Display', v.display) + fact('Controller', v.controller)
    + fact(`Newest (${s.channel === 'nightly' ? 'nightly' : 'latest release'})`, unknown ? 'unknown' : v.latest)
    + displayFacts(s.display_info);
  if (s.channel) $('fwChannel').value = s.channel;
  const any = behind.display || behind.controller;
  $('fwUpdate').hidden = !any;
  $('fwUpdate').textContent = any ? `Update to v${bare(v.latest)}` : 'Update';   // the machine's own spelling, as in the versions above
  const p = s.progress || {};
  const running = s.updating || [1, 2, 3].includes(p.phase);
  $('fwProgress').hidden = !running && !watching;
  $('fwBar').value = p.phase === 4 ? 100 : Number(p.progress) || 0;
  $('fwPhase').textContent = PHASES[p.phase] || '';
  $('fwUpdate').disabled = $('fwChannel').disabled = $('fwCheck').disabled = running || !!watching;
  if (!watching && !running && unknown) status(`The newest nightly is not known: the GaggiMate could not read it from GitHub (the nightly release is not available there now) and still shows ${v.latest} from its last check.`);
  else if (!watching && !running) status(any ? `${[behind.display && 'The display', behind.controller && 'the controller'].filter(Boolean).join(' and ')} can be updated to ${v.latest}.` : 'The GaggiMate is up to date.');
}

async function load() {
  loaded = true;
  status('Asking the GaggiMate…');
  try { render(await api('/api/machine/firmware')); }
  catch (err) { status(`The GaggiMate did not answer: ${err.message}`, 'bad'); }
}

async function switchChannel() {
  const channel = $('fwChannel').value;
  if (!state || channel === state.channel) return;
  if (!await window.gmConfirm({ title: `Switch to the ${channel === 'nightly' ? 'nightly' : 'latest release'} channel?`,
    body: channel === 'nightly' ? 'The GaggiMate will offer the newest test builds: they can have bugs.' : 'The GaggiMate will offer only the released versions, and only one newer than what it runs: from a nightly, going back needs a USB flash (see below).',
    confirm: 'Switch' })) { $('fwChannel').value = state.channel; return; }
  status('Switching…');
  try { render(await post('/api/machine/firmware/channel', { channel, confirm: true })); }
  catch (err) { $('fwChannel').value = state.channel; status(`Not switched: ${err.message}`, 'bad'); }
}

async function update() {
  if (!state) return;
  const v = state.versions, b = state.behind;
  const part = b.display && b.controller ? 'the display and the controller' : b.display ? 'the display' : 'the controller';
  if (!await window.gmConfirm({ title: `Update the GaggiMate to ${v.latest}?`,
    body: `BenchMate makes a backup first (it is listed under Backups). Then the GaggiMate downloads ${v.latest} from GitHub and installs it on ${part}. It takes a few minutes and the machine restarts: keep it switched on and do not pull a shot meanwhile.`,
    confirm: 'Continue' })) return;
  if (!await window.gmConfirm({ title: 'Start the update now?', body: `From ${v.display || '?'} to ${v.latest}.`, confirm: 'Update', danger: true })) return;
  status('Making a backup first…');
  $('fwUpdate').disabled = true;
  try {
    const res = await post('/api/machine/firmware/update', { confirm: true });
    watching = { target: res.latest, since: Date.now() };
    status(`Backup ${res.backup || ''} made. The GaggiMate is updating ${part}: keep it switched on.`);
    poll();
  } catch (err) { status(`Not started: ${err.message}`, 'bad'); $('fwUpdate').disabled = false; }
}

async function poll() {
  if (!watching) return;
  try {
    const s = await api('/api/machine/firmware');
    const p = s.progress || {};
    render(s);
    if (p.phase === 5) { watching = null; render(s); status('The update failed: the GaggiMate keeps its current firmware. The backup is in the list beside.', 'bad'); return; }
    const done = [s.versions.display, s.versions.controller].map(bare).includes(bare(watching.target)) && !s.behind.display && !s.behind.controller;
    if (done) { watching = null; render(s); status(`Reconnected: the GaggiMate now runs ${s.versions.display || s.versions.controller}.`, 'ok'); return; }
    if ([1, 2, 3].includes(p.phase)) status(`${PHASES[p.phase]}… ${Number(p.progress) || 0} %`);
  } catch {
    status('Reconnecting… (the GaggiMate restarts after an update)');
  }
  if (Date.now() - watching.since > 15 * 60 * 1000) { watching = null; status('No answer for 15 minutes: check the GaggiMate itself.', 'bad'); return; }
  setTimeout(poll, 2000);
}

$('fwCheck').addEventListener('click', load);
$('fwChannel').addEventListener('change', switchChannel);
$('fwUpdate').addEventListener('click', update);
document.addEventListener('gm-diagnose-tab', e => { if (e.detail?.id === 'update' && !loaded) load(); });
if (!$('update').hidden && !loaded) load();
