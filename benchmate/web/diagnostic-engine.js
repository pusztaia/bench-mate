// @ts-check
import { groupSamplesByPhase, identifyBrewSamples, identifyMainExtractionSamples, findPumpStop, numberOr } from './shot-parser.js';
import { getFinalVolumetricTarget, profilePhaseMap, validateProfile } from './profile-analyzer.js';
import { scoreExecution, isUtilityRun } from './execution-score.js';

export const CALIBRATION = Object.freeze({
  flowTrackGoodMae: 0.28,
  flowTrackWarnMae: 0.55,
  scaleConnectedGood: 0.98,
  temperatureStabilityGoodStd: 0.35,
  temperatureStabilityWarnStd: 0.7,
  scaleFlowCvGood: 0.16,
  scaleFlowCvWarn: 0.28,
  finalWeightToleranceG: 1.0,
  coastInfoG: 0.7,
  channelingFlowJumpRatio: 1.35,
  channelingResistanceDropRatio: 0.72,
  minEvaluableShotS: 10,  // shorter than this (a stopped or failed start) is not evaluated: no score, no advice
});

const finite = arr => arr.filter(Number.isFinite);
const mean = arr => {
  const xs = finite(arr);
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : NaN;
};
const std = arr => {
  const xs = finite(arr);
  if (xs.length < 2) return 0;
  const m = mean(xs);
  return Math.sqrt(xs.reduce((a, x) => a + (x - m) ** 2, 0) / xs.length);
};
const median = arr => {
  const xs = finite(arr).sort((a, b) => a - b);
  if (!xs.length) return NaN;
  const i = Math.floor(xs.length / 2);
  return xs.length % 2 ? xs[i] : (xs[i - 1] + xs[i]) / 2;
};
const mae = (a, b) => {
  const errors = [];
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    if (Number.isFinite(a[i]) && Number.isFinite(b[i])) errors.push(Math.abs(a[i] - b[i]));
  }
  return mean(errors);
};

function severityRank(s) { return ({critical: 4, warning: 3, action: 2, info: 1, good: 0}[s] ?? 0); }

function phaseMetrics(shot, profile) {
  const groups = groupSamplesByPhase(shot);
  const pmap = profilePhaseMap(profile);
  return [...groups.entries()].map(([name, samples]) => {
    const first = samples[0], last = samples.at(-1);
    const expected = pmap.get(name) || null;
    const weights = samples.map(s => s.scale_weight_g);
    return {
      name,
      phase: expected?.phase || null,
      samples: samples.length,
      start_s: first.time_s,
      end_s: last.time_s,
      duration_s: Math.max(0, last.time_s - first.time_s),
      start_weight_g: Number.isFinite(first.scale_weight_g) ? first.scale_weight_g : null,
      end_weight_g: Number.isFinite(last.scale_weight_g) ? last.scale_weight_g : null,
      weight_delta_g: Number.isFinite(first.scale_weight_g) && Number.isFinite(last.scale_weight_g) ? last.scale_weight_g - first.scale_weight_g : null,
      avg_pressure_bar: mean(samples.map(s => s.pressure_bar)),
      avg_target_pressure_bar: mean(samples.map(s => s.target_pressure_bar)),
      avg_pump_flow_ml_s: mean(samples.map(s => s.pump_flow_ml_s)),
      avg_target_flow_ml_s: mean(samples.map(s => s.target_flow_ml_s)),
      avg_scale_flow_ml_s: mean(samples.map(s => s.scale_flow_ml_s)),
      avg_temperature_c: mean(samples.map(s => s.temperature_c)),
      expected_duration_s: expected?.duration ?? null,
      expected_pump_target: expected?.pump?.target ?? null,
    };
  });
}

function tasteState(shot, override = {}) {
  const notes = shot.notes || {};
  return {
    rating: numberOr(override.rating, numberOr(notes.rating, 0)),
    balance: override.balance || notes.balanceTaste || '',
    descriptors: String(override.descriptors || '').toLowerCase(),
    doseIn: numberOr(override.doseIn, numberOr(notes.doseIn, NaN)),
    doseOut: numberOr(override.doseOut, numberOr(notes.doseOut, shot.shot.final_weight_g)),
    grind: override.grind || notes.grindSetting || '',
  };
}

function chooseRecommendation(context) {
  const {taste, scale, channelingRisk, hydraulic, finalTarget, finalWeight, thermal} = context;
  const text = `${taste.balance} ${taste.descriptors}`.toLowerCase();
  const balancedGood = taste.rating >= 4 && /balanced|sweet|good|excellent/.test(text || 'balanced') && !/sour|bitter|dry|astringent|thin|hollow/.test(text);

  if (scale.requiresVolumetric && !scale.shotStartedVolumetric) {
    return {
      priority: 1,
      action: 'Fix brew-by-weight activation before changing espresso parameters',
      detail: 'The profile expects a scale-based stop, but the shot did not start in volumetric mode. Verify BOOKOO connection, tare and brew-by-weight state, then repeat the same recipe.',
      confidence: 'project empirical calibration',
      falsify: 'If the next shot starts volumetric and still misses the target, investigate the profile stop logic or scale latency.',
    };
  }
  if (scale.requiresVolumetric && scale.connectedFraction < 0.9) {
    return {
      priority: 1,
      action: 'Stabilize the scale connection',
      detail: 'Do not tune grind or profile targets while weight data is intermittent.',
      confidence: 'supported principle',
      falsify: 'If scale connectivity is stable throughout the next shot, move on to hydraulic/taste diagnosis.',
    };
  }
  if (channelingRisk.high) {
    return {
      priority: 2,
      action: 'Keep the profile and improve puck preparation first',
      detail: 'Flow acceleration together with resistance loss suggests uneven puck flow. Check distribution, WDT, tamp and screen seating before interpreting taste knobs.',
      confidence: 'barista heuristic',
      falsify: 'If 2–3 well-prepared shots repeat the same hydraulic pattern, the profile/grind becomes the more likely cause.',
    };
  }
  if (balancedGood) {
    return {
      priority: 3,
      action: 'Keep the current baseline',
      detail: 'The shot is rated well and balanced. Do not chase the pressure target if flow and yield control are stable.',
      confidence: 'project empirical calibration',
      falsify: 'Change only if repeated shots show a consistent sensory or repeatability problem.',
    };
  }
  if (/bitter|dry|astringent|ashy|roasty/.test(text)) {
    return {
      priority: 4,
      action: 'Shorten the beverage yield slightly',
      detail: finalTarget ? `Test an earlier final stop, about ${(Math.max(10, finalTarget - 0.5)).toFixed(1)} g, while keeping grind and pressure profile unchanged.` : 'Test a slightly shorter ratio while keeping grind and pressure profile unchanged.',
      confidence: 'barista heuristic',
      falsify: 'If dryness remains while extraction becomes hollow, restore the ratio and investigate temperature or channeling.',
    };
  }
  if (/sour|sharp|thin|hollow|green/.test(text)) {
    if (hydraulic.flowTrackingGood && hydraulic.pressureGapBar > 1.5) {
      return {
        priority: 4,
        action: 'Try one small step finer',
        detail: 'The machine is riding the flow ceiling while pressure remains well below the ceiling. If the cup is sour/thin, a small resistance increase is the most reversible test.',
        confidence: 'barista heuristic',
        falsify: 'If flow becomes unstable, spraying appears or bitterness rises without more sweetness, return to the previous grind.',
      };
    }
    return {
      priority: 4,
      action: 'Increase extraction gently, one variable only',
      detail: 'First try a slightly longer ratio or a small temperature increase; choose one, not both.',
      confidence: 'barista heuristic',
      falsify: 'If the cup becomes drier without gaining sweetness, revert and investigate uniformity.',
    };
  }
  if (/muted|chocolate|flat|dull|low fruit|less fruit/.test(text)) {
    return {
      priority: 5,
      action: 'Preserve extraction but reduce body/harshness bias',
      detail: 'Do not increase pressure just to hit the setpoint. Test a modestly gentler peak/decline or slightly longer ratio only after confirming stable flow.',
      confidence: 'barista heuristic',
      falsify: 'If acidity becomes thin or hollow, restore the previous hydraulic setting.',
    };
  }
  if (Number.isFinite(thermal.offsetMeanC) && Math.abs(thermal.offsetMeanC) > 2 && thermal.stabilityStdC > 0.7) {
    return {
      priority: 6,
      action: 'Check thermal control before sensory tuning',
      detail: 'The temperature is both offset and unstable during brewing. Repeat after full warm-up and verify sensor/PID behavior.',
      confidence: 'supported principle',
      falsify: 'If the next shot is thermally stable, tune based on taste and hydraulics instead.',
    };
  }
  return {
    priority: 9,
    action: 'Repeat the same shot and add taste feedback',
    detail: 'The telemetry alone does not justify a strong recipe change. Two or three repeatable shots are more useful than a speculative adjustment.',
    confidence: 'supported principle',
    falsify: 'A repeated, consistent defect will provide a safer direction for the next change.',
  };
}

// A result without a score (too short, or a utility run): the measurements stay, the advice says why.
function unscoredResult({shot, profile, taste, scale, thermal, hydraulic, channelingRisk, finalTarget, profileReport, durationS, tooShort, notScored, title, text, action}) {
  return {
    technicalScore: null, tooShort, notScored, durationS, scoreBreakdown: null,
    confidence: profile ? 'high' : 'medium', taste, scale, thermal, hydraulic, channelingRisk, finalTarget,
    phaseMetrics: phaseMetrics(shot, profile),
    findings: [{severity: 'info', area: 'Shot', title, detail: text, confidence: 'supported principle'}],
    recommendation: {priority: 0, action, detail: text, confidence: 'supported principle', falsify: ''},
    profileReport,
  };
}

export function diagnoseShot(shot, profile = null, tasteOverride = {}, history = []) {
  const findings = [];
  const add = (severity, area, title, detail, confidence = 'supported principle') => findings.push({severity, area, title, detail, confidence});
  const samples = shot.samples;
  const brew = identifyBrewSamples(shot, profile);
  const main = identifyMainExtractionSamples(shot, profile);
  const taste = tasteState(shot, tasteOverride);

  // Hardware or Bluetooth scale (firmware 1.9.0 `active_scale_connected`); older parses only have the Bluetooth bit.
  const connectedFraction = mean(samples.map(s => (s.system_info?.active_scale_connected ?? s.system_info?.bluetooth_scale_connected) ? 1 : 0));
  const shotStartedVolumetric = Boolean(samples.find(s => s.system_info?.shot_started_volumetric)?.system_info?.shot_started_volumetric);
  const currentVolFraction = mean(brew.map(s => s.system_info?.currently_volumetric ? 1 : 0));
  const finalTarget = profile ? getFinalVolumetricTarget(profile) : null;
  const requiresVolumetric = Boolean(finalTarget != null || shotStartedVolumetric || currentVolFraction > 0);
  // a machine without a scale: no sample reports one, and nothing in the shot depends on weight. Not a fault.
  const noScale = connectedFraction === 0 && !requiresVolumetric;
  const pumpStop = findPumpStop(shot);
  const finalWeight = numberOr(shot.shot.final_weight_g, NaN);
  const coast = pumpStop && Number.isFinite(pumpStop.weight_g) && Number.isFinite(finalWeight) ? finalWeight - pumpStop.weight_g : NaN;

  const tempDiff = brew.map(s => s.temperature_c - s.target_temperature_c);
  const thermal = {
    offsetMeanC: mean(tempDiff),
    trackingMaeC: mean(tempDiff.map(Math.abs)),
    stabilityStdC: std(brew.map(s => s.temperature_c)),
    minC: Math.min(...finite(brew.map(s => s.temperature_c))),
    maxC: Math.max(...finite(brew.map(s => s.temperature_c))),
  };

  const mainTargetFlow = main.map(s => s.target_flow_ml_s);
  const mainPumpFlow = main.map(s => s.pump_flow_ml_s);
  const flowMae = mae(mainTargetFlow, mainPumpFlow);
  const pressureGap = mean(main.map(s => s.target_pressure_bar - s.pressure_bar));
  const mainScaleFlow = finite(main.map(s => s.scale_flow_ml_s)).filter(v => v > 0.15);
  const flowMean = mean(mainScaleFlow);
  const flowCv = flowMean > 0 ? std(mainScaleFlow) / flowMean : NaN;
  const resistance = finite(main.map(s => s.puck_resistance));
  const hydraulic = {
    flowTrackingMae: flowMae,
    flowTrackingGood: Number.isFinite(flowMae) && flowMae <= CALIBRATION.flowTrackGoodMae,
    pressureGapBar: pressureGap,
    scaleFlowCv: flowCv,
    resistanceMedian: median(resistance),
  };

  let channelingRisk = {high: false, score: 0};
  if (main.length >= 8) {
    const cut = Math.max(2, Math.floor(main.length / 3));
    const early = main.slice(0, cut), late = main.slice(-cut);
    const earlyFlow = mean(early.map(s => s.scale_flow_ml_s).filter(v => v > 0.15));
    const lateFlow = mean(late.map(s => s.scale_flow_ml_s).filter(v => v > 0.15));
    const earlyR = median(early.map(s => s.puck_resistance));
    const lateR = median(late.map(s => s.puck_resistance));
    const flowJump = earlyFlow > 0 ? lateFlow / earlyFlow : 1;
    const resistanceDrop = earlyR > 0 ? lateR / earlyR : 1;
    const score = (flowJump > CALIBRATION.channelingFlowJumpRatio ? 1 : 0) + (resistanceDrop < CALIBRATION.channelingResistanceDropRatio ? 1 : 0);
    channelingRisk = {high: score === 2, score, flowJump, resistanceDrop};
  }

  if (requiresVolumetric && !shotStartedVolumetric) {
    add('critical', 'Scale', 'Brew-by-weight did not activate', 'Scale data may be present, but the shot did not start in volumetric mode; weight stop conditions may therefore fail.', 'project empirical calibration');
  } else if (noScale) {
    add('info', 'Scale', 'No scale', 'No scale was connected during this shot; the weight checks are left out and the score is not reduced.', 'supported principle');
  } else if (connectedFraction >= CALIBRATION.scaleConnectedGood) {
    add('good', 'Scale', 'Scale stable', `${(connectedFraction * 100).toFixed(0)}% of samples report a connected scale.`, 'supported principle');
  } else {
    add('warning', 'Scale', 'Scale intermittent', `Connected in ${(connectedFraction * 100).toFixed(0)}% of samples.`, 'supported principle');
  }

  if (Number.isFinite(coast) && coast > CALIBRATION.coastInfoG) {
    add('info', 'Scale', 'Post-stop beverage coast', `About ${coast.toFixed(1)} g arrived after the detected pump stop. Calibrate from 2–3 repeat shots before changing a global stop offset.`, 'project empirical calibration');
  }
  if (finalTarget != null && Number.isFinite(finalWeight)) {
    const delta = finalWeight - finalTarget;
    const sev = Math.abs(delta) <= CALIBRATION.finalWeightToleranceG ? 'good' : Math.abs(delta) <= 2 ? 'info' : 'warning';
    add(sev, 'Yield', 'Final weight vs profile target', `${finalWeight.toFixed(1)} g final vs ${finalTarget.toFixed(1)} g final volumetric target (${delta >= 0 ? '+' : ''}${delta.toFixed(1)} g).`, 'project empirical calibration');
  }

  if (thermal.stabilityStdC <= CALIBRATION.temperatureStabilityGoodStd) {
    add('good', 'Temperature', 'Brew temperature is stable', `Standard deviation during brew: ${thermal.stabilityStdC.toFixed(2)} °C. Mean sensor offset vs target: ${thermal.offsetMeanC.toFixed(2)} °C.`, 'supported principle');
  } else if (thermal.stabilityStdC <= CALIBRATION.temperatureStabilityWarnStd) {
    add('info', 'Temperature', 'Moderate thermal movement', `Standard deviation during brew: ${thermal.stabilityStdC.toFixed(2)} °C. Treat the absolute target offset separately from stability.`, 'supported principle');
  } else {
    add('warning', 'Temperature', 'Temperature unstable during brew', `Standard deviation during brew: ${thermal.stabilityStdC.toFixed(2)} °C.`, 'supported principle');
  }

  if (hydraulic.flowTrackingGood && pressureGap > 1.5) {
    add('info', 'Hydraulics', 'Flow ceiling active; pressure ceiling not reached', `Main extraction pump flow tracks target with MAE ${flowMae.toFixed(2)} ml/s while pressure averages about ${pressureGap.toFixed(1)} bar below target. Do not chase the pressure number automatically.`, 'project empirical calibration');
  } else if (Number.isFinite(flowMae) && flowMae <= CALIBRATION.flowTrackWarnMae) {
    add('good', 'Hydraulics', 'Pump flow tracks target', `Main extraction flow MAE: ${flowMae.toFixed(2)} ml/s.`, 'supported principle');
  } else if (Number.isFinite(flowMae)) {
    add('warning', 'Hydraulics', 'Pump flow deviates from target', `Main extraction flow MAE: ${flowMae.toFixed(2)} ml/s.`, 'supported principle');
  }

  if (Number.isFinite(flowCv)) {
    if (flowCv <= CALIBRATION.scaleFlowCvGood) add('good', 'Extraction', 'Beverage flow is stable', `Scale-flow CV during main extraction: ${(flowCv * 100).toFixed(0)}%.`, 'barista heuristic');
    else if (flowCv <= CALIBRATION.scaleFlowCvWarn) add('info', 'Extraction', 'Some beverage-flow variation', `Scale-flow CV: ${(flowCv * 100).toFixed(0)}%. Watch repeatability rather than diagnosing channeling from this alone.`, 'barista heuristic');
    else add('warning', 'Extraction', 'Beverage flow is unstable', `Scale-flow CV: ${(flowCv * 100).toFixed(0)}%.`, 'barista heuristic');
  }
  if (channelingRisk.high) add('warning', 'Extraction', 'Possible channeling / puck degradation', `Late beverage flow increased while puck resistance fell. This is a risk signal, not proof of visible channeling.`, 'barista heuristic');

  const profileReport = profile ? validateProfile(profile) : null;
  if (profileReport) {
    for (const f of profileReport.findings.filter(f => f.severity === 'critical')) add('critical', 'Profile', f.title, f.detail, 'supported principle');
  }

  const execution = scoreExecution(shot, profile, {requiresVolumetric, shotStartedVolumetric, connectedFraction, noScale, finalTarget, finalWeight});
  const technicalScore = execution.total;

  const scale = {connectedFraction, noScale, shotStartedVolumetric, currentVolFraction, requiresVolumetric, pumpStop, coast};
  const recommendation = chooseRecommendation({taste, scale, channelingRisk, hydraulic, finalTarget, finalWeight, thermal});

  findings.sort((a, b) => severityRank(b.severity) - severityRank(a.severity));

  // Too short to evaluate: the measurements are kept, but there is no score and no advice from a few seconds.
  // The length is the shorter of the log's duration and the time the samples reach (time_s counts from the shot's
  // start; the last sample covers one more interval): a truncated log has little to judge.
  const lastS = numberOr(samples.at(-1)?.time_s, 0);
  const intervalS = samples.length > 1 ? (lastS - numberOr(samples[0]?.time_s, 0)) / (samples.length - 1) : 0;
  const sampledS = lastS + intervalS;
  const durationS = Math.min(numberOr(shot.shot.duration_s, sampledS), sampledS);
  if (durationS < CALIBRATION.minEvaluableShotS) {
    const text = `The shot lasted ${durationS.toFixed(1)} s, under ${CALIBRATION.minEvaluableShotS} s: it was probably stopped early.`;
    const r = unscoredResult({shot, profile, taste, scale, thermal, hydraulic, channelingRisk, finalTarget, profileReport, durationS, tooShort: true, notScored: null,
      title: 'Too short to evaluate', text: `${text} Nothing is scored.`, action: 'Too short to evaluate'});
    return {...r, recommendation: {...r.recommendation, detail: `${text} Pull a full shot to get a diagnosis.`}};
  }
  if (isUtilityRun(profile, shot.shot.profile_name)) {
    const text = 'This is a utility run (backflush, descale or a calibration), not an espresso: nothing is scored.';
    return unscoredResult({shot, profile, taste, scale, thermal, hydraulic, channelingRisk, finalTarget, profileReport, durationS, tooShort: false, notScored: 'utility profile',
      title: 'Not scored', text, action: 'Not scored'});
  }

  return {
    technicalScore, tooShort: false, notScored: null, durationS, scoreBreakdown: execution,
    confidence: profile && execution.components.every(c => c.evaluable) ? 'high' : 'medium',
    taste,
    scale,
    thermal,
    hydraulic,
    channelingRisk,
    finalTarget,
    phaseMetrics: phaseMetrics(shot, profile),
    findings,
    recommendation,
    profileReport,
  };
}

// Over the shots that can be evaluated: a shot too short to evaluate is left out (`skipped`).
export function repeatabilityReport(shots, profile = null) {
  if (!shots?.length) return null;
  const diagnosed = shots.map(s => [s, diagnoseShot(s, profile, {}, [])]);
  const kept = diagnosed.filter(([, d]) => !d.tooShort && !d.notScored);
  if (!kept.length) return null;
  const rows = kept.map(([s, d]) => {
    return {
      id: s.shot.id,
      profile: s.shot.profile_name,
      finalWeight: s.shot.final_weight_g,
      duration: s.shot.duration_s,
      flow: d.hydraulic.scaleFlowCv,
      coast: d.scale.coast,
      score: d.technicalScore,
    };
  });
  const weights = rows.map(r => r.finalWeight);
  const durations = rows.map(r => r.duration);
  const coasts = rows.map(r => r.coast);
  return {
    count: rows.length,
    skipped: diagnosed.length - kept.length,
    rows,
    finalWeightMean: mean(weights),
    finalWeightStd: std(weights),
    durationMean: mean(durations),
    durationStd: std(durations),
    coastMean: mean(coasts),
    coastStd: std(coasts),
  };
}
