// @ts-check
// The PID simulator of Diagnose -> PID (1.5.5): a small model of the boiler (the dead time L, the heating rate k and the lag tau that pid-model.js fits to the
// machine's heat-ups) under a controller that works the way the GaggiMate's heater controller is documented to: once a second, the output 0-1000 is
// Kp*e + I + Kd*de + a feed-forward from the water flow (Kff), clamped, with the integral held back while the output is at its limit. Pure functions: nothing
// is read, sent or written; the picture is a teaching model, not a measurement. Tested in tests/run-pid-sim.mjs.

export const SCENARIOS = ['heatup', 'shot', 'step', 'recorded'];
export const DEFAULTS = {
  plant: { L: 3, k: 2, tau: 10 },     // an example boiler (its heat-up under Kp 30 · Ki 0.21 · Kd 340 looks like the owner's: about 4.5 °C over, 25 s at full power), used when no heat-up model is available
  heaterW: 1100, ambientC: 25, inletC: 23, targetC: 94, startC: 20,
  holdFrac: 0.03,        // the share of full power that holds the target at rest (heat lost to the room)
  waterShare: 0.27,       // how much of the cold water's heat the heater has to replace within the shot (the boiler's own heat covers the rest)
  flow: 2, flowStartS: 5, flowS: 25, stepC: 4, stepAtS: 5,
  quantC: 0.1,           // the temperature sensor's resolution
};
const DT = 0.25;         // the plant's step, seconds; the controller runs every fourth step (1 Hz)
const fin = v => typeof v === 'number' && Number.isFinite(v);
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** The feed-forward output (0-1000 units) for a water flow: Kff * (4.18 * (target - inlet) * flow + 5) / 0.95, only when Kff > 0 and water flows. */
export function feedForward(kff, targetC, flow, inletC = DEFAULTS.inletC) {
  return kff > 0 && flow > 0.01 ? kff * (4.18 * Math.max(0, targetC - inletC) * flow + 5) / 0.95 : 0;
}

/** The scenario's setup: { t0 (start temperature), sp(t) (target), flow(t) (ml/s), end (seconds), steady (start at rest on the target) }. */
export function scenarioSetup(name, plant, o = {}) {
  const c = { ...DEFAULTS, ...o };
  if (name === 'heatup') {
    const rise = Math.max(20, c.targetC - c.startC);
    return { t0: c.startC, sp: () => c.targetC, flow: () => 0, end: Math.round(clamp(3.5 * rise / Math.max(plant.k, 0.05) + 80, 150, 900)), steady: false };
  }
  if (name === 'shot') {
    return { t0: c.targetC, sp: () => c.targetC, flow: t => (t >= c.flowStartS && t < c.flowStartS + c.flowS ? c.flow : 0), end: Math.round(c.flowStartS + c.flowS + 40), steady: true };
  }
  if (name === 'recorded' && /** @type {any} */ (c).rec) {   // a shot the machine recorded: its water, its target and its start (the heater's output then is taken as the controller's)
    const r = /** @type {any} */ (c).rec, at = (arr, t) => arr[Math.max(0, Math.min(arr.length - 1, Math.floor(t / r.dt + 1e-9)))];
    return { t0: r.temp[0], sp: t => at(r.sp, t), flow: t => at(r.flow, t), end: r.end, steady: false, u0: (r.hp[0] || 0) / 100, integral0: (r.hp[0] || 0) * 10 };
  }
  return { t0: c.targetC, sp: t => (t >= c.stepAtS ? c.targetC + c.stepC : c.targetC), flow: () => 0, end: 150, steady: true };
}

/** A recorded curve ({ columns: [t_s, ct, tt, hp, pw, fl, pr], samples, interval_s, pid }) in the form the simulator takes, or null when it is unusable. */
export function recordedFrom(rec) {
  const cols = rec?.columns, rows = rec?.samples;
  if (!Array.isArray(cols) || !Array.isArray(rows) || rows.length < 20) return null;
  const ix = n => cols.indexOf(n);
  const [it, ic, itt, ih, ifl] = ['t_s', 'ct', 'tt', 'hp', 'fl'].map(ix);
  if ([it, ic, itt, ih, ifl].some(i => i < 0)) return null;
  const clean = rows.filter(r => Array.isArray(r) && [r[it], r[ic], r[itt], r[ih]].every(fin));
  if (clean.length < 20) return null;
  const dt = fin(rec.interval_s) && rec.interval_s > 0 ? rec.interval_s : (clean[clean.length - 1][it] - clean[0][it]) / (clean.length - 1);
  if (!(dt > 0)) return null;   // equal times: no step to simulate with
  const t0 = clean[0][it];
  return { dt, t: clean.map(r => r[it] - t0), temp: clean.map(r => r[ic]), sp: clean.map(r => r[itt]), hp: clean.map(r => r[ih]), flow: clean.map(r => (fin(r[ifl]) ? r[ifl] : 0)), end: clean[clean.length - 1][it] - t0, pid: rec.pid };
}

/** One run. pid { kp, ki, kd, kff }, plant { L, k, tau }, name one of SCENARIOS, options as DEFAULTS. -> { t[], temp[], sp[], flow[], out[] (0-1000), p[], i[], d[], ff[] (output units, per second), end, metrics } */
export function simulate({ pid, plant, name, ...opt }) {
  const c = { ...DEFAULTS, ...opt };
  const { L, k, tau } = plant;
  const setup = scenarioSetup(name, plant, c);
  const kp = +pid.kp || 0, ki = +pid.ki || 0, kd = +pid.kd || 0, kff = +pid.kff || 0;
  const delaySteps = Math.max(0, Math.round(L / DT));
  const u0 = setup.u0 ?? (setup.steady ? c.holdFrac : 0);
  const queue = new Array(delaySteps).fill(u0);
  let temp = setup.t0, lagged = u0;
  let integral = setup.integral0 ?? (setup.steady ? c.holdFrac * 1000 : 0), prevErr = null, uNow = u0;
  let sensed = Math.round(temp / c.quantC) * c.quantC;
  const draw = (T, flow) => (flow > 0.01 ? c.waterShare * 4.18 * Math.max(0, T - c.inletC) * flow / c.heaterW : 0);
  const ref = Math.max(5, c.targetC - c.ambientC);
  const r = { t: [], temp: [], sp: [], flow: [], out: [], p: [], i: [], d: [], ff: [] };
  const n = Math.round(setup.end / DT);
  let held = { out: 0, p: 0, i: 0, d: 0, ff: 0 }, satS = 0;
  for (let s = 0; s <= n; s++) {
    const t = s * DT, sp = setup.sp(t), flow = setup.flow(t);
    if (s % 4 === 0) {   // the controller, once a second, on the sensor's reading
      sensed = Math.round(temp / c.quantC) * c.quantC;
      const e = sp - sensed;
      const P = kp * e, D = prevErr === null ? 0 : kd * (e - prevErr), FF = feedForward(kff, sp, flow, c.inletC);
      prevErr = e;
      let total = P + integral + D + FF;
      const pushing = (total >= 1000 && e > 0) || (total <= 0 && e < 0);
      if (!pushing) integral += ki * e;
      integral = clamp(integral, -1000, 1000);
      total = clamp(P + integral + D + FF, 0, 1000);
      held = { out: total, p: P, i: integral, d: D, ff: FF };
      uNow = total / 1000;
      if (total >= 999) satS += 1;
    }
    r.t.push(t); r.temp.push(temp); r.sp.push(sp); r.flow.push(flow);
    r.out.push(held.out); r.p.push(held.p); r.i.push(held.i); r.d.push(held.d); r.ff.push(held.ff);
    // the plant: the heater's power reaches the water after the dead time and a lag; the room and the cold water take heat away
    queue.push(uNow);
    const delayed = delaySteps ? queue.shift() : uNow;
    lagged += (delayed - lagged) * (DT / Math.max(tau, DT));
    const loss = c.holdFrac * (temp - c.ambientC) / ref + draw(temp, flow);
    temp += k * (lagged - loss) * DT;
  }
  r.end = setup.end;
  r.metrics = metricsOf(name, r, c, setup, satS);
  return r;
}

/** The figures a scenario is judged by, from a run. */
export function metricsOf(name, r, c, setup, satS) {
  const T = r.temp, t = r.t, sp = r.sp;
  const last = sp[sp.length - 1];
  const m = { satS: Math.round(satS), maxOut: Math.round(Math.max(...r.out) / 10) };
  const firstWithin = (band, from = 0, target = last) => { for (let i = from; i < T.length; i++) if (Math.abs(T[i] - target) <= band) return i; return -1; };
  const settleIdx = (band, from, target) => { let idx = -1; for (let i = T.length - 1; i >= from; i--) { if (Math.abs(T[i] - target) > band) { idx = i + 1; break; } if (i === from) idx = from; } return idx >= T.length ? -1 : idx; };
  if (name === 'heatup') {
    const hi = Math.max(...T);
    m.overshoot = Math.max(0, hi - last);
    const rise = firstWithin(1);
    m.riseS = rise >= 0 ? t[rise] : null;
    const st = settleIdx(0.5, 0, last);
    m.settleS = st >= 0 ? t[st] : null;
  } else if (name === 'recorded') {
    let lo = 0, hi = 0, sq = 0;
    for (let i = 0; i < T.length; i++) { const e = T[i] - sp[i]; lo = Math.max(lo, -e); hi = Math.max(hi, e); sq += e * e; }
    m.maxDrop = lo; m.maxRise = hi; m.rms = Math.sqrt(sq / T.length); m.dropAtEnd = sp[sp.length - 1] - T[T.length - 1]; m.recoverS = null;
  } else if (name === 'shot') {
    const a = Math.round(c.flowStartS / DT);
    let lo = Infinity, hi = -Infinity;
    for (let i = a; i < T.length; i++) { lo = Math.min(lo, T[i]); hi = Math.max(hi, T[i]); }
    m.maxDrop = Math.max(0, last - lo);
    m.maxRise = Math.max(0, hi - last);
    const endIdx = Math.min(T.length - 1, Math.round((c.flowStartS + c.flowS) / DT));
    m.dropAtEnd = last - T[endIdx];
    const st = settleIdx(0.5, endIdx, last);
    m.recoverS = st >= 0 ? Math.max(0, t[st] - (c.flowStartS + c.flowS)) : null;
  } else {
    const a = Math.round(c.stepAtS / DT);
    let hi = -Infinity;
    for (let i = a; i < T.length; i++) hi = Math.max(hi, T[i]);
    m.overshoot = Math.max(0, hi - last);
    const rise = firstWithin(1, a);
    m.riseS = rise >= 0 ? t[rise] - c.stepAtS : null;
    const st = settleIdx(0.5, a, last);
    m.settleS = st >= 0 ? t[st] - c.stepAtS : null;
  }
  return m;
}

/** What each K does at the values set, in numbers a reader can check against the picture: the heater's share (of full power) it adds in a typical case. */
export function perK(pid, o = {}) {
  const c = { ...DEFAULTS, ...o };
  const pct = units => units / 10;
  return {
    kp: { per: pct(pid.kp), text: `1 °C below the target adds ${fmt(pct(pid.kp))} % heater, at once, and takes it away again as the error shrinks.` },
    ki: { per: pct(pid.ki * 60), text: `Every second it adds ${fmt(pct(pid.ki), 2)} % per °C of error: 1 °C of error for a minute adds ${fmt(pct(pid.ki * 60))} %. It is what removes a lasting offset.` },
    kd: { per: pct(pid.kd * 0.1), text: `Temperature rising by 0.1 °C each second takes ${fmt(pct(pid.kd * 0.1))} % off (falling adds it): it brakes before the target is reached, and a noisy reading makes it jump.` },
    kff: { per: pct(feedForward(pid.kff, c.targetC, c.flow, c.inletC)), text: `With ${fmt(c.flow)} ml/s flowing it lifts the heater by ${fmt(pct(feedForward(pid.kff, c.targetC, c.flow, c.inletC)))} % straight away, before the temperature has fallen at all.` },
  };
}
const fmt = (v, d = 1) => (fin(v) ? v.toFixed(d).replace(/\.0+$/, '').replace(/(\.\d*?)0+$/, '$1') : '–');

const NAMES = { kp: 'Kp', ki: 'Ki', kd: 'Kd', kff: 'Kff' };
/** One or two sentences on what the run shows, with the numbers, beside the run with the machine's own values (base) when there is one. */
export function describe({ name, now, base, moved }) {
  const m = now.metrics, b = base?.metrics;
  const bits = [];
  const cmp = (label, v, w, unit, d = 1) => {
    if (!fin(v)) return;
    if (!fin(w) || Math.abs(v - w) < Math.max(0.05, Math.abs(w) * 0.08)) bits.push(`${label} ${fmt(v, d)} ${unit}`);
    else bits.push(`${label} ${fmt(v, d)} ${unit} (was ${fmt(w, d)})`);
  };
  if (name === 'heatup') {
    cmp('overshoot', m.overshoot, b?.overshoot, '°C'); cmp('within 1 °C after', m.riseS, b?.riseS, 's', 0); cmp('settled after', m.settleS, b?.settleS, 's', 0);
  } else if (name === 'shot' || name === 'recorded') {
    cmp('largest drop', m.maxDrop, b?.maxDrop, '°C');
    if (m.dropAtEnd >= 0.1) cmp('still below the target when the water stops by', m.dropAtEnd, b?.dropAtEnd, '°C');
    if (m.maxRise >= 0.3) cmp('rise above the target', m.maxRise, b?.maxRise, '°C');
    if (fin(m.recoverS)) cmp('back within 0.5 °C after', m.recoverS, b?.recoverS, 's', 0);
  } else {
    cmp('overshoot', m.overshoot, b?.overshoot, '°C'); cmp('within 1 °C after', m.riseS, b?.riseS, 's', 0); cmp('settled after', m.settleS, b?.settleS, 's', 0);
  }
  const lead = moved ? `${NAMES[moved]}: ` : '';
  let why = '';
  if (name === 'heatup' && m.overshoot > 3) why = 'The temperature runs past the target: the heater keeps pushing while the heat is still on its way. Less Kp or Ki, or more Kd, shortens that.';
  else if (name === 'heatup' && fin(m.settleS) && m.settleS > m.riseS + 60) why = 'It reaches the target but takes long to settle: a small Ki and Kd keep it creeping up.';
  else if ((name === 'shot' || name === 'recorded') && m.maxRise > 1.5) why = 'The heater gives more than the water takes, so the temperature climbs above the target: less Kff.';
  else if ((name === 'shot' || name === 'recorded') && m.maxDrop > 1) why = 'The cold water takes heat faster than the heater gives it: more Kff (it reacts to the water itself) or more Kp/Ki (they react to the fall) shrinks the drop.';
  else if (name === 'step' && m.overshoot > 2) why = 'The new target is overshot: less Kp or Ki, or more Kd.';
  return { text: `${lead}${bits.join(' · ')}.`, why };
}

// ---- a recorded shot: the model's water share and room loss fitted to it, and K values searched on it ----

/** The temperature the boiler model gives when the heater's output is the one the machine recorded (the controller left out): one value per sample. */
export function driveOpenLoop(rec, plant, { waterShare, holdFrac }, o = {}) {
  const c = { ...DEFAULTS, ...o };
  const { L, k, tau } = plant, delaySteps = Math.max(0, Math.round(L / DT));
  const u0 = (rec.hp[0] || 0) / 100;
  const queue = new Array(delaySteps).fill(u0);
  let temp = rec.temp[0], lagged = u0;
  const ref = Math.max(5, c.targetC - c.ambientC), out = [];
  const n = Math.round(rec.end / DT);
  let idx = 0;
  out.push(temp);
  for (let s = 0; s <= n; s++) {
    const t = s * DT;
    while (idx + 1 < rec.t.length && rec.t[idx + 1] <= t + 1e-9) { out.push(temp); idx++; }
    const i = Math.min(rec.hp.length - 1, Math.floor(t / rec.dt + 1e-9));
    const u = rec.hp[i] / 100, flow = rec.flow[i];
    queue.push(u);
    const delayed = delaySteps ? queue.shift() : u;
    lagged += (delayed - lagged) * (DT / Math.max(tau, DT));
    const draw = flow > 0.01 ? waterShare * 4.18 * Math.max(0, temp - c.inletC) * flow / c.heaterW : 0;
    temp += k * (lagged - holdFrac * (temp - c.ambientC) / ref - draw) * DT;
  }
  while (out.length < rec.temp.length) out.push(temp);
  return out.slice(0, rec.temp.length);
}

const rmsOf = (a, b, from = 0) => { let sq = 0, n = 0; for (let i = from; i < a.length; i++) { sq += (a[i] - b[i]) ** 2; n++; } return Math.sqrt(sq / Math.max(1, n)); };

/** Fit the water share and the room loss so the model follows the recorded temperature: { waterShare, holdFrac, rms, rmsFlat } (rmsFlat: a model that ignores the water and the heater). */
export function fitRecorded(rec, plant, o = {}) {
  const from = Math.round(1 / rec.dt);   // the first second is the start's own
  const err = (w, h) => rmsOf(driveOpenLoop(rec, plant, { waterShare: w, holdFrac: h }, o), rec.temp, from);
  let best = { w: DEFAULTS.waterShare, h: DEFAULTS.holdFrac, e: Infinity };
  for (const w of [0.03, 0.06, 0.1, 0.15, 0.2, 0.3, 0.4, 0.55, 0.75, 1, 1.4, 2]) for (const h of [0, 0.01, 0.02, 0.03, 0.05, 0.08]) { const e = err(w, h); if (e < best.e) best = { w, h, e }; }
  let dw = best.w * 0.25, dh = 0.01;
  for (let i = 0; i < 30; i++) {
    let moved = false;
    for (const [w, h] of [[best.w + dw, best.h], [Math.max(0.005, best.w - dw), best.h], [best.w, best.h + dh], [best.w, Math.max(0, best.h - dh)]]) { const e = err(w, h); if (e < best.e - 1e-9) { best = { w, h, e }; moved = true; } }
    if (!moved) { dw /= 2; dh /= 2; }
  }
  const flat = rec.temp.map(() => rec.temp[0]);
  return { waterShare: best.w, holdFrac: best.h, rms: best.e, rmsFlat: rmsOf(flat, rec.temp, from) };
}

const BOUNDS = { kp: [5, 300], ki: [0, 1.5], kd: [0, 800], kff: [0, 1.5] };
/** How well K values do on a run (lower is better): the shortfall of the temperature and, three times as much, its excess, the extremes, how far it is from the target at the end (settling),
 *  a restless heater, a heater held at its limit and straying far from the values the search started from. */
export function costOf(run, pid, from, name = '') {
  const T = run.temp, sp = run.sp, n = T.length;
  // a shot counts while the water runs (and three seconds after): what the temperature does once the shot is over does not matter
  const shot = name === 'shot' || name === 'recorded';
  let w0 = 0, w1 = n - 1;
  if (shot) {
    const on = run.flow.findIndex(v => v > 0.01), off = run.flow.length - 1 - [...run.flow].reverse().findIndex(v => v > 0.01);
    if (on >= 0) { w0 = on; w1 = Math.min(n - 1, off + 12); }
  }
  let neg = 0, pos = 0, lo = 0, hi = 0, tail = 0, tailN = 0;
  for (let i = shot ? w0 : 0; i <= (shot ? w1 : n - 1); i++) {
    const e = T[i] - sp[i];
    if (e < 0) { neg += e * e; lo = Math.max(lo, -e); } else { pos += e * e; hi = Math.max(hi, e); }
    if (!shot && i >= n * 0.6) { tail += e * e; tailN++; }
  }
  let rough = 0, cnt = 0;
  for (let i = 4; i < run.out.length; i += 4) { rough += Math.abs(run.out[i] - run.out[i - 4]) / 10; cnt++; }
  rough /= Math.max(1, cnt);
  let stray = 0;
  for (const key of ['kp', 'ki', 'kd', 'kff']) { const eps = key === 'ki' || key === 'kff' ? 0.05 : 10; stray += Math.log((pid[key] + eps) / (from[key] + eps)) ** 2; }
  const len = shot ? Math.max(1, w1 - w0 + 1) : n;
  return neg / len + 3 * pos / len + 0.4 * lo * lo + 1.5 * hi * hi + 2 * tail / Math.max(1, tailN) + 0.004 * rough * rough + 0.03 * stray + 0.3 * (run.metrics.satS / Math.max(1, run.end));
}

/** The K values that put the temperature best on the target in a scenario of the model: a pattern search from the values now and from a few other starts, deterministic.
 *  -> { pid, run, startRun, cost, costFrom }. opts as simulate()'s (the plant, the scenario's settings, a recorded shot with its fit). */
export function optimizeK({ plant, name, from, starts = [], ...opts }) {
  const runOf = pid => simulate({ pid, plant, name, ...opts });
  const clampPid = p => { const q = {}; for (const key of Object.keys(BOUNDS)) q[key] = Math.min(BOUNDS[key][1], Math.max(BOUNDS[key][0], Number.isFinite(+p[key]) ? +p[key] : BOUNDS[key][0])); return q; };
  const start0 = clampPid(from), startRun = runOf(start0), costFrom = costOf(startRun, start0, start0, name);
  let best = null;
  for (const begin of [start0, ...starts.map(clampPid)]) {
    let cur = begin, curRun = runOf(cur), curCost = costOf(curRun, cur, start0, name);
    for (const factor of [1.7, 1.35, 1.15, 1.06]) {
      for (let round = 0; round < 14; round++) {
        let moved = false;
        for (const key of ['kff', 'ki', 'kp', 'kd']) {
          const step = key === 'ki' || key === 'kff' ? Math.max(0.01, cur[key] * (factor - 1)) : cur[key] * (factor - 1) + 1;
          for (const v of [cur[key] + step, cur[key] - step]) {
            const cand = clampPid({ ...cur, [key]: v }), run = runOf(cand), cost = costOf(run, cand, start0, name);
            if (cost < curCost - 1e-9) { cur = cand; curRun = run; curCost = cost; moved = true; }
          }
        }
        if (!moved) break;
      }
    }
    if (!best || curCost < best.cost) best = { pid: cur, run: curRun, cost: curCost };
  }
  const round2 = (v, d) => Math.round(v * 10 ** d) / 10 ** d;
  const pid = { kp: Math.round(best.pid.kp), ki: round2(best.pid.ki, 2), kd: Math.round(best.pid.kd / 5) * 5, kff: round2(best.pid.kff, 2) };
  return { pid, run: runOf(pid), startRun, cost: best.cost, costFrom };
}
