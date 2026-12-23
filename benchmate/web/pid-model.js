// @ts-check
// A boiler model fitted to the heat-ups, and the PID it implies (spec 2026-11-06-v1.4-pid-model-fit-design.md). Pure functions: nothing is read, sent or written.
export const LIMITS = {
  fullHp: 95, backoffHp: 90, backoffSamples: 2, nearTargetC: 8, minRiseC: 6, minStartGapC: 10, minWindowS: 15, startWithinS: 5,
  pumpOffFlow: 0.01, maxRms: 1.0, lRange: [1, 10], lStep: 0.25, tauRange: [0.5, 40], tauFactor: 1.15, refineRounds: 40,
  minWindows: 3, maxSpread: 0.25, tauC: 1.5, kpRange: [20, 300], kdRange: [50, 800],
};
const fin = v => typeof v === 'number' && Number.isFinite(v);
const median = values => { const v = values.filter(fin).sort((a, b) => a - b); if (!v.length) return null; const m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
const mad = values => { const m = median(values); return m === null ? null : median(values.filter(fin).map(v => Math.abs(v - m))); };

/** The full-power stretch of one heat-up: { points: [{t, y}] (t from 0 at the start of the stretch), target } or { reason }. Rows: [t_s, ct, tt, hp, pw, fl, pr]. */
export function windowOf(rows) {
  const r = (Array.isArray(rows) ? rows : []).filter(x => Array.isArray(x) && x.slice(0, 4).every(fin));
  if (r.length < 5) return { reason: 'too few samples' };
  const first = r.findIndex(x => x[3] >= LIMITS.fullHp);
  if (first < 0) return { reason: 'the heater never reached full power' };
  const start = Array.isArray(rows) && Array.isArray(rows[0]) && fin(rows[0][0]) ? rows[0][0] : r[0][0];   // the record's own start, not the first row that has numbers
  if (r[first][0] - start > LIMITS.startWithinS) return { reason: 'the heater was not at full power from the start' };
  const target = median(r.map(x => x[2]));
  if (!(target - r[first][1] >= LIMITS.minStartGapC)) return { reason: 'a warm start' };
  let end = r.length - 1, low = 0;
  for (let i = first; i < r.length; i++) {
    low = r[i][3] < LIMITS.backoffHp ? low + 1 : 0;
    if (low >= LIMITS.backoffSamples) { end = i - LIMITS.backoffSamples; break; }
    if (r[i][1] >= target - LIMITS.nearTargetC) { end = i; break; }
  }
  const w = r.slice(first, end + 1);
  if (w.some(x => fin(x[5]) && x[5] >= LIMITS.pumpOffFlow)) return { reason: 'the pump was on' };
  if (w.length < 2 || w[w.length - 1][0] - w[0][0] < LIMITS.minWindowS) return { reason: 'too short' };
  if (w[w.length - 1][1] - w[0][1] < LIMITS.minRiseC) return { reason: 'too small a rise' };
  const t0 = w[0][0];
  return { points: w.map(x => ({ t: x[0] - t0, y: x[1] })), target };
}

const shape = (t, L, tau) => { const x = t - L; return x <= 0 ? 0 : x - tau * (1 - Math.exp(-x / tau)); };
/** Least squares of y = a + k * shape for one (L, tau): { a, k, sse }, or null when the shape is flat. */
function regress(points, L, tau) {
  let n = 0, sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
  for (const p of points) { const s = shape(p.t, L, tau); n++; sx += s; sy += p.y; sxx += s * s; sxy += s * p.y; syy += p.y * p.y; }
  const d = n * sxx - sx * sx;
  if (d < 1e-9) return null;
  const k = (n * sxy - sx * sy) / d, a = (sy - k * sx) / n;
  return { a, k, sse: Math.max(0, syy - 2 * a * sy - 2 * k * sxy + n * a * a + 2 * a * k * sx + k * k * sxx) };
}
/** The model's temperature at t seconds from the start of the stretch, for drawing. */
export const modelAt = (fit, t) => fit.a + fit.k * shape(t, fit.L, fit.tau);

/** { L, k, tau, a, rms } for the points of one window, or { reason }. */
export function fitWindow(points) {
  const [l0, l1] = LIMITS.lRange, [t0, t1] = LIMITS.tauRange;
  /** @type {any} */ let best = null;
  const tryCell = (L, tau) => { const f = regress(points, L, tau); if (f && f.k > 0 && (!best || f.sse < best.sse)) best = { L, tau, ...f }; };
  for (let L = l0; L <= l1 + 1e-9; L += LIMITS.lStep) for (let tau = t0; tau <= t1 * 1.0001; tau *= LIMITS.tauFactor) tryCell(L, tau);
  if (!best) return { reason: 'no rising curve' };
  let dL = LIMITS.lStep, dT = best.tau * (LIMITS.tauFactor - 1);
  for (let i = 0; i < LIMITS.refineRounds; i++) {
    const L0 = best.L, T0 = best.tau;
    for (const [L, tau] of [[L0 - dL, T0], [L0 + dL, T0], [L0, T0 - dT], [L0, T0 + dT]]) if (L >= l0 && L <= l1 && tau >= t0 && tau <= t1) tryCell(L, tau);
    if (best.L === L0 && best.tau === T0) { dL /= 2; dT /= 2; }
  }
  const rms = Math.sqrt(best.sse / points.length);
  const edge = best.L >= l1 - 1e-6 || best.L <= l0 + 1e-6 || best.tau >= t1 - 1e-6 || best.tau <= t0 + 1e-6;
  if (edge) return { reason: 'a parameter at the edge of its range' };
  if (rms > LIMITS.maxRms) return { reason: `the model does not follow the curve (RMS ${rms.toFixed(1)} °C)` };
  return { L: best.L, k: best.k, tau: best.tau, a: best.a, rms };
}

const SEEN_LATE = 'the heat-up was seen only from partway';
/** The heat-up records ({ samples, started_at_utc, from_start }, oldest first) -> { status, L, k, tau, spread, relK, used, skipped: [{reason, n}], rms, latest }. */
export function summarize(records) {
  /** @type {any[]} */ const fits = [], reasons = new Map();
  for (const rec of records) {
    if (rec?.from_start === false) { reasons.set(SEEN_LATE, (reasons.get(SEEN_LATE) || 0) + 1); continue; }   // seen only from partway: its start is not the heater's
    const w = windowOf(rec?.samples);
    const f = w.points ? fitWindow(w.points) : w;
    if (f.reason) { reasons.set(f.reason, (reasons.get(f.reason) || 0) + 1); continue; }
    fits.push({ ...f, points: w.points, started: rec.started_at_utc });
  }
  const skipped = [...reasons].map(([reason, n]) => ({ reason, n })).sort((a, b) => b.n - a.n);
  if (!fits.length) return { status: 'none', used: 0, skipped };
  const L = median(fits.map(f => f.L)), k = median(fits.map(f => f.k)), tau = median(fits.map(f => f.tau));
  const spread = { L: mad(fits.map(f => f.L)), k: mad(fits.map(f => f.k)), tau: mad(fits.map(f => f.tau)) };
  const relK = spread.k / k;
  const status = fits.length < LIMITS.minWindows ? 'few' : relK >= LIMITS.maxSpread ? 'noisy' : 'ok';
  return { status, L, k, tau, spread, relK, used: fits.length, skipped, rms: median(fits.map(f => f.rms)), latest: fits[fits.length - 1] };
}

/** SIMC for an integrating process with dead time and a lag; the output is 0-1000. -> { kp, ki, kd, clamped: ['kp'|'kd'], raw } */
export function simcPid({ L, k, tau }) {
  const tauC = LIMITS.tauC * L, kp0 = 1000 / (k * (tauC + L)), ti = 4 * (tauC + L);
  const clamp = (v, /** @type {any} */ [lo, hi]) => Math.min(hi, Math.max(lo, v));
  // a Kp held to the machine's range keeps the times Ti and Td: Ki and Kd follow the Kp that is actually suggested
  const kp = clamp(kp0, LIMITS.kpRange), kd0 = kp * tau, kd = clamp(kd0, LIMITS.kdRange), clamped = [];
  if (kp !== kp0) clamped.push('kp');
  if (kd !== kd0) clamped.push('kd');
  return { kp, ki: kp / ti, kd, clamped, raw: { kp: kp0, ki: kp0 / ti, kd: kp0 * tau } };
}
