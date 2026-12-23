// @ts-check
// The Dashboard's state model (1.5, phase 3): what the machine is doing, in one word and one line, derived from the status the page already polls (mode `m`, the running
// process, the system state `sys`, the temperatures `ct` / `tt` and the heat-up watcher's verdict); the last shot as a small card; and which recorded shot it was.
// Pure functions: nothing is sent, nothing is read from the network, no value is changed (tests/run-dash-state.mjs). The page only shows what these return.
import { activeWeight, shotRunning } from './live-view.js';

const finite = v => typeof v === 'number' && Number.isFinite(v);
const num = v => (v === null || v === undefined || v === '' ? NaN : Number(v));
const f1 = v => (finite(v) ? v.toFixed(1) : '–');

export const MODE_STATE = { 0: 'standby', 2: 'steam', 3: 'water', 4: 'grind' };
export const STATE_LABEL = { offline: 'Offline', standby: 'Standby', heating: 'Heating', settling: 'Settling', ready: 'Ready', brewing: 'Brewing', steam: 'Steam', water: 'Hot water', grind: 'Grinding', notready: 'Not ready' };

/**
 * The state of the machine: { id, label, detail, tone } with tone good | warn | crit | info | neutral.
 *   offline    no status at all (the controls are disabled by the page, with the reason)
 *   standby / steam / water / grind    the machine's mode
 *   notready   Brew mode but the system state is not "ready"
 *   brewing    a shot or infusion is running
 *   heating    Brew mode, below the target by more than the band
 *   settling   Brew mode, near the target, not yet stable for the hold time
 *   ready      Brew mode, temperature stable (the heat-up watcher says so)
 */
export function dashState(status, heatup) {
  if (!status || typeof status !== 'object') {
    return { id: 'offline', label: STATE_LABEL.offline, detail: 'No live status from the machine. The controls wait until it answers; nothing is queued.', tone: 'crit' };
  }
  const mode = num(status.m), ct = num(status.ct), tt = num(status.tt);
  const temp = finite(ct) ? `${f1(ct)} °C` : '';
  if (shotRunning(status)) {
    const e = num(status.process?.e) / 1000;
    const name = status.process?.l || (status.process?.s === 'infusion' ? 'Infusion' : 'Brewing');
    return { id: 'brewing', label: STATE_LABEL.brewing, detail: `${name}${finite(e) && e > 0 ? ` · ${f1(e)} s` : ''}`, tone: 'info' };
  }
  if (mode in MODE_STATE) {
    const id = MODE_STATE[mode];
    return { id, label: STATE_LABEL[id], detail: temp ? `${temp}${finite(tt) && tt > 0 ? ` of ${f1(tt)} °C` : ''}` : '', tone: 'neutral' };
  }
  if (mode !== 1) return { id: 'standby', label: Number.isFinite(mode) ? `Mode ${mode}` : STATE_LABEL.standby, detail: temp, tone: 'neutral' };
  if (status.sys && status.sys.s && status.sys.s !== 'ready') {
    return { id: 'notready', label: STATE_LABEL.notready, detail: `The machine reports "${status.sys.s}".`, tone: 'warn' };
  }
  const band = finite(num(heatup?.band_c)) ? num(heatup.band_c) : 2;
  if (heatup?.stable) return { id: 'ready', label: STATE_LABEL.ready, detail: `Temperature stable at ${f1(tt)} °C`, tone: 'good' };
  if (finite(ct) && finite(tt) && tt > 0 && ct < tt - band) return { id: 'heating', label: STATE_LABEL.heating, detail: `${f1(ct)} °C of ${f1(tt)} °C`, tone: 'warn' };
  const hold = num(heatup?.hold_s), so = num(heatup?.stable_s);
  return { id: 'settling', label: STATE_LABEL.settling, detail: finite(hold) && finite(so) ? `Stable for ${f1(so)} of ${f1(hold)} s` : `${temp}${finite(tt) && tt > 0 ? ` of ${f1(tt)} °C` : ''}`, tone: 'warn' };
}

/**
 * Follows the shots across polls: next = trackShot(prev, status, nowMs). While one runs it keeps the last figures (time, weight, profile); when it stops it
 * becomes `ended` for `keepMs`; a new shot clears it. A missing status (offline) changes nothing: the page never claims a shot ended because the link dropped.
 */
export function trackShot(prev, status, now, keepMs = 10 * 60 * 1000) {
  const t = prev || { running: false, startedAt: null, last: null, ended: null };
  if (!status || typeof status !== 'object') return t;
  if (shotRunning(status)) {
    const e = num(status.process?.e) / 1000, w = num(activeWeight(status));
    return { running: true, startedAt: t.running ? t.startedAt : now, last: { elapsed_s: finite(e) ? e : (t.last?.elapsed_s ?? null), weight_g: finite(w) ? w : (t.last?.weight_g ?? null), profile: status.p || t.last?.profile || '' }, ended: null };
  }
  if (t.running && t.last) return { running: false, startedAt: t.startedAt, last: t.last, ended: { ...t.last, startedAt: t.startedAt, endedAt: now } };
  if (t.ended && now - t.ended.endedAt > keepMs) return { ...t, ended: null };
  return t;
}

/** What the "last shot" card says: { profile, figures: [{ label, value, unit }] }; a figure the status never gave shows a dash, never a zero. */
export function postShotModel(ended, row) {
  if (!ended) return null;
  const figures = [
    { label: 'Time', value: finite(ended.elapsed_s) ? f1(ended.elapsed_s) : '–', unit: finite(ended.elapsed_s) ? 's' : '' },
    { label: 'Yield', value: finite(ended.weight_g) ? f1(ended.weight_g) : '–', unit: finite(ended.weight_g) ? 'g' : '' },
  ];
  if (row && finite(num(row.tech_score))) figures.push({ label: 'Technical score', value: String(Math.round(num(row.tech_score))), unit: '', calculated: true });
  return { profile: ended.profile || (row?.profile_name ?? ''), figures, shotId: row && Number.isInteger(row.id) ? row.id : null };
}

/** Which recorded shot it was: the newest row (by time) whose duration matches the one we watched (±3 s) and that is not older than an hour; null when none. */
export function matchShotRow(rows, ended) {
  if (!Array.isArray(rows) || !ended || !finite(ended.elapsed_s)) return null;
  const hour = 60 * 60 * 1000;
  let best = null, bestT = -Infinity;
  for (const r of rows) {
    const d = num(r.duration_s), t = Date.parse(r.timestamp_iso_utc);
    if (!finite(d) || Math.abs(d - ended.elapsed_s) > 3 || !Number.isFinite(t)) continue;
    if (finite(ended.endedAt) && t < ended.endedAt - hour) continue;
    if (t > bestT) { best = r; bestT = t; }
  }
  return best;
}
