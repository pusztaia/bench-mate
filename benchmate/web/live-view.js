// @ts-check
// The Dashboard's live view without the DOM: one history sample from a status, the 5-minute window, shot focus,
// the chart's axes, the figures above the chart and the water meter's split. index.html draws with these;
// tests/run-tests.mjs tests them.

export const HISTORY_WINDOW_MS = 5 * 60 * 1000;  // keep the last 5 minutes, whatever the poll rate

export const num = v => (v == null || v === '' || !Number.isFinite(Number(v)) ? null : Number(v));

// The firmware stops a running process when the mode changes; only a running shot is protected.
export const shotRunning = s => { const p = s?.process; return !!(p && p.a && (p.s === 'brew' || p.s === 'infusion') && p.u !== 1); };

// The heater's duty in %: standby switches the heater off, but the machine keeps sending the last value it had (`hp` is the PID's last output), so standby shows 0.
export const heaterDuty = s => (Number(s?.m) === 0 ? 0 : num(s?.hp));

// The weight on the machine's scale (or its flow estimate), undefined when no scale is connected: the firmware keeps the last `cw` after a scale
// switches off, so it must not be shown. A status that says nothing about a scale source (older or partial) is taken as it comes.
export function activeWeight(s) {
  if (!s) return undefined;
  const src = s.scaleSource;
  const live = typeof src === 'string' ? (src === 'hardware' || src === 'estimation' || (src === 'bluetooth' && !!s.bc)) : (s.bc === undefined || !!s.bc);
  return live ? (s.cw ?? s.bw) : undefined;
}

// One chart sample from a live status (missing values are NaN: a gap in the line).
export function historySample(s, t) {
  const w = activeWeight(s);
  // no temperature target in standby (the machine reports 0 °C): a gap in the target line, not a drop to 0
  const tt = Number(s.m) === 0 || !(Number(s.tt) > 0) ? NaN : Number(s.tt);
  return { t, ct: Number(s.ct), tt, pr: Number(s.pr), pt: Number(s.pt),
    // a scale not tared yet can read below 0: the chart shows no negative weight
    fl: Number(s.fl), tf: Number(s.tf), cw: w == null ? NaN : Math.max(0, Number(w)), run: s.process && s.process.a ? 1 : 0,
    // the weight a volumetric phase stops at (g): the dashed line of the weight lane
    wt: s.process && s.process.tt === 'volumetric' && Number(s.process.pt) > 0 ? Number(s.process.pt) : NaN };
}

// Drops the samples older than the window (in place) and returns the history.
export function trimHistory(history, now, windowMs = HISTORY_WINDOW_MS) {
  const cutoff = now - windowMs;
  while (history.length && history[0].t < cutoff) history.shift();
  return history;
}

// The server's last 5 minutes (GET /api/live/history: status subsets with `t` in server ms) laid over the page's own
// samples: what arrived while the page was hidden or closed. `offset` = this clock − the server's. The page's samples
// older than the server's first one stay; a pause longer than gapMs breaks the lines (a sample of NaNs).
export const HISTORY_GAP_MS = 5000;
export function mergeServerHistory(local, samples, offset = 0, gapMs = HISTORY_GAP_MS) {
  const server = (samples || []).filter(s => Number.isFinite(s?.t)).map(s => historySample(s, s.t + offset));
  if (!server.length) return local;
  const out = local.filter(p => p.t < server[0].t);
  for (const p of server) {
    const prev = out[out.length - 1];
    if (prev && p.t - prev.t > gapMs) out.push(historySample({}, prev.t + 1));
    out.push(p);
  }
  return out;
}

// Shot focus: while a process runs (the newest sample's `run`), only that run from its first sample, and the one
// before it so the lines start from rest.
export function focusWindow(points) {
  const focus = points.length > 0 && !!points[points.length - 1].run;
  if (!focus) return { focus, points };
  let start = points.length - 1;
  while (start > 0 && points[start - 1].run) start--;
  return { focus, points: points.slice(Math.max(0, start - 1)) };
}

// The time spans a process ran, as [from, to] times (the shaded bands).
export function runSpans(points) {
  const spans = [];
  let from = null;
  points.forEach((p, i) => {
    if (p.run && from == null) from = p.t;
    if (from != null && (!p.run || i === points.length - 1)) { spans.push([from, p.t]); from = null; }
  });
  return spans;
}

export function niceRange(values, floorSpan) {
  const finite = values.filter(Number.isFinite);
  if (!finite.length) return [0, floorSpan];
  let lo = Math.min(...finite), hi = Math.max(...finite);
  if (hi - lo < floorSpan) { const mid = (hi + lo) / 2; lo = mid - floorSpan / 2; hi = mid + floorSpan / 2; }
  const pad = (hi - lo) * 0.12;
  return [lo - pad, hi + pad];
}

// Four equal steps of a round size (1, 2, 2.5, 3, 4, 5, 6, 8 × 10ⁿ) that cover lo..hi: the grid lines get round labels.
export function niceTicks(lo, hi, min = -Infinity) {
  const raw = (hi - lo) / 4, mag = 10 ** Math.floor(Math.log10(raw));
  for (const m of [1, 2, 2.5, 3, 4, 5, 6, 8, 10, 20]) {
    const step = m * mag, from = Math.max(min, Math.floor(lo / step) * step);
    if (from + 4 * step >= hi) return [from, from + 4 * step];
  }
  return [lo, hi];
}

export function historyPath(points, x, y, field) {
  let d = '', gap = true;  // a missing value breaks the line
  for (const p of points) {
    const v = p[field];
    if (!Number.isFinite(v)) { gap = true; continue; }
    d += `${gap ? 'M' : 'L'}${x(p.t).toFixed(1)},${y(v).toFixed(1)} `;
    gap = false;
  }
  return d.trim();
}

// The figures above the chart while a process runs (null = hidden with its label), from the status' `process`
// and the selected profile's planned length (s; null when unknown).
export function shotFigures(proc, pkr, planned) {
  if (!proc) return null;
  const elapsed = num(proc.e) == null ? null : num(proc.e) / 1000;
  const pt = num(proc.pt), pp = num(proc.pp), r = num(pkr);
  const volumetric = proc.tt === 'volumetric';
  return {
    phase: proc.l || (proc.s === 'infusion' ? 'Infusion' : 'Brewing'),
    stepLabel: volumetric ? 'Weight to target' : 'Phase left',
    step: pt == null || pp == null ? null : volumetric ? `${Math.max(0, pt - pp).toFixed(1)} g` : `${Math.max(0, Math.ceil((pt - pp) / 1000))} s`,
    elapsed: elapsed == null ? null : `${elapsed.toFixed(1)} s`,
    left: planned && elapsed != null ? `${Math.max(0, Math.ceil(planned - elapsed))} s` : null,
    barPct: planned && elapsed != null ? Math.min(100, elapsed / planned * 100) : 0,
    resistance: r != null && r > 0 && r < 100 ? r.toFixed(2) : null,
  };
}

// The water meter: while a process runs, the cup's weight in full colour and the water the puck holds after it.
export function waterParts(water, weight, running) {
  const inCup = water != null && weight != null && running ? Math.min(weight, water) : null;
  return inCup == null ? { parts: [water, null], held: null } : { parts: [inCup, water - inCup], held: water - inCup };
}

// A bar meter's fill, in % of its scale (0 when there is no value).
export const meterPct = (v, max) => v == null ? 0 : Math.max(0, Math.min(100, v / max * 100));

// A profile's planned length: the sum of its phase durations (s), null without any.
export function profileSeconds(profile) {
  const total = (profile?.phases || []).reduce((a, ph) => a + Math.max(0, Number(ph.duration) || 0), 0);
  return total > 0 ? total : null;
}
