// @ts-check
// The rule-based PID advice: from the heat-ups, the rest ripple and the shots kept under the PID the machine has now, at most one small step
// in one coefficient, with its reason and what to check next. Pure functions; nothing is sent anywhere and nothing is written to the machine.
// All thresholds are in THRESHOLDS (starting values, to be tuned on real data).

export const THRESHOLDS = {
  minHeatups: 3,        // fewer heat-ups under this PID: "not enough data yet"
  minShots: 3,          // fewer warm shots: the shot rules are skipped
  minFlushes: 3,        // fewer flushes under this PID: the flush rules are skipped
  flushOvershootC: 1.5, // median overshoot after a flush's recovery above this: lower Ki (the integral wound up while the heater ran flat out)
  flushUnsettled: 0.5,  // this share of the flushes (settle_s present but empty) never stayed within 1 °C of the target in the 2 minutes after: a sustained swing, lower Kp
  flushRecoverS: 60,    // median seconds back within 1 °C after a flush above this: the heater is at its limit, or Kp is too weak
  overshootC: 1.5,      // median overshoot above this: lower Kp
  settleS: 60,          // median settle (peak to stable) above this with a small overshoot: raise Kd
  rippleP2pC: 1.0,      // rest ripple (peak to peak) above this with the heater not saturated: lower Kp
  restSaturatedHp: 95,  // rest heater power (%) at or above this: the ripple is not the PID's doing
  meanErrorC: 0.5,      // signed mean error (rest or main phase) beyond this: raise or lower Ki
  maxDropC: 3,          // median dip under the target after the pump starts: raise Kff
  recoverS: 20,         // median seconds to come back within 1 °C: raise Kff
  saturatedS: 15,       // median seconds at full power in a shot with a dip: the heater is at its limit
  coldStartBelowC: 25,  // a heat-up that started this far under its target is a cold start
  coldGapS: 1800,       // a shot this long after the previous one is a cold-start shot
  kffMatchPct: 20,      // a Kff within this many percent of 1000 / heater watts counts as matching the heater
  stepPct: [10, 15],    // the size of the suggested step: the second when the figure is more than twice its threshold
};

const fin = v => typeof v === 'number' && Number.isFinite(v);
const median = values => {
  const v = values.filter(fin).sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = v.length >> 1;
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
};
const r1 = v => Math.round(v * 10) / 10;

/** '58.397, 1.027, 249.055, 0.0' -> '58.397,1.027,249.055,0'; null when it is not four (or three) numbers. */
export function canonPid(text) {
  const parts = String(text ?? '').split(',').map(s => s.trim());
  if (parts.length < 3 || parts.length > 4 || parts.some(s => s === '' || !Number.isFinite(Number(s)))) return null;
  while (parts.length < 4) parts.push('0');
  return parts.map(Number).join(',');
}

const step = (value, threshold) => THRESHOLDS.stepPct[value > 2 * threshold ? 1 : 0];
const result = (over) => ({ status: 'ok', coefficient: null, direction: null, step_pct: null, value: null, reason: '', check: '', observations: [], missing: [], ...over });
const KEYS = ['kp', 'ki', 'kd', 'kff'];
const r2 = v => Math.round(v * 100) / 100;
const NAME = { kp: 'Kp', ki: 'Ki', kd: 'Kd', kff: 'Kff' };

/**
 * adviseFrom({ pid, heatups, flushes, shots }) -> { status: 'ok' | 'no_data' | 'saturated' | 'no_change', coefficient, direction, step_pct, reason, check,
 * observations, missing }.
 *   heatups: the stored rows (GET /api/pid): overshoot_c, settle_s, start_c, target_c, hp_*, rest { p2p, mean_error, hp_avg }, pid.
 *   shots: { pid, pid_changed, heater, figures } with figures from pid-figures.js (and figures.since_prev_s from sinceShots).
 * Only data under `pid` counts; shots during which the PID changed are left out.
 */
export function adviseFrom(input = {}) {
  const advice = rules(input);
  // a percentage step from 0 does nothing: switch the term on with a small value instead (Kff has its own rule, from the heater's watts)
  const have = String(canonPid(input.pid) ?? '').split(',').map(Number);
  const at = KEYS.indexOf(advice.coefficient);
  if (advice.status === 'ok' && advice.direction === 'up' && at >= 0 && advice.coefficient !== 'kff' && have[at] === 0) {
    advice.direction = 'set';
    advice.step_pct = null;
    advice.reason += ` ${NAME[advice.coefficient]} is 0, so a percentage step does nothing: switch it on with a small value.`;
  }
  return advice;
}

// A heat-up that started above its target is a cool-down (steam back to brew): the boiler only cools, so it has no overshoot and no settle time
// to read the PID by (they are 0 by construction). A start within 1 degree of the target is a small step, not a cool-down.
export const COOL_ABOVE_C = 1;
export const isCoolDown = h => fin(h?.start_c) && fin(h?.target_c) && h.start_c > h.target_c + COOL_ABOVE_C;

/** @param {any} [opts] */
function rules({ pid, heatups, flushes, shots, heaterW } = {}) {
  const T = THRESHOLDS, current = canonPid(pid);
  const kff = current ? Number(current.split(',')[3]) : 0;
  const watts = fin(heaterW) && heaterW > 0 ? heaterW : null;
  const ideal = watts ? r2(1000 / watts) : null;   // Kff in output units per watt of the heater: the flow feed-forward's physical value
  const same = row => current !== null && canonPid(row?.pid) === current;
  const everyRun = (Array.isArray(heatups) ? heatups : []).filter(same);   // heat-ups and cool-downs: the rest window after either says how the PID holds
  const all = everyRun.filter(h => !isCoolDown(h));                         // the heat-ups: overshoot, settle and heater power
  const observations = [];
  if (everyRun.length > all.length) observations.push(`${everyRun.length - all.length} cool-down(s) from a higher temperature are left out of overshoot and settle.`);

  // ---- heat-ups: the warm ones decide; cold starts are kept apart (they are used when there are not enough warm ones)
  const isCold = h => fin(h.start_c) && fin(h.target_c) && h.start_c < h.target_c - T.coldStartBelowC;
  const warmHeat = all.filter(h => !isCold(h));
  let heat = warmHeat;
  if (warmHeat.length < T.minHeatups && all.length >= T.minHeatups) {
    heat = all;
    observations.push(`Only ${warmHeat.length} warm heat-up(s): the cold starts are used too.`);
  }
  if (heat.length < T.minHeatups) {
    const more = T.minHeatups - all.length;   // (all: the heat-ups; cool-downs are not counted)
    return result({ status: 'no_data', reason: 'Not enough data yet under the current PID.', missing: [`${more} more heat-up${more === 1 ? '' : 's'} under the current PID`], observations });
  }
  const med = pick => median(heat.map(pick));
  const overshoot = med(h => h.overshoot_c), settle = med(h => h.settle_s);
  const restMed = pick => median(everyRun.map(pick));
  const p2p = restMed(h => h.rest?.p2p), restHp = restMed(h => h.rest?.hp_avg), restError = restMed(h => h.rest?.mean_error);
  if (overshoot !== null) observations.push(`Overshoot ${r1(overshoot)} °C and settle ${settle === null ? '?' : Math.round(settle)} s (median of ${heat.length} heat-ups).`);
  if (p2p !== null) observations.push(`Ripple at rest ${r1(p2p)} °C peak to peak, mean error ${r1(restError ?? 0)} °C.`);

  // ---- shots: warm ones under this PID, with no PID change inside
  const mine = (Array.isArray(shots) ? shots : []).filter(s => same(s) && !s.pid_changed && s.figures?.main);
  const gapOf = s => s.since_prev_s ?? s.figures?.since_prev_s;
  const warmShots = mine.filter(s => !(fin(gapOf(s)) && gapOf(s) > T.coldGapS));
  const shotRules = warmShots.length >= T.minShots;
  if (!shotRules) observations.push(`Shot rules skipped: ${warmShots.length} warm shot(s) under this PID (${T.minShots} needed).`);
  const heaterKnown = heat.some(h => fin(h.hp_avg)) || warmShots.some(s => s.heater && fin(s.heater.hp_avg));
  if (!heaterKnown) observations.push('No heater data for these heat-ups and shots (collected from the version that records it).');
  if (kff === 0) observations.push('Kff is 0: the flow feed-forward is off, so a dip when the pump starts is expected.');
  if (ideal) observations.push(`Kff by the heater's watts: 1000 / ${watts} W = ${ideal}.`);
  const shotMed = pick => median(warmShots.map(pick));
  const drop = shotRules ? shotMed(s => s.figures.main.max_drop) : null;
  const recover = shotRules ? shotMed(s => s.figures.main.recover_s) : null;
  const shotError = shotRules ? shotMed(s => s.figures.main.mean_error) : null;
  if (drop !== null) observations.push(`Dip under the target ${r1(drop)} °C, back in ${recover === null ? '?' : Math.round(recover)} s (median of ${warmShots.length} shots).`);

  // ---- flushes and backflushes under this PID: the boiler is cooled by cold water with no shot to blame, then climbs back (rules below, after the others)
  const flushed = (Array.isArray(flushes) ? flushes : []).filter(same);
  const flushRules = flushed.length >= T.minFlushes;
  const flushMed = pick => (flushRules ? median(flushed.map(pick)) : null);
  const fDip = flushMed(f => f.drop_c), fBack = flushMed(f => (f.settle_s === undefined ? f.recover_s : f.settle_s)), fOver = flushMed(f => f.overshoot_c), fFull = flushMed(f => f.hp_saturated_s);
  if (flushRules) observations.push(`After a flush the temperature dips ${fDip === null ? '?' : r1(fDip)} °C, is back in ${fBack === null ? '?' : Math.round(fBack)} s and overshoots ${fOver === null ? '?' : r1(fOver)} °C (median of ${flushed.length} flushes).`);
  else if (flushed.length) observations.push(`Flush rules skipped: ${flushed.length} flush(es) under this PID (${T.minFlushes} needed).`);
  const fUnsettled = flushRules ? flushed.filter(f => f.settle_s === null).length / flushed.length : 0;   // an old record has no settle_s at all (undefined): it does not count
  if (fUnsettled > 0) observations.push(`${Math.round(fUnsettled * flushed.length)} of ${flushed.length} flushes did not stay within 1 °C of the target in the 2 minutes after the temperature was back.`);

  // ---- the rules, in the order of the spec table: the first that applies wins
  if (overshoot !== null && overshoot > T.overshootC) {
    return result({ coefficient: 'kp', direction: 'down', step_pct: step(overshoot, T.overshootC), observations,
      reason: `The boiler overshoots the target by ${r1(overshoot)} °C (limit ${T.overshootC} °C): Kp is too strong.`,
      check: 'On the next heat-up from the same start, the overshoot should be smaller and the settle not longer.' });
  }
  if (settle !== null && settle > T.settleS) {
    return result({ coefficient: 'kd', direction: 'up', step_pct: step(settle, T.settleS), observations,
      reason: `The overshoot is small (${r1(overshoot ?? 0)} °C) but it takes ${Math.round(settle)} s to settle (limit ${T.settleS} s): more damping.`,
      check: 'On the next heat-up, the time from the peak to stable should shorten without a larger overshoot.' });
  }
  if (p2p !== null && p2p > T.rippleP2pC && !(restHp !== null && restHp >= T.restSaturatedHp)) {
    return result({ coefficient: 'kp', direction: 'down', step_pct: step(p2p, T.rippleP2pC), observations,
      reason: `At rest the temperature swings ${r1(p2p)} °C peak to peak (limit ${T.rippleP2pC} °C) with the heater not at its limit: the control is too aggressive.`,
      check: 'After the next heat-up settles, the 60 s of rest ripple should be smaller.' });
  }
  const dipping = shotRules && ((drop !== null && drop > T.maxDropC) || (recover !== null && recover > T.recoverS));
  // a dip when the pump starts pulls the mean error of the shots down: that is the feed-forward's business, so it is not read as the integral's
  const error = [restError, dipping ? null : shotError].filter(fin).find(e => Math.abs(e) > T.meanErrorC);
  if (error !== undefined) {
    const below = error < 0;
    return result({ coefficient: 'ki', direction: below ? 'up' : 'down', step_pct: step(Math.abs(error), T.meanErrorC), observations,
      reason: `The temperature sits ${r1(Math.abs(error))} °C ${below ? 'below' : 'above'} the target on average (limit ${T.meanErrorC} °C): ${below ? 'more' : 'less'} integral action.`,
      check: 'The mean error at rest and in the next shots should move toward 0 without a new overshoot.' });
  }
  // a Kff far from the heater's value is set to it only when the shots dip: shots that hold the temperature are the proof that the value works
  const farKff = ideal && kff > 0 && Math.abs(kff - ideal) / ideal > T.kffMatchPct / 100;
  if (farKff && dipping) {
    return result({ coefficient: 'kff', direction: 'set', value: ideal, observations,
      reason: `The temperature dips ${r1(drop ?? 0)} °C when the pump starts, and Kff is ${r2(kff)} while a ${watts} W heater's flow feed-forward expects 1000 / ${watts} = ${ideal}.`,
      check: 'After the change, the temperature dip when the pump starts should be smaller (too high a Kff makes the temperature overshoot instead).' });
  }
  if (farKff) {
    observations.push(shotRules
      ? `Kff is ${r2(kff)}, not 1000 / ${watts} W = ${ideal}, but the shots hold the temperature (dip ${r1(drop ?? 0)} °C, back in ${recover === null ? '?' : Math.round(recover)} s): no change needed.`
      : `Kff is ${r2(kff)}, not 1000 / ${watts} W = ${ideal}; there are too few shots to tell whether that matters.`);
  }
  if (dipping && kff === 0) {
    const full0 = shotMed(s => s.heater?.hp_saturated_s);
    if (!(full0 !== null && full0 >= T.saturatedS)) {
      return result({ coefficient: 'kff', direction: 'set', value: ideal, observations,
        reason: `The temperature dips ${r1(drop ?? 0)} °C when the pump starts, and Kff is 0, so the flow feed-forward is off. ` + (ideal ? `Set Kff to 1000 / ${watts} W = ${ideal}.` : 'Enter the heater\'s watts to get its value (Kff = 1000 / watts).'),
        check: 'The dip in the next shots should be smaller; the PID gains stay as they are.' });
    }
  }
  if (dipping) {
    const full = shotMed(s => s.heater?.hp_saturated_s);
    if (full !== null && full >= T.saturatedS) {
      return result({ status: 'saturated', observations,
        reason: `The temperature dips ${r1(drop ?? 0)} °C after the pump starts, but the heater is at its limit for ${Math.round(full)} s of it: the PID cannot help, the heater is at its limit.`,
        check: 'A smaller dose or a longer pre-infusion lets the boiler keep up; more PID gain will not.' });
    }
    return result({ coefficient: 'kff', direction: 'up', step_pct: step(Math.max(drop ?? 0, T.maxDropC), T.maxDropC), observations,
      reason: `The temperature dips ${r1(drop ?? 0)} °C when the pump starts and takes ${recover === null ? 'longer than the shot' : Math.round(recover) + ' s'} to come back (limits ${T.maxDropC} °C, ${T.recoverS} s): more feed-forward.`,
      check: `The dip in the next shots should be smaller.${full === null ? ' Heater power unknown for these shots (collected from the version that records it).' : ''}` });
  }
  // flushes last: a heat-up, rest or shot problem is dealt with first
  if (fOver !== null && fOver > T.flushOvershootC) {
    return result({ coefficient: 'ki', direction: 'down', step_pct: step(fOver, T.flushOvershootC), observations,
      reason: `After a flush the temperature climbs back and then overshoots the target by ${r1(fOver)} °C (limit ${T.flushOvershootC} °C): the integral builds up while the heater runs flat out, so Ki is too strong.`,
      check: 'After the next flush, the overshoot once the temperature is back should be smaller and the time to come back not much longer.' });
  }
  if (fUnsettled >= T.flushUnsettled) {
    return result({ coefficient: 'kp', direction: 'down', step_pct: step(fUnsettled, T.flushUnsettled), observations,
      reason: `After a flush the temperature does not settle: in ${Math.round(fUnsettled * flushed.length)} of ${flushed.length} flushes it left the 1 °C band again and kept swinging for the 2 minutes watched. A swing that does not die out means the control is too strong for the cooled boiler: Kp is too strong.`,
      check: 'After the next flush, the temperature should stay within 1 °C of the target (a number in the Settled column of the flushes card, not a dash).' });
  }
  if (fBack !== null && fBack > T.flushRecoverS) {
    if (fFull !== null && fFull >= T.saturatedS) {
      return result({ status: 'saturated', observations,
        reason: `After a flush the temperature takes ${Math.round(fBack)} s to come back (limit ${T.flushRecoverS} s), but the heater runs at full power for ${Math.round(fFull)} s of it: the heater is at its limit, the PID cannot help.`,
        check: 'A shorter flush cools the boiler less; more PID gain will not make the heater stronger.' });
    }
    return result({ coefficient: 'kp', direction: 'up', step_pct: step(fBack, T.flushRecoverS), observations,
      reason: `After a flush the temperature takes ${Math.round(fBack)} s to come back (limit ${T.flushRecoverS} s) and the heater is not at full power for long (${fFull === null ? '?' : Math.round(fFull)} s): the control reacts too weakly.`,
      check: 'After the next flush, the time to come back should be shorter without a larger overshoot or more ripple at rest.' });
  }
  return result({ status: 'no_change', observations, reason: 'Nothing is out of range under the current PID: no change suggested.', check: 'Look again after a few more heat-ups and shots.' });
}

export const coefficientName = key => NAME[key] ?? '';
