// @ts-check
// What the PID section's "Ask AI" sends to the AI of Settings -> AI (POST /api/pid/advice), built only when the button is pressed: the
// heat-up, rest-ripple, shot-holding and heater figures per PID value, relative times, and the rule-based observations. Never sent:
// profile or phase names, ratings, notes, coffee, milk, shot ids, file names, dates, the machine's address. Pure functions, Node-tested.
import { canonPid, isCoolDown } from './pid-advice.js';

export const ALLOWED_TOP = ['current_pid', 'pid_since_s', 'heater_w', 'pids', 'observations', 'rule_advice', 'flushes'];
export const MAX_HEATUPS = 20, MAX_SHOTS = 10, MAX_FLUSHES = 10;

const fin = v => typeof v === 'number' && Number.isFinite(v);
const num = v => (fin(v) ? v : null);
const ago = (iso, now) => {
  const t = Date.parse(iso);
  return fin(t) && fin(now) ? Math.max(0, Math.round((now - t) / 1000)) : null;
};

function heatupFigures(h, now) {
  const rest = h.rest && typeof h.rest === 'object' ? { sd: num(h.rest.sd), p2p: num(h.rest.p2p), mean_error: num(h.rest.mean_error), hp_avg: num(h.rest.hp_avg) } : null;
  return { ago_s: ago(h.finished_at_utc || h.started_at_utc, now), target_c: num(h.target_c), start_c: num(h.start_c), overshoot_c: num(h.overshoot_c),
    settle_s: num(h.settle_s), total_s: num(h.total_s), from_start: !!h.from_start, cool_down: isCoolDown(h), hp_avg: num(h.hp_avg), hp_max: num(h.hp_max), hp_saturated_s: num(h.hp_saturated_s), rest };
}

function shotFigures(s, now) {
  const f = s.figures && typeof s.figures === 'object' ? s.figures : {}, main = f.main && typeof f.main === 'object' ? f.main : {};
  const heater = s.heater && typeof s.heater === 'object'
    ? { hp_avg: num(s.heater.hp_avg), hp_max: num(s.heater.hp_max), hp_saturated_s: num(s.heater.hp_saturated_s), hp_at_min_temp: num(s.heater.hp_at_min_temp), min_ct: num(s.heater.min_ct) } : null;
  return { ago_s: ago(s.timestamp_iso_utc, now), target_c: num(f.target_c), flow_avg: num(f.flow_avg), water_ml: num(f.water_ml),
    water_ml_by_phase: (Array.isArray(f.water_by_phase) ? f.water_by_phase : []).map(p => num(p?.ml)).filter(v => v !== null),
    since_prev_s: num(s.since_prev_s ?? f.since_prev_s),
    main: { mean_error: num(main.mean_error), sd: num(main.sd), max_drop: num(main.max_drop), recover_s: num(main.recover_s) }, heater };
}

/**
 * pidContext({ pid, since, now, heatups, shots, observations, advice }) -> the summary to send.
 *   heatups: GET /api/pid rows (all PID values); shots: /api/pid/shots rows each with `figures` (pid-figures.js) - only those under the
 *   current `pid` without a PID change inside count; advice: the rule-based result. At most 20 heat-ups and 10 shots, the newest, oldest first.
 * @param {any} [opts]
 */
export function pidContext({ pid, since, now, heatups, flushes, shots, observations, advice, heaterW } = {}) {
  const current = canonPid(pid);
  const groups = new Map();
  const group = key => { if (!groups.has(key)) groups.set(key, { pid: key, heatups: [], shots: [] }); return groups.get(key); };
  if (current) group(current);
  const time = h => Date.parse(h.finished_at_utc || h.started_at_utc) || 0;
  const newest = (Array.isArray(heatups) ? heatups : []).filter(h => canonPid(h?.pid)).sort((a, b) => time(a) - time(b)).slice(-MAX_HEATUPS);
  for (const h of newest) group(canonPid(h.pid)).heatups.push(heatupFigures(h, now));
  const mine = (Array.isArray(shots) ? shots : []).filter(s => current && canonPid(s?.pid) === current && !s.pid_changed)
    .sort((a, b) => (Date.parse(a.timestamp_iso_utc) || 0) - (Date.parse(b.timestamp_iso_utc) || 0)).slice(-MAX_SHOTS);
  for (const s of mine) group(current).shots.push(shotFigures(s, now));
  // how the boiler recovered after the newest flushes and backflushes under the current PID (no times of day: seconds ago only)
  const flushed = (Array.isArray(flushes) ? flushes : []).filter(f => current && canonPid(f?.pid) === current)
    .sort((a, b) => (Date.parse(a.started_at_utc) || 0) - (Date.parse(b.started_at_utc) || 0)).slice(-MAX_FLUSHES)
    .map(f => ({ ago_s: ago(f.started_at_utc, now), flush_s: num(f.duration_s), dip_c: num(f.drop_c), back_in_s: num(f.recover_s), settled_in_s: num(f.settle_s), overshoot_c: num(f.overshoot_c), hp_saturated_s: num(f.hp_saturated_s) }));
  const out = { current_pid: current, pid_since_s: ago(since, now), heater_w: num(heaterW), pids: [...groups.values()], observations: (Array.isArray(observations) ? observations : []).map(String).slice(0, 12), flushes: flushed };
  if (advice && typeof advice === 'object') out.rule_advice = { status: advice.status ?? null, coefficient: advice.coefficient ?? null, direction: advice.direction ?? null, step_pct: num(advice.step_pct), value: num(advice.value), reason: String(advice.reason ?? '') };
  return out;
}

// A short stable key of the summary without its relative times, so the same data is not asked twice (cyrb53, 14 hex digits).
export function contextKey(ctx) {
  const text = JSON.stringify(ctx, (k, v) => (k === 'ago_s' || k === 'pid_since_s' ? undefined : v));
  let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 2654435761);
    h2 = Math.imul(h2 ^ c, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16).padStart(14, '0');
}
