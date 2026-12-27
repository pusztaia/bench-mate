// @ts-check
import { identifyBrewSamples } from './shot-parser.js';
import { machineWarning } from './util.js';

export const MACHINE_HEALTH_CALIBRATION = Object.freeze({
  temperatureStabilityGoodStdC: 0.35,
  temperatureStabilityWarnStdC: 0.70,
  temperatureTrackingGoodMaeC: 1.20,
  temperatureTrackingWarnMaeC: 2.00,
  idlePressureGoodAbsBar: 0.25,
  idlePressureWarnAbsBar: 0.60,
  idlePressureNoiseGoodStdBar: 0.08,
  idlePressureNoiseWarnStdBar: 0.18,
  flowTrackingGoodMae: 0.30,
  flowTrackingWarnMae: 0.60,
  scaleConnectedGood: 0.98,
  scaleConnectedWarn: 0.93,
  bbwSuccessGood: 0.95,
  bbwSuccessWarn: 0.80,
  linkRssiGoodDbm: -70,      // controller link (firmware 1.10.0): a Bluetooth signal at or above this is good, below linkRssiWarnDbm weak
  linkRssiWarnDbm: -80,
  linkLatencyGoodMs: 250,    // the round trip to the controller
  linkLatencyWarnMs: 500,
  linkResentWarn: 15,        // frames resent during the 8 s sample
  storageWarnPct: 85,        // the machine's own storage (profiles and shot history)
  storageCriticalPct: 95,
  historyShots: 12,
});

const finite = xs => xs.filter(Number.isFinite);
const mean = xs => { const a=finite(xs); return a.length ? a.reduce((s,v)=>s+v,0)/a.length : NaN; };
const std = xs => { const a=finite(xs); if(a.length<2) return 0; const m=mean(a); return Math.sqrt(a.reduce((s,v)=>s+(v-m)**2,0)/a.length); };
const median = xs => { const a=finite(xs).sort((a,b)=>a-b); if(!a.length) return NaN; const i=Math.floor(a.length/2); return a.length%2?a[i]:(a[i-1]+a[i])/2; };
const mae = (a,b) => { const e=[]; for(let i=0;i<Math.min(a.length,b.length);i++) if(Number.isFinite(a[i])&&Number.isFinite(b[i])) e.push(Math.abs(a[i]-b[i])); return mean(e); };
const clamp = (v,lo,hi)=>Math.max(lo,Math.min(hi,v));
const signed = v => `${v<0?'−':'+'}${Math.abs(v).toFixed(2)}`;
const norm = s=>String(s??'').trim().toLocaleLowerCase().replace(/\s+/g,' ');

function profileNeedsVolumetric(profile){
  const dose=Number(profile?.dose);
  return Boolean(profile?.phases?.some(p=>Array.isArray(p.targets)&&p.targets.some(t=>Number(t?.value)>0&&(t.type==='volumetric'||(t.type==='ratio'&&dose>0)))));
}

function profileForShot(shot, profiles=[]){
  const sid=String(shot?.shot?.profile_id??'').trim();
  if(sid){ const p=profiles.find(x=>String(x?.id??'').trim()===sid); if(p) return p; }
  const name=norm(shot?.shot?.profile_name);
  if(name){ const hits=profiles.filter(x=>norm(x?.label)===name); if(hits.length===1) return hits[0]; }
  return null;
}

function item(key,label,score,severity,status,detail,source,weight){
  return {key,label,score:Number.isFinite(score)?Math.round(clamp(score,0,100)):null,severity,status,detail,source,weight};
}

function temperatureHealth(shots){
  const per=[];
  for(const shot of shots){
    const brew=identifyBrewSamples(shot,null).filter(s=>Number.isFinite(s.temperature_c)&&Number.isFinite(s.target_temperature_c)&&s.target_temperature_c>40);
    if(brew.length<8) continue;
    const offsets=brew.map(s=>s.temperature_c-s.target_temperature_c);
    per.push({std:std(brew.map(s=>s.temperature_c)),mae:mean(offsets.map(Math.abs)),offset:mean(offsets),low:Math.min(...offsets)});
  }
  if(!per.length) return item('temperature','Temperature control',NaN,'info','Not tested','No recent shot contains enough valid brew-temperature samples.','shot history',22);
  const stability=median(per.map(x=>x.std)), tracking=median(per.map(x=>x.mae)), offset=median(per.map(x=>x.offset));
  let score=100,severity='good',status='Stable';
  if(stability>MACHINE_HEALTH_CALIBRATION.temperatureStabilityWarnStdC||tracking>MACHINE_HEALTH_CALIBRATION.temperatureTrackingWarnMaeC){score=55;severity='warning';status='Check';}
  else if(stability>MACHINE_HEALTH_CALIBRATION.temperatureStabilityGoodStdC||tracking>MACHINE_HEALTH_CALIBRATION.temperatureTrackingGoodMaeC){score=82;severity='info';status='Moderate';}
  const off=Math.abs(offset)<0.05?'at the target':`${Math.abs(offset).toFixed(2)} °C ${offset<0?'under':'over'} the target`;
  return {...item('temperature','Temperature control',score,severity,status,`On average the water is ${off} while you brew, and swings by ${stability.toFixed(2)} °C (${per.length} shot${per.length===1?'':'s'}; typical distance from the target ${tracking.toFixed(2)} °C).`,'shot history',22),
    figure:[signed(offset),'°C off'], lows:per.map(x=>x.low)};
}

function pressureSensorHealth(live){
  const rows=(live?.status_samples||[]).filter(s=>Number.isFinite(Number(s.pr)));
  if(rows.length<4) return item('pressure','Pressure sensor',NaN,'info','Not tested','Not enough live pressure samples were received.','live /ws evt:status',18);
  const pressures=rows.map(s=>Number(s.pr));
  const targets=rows.map(s=>Number(s.pt)).filter(Number.isFinite);
  const flows=rows.map(s=>Number(s.fl)).filter(Number.isFinite);
  const flowPlausible=flows.some(v=>Math.abs(v)>1e-12);
  const likelyIdle=Math.max(...pressures.map(Math.abs))<1.2 && (!targets.length || Math.max(...targets.map(Math.abs))<0.8) && (!flowPlausible || Math.max(...flows.map(Math.abs))<0.35);
  if(!likelyIdle) return item('pressure','Pressure sensor',NaN,'info','Not tested','Machine did not appear idle during the live sample window, so zero-offset is intentionally not scored.','live /ws evt:status',18);
  const avg=mean(pressures), noise=std(pressures), abs=Math.abs(avg), figure=[signed(avg),'bar at rest'], reads=`At rest it reads ${signed(avg)} bar, with ${noise.toFixed(3)} bar of noise.`;
  if(abs<=MACHINE_HEALTH_CALIBRATION.idlePressureGoodAbsBar&&noise<=MACHINE_HEALTH_CALIBRATION.idlePressureNoiseGoodStdBar)
    return {...item('pressure','Pressure sensor',100,'good','Normal',`${reads}`,'live /ws evt:status',18),figure};
  if(abs<=MACHINE_HEALTH_CALIBRATION.idlePressureWarnAbsBar&&noise<=MACHINE_HEALTH_CALIBRATION.idlePressureNoiseWarnStdBar)
    return {...item('pressure','Pressure sensor',78,'info','Watch',`${reads} Repeat while fully idle before recalibrating.`,'live /ws evt:status',18),figure};
  return {...item('pressure','Pressure sensor',45,'warning','Check',`${reads} Verify sensor zero/calibration and wiring.`,'live /ws evt:status',18),figure};
}

function flowHealth(shots, live){
  const errs=[];
  for(const shot of shots){
    const brew=identifyBrewSamples(shot,null);
    // Only score samples where pressure is clearly below its ceiling. In this regime
    // the logged target-flow behaves as the active hydraulic limit rather than a mere ceiling.
    const active=brew.filter(s=>Number.isFinite(s.target_flow_ml_s)&&s.target_flow_ml_s>=0.5&&Number.isFinite(s.pump_flow_ml_s)&&Number.isFinite(s.target_pressure_bar)&&Number.isFinite(s.pressure_bar)&&(s.target_pressure_bar-s.pressure_bar)>0.8);
    if(active.length>=5) errs.push(mae(active.map(s=>s.target_flow_ml_s),active.map(s=>s.pump_flow_ml_s)));
  }
  const liveFlows=(live?.status_samples||[]).map(s=>Number(s.fl)).filter(Number.isFinite);
  const liveFlowAnomaly=liveFlows.length>=4 && (liveFlows.every(v=>Math.abs(v)<1e-20) || liveFlows.some(v=>Math.abs(v)>20));
  if(!errs.length){
    const detail=liveFlowAnomaly?'Live `fl` telemetry looks invalid, and recent shots do not contain enough flow-limited samples for a safe pump score.':'Recent shots do not contain enough unambiguous flow-limited samples for a safe pump score.';
    return item('flow','Pump / flow control',NaN,'info','Not tested',detail,'shot history',20);
  }
  const e=median(errs);
  let score=100,severity='good',status='Tracks target';
  if(e>MACHINE_HEALTH_CALIBRATION.flowTrackingWarnMae){score=55;severity='warning';status='Check';}
  else if(e>MACHINE_HEALTH_CALIBRATION.flowTrackingGoodMae){score=82;severity='info';status='Moderate';}
  // a side remark, not the finding: the page shows it apart (faint), so it does not read against a good score
  const note=liveFlowAnomaly?'The live flow reading is left out: it looks invalid.':'';
  return {...item('flow','Pump / flow control',score,severity,status,`The flow stays within ${e.toFixed(2)} ml/s of what the profile asks for (the middle of ${errs.length} shot${errs.length===1?'':'s'}).`,'shot history',20),note,figure:[e.toFixed(2),'ml/s off']};
}

function scaleHealth(shots){
  const fractions=[];
  for(const shot of shots){
    const samples=shot.samples||[]; if(!samples.length) continue;
    // hardware or Bluetooth scale (firmware 1.9.0); older parses only carry the Bluetooth bit
    fractions.push(mean(samples.map(s=>(s.system_info?.active_scale_connected??s.system_info?.bluetooth_scale_connected)?1:0)));
  }
  if(!fractions.length) return item('scale','Scale',NaN,'info','Not tested','No scale connection flags found in recent shot history.','shot history',14);
  // a machine without a scale (none of the recent shots had one connected) is not a fault: not scored
  if(fractions.every(x=>x===0)) return item('scale','Scale',NaN,'info','No scale',`No scale was connected in the ${fractions.length} recent shot${fractions.length===1?'':'s'}; not scored.`,'shot history',14);
  const f=median(fractions), figure=[`${Math.round(f*100)} %`,'connected'];
  if(f>=MACHINE_HEALTH_CALIBRATION.scaleConnectedGood) return {...item('scale','Scale',100,'good','Stable',`Connected for ${(f*100).toFixed(1)} % of the time in your last ${fractions.length} shot${fractions.length===1?'':'s'}.`,'shot history',14),figure};
  if(f>=MACHINE_HEALTH_CALIBRATION.scaleConnectedWarn) return {...item('scale','Scale',78,'info','Intermittent',`Connected for only ${(f*100).toFixed(1)} % of the time. If this repeats, check the scale's placement, battery and (for Bluetooth) interference.`,'shot history',14),figure};
  return {...item('scale','Scale',45,'warning','Unstable',`Connected for only ${(f*100).toFixed(1)} % of the time. Do not tune brew-by-weight until the scale connection is reliable.`,'shot history',14),figure};
}

function bbwHealth(shots,profiles){
  const required=[];
  for(const shot of shots){
    const p=profileForShot(shot,profiles);
    if(!profileNeedsVolumetric(p)) continue;
    const samples=shot.samples||[];
    if(!samples.length) continue;
    required.push(Boolean(samples.find(s=>s.system_info?.shot_started_volumetric)));
  }
  if(!required.length) return item('bbw','Brew-by-weight',NaN,'info','Not tested','No recent shot could be matched to a machine profile with a positive volumetric target.','profile + shot history',10);
  const rate=mean(required.map(Boolean).map(v=>v?1:0));
  if(rate>=MACHINE_HEALTH_CALIBRATION.bbwSuccessGood) return item('bbw','Brew-by-weight',100,'good','Working',`${required.filter(Boolean).length}/${required.length} recent scale-target shots started in volumetric mode.`,'profile + shot history',10);
  if(rate>=MACHINE_HEALTH_CALIBRATION.bbwSuccessWarn) return item('bbw','Brew-by-weight',75,'info','Watch',`${required.filter(Boolean).length}/${required.length} recent scale-target shots started in volumetric mode.`,'profile + shot history',10);
  return item('bbw','Brew-by-weight',35,'warning','Check',`${required.filter(Boolean).length}/${required.length} recent scale-target shots started in volumetric mode. Verify scale connection/tare before recipe changes.`,'profile + shot history',10);
}

function firmwareHealth(live){
  const ota=live?.ota;
  if(!ota) return item('firmware','Firmware',NaN,'info','Unknown','GaggiMate did not return OTA settings during this health check.','/ws req:ota-settings',8);
  const update=Boolean(ota.displayUpdateAvailable||ota.controllerUpdateAvailable);
  const versions=[ota.displayVersion?`display ${ota.displayVersion}`:null,ota.controllerVersion?`controller ${ota.controllerVersion}`:null].filter(Boolean).join(' · ');
  if(update) return {...item('firmware','Firmware',85,'info','Update available',`${versions||'Versions reported'}${ota.latestVersion?` · latest ${ota.latestVersion}`:''}. An update is available; this is informational, not a hardware fault.`,'/ws req:ota-settings',8),latest:ota.latestVersion||'A newer version'};
  return item('firmware','Firmware',100,'good','Current',`${versions||'Firmware versions reported'}${ota.hardware?` · ${ota.hardware}`:''}.`,'/ws req:ota-settings',8);
}

// The controller link (firmware 1.10.0 reports it in every status frame: lnk ble / uart / none, rssi, lat = round trip ms, rtx = frames resent since boot).
function controllerLinkHealth(live){
  const src='live /ws evt:status';
  const frames=(live?.status_samples||[]).filter(s=>s&&[s.lnk,s.lat,s.rtx,s.rssi].some(v=>v!==null&&v!==undefined));
  if(!frames.length) return item('link','Controller link',NaN,'info','Not reported','The firmware sent no controller link data (GaggiMate 1.10.0+ does).',src,6);
  const first=frames[0], last=frames[frames.length-1], kind=last.lnk, C=MACHINE_HEALTH_CALIBRATION;
  if(kind==='none') return item('link','Controller link',30,'warning','Not connected','The display reports no link to the controller.',src,6);
  const lat=Number.isFinite(last.lat)&&last.lat>=0?last.lat:null;
  const rssi=kind==='ble'&&Number.isFinite(last.rssi)&&last.rssi!==0?last.rssi:null;
  const resent=Number.isFinite(last.rtx)&&Number.isFinite(first.rtx)&&last.rtx>=first.rtx?last.rtx-first.rtx:null;
  const facts=[kind==='uart'?'wired (UART)':kind==='ble'?'Bluetooth':null, rssi!==null?`${rssi} dBm`:null, lat!==null?`round trip ${lat} ms`:null,
    resent!==null?`${resent} frame${resent===1?'':'s'} resent during this check`:null, Number.isFinite(last.rtx)?`${last.rtx} since boot`:null].filter(Boolean).join(' · ');
  let level=0; const why=[];
  if(rssi!==null){ if(rssi<C.linkRssiWarnDbm){ level=2; why.push('a weak signal'); } else if(rssi<C.linkRssiGoodDbm){ level=Math.max(level,1); why.push('a modest signal'); } }
  if(lat!==null){ if(lat>C.linkLatencyWarnMs){ level=2; why.push('a slow link'); } else if(lat>C.linkLatencyGoodMs){ level=Math.max(level,1); why.push('some delay'); } }
  if(resent!==null&&resent>=C.linkResentWarn){ level=2; why.push('frames being resent'); }
  if(level===0) return item('link','Controller link',100,'good',kind==='uart'?'Wired':'Good',`${facts}.`,src,6);
  if(level===1) return item('link','Controller link',75,'info','Watch',`${facts}: ${why.join(', ')}. A Bluetooth link works best with the display and the controller close together.`,src,6);
  return item('link','Controller link',50,'warning','Weak',`${facts}: ${why.join(', ')}. Move the display and the controller closer together, away from metal and other radios; a firmware update goes over this link.`,src,6);
}

// The firmware's own check of its tasks (GaggiMate 1.9.0+, in the same answer as the versions): the controller's logic task and the display's UI task.
function taskHealth(live){
  const ota=live?.ota, src='/ws req:ota-settings';
  const flags=[['controller',ota?.controllerTaskHealth],['display',ota?.uiTaskHealth]].filter(([,v])=>typeof v==='boolean');
  if(!flags.length) return item('tasks','Firmware tasks',NaN,'info','Not reported','The machine did not report the state of its firmware tasks.',src,6);
  const bad=flags.filter(([,v])=>!v).map(([n])=>n);
  if(!bad.length) return item('tasks','Firmware tasks',100,'good','Running',`The ${flags.map(f=>f[0]).join(' and ')} task${flags.length>1?'s are':' is'} running.`,src,6);
  return item('tasks','Firmware tasks',25,'critical','Stalled',`The firmware's own check says the ${bad.join(' and ')} task is not running healthily. Restart the machine; if it comes back, fetch the crash dump (Health, below the connection log) for a bug report.`,src,6);
}

// The machine's own storage (LittleFS: profiles and shot history) and memory, from the same answer as the firmware versions.
function storageHealth(live){
  const ota=live?.ota, src='/ws req:ota-settings', C=MACHINE_HEALTH_CALIBRATION;
  const pct=Number(ota?.spiffsUsedPct);
  if(!ota||ota.spiffsUsedPct===null||ota.spiffsUsedPct===undefined||!Number.isFinite(pct)) return item('storage','Machine storage',NaN,'info','Not reported','The machine did not report its storage use.',src,6);
  const mb=b=>`${(b/1048576).toFixed(1)} MB`, total=Number(ota.spiffsTotal), used=Number(ota.spiffsUsed), free=Number(ota.spiffsFree);
  const heap=Number.isFinite(Number(ota.heapFree))&&ota.heapFree!==null?` · memory ${Math.round(ota.heapFree/1024)} kB free${Number.isFinite(Number(ota.heapLargest))&&ota.heapLargest!==null?` (largest block ${Math.round(ota.heapLargest/1024)} kB)`:''}`:'';
  const facts=`${pct} % used${Number.isFinite(total)&&Number.isFinite(used)&&total>0?` (${mb(used)} of ${mb(total)})`:''}${Number.isFinite(free)&&ota.spiffsFree!==null?`, ${mb(free)} free`:''}${heap}`;
  const tip='The shots BenchMate has synced stay in its archive when old ones are deleted on the machine.';
  if(pct>=C.storageCriticalPct) return item('storage','Machine storage',25,'critical','Almost full',`${facts}. New shots and profiles may not be saved. Delete old shots on the machine. ${tip}`,src,6);
  if(pct>=C.storageWarnPct) return item('storage','Machine storage',60,'warning','Filling up',`${facts}. Delete old shots on the machine before it is full. ${tip}`,src,6);
  return item('storage','Machine storage',100,'good','Plenty of room',`${facts}.`,src,6);
}

function machineWarningsHealth(live){
  // `warn` only arrives on the slow state frame (GaggiMate 1.9.0+); older firmware
  // never sends it, so absence is "not tested", not a clean bill of health.
  const rows=(live?.status_samples||[]).filter(s=>Array.isArray(s.warn));
  if(!rows.length) return item('warnings','Machine warnings',NaN,'info','Not tested','No `warn` state was received during the live sample window (requires GaggiMate 1.9.0+).','live /ws evt:status',12);
  const latest=rows[rows.length-1].warn;
  const active=latest.filter(w=>w&&w.a&&Number(w.l)>=1);
  if(!active.length) return item('warnings','Machine warnings',100,'good','Clear','No active machine warnings reported.','live /ws evt:status',12);
  const names=active.map(w=>machineWarning(w.k)).join(', ');
  const hasError=active.some(w=>Number(w.l)>=2);
  if(hasError) return item('warnings','Machine warnings',35,'critical','Error',`Active error-level warning(s): ${names}.`,'live /ws evt:status',12);
  return item('warnings','Machine warnings',65,'warning','Warning',`Active warning(s): ${names}.`,'live /ws evt:status',12);
}

function connectionHealth(live){
  const n=live?.status_samples?.length||0;
  if(live?.connected&&n>0) return item('connection','GaggiMate connection',100,'good','Online',`${n} live status samples received from ${live.host||'GaggiMate'}.`,'live /ws',8);
  return item('connection','GaggiMate connection',0,'critical','Offline','No live status telemetry was received. Check IP/network and that the GaggiMate display web service is reachable.','live /ws',8);
}

export function assessMachineHealth({live=null,shots=[],profiles=[]}={}){
  const recent=(shots||[]).slice(-MACHINE_HEALTH_CALIBRATION.historyShots);
  const items=[
    connectionHealth(live),
    temperatureHealth(recent),
    pressureSensorHealth(live),
    flowHealth(recent,live),
    scaleHealth(recent),
    bbwHealth(recent,profiles),
    firmwareHealth(live),
    controllerLinkHealth(live),
    storageHealth(live),
    taskHealth(live),
    machineWarningsHealth(live),
  ];
  const scored=items.filter(x=>Number.isFinite(x.score)&&x.weight>0);
  const totalWeight=scored.reduce((s,x)=>s+x.weight,0);
  const score=totalWeight?Math.round(scored.reduce((s,x)=>s+x.score*x.weight,0)/totalWeight):null;
  const severity=score==null?'info':score>=90?'good':score>=75?'info':score>=55?'warning':'critical';
  const tested=scored.length;
  const warnings=items.filter(x=>x.severity==='warning'||x.severity==='critical').length;
  return {score,severity,tested,total:items.length,warnings,historyShots:recent.length,items,generatedAt:new Date().toISOString()};
}
