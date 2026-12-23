#!/usr/bin/env node
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';

const enginePath = process.argv[2];
if (!enginePath) {
  console.error('Usage: audit_engine.mjs <path-to-profile-engine.js>');
  process.exit(2);
}

const source = fs.readFileSync(enginePath, 'utf8');
const sandbox = { console };
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
new vm.Script(source, { filename: path.basename(enginePath) }).runInContext(sandbox);
const E = sandbox.GaggiMateProfileEngine;
if (!E) throw new Error('GaggiMateProfileEngine was not exported on globalThis.');

const finite = x => Number.isFinite(Number(x));
const errors = [];
const warnings = [];
let count = 0;

function issue(list, code, ctx, detail) {
  list.push({ code, ctx, detail });
}

function checkProfile(profile, ctx, hasScale) {
  count++;
  const phases = profile?.json?.phases ?? [];
  if (!finite(profile.baseTemp) || profile.baseTemp < 79 || profile.baseTemp > 98) issue(errors, 'BASE_TEMP', ctx, profile.baseTemp);
  if (!finite(profile.peakP) || profile.peakP < 5.5 || profile.peakP > 10.5) issue(errors, 'PEAK_P', ctx, profile.peakP);
  if (!finite(profile.mainF) || profile.mainF < 0.8 || profile.mainF > 5.5) issue(errors, 'MAIN_F', ctx, profile.mainF);
  if (!finite(profile.yv) || profile.yv <= 0) issue(errors, 'YIELD', ctx, profile.yv);
  if (!phases.length) issue(errors, 'NO_PHASES', ctx, 'empty');
  if (!phases.some(p => p.phase === 'brew')) issue(errors, 'NO_BREW', ctx, 'missing brew phase');
  if (!phases.some(p => p.phase === 'preinfusion')) issue(warnings, 'NO_PI', ctx, 'missing preinfusion');

  let total = 0;
  const vols = [];
  phases.forEach((ph, i) => {
    total += Number(ph.duration) || 0;
    if (!finite(ph.duration) || Number(ph.duration) <= 0) issue(errors, 'DURATION', `${ctx}/p${i}`, ph.duration);
    if (!finite(ph.temperature) || ph.temperature < 70 || ph.temperature > 102) issue(errors, 'PH_TEMP', `${ctx}/p${i}`, ph.temperature);
    const p = ph.pump?.pressure ?? 0;
    const f = ph.pump?.flow ?? 0;
    if (!finite(p) || p < 0 || p > 12) issue(errors, 'PRESSURE', `${ctx}/p${i}`, p);
    if (!finite(f) || f < 0 || f > 9) issue(errors, 'FLOW', `${ctx}/p${i}`, f);
    const td = ph.transition?.duration ?? 0;
    if (!finite(td) || td < 0 || td > Number(ph.duration)) issue(errors, 'TRANSITION_DURATION', `${ctx}/p${i}`, td);
    for (const t of ph.targets ?? []) {
      if (t.type === 'pumped') issue(errors, 'LEGACY_PUMPED', `${ctx}/p${i}`, JSON.stringify(t));
      if (t.type === 'volumetric') vols.push(Number(t.value));
      if (!finite(t.value)) issue(errors, 'TARGET_NAN', `${ctx}/p${i}`, JSON.stringify(t));
    }
  });
  if (Math.abs(total - Number(profile.total)) > 1e-9) issue(errors, 'TOTAL_MISMATCH', ctx, `${total} != ${profile.total}`);

  if (hasScale) {
    if (!vols.length) issue(errors, 'SCALE_NO_TARGET', ctx, 'no volumetric target');
    for (let i = 1; i < vols.length; i++) if (vols[i] < vols[i - 1] - 1e-9) issue(errors, 'VOLUME_ORDER', ctx, vols.join(','));
    if (vols.length && Math.abs(vols.at(-1) - Number(profile.scaleStopYield)) > 1e-9) issue(errors, 'FINAL_SCALE_STOP', ctx, `${vols.at(-1)} != ${profile.scaleStopYield}`);
    if (!(Number(profile.scaleStopYield) < Number(profile.yv))) issue(errors, 'COAST_DIRECTION', ctx, `${profile.scaleStopYield} !< ${profile.yv}`);
  } else if (vols.length) {
    issue(errors, 'NO_SCALE_HAS_VOLUME', ctx, vols.join(','));
  }

  for (const [axis, value] of Object.entries(profile.predictedBp ?? {})) {
    if (!finite(value) || value < 1 || value > 10) issue(errors, 'PREDICTED_RANGE', `${ctx}/${axis}`, value);
  }

  if (profile.total < 12 || profile.total > 85) issue(warnings, 'TOTAL_EXTREME', ctx, profile.total);
  if (phases.filter(p => p.phase === 'preinfusion').reduce((s,p)=>s+(Number(p.duration)||0),0) > 30) issue(warnings, 'PI_LONG', ctx, 'preinfusion > 30s');
}

const cupPresets = [
  ['match', bp => ({ ...bp })],
  ['clarity', bp => ({ ...bp, Clarity: E.clamp((bp.Clarity ?? 5) + 2, 0, 10), Acidity: E.clamp((bp.Acidity ?? 5) + 1, 0, 10), Body: E.clamp((bp.Body ?? 5) - 1, 0, 10) })],
  ['sweet', bp => ({ ...bp, Sweetness: E.clamp((bp.Sweetness ?? 5) + 2, 0, 10), Bitterness: E.clamp((bp.Bitterness ?? 5) - 1, 0, 10) })],
  ['body', bp => ({ ...bp, Body: E.clamp((bp.Body ?? 5) + 2, 0, 10), Chocolate: E.clamp((bp.Chocolate ?? 5) + 1, 0, 10), Clarity: E.clamp((bp.Clarity ?? 5) - 1, 0, 10) })],
];

for (let rl = 0; rl < E.ROAST_LABELS.length; rl++) {
  for (let ra = 0; ra < E.AGE_LABELS.length; ra++) {
    for (const bpDef of E.BASE_PROCESSING) {
      for (const fermDef of E.FERMENTATIONS) {
        const bean = E.beanFlavourDefaults(rl, ra, bpDef.id, fermDef.id);
        const ratio = E.recommendedRatio(rl, ra, bpDef.id, fermDef.id);
        for (const archDef of E.ARCHETYPES) {
          for (const [presetName, makeCup] of cupPresets) {
            for (const hasScale of [false, true]) {
              const ctx = `${E.ROAST_LABELS[rl]}|${E.AGE_LABELS[ra]}|${bpDef.id}|${fermDef.id}|${archDef.id}|${presetName}|scale=${hasScale}`;
              const profile = E.buildProfile({
                rl, ra, baseProcess: bpDef.id, fermentation: fermDef.id,
                ratioTarget: ratio, arch: archDef.id, beanBp: bean, cupBp: makeCup(bean),
                dose: 18, hasBluetoothScale: hasScale,
                profileId: 'audit', profileLabel: 'audit', profileDescription: ''
              });
              checkProfile(profile, ctx, hasScale);
            }
          }
        }
      }
    }
  }
}

const summarize = list => Object.entries(list.reduce((m,x)=>(m[x.code]=(m[x.code]||0)+1,m),{})).sort((a,b)=>b[1]-a[1]);
console.log(`Engine: ${E.ENGINE_VERSION ?? 'unknown'}`);
console.log(`Profiles checked: ${count}`);
console.log(`Errors: ${errors.length}`);
console.log(`Warnings: ${warnings.length}`);
if (errors.length) {
  console.log('\nError summary:');
  for (const [code,n] of summarize(errors)) console.log(`  ${code}: ${n}`);
  console.log('\nFirst errors:');
  errors.slice(0, 20).forEach(x => console.log(`  [${x.code}] ${x.ctx}: ${x.detail}`));
}
if (warnings.length) {
  console.log('\nWarning summary:');
  for (const [code,n] of summarize(warnings)) console.log(`  ${code}: ${n}`);
  console.log('\nFirst warnings:');
  warnings.slice(0, 20).forEach(x => console.log(`  [${x.code}] ${x.ctx}: ${x.detail}`));
}
process.exit(errors.length ? 1 : 0);
