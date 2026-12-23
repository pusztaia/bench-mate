// @ts-check
// The machine's pump flow model (1.5.11), pure functions. The GaggiMate keeps it as the string `pumpModelCoeffs`: two numbers are the flow at
// 1 bar and at 9 bar (ml/s; the default is "10.205,5.521" and the firmware draws a straight line through them), four numbers are a, b, c, d of
// Q = a*P^3 + b*P^2 + c*P + d. Q is the most the pump gives at that pressure (full drive); the machine sets the real flow as a share of it.
// Nothing here talks to the machine.

const fin = v => typeof v === 'number' && Number.isFinite(v);

/** "10.205,5.521" or "a,b,c,d" -> { form, values, poly [a,b,c,d], oneBar, nineBar } (the two-value form as its line); null when it is neither. */
export function parseCoeffs(text) {
  if (typeof text !== 'string') return null;
  const v = text.split(',').map(s => Number(s.trim()));
  if (!v.every(fin) || text.split(',').some(s => s.trim() === '')) return null;
  let poly, form;
  if (v.length === 2) { const c = (v[1] - v[0]) / 8; poly = [0, 0, c, v[0] - c]; form = 'two'; }
  else if (v.length === 4) { poly = v.slice(); form = 'four'; }
  else return null;
  return { form, values: v, poly, oneBar: fullFlow(poly, 1), nineBar: fullFlow(poly, 9) };
}

/** The most the pump gives at a pressure (ml/s, never below 0). */
export function fullFlow(poly, bar) {
  const [a, b, c, d] = poly;
  return Math.max(0, a * bar ** 3 + b * bar ** 2 + c * bar + d);
}

/** The curve for drawing: [{ bar, flow }] from 0 to 12 bar. */
export function curve(poly, to = 12, step = 0.5) {
  const out = [];
  for (let p = 0; p <= to + 1e-9; p += step) out.push({ bar: +p.toFixed(2), flow: fullFlow(poly, p) });
  return out;
}

const median = a => { const v = a.filter(fin).sort((x, y) => x - y); if (!v.length) return null; const m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };

/**
 * One shot: how much the scale saw against what the machine says the pump delivered, while water ran into the cup (from the first 3 g to
 * the last pump flow). -> { n, ratio, scale, pump, bar } or null when too few samples have both flows.
 * The machine's pump flow is worked out from this very model, so it only differs from the scale where the model is off (or where the puck holds water back).
 */
export function compareShot(shot) {
  const s = shot?.samples || [];
  const start = s.findIndex(x => fin(x.scale_weight_g) && x.scale_weight_g >= 3);
  if (start < 0) return null;
  const rows = s.slice(start).filter(x => fin(x.pump_flow_ml_s) && x.pump_flow_ml_s > 0.4 && fin(x.scale_flow_ml_s) && x.scale_flow_ml_s > 0.2 && fin(x.pressure_bar) && x.pressure_bar > 1);
  if (rows.length < 8) return null;
  const scale = median(rows.map(x => x.scale_flow_ml_s)), pump = median(rows.map(x => x.pump_flow_ml_s));
  return { n: rows.length, ratio: scale / pump, scale, pump, bar: median(rows.map(x => x.pressure_bar)) };
}

/**
 * Several shots against the machine's model: the median ratio and a verdict in words.
 * status: 'ok' (within 8 %), 'low' (the scale sees less than the model says), 'high' (more), 'few' (fewer than 3 shots with usable data).
 */
export function compareShots(shots) {
  const each = (shots || []).map(compareShot).filter(Boolean);
  if (each.length < 3) return { status: 'few', n: each.length, ratio: null, text: `Only ${each.length} of the recent shots have a scale flow to compare (3 needed): a shot with the scale connected and a steady flow is what counts.` };
  const ratio = median(each.map(e => e.ratio)), pct = Math.round(Math.abs(1 - ratio) * 100);
  if (Math.abs(1 - ratio) <= 0.08) return { status: 'ok', n: each.length, ratio, text: `The scale agrees with the model within ${Math.max(pct, 1)} % over ${each.length} shots.` };
  const low = ratio < 1;
  return {
    status: low ? 'low' : 'high', n: each.length, ratio,
    text: `Over ${each.length} shots the scale saw about ${pct} % ${low ? 'less' : 'more'} water than the model says the pump gave. ${low
      ? 'The model may give the pump too much flow (the puck also holds back some water, so a small shortfall is normal).'
      : 'The model may give the pump too little flow.'} Settings → Calibration → Pump flow on the machine measures it properly; BenchMate only points it out.`,
  };
}

/**
 * The history of the machine's value, newest first: one period per value the machine had, from the time BenchMate saw it to the next change. A shot belongs to the
 * period it was made in (a shot from before the first value was seen belongs to the first). history [{ coeffs, seen_at_utc }] oldest first, entries
 * [{ timestamp_iso_utc, shot }] (shot: a normalised shot or null).
 * -> [{ coeffs, model, since, first, current, shots, withScale, ratio, status }]; ratio / status are compareShots' over that period's shots (3 or more with a scale).
 */
export function periods(history, entries) {
  const rows = (history || []).filter(r => parseCoeffs(r.coeffs));
  const at = iso => Date.parse(iso);
  return rows.map((r, i) => {
    const from = i === 0 ? -Infinity : at(r.seen_at_utc), to = i + 1 < rows.length ? at(rows[i + 1].seen_at_utc) : Infinity;
    const mine = (entries || []).filter(e => { const x = at(e.timestamp_iso_utc); return Number.isFinite(x) && x >= from && x < to; });
    const cmp = compareShots(mine.map(e => e.shot).filter(Boolean));
    return { coeffs: r.coeffs, model: parseCoeffs(r.coeffs), since: r.seen_at_utc, first: i === 0, current: i === rows.length - 1, shots: mine.length, withScale: cmp.n, ratio: cmp.ratio, status: cmp.status };
  }).reverse();
}

/** A sentence about the flow the simulator was asked for, against the pump's limit at a pressure ('' when it fits). */
export function limitNote(poly, bar, flow) {
  const q = fullFlow(poly, bar);
  return flow > q + 1e-9 ? `The pump model gives at most ${q.toFixed(1)} ml/s at ${bar} bar: this flow is more than the pump can deliver there.` : '';
}
