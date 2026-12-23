// @ts-check
import { diagnoseShot } from './diagnostic-engine.js';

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

function sortKey(shot) {
  const ts = shot?.shot?.timestamp_iso_utc;
  if (ts) return ts;
  const id = Number(shot?.shot?.id);
  return Number.isFinite(id) ? String(id).padStart(12, '0') : '';
}

export function buildTrendSeries(entries) {
  const sorted = [...(entries || [])].sort((a, b) => sortKey(a.shot) < sortKey(b.shot) ? -1 : sortKey(a.shot) > sortKey(b.shot) ? 1 : 0);
  // a shot too short to evaluate, or a utility run, has no score and would skew the means: left out
  return sorted.map(({shot, profile = null}) => [shot, diagnoseShot(shot, profile, {}, [])]).filter(([, d]) => !d.tooShort && !d.notScored).map(([shot, d]) => {
    const finalWeight = Number(shot.shot.final_weight_g);
    const weightDeltaG = d.finalTarget != null && Number.isFinite(finalWeight) ? finalWeight - d.finalTarget : null;
    return {
      id: shot.shot.id,
      timestamp: shot.shot.timestamp_iso_utc || null,
      profileName: shot.shot.profile_name || null,
      technicalScore: d.technicalScore,
      durationS: Number(shot.shot.duration_s),
      finalWeightG: Number.isFinite(finalWeight) ? finalWeight : null,
      weightDeltaG,
      thermalOffsetC: d.thermal.offsetMeanC,
      thermalStdC: d.thermal.stabilityStdC,
      flowMae: d.hydraulic.flowTrackingMae,
      flowCv: d.hydraulic.scaleFlowCv,
      channelingHigh: Boolean(d.channelingRisk.high),
      coastG: d.scale.coast,
    };
  });
}

function direction(values) {
  const xs = finite(values);
  if (xs.length < 4) return 'insufficient data';
  const cut = Math.max(1, Math.floor(xs.length / 3));
  const early = mean(xs.slice(0, cut));
  const late = mean(xs.slice(-cut));
  if (!Number.isFinite(early) || !Number.isFinite(late)) return 'insufficient data';
  const delta = late - early;
  return {delta, early, late};
}

function scoreDirectionLabel(d) {
  if (d === 'insufficient data') return 'insufficient data';
  if (d.delta > 3) return 'improving';
  if (d.delta < -3) return 'declining';
  return 'stable';
}

function thermalDirectionLabel(d) {
  if (d === 'insufficient data') return 'insufficient data';
  if (d.late - d.early > 0.15) return 'declining';
  if (d.late - d.early < -0.15) return 'improving';
  return 'stable';
}

function flowDirectionLabel(d) {
  if (d === 'insufficient data') return 'insufficient data';
  if (d.delta > 0.1) return 'declining';
  if (d.delta < -0.1) return 'improving';
  return 'stable';
}

export function summarizeTrend(points) {
  if (!points?.length) return null;
  const scores = points.map(p => p.technicalScore);
  const thermalOffsets = points.map(p => p.thermalOffsetC);
  const thermalStds = points.map(p => p.thermalStdC);
  const flowMaes = points.map(p => p.flowMae);
  const scoreDir = direction(scores);
  const thermalDir = direction(thermalStds);
  const flowDir = direction(flowMaes);
  return {
    count: points.length,
    scoreMean: mean(scores),
    scoreStd: std(scores),
    thermalOffsetMean: mean(thermalOffsets),
    flowMaeMean: mean(flowMaes),
    channelingCount: points.filter(p => p.channelingHigh).length,
    scoreTrend: scoreDirectionLabel(scoreDir),
    thermalTrend: thermalDirectionLabel(thermalDir),
    flowTrend: flowDirectionLabel(flowDir),
  };
}
