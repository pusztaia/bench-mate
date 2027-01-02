import assert from 'node:assert/strict';
import { normalizeShot, findPumpStop, identifyBrewSamples } from '../web/shot-parser.js';
import { diagnoseShot, repeatabilityReport } from '../web/diagnostic-engine.js';
import { validateProfile, getFinalVolumetricTarget } from '../web/profile-analyzer.js';
import { assessMachineHealth } from '../web/machine-health-engine.js';
import { buildTrendSeries, summarizeTrend } from '../web/trend-engine.js';
import { readFileSync } from 'node:fs';
import { tempScale, gaugeScale, targetMarkX, faceFor, ringTargetFrac } from '../web/gauges.js';
import * as lv from '../web/live-view.js';
import { scoreExecution, EXECUTION_CALIBRATION, ramp, isUtilityProfile, scoreSummary, breakdownRows } from '../web/execution-score.js';
import * as ins from '../web/insights-engine.js';
import * as gear from '../web/gear-engine.js';
import { grindStart, grindContext, longProfile, tasteAdvice } from '../web/grind-start.js';
import { originsOf, decodeArcs, homeFeature } from '../web/world-map.js';
import { FLAG_CODES, flagSvg } from '../web/flags.js';
import { explainContext, contextKey, thinCurve, phaseFigures, followupHtml, followupBody, FOLLOWUP_QUESTIONS, FOLLOWUP_MAX } from '../web/shot-explain.js';
import * as coach from '../web/coach-context.js';
import * as sug from '../web/profile-suggest.js';
import { applyProposal, describeChange } from '../web/profile-proposal.js';
import { compareSvg, diffFacts, curveFacts } from '../web/profile-diff.js';
import { refRow, refNote } from '../web/profile-ref.js';
import * as advice from '../web/coffee-advice.js';
import '../web/profile-engine.js';  // a classic UMD script: sets globalThis.GaggiMateProfileEngine
import '../web/inventory.js';  // a classic script: sets globalThis.GaggiMateInventory
import '../web/bean-merge.js';  // a classic script: sets globalThis.GaggiMateBeanMerge
import '../web/url-shot.js';  // a classic script: sets globalThis.GaggiMateUrlShot

const makeShot=(vol=true,rating=5,balance='balanced')=>normalizeShot({
  shot:{id:1,profile_name:'Test',duration_s:10,final_weight_g:43.4},notes:{rating,balanceTaste:balance,doseIn:'18.5',doseOut:'43.4'},
  phase_transitions:[{time_s:0,phase_name:'Wetting'},{time_s:2,phase_name:'Extraction'}],
  samples:Array.from({length:40},(_,i)=>({sample_index:i,time_s:i*.25,target_temperature_c:94,temperature_c:93.2+(i%3)*.03,target_pressure_bar:i<8?2:7.2,pressure_bar:i<8?2:3,pump_flow_ml_s:i<8?1:2.1,target_flow_ml_s:i<8?1:2.1,puck_flow_ml_s:i<8?.5:2.1,scale_flow_ml_s:i<8?0.2:1.8+(i%2)*.04,scale_weight_g:i*1.1,puck_resistance:i<8?2:1,phase_name:i<8?'Wetting':'Extraction',system_info:{shot_started_volumetric:vol,currently_volumetric:vol,bluetooth_scale_connected:true,volumetric_available:true,extended_recording:false}}))
});
const profile={label:'Test',phases:[{name:'Wetting',phase:'preinfusion',valve:1,duration:2,transition:{duration:1},pump:{target:'flow',flow:4,pressure:3}},{name:'Extraction',phase:'brew',valve:1,duration:20,transition:{duration:0},pump:{target:'pressure',pressure:7.2,flow:2.1},targets:[{type:'volumetric',operator:'gte',value:42.5},{type:'pumped',operator:'gte',value:30}]}]};

let r=validateProfile(profile);assert.equal(r.score,100);assert.ok(r.findings.some(x=>x.title==='Multiple stop conditions'));
r=validateProfile({phases:[{name:'Bad',phase:'brew',duration:2,transition:{duration:4},pump:{target:'pressure',pressure:9,flow:2}}]});assert.ok(r.findings.some(x=>x.title==='Transition exceeds phase'));
let d=diagnoseShot(makeShot(true,5,'balanced'),profile);assert.equal(d.recommendation.action,'Keep the current baseline');assert.ok(d.findings.some(x=>x.title.includes('pressure ceiling not reached')));assert.ok(!d.findings.some(x=>x.severity==='critical'));assert.ok(!Number.isFinite(d.scale.coast) || d.scale.coast < 5);
d=diagnoseShot(makeShot(false,2,'sour'),profile);assert.equal(d.recommendation.action,'Fix brew-by-weight activation before changing espresso parameters');assert.ok(d.findings.some(x=>x.title==='Brew-by-weight did not activate'));
d=diagnoseShot(makeShot(false,3,'balanced'),null);assert.ok(!d.findings.some(x=>x.title==='Brew-by-weight did not activate'));

const live={connected:true,host:'http://gaggimate',status_samples:Array.from({length:10},(_,i)=>({ct:93.1,tt:93,pr:(i%2)*0.01,fl:0,pt:0,m:0,p:'Test'})),ota:{displayVersion:'1.8.1',controllerVersion:'1.8.1',latestVersion:'1.8.1',displayUpdateAvailable:false,controllerUpdateAvailable:false,hardware:'Pro'}};
let mh=assessMachineHealth({live,shots:[makeShot(true),makeShot(true)],profiles:[{...profile,id:'pid'}]});
// Name matching is sufficient for the test fixture; all measurable subsystems should be healthy.
assert.ok(mh.score>=90);assert.equal(mh.items.find(x=>x.key==='pressure').severity,'good');assert.equal(mh.items.find(x=>x.key==='scale').severity,'good');
const badLive={...live,status_samples:Array.from({length:10},()=>({ct:93,tt:93,pr:0.9,fl:0,pt:0,m:0,p:'Test'}))};
{ const w=assessMachineHealth({live:{status_samples:[{warn:[{k:'scaleConnected',a:1,l:1},{k:'water',a:0,l:2}]}]},shots:[],profiles:[]}).items.find(x=>x.key==='warnings');assert.match(w.detail,/: Scale not connected\./,'the warning, not the key'); }
mh=assessMachineHealth({live:badLive,shots:[makeShot(true)],profiles:[profile]});assert.equal(mh.items.find(x=>x.key==='pressure').severity,'warning');

const withMeta=(shot,id,ts)=>{shot.shot.id=id;shot.shot.timestamp_iso_utc=ts;return shot;};
const makeDegradedShot=(id,ts)=>{
  const shot=makeShot(true,3,'balanced');
  shot.samples.forEach((s,i)=>{s.temperature_c=93.2+(i%2?1.6:-1.6);s.pump_flow_ml_s=s.pump_flow_ml_s>1?s.pump_flow_ml_s+1.2:s.pump_flow_ml_s;});
  return withMeta(shot,id,ts);
};
const trendEntries=[
  {shot:withMeta(makeShot(true,5,'balanced'),1,'2026-01-01T00:00:00Z'),profile:null},
  {shot:withMeta(makeShot(true,5,'balanced'),2,'2026-01-02T00:00:00Z'),profile:null},
  {shot:withMeta(makeShot(true,5,'balanced'),3,'2026-01-03T00:00:00Z'),profile:null},
  {shot:makeDegradedShot(4,'2026-01-04T00:00:00Z'),profile:null},
  {shot:makeDegradedShot(5,'2026-01-05T00:00:00Z'),profile:null},
  {shot:makeDegradedShot(6,'2026-01-06T00:00:00Z'),profile:null},
];
const trendPoints=buildTrendSeries(trendEntries);
assert.equal(trendPoints.length,6);
assert.deepEqual(trendPoints.map(p=>p.id),[1,2,3,4,5,6]);
const trendSummary=summarizeTrend(trendPoints);
assert.equal(trendSummary.scoreTrend,'declining');
assert.equal(trendSummary.thermalTrend,'declining');
assert.equal(summarizeTrend([trendPoints[0],trendPoints[1]]).scoreTrend,'insufficient data');
assert.equal(summarizeTrend([]),null);
assert.equal(buildTrendSeries([]).length,0);

// --- GaggiMate firmware 1.9.0 ---------------------------------------------
// Ratio stop targets (yield / profile dose) count as weight-based stops.
const ratioProfile={label:'Ratio',dose:18,phases:[{name:'Extraction',phase:'brew',duration:30,transition:{duration:0},pump:{target:'pressure',pressure:9,flow:0},targets:[{type:'ratio',operator:'gte',value:2}]}]};
r=validateProfile(ratioProfile);
assert.ok(!r.findings.some(x=>x.title==='Unknown stop target'));
assert.equal(r.summary.volumetricTargets,1);
assert.ok(r.findings.some(x=>x.title==='Scale stop has no pumped fallback'));
assert.equal(getFinalVolumetricTarget(ratioProfile),36);
r=validateProfile({...ratioProfile,dose:0});
assert.ok(r.findings.some(x=>x.title==='Ratio stop without dose'));
assert.equal(getFinalVolumetricTarget({...ratioProfile,dose:0}),null);
// Simple pump phases (pump power as a plain number) are not an unknown pump target.
r=validateProfile({phases:[{name:'Flush',phase:'brew',duration:5,transition:{duration:0},pump:100}]});
assert.ok(!r.findings.some(x=>x.title==='Unknown pump target'));

// What the firmware's parser would silently change is flagged (src/display/models/profile.h): operators, stop types, the pump's shape, the -1 sentinel.
{
  const ph = (over = {}) => ({ name: 'P', phase: 'brew', valve: 1, duration: 20, transition: { type: 'instant', duration: 0, adaptive: false }, pump: { target: 'pressure', pressure: 9, flow: 0 }, ...over });
  const find = (profile, title) => validateProfile(profile).findings.find(f => f.title === title);
  assert.equal(find({ type: 'pro', phases: [ph()] }, 'Unknown target operator'), undefined);
  assert.equal(find({ type: 'pro', phases: [ph({ targets: [{ type: 'pressure', operator: 'gt', value: 5 }] })] }, 'Unknown target operator').severity, 'critical');
  assert.equal(find({ type: 'pro', phases: [ph({ targets: [{ type: 'weight', operator: 'gte', value: 5 }] })] }, 'Unknown stop target').severity, 'critical');
  assert.ok(find({ type: 'pro', phases: [ph({ targets: [{ type: 'pressure', operator: 'lte', value: 3 }] })] }, 'lte stop fires at once'));
  assert.equal(find({ type: 'pro', phases: [ph({ targets: [{ type: 'volumetric', operator: 'lte', value: 3 }] })] }, 'lte stop fires at once'), undefined);
  // -1 holds the measured value: no "unusual" warning; 0 on the setpoint side delivers nothing
  assert.equal(find({ type: 'pro', phases: [ph({ pump: { target: 'pressure', pressure: -1, flow: 2 } })] }, 'Unusual pressure'), undefined);
  assert.ok(find({ type: 'pro', phases: [ph({ pump: { target: 'flow', pressure: 9, flow: 0 } })] }, 'Pump setpoint is zero'));
  assert.equal(find({ type: 'pro', phases: [ph()] }, 'Pump setpoint is zero'), undefined);
  assert.equal(find({ type: 'pro', phases: [ph({ pump: 150 })] }, 'Pump power out of range').severity, 'critical');
  assert.equal(find({ type: 'pro', phases: [ph({ pump: undefined })] }, 'No pump').severity, 'critical');
  assert.ok(find({ type: 'pro', phases: [ph({ valve: 2 })] }, 'Valve not 0 or 1'));
  assert.ok(find({ type: 'pro', phases: [ph({ duration: 400 })] }, 'Phase longer than the firmware cap'));
  assert.ok(find({ type: 'pro', phases: [ph({ transition: { type: 'cubic', duration: 0, adaptive: false } })] }, 'Unknown transition type'));
  assert.ok(find({ type: 'turbo', phases: [ph()] }, 'Unknown profile type'));
  // the weight stop's "no pumped fallback" note matters only where a weight stop holds off the duration cap ("standard")
  const weight = { phases: [ph({ targets: [{ type: 'volumetric', operator: 'gte', value: 40 }] })] };
  assert.ok(find({ ...weight, type: 'standard' }, 'Scale stop has no pumped fallback'));
  assert.equal(find({ ...weight, type: 'pro' }, 'Scale stop has no pumped fallback'), undefined);
}

// A hardware scale reports active_scale_connected without the Bluetooth bit and must count as connected.
const hwScaleShot=makeShot(true,5,'balanced');
hwScaleShot.samples.forEach(s=>{s.system_info={...s.system_info,bluetooth_scale_connected:false,active_scale_connected:true};});
d=diagnoseShot(hwScaleShot,profile);
assert.ok(d.findings.some(x=>x.title==='Scale stable'));
assert.ok(!d.findings.some(x=>x.title==='Scale intermittent'));
mh=assessMachineHealth({live,shots:[hwScaleShot,hwScaleShot],profiles:[{...profile,id:'pid'}]});
assert.equal(mh.items.find(x=>x.key==='scale').severity,'good');
// ...while an older parse without the new flag still falls back to the Bluetooth bit.
const btOnlyShot=makeShot(true,5,'balanced');
btOnlyShot.samples.forEach(s=>{delete s.system_info.active_scale_connected;});
assert.ok(diagnoseShot(btOnlyShot,profile).findings.some(x=>x.title==='Scale stable'));

// --- The controller link and the machine's storage (firmware 1.10.0 reports both) ---------------------------
{
  const frames=(over)=>Array.from({length:10},(_,i)=>({ct:93,tt:93,pr:0,fl:0,pt:0,m:0,p:'Test',lnk:'ble',rssi:-52,lat:120,rtx:5+(over.rtxStep||0)*i,...over.frame}));
  const link=(over)=>assessMachineHealth({live:{...live,status_samples:frames(over)},shots:[],profiles:[]}).items.find(x=>x.key==='link');
  assert.equal(assessMachineHealth({live,shots:[],profiles:[]}).items.find(x=>x.key==='link').status,'Not reported','a firmware without link data: not tested');
  assert.equal(assessMachineHealth({live,shots:[],profiles:[]}).items.find(x=>x.key==='link').score,null);
  let l=link({});assert.equal(l.severity,'good');assert.match(l.detail,/Bluetooth · -52 dBm · round trip 120 ms · 0 frames resent during this check · 5 since boot/);
  l=link({frame:{rssi:-74}});assert.equal(l.severity,'info');assert.match(l.detail,/a modest signal/);
  l=link({frame:{rssi:-85}});assert.equal(l.severity,'warning');assert.match(l.detail,/a weak signal/);
  l=link({frame:{lat:600}});assert.equal(l.severity,'warning');assert.match(l.detail,/a slow link/);
  l=link({frame:{lat:300}});assert.equal(l.severity,'info');assert.match(l.detail,/some delay/);
  l=link({rtxStep:2});assert.equal(l.severity,'warning');assert.match(l.detail,/18 frames resent/);assert.match(l.detail,/frames being resent/);
  l=link({frame:{lnk:'uart',rssi:0,lat:3}});assert.equal(l.severity,'good');assert.equal(l.status,'Wired');assert.doesNotMatch(l.detail,/dBm/,'no signal strength on a wire');
  l=link({frame:{lnk:'none'}});assert.equal(l.severity,'warning');assert.equal(l.status,'Not connected');
  l=link({frame:{lat:-1,rssi:0}});assert.equal(l.severity,'good');assert.doesNotMatch(l.detail,/round trip|dBm/,'an unmeasured latency and a zero signal are left out');
  const store=(pct,extra={})=>assessMachineHealth({live:{...live,ota:{...live.ota,spiffsUsedPct:pct,spiffsTotal:1572864,spiffsUsed:Math.round(1572864*pct/100),spiffsFree:Math.round(1572864*(100-pct)/100),heapFree:150000,heapLargest:90000,...extra}},shots:[],profiles:[]}).items.find(x=>x.key==='storage');
  let st=store(40);assert.equal(st.severity,'good');assert.match(st.detail,/40 % used \(0\.6 MB of 1\.5 MB\), 0\.9 MB free · memory 146 kB free \(largest block 88 kB\)/);
  st=store(88);assert.equal(st.severity,'warning');assert.equal(st.status,'Filling up');assert.match(st.detail,/Delete old shots on the machine/);
  st=store(97);assert.equal(st.severity,'critical');assert.equal(st.status,'Almost full');assert.ok(st.score<=30);
  assert.equal(assessMachineHealth({live,shots:[],profiles:[]}).items.find(x=>x.key==='storage').status,'Not reported','an older firmware without the figures: not tested');
  assert.equal(store(null).status,'Not reported');
  // both are in the check, and a total that did not have them is still the same list
  // the firmware's own check of its tasks
  const tasks=(over)=>assessMachineHealth({live:{...live,ota:{...live.ota,...over}},shots:[],profiles:[]}).items.find(x=>x.key==='tasks');
  assert.equal(tasks({}).status,'Not reported');assert.equal(tasks({}).score,null,'a firmware that does not say: not tested');
  let tk=tasks({controllerTaskHealth:true,uiTaskHealth:true});assert.equal(tk.severity,'good');assert.equal(tk.status,'Running');assert.match(tk.detail,/The controller and display tasks are running/);
  tk=tasks({controllerTaskHealth:true});assert.equal(tk.severity,'good');assert.match(tk.detail,/The controller task is running/);
  tk=tasks({controllerTaskHealth:false,uiTaskHealth:true});assert.equal(tk.severity,'critical');assert.equal(tk.status,'Stalled');assert.match(tk.detail,/the controller task is not running healthily/);assert.match(tk.detail,/crash dump/);assert.ok(tk.score<=30);
  tk=tasks({controllerTaskHealth:false,uiTaskHealth:false});assert.match(tk.detail,/the controller and display task/);
  assert.equal(assessMachineHealth({live,shots:[],profiles:[]}).items.length,11);
}

// --- Coffee library stock (inventory.js) -----------------------------------
const inv = globalThis.GaggiMateInventory;
const NOW = new Date('2026-10-15T08:00:00Z');
const bagOf = ({ weight_g, status, used }) => ({ weight_g, status, opened_at: '', usage: used ? [{ at: '2026-10-01T08:00:00Z', g: used }] : [] });
// the dose cases the server's shot_notes.record_usage is tested against too (tests/test_inventory_cases.py)
for (const c of JSON.parse(readFileSync(new URL('./fixtures/inventory-cases.json', import.meta.url))).cases) {
  const bean = { bags: c.bags.map(bagOf) };
  const after = inv.takeDose(bean, c.dose, NOW);
  assert.deepEqual(bean.bags.map(b => b.usage.length), c.bags.map(b => b.used ? 1 : 0), `${c.name}: the bean passed in is not changed`);
  c.expect.bags.forEach((want, i) => {
    const bag = after.bags[i], taken = inv.round1(inv.used(bag) - c.bags[i].used);
    assert.equal(bag.status, want.status, `${c.name}: bag ${i + 1} status`);
    assert.equal(taken, want.taken, `${c.name}: bag ${i + 1} taken`);
    assert.equal(Boolean(bag.opened_at), Boolean(want.opened), `${c.name}: bag ${i + 1} opened_at`);
    assert.ok(bag.usage.every(u => u.g !== 0), `${c.name}: no zero usage rows`);
  });
  assert.equal(inv.round1(inv.stockLeft(after)), c.expect.left, `${c.name}: left`);
}
// the bag in use, the stock, a bean without bags
{
  const bean = { roast_date: '2026-09-01', bags: [{ weight_g: 250, status: 'empty', usage: [{ g: 250 }], roast_date: '2026-08-01' },
    { weight_g: 250, status: 'unopened', usage: [], roast_date: '2026-10-08' }, { weight_g: 1000, status: 'open', usage: [{ g: 300 }], roast_date: '2026-09-20' }] };
  assert.equal(inv.activeBag(bean), bean.bags[2]);
  assert.equal(inv.stockLeft(bean), 950); assert.equal(inv.stockTotal(bean), 1250); assert.ok(inv.inStock(bean));
  assert.equal(inv.roastDate(bean), '2026-09-20'); assert.equal(inv.roastAgeDays(bean, NOW), 25);
  assert.equal(inv.waitingNote(bean, NOW), ' (7 d)', 'the bag waiting: its age, the bag in use and the empty one left out');
  bean.bags.push({ weight_g: 250, status: 'unopened', usage: [] }, { weight_g: 250, status: 'unopened', usage: [], roast_date: '2026-10-20' }, { weight_g: 250, status: 'unopened', usage: [], roast_date: '2026-09-24' });
  assert.equal(inv.waitingNote(bean, NOW), ' (7 and 21 and ? and ? d)', 'youngest first; a bag without a date or with a future date is a "?", so the count agrees');
  bean.bags.length = 3;
  assert.equal(inv.waitingNote({ bags: [{ status: 'open', usage: [] }] }, NOW), '', 'nothing waits: no note');
  bean.bags[2].status = 'empty';
  assert.equal(inv.activeBag(bean), bean.bags[1], 'no open bag: the first waiting one');
  assert.equal(inv.roastDate(bean), '2026-10-08');
  bean.bags[1].status = 'empty';
  assert.equal(inv.activeBag(bean), null); assert.equal(inv.roastDate(bean), '2026-09-01', 'no live bag: the bean\'s own date');
  assert.ok(!inv.inStock(bean), 'every bag empty: out of stock');
  assert.ok(inv.inStock({ bags: [] }), 'no bags: a catalogue entry, shown as in stock');
  assert.equal(inv.left({ weight_g: 250, status: 'open', usage: [{ g: 300 }] }), 0, 'over-used: nothing left, not negative');
  assert.equal(inv.used({ usage: [{ g: 20 }, { g: -30 }] }), 0, 'more given back than used: 0');
  assert.equal(inv.roastAgeDays({ bags: [] }, NOW), null);
}
// the editor's "Used" column: one adjustment row, possibly negative, none under 0.1 g
{
  const bag = { weight_g: 250, status: 'open', usage: [{ g: 18 }] };
  assert.ok(inv.correctUsage(bag, '20', NOW)); assert.equal(bag.usage.at(-1).g, 2); assert.equal(bag.usage.at(-1).adj, true, 'a correction is marked, so it is not a last dose');
  assert.ok(inv.correctUsage(bag, 10, NOW)); assert.equal(bag.usage.at(-1).g, -10); assert.equal(inv.used(bag), 10);
  assert.ok(!inv.correctUsage(bag, 10.04, NOW)); assert.equal(bag.usage.length, 3);
  assert.ok(inv.correctUsage(bag, '', NOW)); assert.equal(inv.used(bag), 0, 'cleared: back to nothing used');
}
// freshness by days since roast (its stage, and the sentence over the lane)
for (const [days, cls] of [[null, null], [-1, null], [0, 'info'], [6, 'info'], [7, 'good'], [35, 'good'], [36, 'warn'], [60, 'warn'], [61, 'warn']])
  assert.equal(inv.freshness(days)?.cls ?? null, cls, `freshness ${days}`);
for (const [days, text] of [[null, ''], [-1, ''], [6, 'Resting, ready in 1 day'], [7, 'At peak for 28 more days'], [34, 'At peak for 1 more day'], [35, 'At peak, last day'], [36, 'Fading, 1 day past its peak'], [61, 'Past its best, 61 days after roast']])
  assert.equal(inv.freshText(days), text, `freshText ${days}`);
// where a coffee stands in the list
for (const [bean, group] of [[{ enabled: false, bags: [] }, 'hidden'], [{ bags: [] }, 'loose'], [{ bags: [{ status: 'empty', weight_g: 250 }] }, 'finished'], [{ bags: [{ status: 'open', weight_g: 0 }] }, 'finished'],
  [{ bags: [{ status: 'unopened', weight_g: 250 }] }, 'waiting'], [{ bags: [{ status: 'unopened', weight_g: 250 }, { status: 'open', weight_g: 250 }] }, 'open']])
  assert.equal(inv.stockGroup(bean), group, `stockGroup ${group}`);
// the ratio as written in the editor, and the recipe line on the card
for (const [text, ratio] of [['1:2.25', 2.25], ['2.25', 2.25], ['1/2', 2], ['2,3', 2.3], [' 1 : 2 ', 2], ['0.4', null], ['21', null], ['abc', null], ['', null], [null, null]])
  assert.equal(inv.parseRatio(text), ratio, `parseRatio ${text}`);
assert.equal(inv.fmtRatio(2.2), '1:2.20'); assert.equal(inv.fmtRatio(0), ''); assert.equal(inv.fmtRatio('x'), '');
assert.equal(inv.recipeText({ dose_g: 19, ratio: 2.25, temperature_c: 93, time_s: 28 }), '19 g → 42.8 g · 1:2.25 · 93 °C · 28 s');
assert.equal(inv.recipeText({ dose_g: 18, yield_g: 40, ratio: 2.2 }), '18 g → 40 g · 1:2.20', 'a given yield wins over dose × ratio');
assert.equal(inv.recipeText({ dose_g: 18 }), '18 g'); assert.equal(inv.recipeText(null), '');

// --- Live readouts (gauges.js) ---------------------------------------------
// the compact face of a phone is lower and has no tick row; the bar and the width stay
assert.ok(faceFor(true).h < faceFor(false).h, 'compact: lower');
assert.equal(faceFor(true).w, faceFor(false).w, 'same width: the scale maths is shared');
assert.equal(faceFor(true).trackH, faceFor(false).trackH);
assert.ok(faceFor(true).trackY + faceFor(true).trackH < faceFor(true).h, 'the bar sits inside the face');
// the temperature scale: 105 °C for coffee, 160 °C in Steam mode and while the boiler is hotter than 105 °C or aims there
assert.equal(tempScale({ m: 1, ct: 93, tt: 93 }).max, 105);
assert.equal(tempScale({ m: 2, ct: 40, tt: 40 }).max, 160, 'Steam mode');
assert.equal(tempScale({ m: 1, ct: 120, tt: 93 }).max, 160, 'still hot after steaming');
assert.equal(tempScale({ m: 1, ct: 93, tt: 140 }).max, 160, 'aiming at steam temperature');
assert.equal(tempScale({ m: 1, ct: 105, tt: 105 }).max, 105, '105 °C exactly: the coffee scale');
assert.equal(tempScale(null).max, 105, 'no status');
assert.equal(tempScale({}).min, 0);
{
  const PRESSURE = { min: 0, max: 12, major: 2, minor: 0.5 };
  const sc = gaugeScale(PRESSURE);
  assert.equal(sc.ticks.length, 25, 'a tick every 0.5 bar, both ends included');
  assert.deepEqual(sc.ticks.filter(t => t.major).map(t => t.label), ['0', '2', '4', '6', '8', '10', '12']);
  assert.ok(sc.ticks.every(t => t.x > 0 && t.x < 300), 'the end ticks sit inside the face');
  assert.equal(sc.ticks[0].anchor, 'start'); assert.equal(sc.ticks.at(-1).anchor, 'end'); assert.equal(sc.ticks[4].anchor, 'middle');
  assert.equal(sc.xOf(6), 150); assert.equal(sc.xOf(-3), 0, 'below the scale: its start'); assert.equal(sc.xOf(20), 300, 'above: its end');
  assert.equal(targetMarkX(sc, { ...PRESSURE, target: 9 }), 225);
  assert.equal(targetMarkX(sc, { ...PRESSURE, target: 0 }), null, 'a target at the bottom of the scale: no mark');
  assert.equal(targetMarkX(sc, { ...PRESSURE, target: null }), null);
  assert.equal(targetMarkX(sc, { ...PRESSURE, target: 'x' }), null);
  assert.equal(targetMarkX(sc, { ...PRESSURE, target: 15 }), 298.5, 'beyond the scale: kept inside the face');
  const steam = gaugeScale(tempScale({ m: 2 }));
  assert.equal(steam.ticks.length, 33); assert.equal(steam.ticks.filter(t => t.major).at(-1).label, '160');
  assert.deepEqual(gaugeScale({ min: 0, max: 8, major: 2, minor: 0.5 }).ticks.filter(t => t.major).map(t => t.label), ['0', '2', '4', '6', '8']);
  assert.deepEqual(gaugeScale({ min: 0, max: 60, major: 10, minor: 2.5 }).ticks.filter(t => t.major).map(t => t.label), ['0', '10', '20', '30', '40', '50', '60']);
  // a narrow face keeps both ends and every other label counted from the end
  const kept = opts => gaugeScale(opts).ticks.filter(t => t.label != null && !t.optional).map(t => t.label);
  assert.deepEqual(kept(tempScale({ m: 1 })), ['0', '15', '45', '75', '105']);
  assert.deepEqual(kept(PRESSURE), ['0', '4', '8', '12']);
  assert.deepEqual(kept(tempScale({ m: 2 })), ['0', '40', '80', '120', '160']);
  assert.ok(gaugeScale(PRESSURE).ticks.every(t => t.label != null || !t.optional), 'only labels are optional');
  // the round face's target mark: a fraction of the ring, none at the bottom of the scale or without a target
  assert.equal(ringTargetFrac({ ...PRESSURE, target: 9 }), 0.75);
  assert.equal(ringTargetFrac({ ...PRESSURE, target: 0 }), null);
  assert.equal(ringTargetFrac({ ...PRESSURE, target: null }), null);
  assert.equal(ringTargetFrac({ ...PRESSURE, target: 99 }), 1, 'clamped to the end');
}

// --- Live view (live-view.js) ----------------------------------------------
{
  const s = lv.historySample({ m: 1, ct: 93.1, tt: 93, pr: 8.9, pt: 9, fl: 2.1, tf: 2, cw: -0.4, process: { a: 1 } }, 1000);
  assert.deepEqual(s, { t: 1000, ct: 93.1, tt: 93, pr: 8.9, pt: 9, fl: 2.1, tf: 2, cw: 0, run: 1, wt: NaN }, 'a scale below 0 reads 0');
  assert.ok(Number.isNaN(lv.historySample({ m: 0, ct: 40, tt: 93 }, 0).tt), 'standby: no temperature target (a gap)');
  assert.ok(Number.isNaN(lv.historySample({ m: 1, tt: 0 }, 0).tt), 'a 0 °C target is none');
  assert.ok(Number.isNaN(lv.historySample({ m: 1 }, 0).cw), 'no scale: a gap');
  assert.equal(lv.historySample({ m: 1, bw: 12 }, 0).cw, 12, 'older firmware: bw');
  assert.ok(Number.isNaN(lv.historySample({ m: 1, cw: 255, scaleSource: 'inactive' }, 0).cw), 'no scale: the last weight the firmware kept is not shown');
  assert.ok(Number.isNaN(lv.historySample({ m: 1, cw: 255, scaleSource: 'bluetooth', bc: false }, 0).cw), 'a Bluetooth scale that is off');
  assert.equal(lv.historySample({ m: 1, cw: 255, scaleSource: 'bluetooth', bc: true }, 0).cw, 255);
  assert.equal(lv.historySample({ m: 1, cw: 20, scaleSource: 'hardware' }, 0).cw, 20);
  assert.ok(Number.isNaN(lv.historySample({ m: 1, bw: 0, bc: false }, 0).cw), 'older firmware: Bluetooth scale off');
  assert.equal(lv.historySample({ m: 1, process: { a: 0 } }, 0).run, 0);
  // the weight target (a volumetric process): the dashed line of the weight lane; none otherwise
  assert.equal(lv.historySample({ m: 1, process: { a: 1, s: 'brew', tt: 'volumetric', pt: 36, pp: 4 } }, 0).wt, 36);
  assert.ok(Number.isNaN(lv.historySample({ m: 1, process: { a: 1, s: 'brew', tt: 'time', pt: 25000, pp: 4000 } }, 0).wt), 'a timed phase has no weight target');
  assert.ok(Number.isNaN(lv.historySample({ m: 1 }, 0).wt) && Number.isNaN(lv.historySample({ m: 1, process: { a: 1, tt: 'volumetric', pt: 0 } }, 0).wt));

  const h = [0, 1, 2, 3].map(min => ({ t: min * 60000 }));
  lv.trimHistory(h, 6 * 60000);
  assert.deepEqual(h.map(p => p.t / 60000), [1, 2, 3], 'only the last 5 minutes');
  assert.deepEqual(lv.trimHistory([], 0), []);

  // the server's samples (server ms) laid over the page's own: the older local ones stay, a long pause is a gap
  const local = [{ t: 100, ct: 90 }, { t: 1100, ct: 91 }, { t: 9000, ct: 99 }];
  const srv = [{ t: 2000, ct: 92, m: 1, process: { a: 0 } }, { t: 2500, ct: 92.5, m: 1 }, { t: 9000, ct: 95, m: 1, process: { a: 1 } }];
  const merged = lv.mergeServerHistory(local, srv, 500);  // this clock is 500 ms ahead of the server's
  assert.deepEqual(merged.map(p => p.t), [100, 1100, 2500, 3000, 3001, 9500], 'local before the server, then the server');
  assert.deepEqual(merged.filter(p => Number.isFinite(p.ct)).map(p => p.ct), [90, 91, 92, 92.5, 95]);
  assert.ok(Number.isNaN(merged[4].ct) && merged[4].run === 0, 'a pause longer than 5 s breaks the lines');
  assert.equal(merged[5].run, 1);
  assert.equal(lv.mergeServerHistory(local, [], 0), local, 'nothing from the server: the page keeps its own');
  assert.equal(lv.mergeServerHistory(local, undefined, 0), local);

  const pts = [0, 0, 1, 1, 0, 0, 1, 1, 1].map((run, i) => ({ t: i, run }));
  let w = lv.focusWindow(pts);
  assert.ok(w.focus); assert.deepEqual(w.points.map(p => p.t), [5, 6, 7, 8], 'the running run only, from the sample before it');
  w = lv.focusWindow(pts.slice(0, 6));
  assert.ok(!w.focus); assert.equal(w.points.length, 6, 'nothing running: the whole window');
  assert.deepEqual(lv.focusWindow([{ t: 0, run: 1 }, { t: 1, run: 1 }]).points.map(p => p.t), [0, 1], 'running since the first sample');
  assert.ok(!lv.focusWindow([]).focus);
  assert.deepEqual(lv.runSpans(pts), [[2, 4], [6, 8]], 'shaded spans; the last one runs to now');

  assert.deepEqual(lv.niceRange([], 4), [0, 4]);
  const [lo, hi] = lv.niceRange([93, 93.2], 4);
  assert.ok(lo < 91.5 && hi > 94.5 && Math.abs((lo + hi) / 2 - 93.1) < 1e-9, 'a flat line gets the floor span, centred');
  for (const [a, b, min] of [[0, 9.7, 0], [88.6, 96.4, 0], [-0.3, 2.2, 0], [0.05, 0.4, 0], [91, 95, -Infinity]]) {
    const [tlo, thi] = lv.niceTicks(a, b, min);
    assert.ok(tlo <= Math.max(a, min) && thi >= b, `niceTicks ${a}..${b} covers the range`);
    assert.ok(tlo >= min, `niceTicks ${a}..${b} not below ${min}`);
    const step = (thi - tlo) / 4, mant = step / 10 ** Math.floor(Math.log10(step));
    assert.ok([1, 2, 2.5, 3, 4, 5, 6, 8].some(m => Math.abs(mant - m) < 1e-9), `niceTicks ${a}..${b}: a round step (${step})`);
  }
  const path = lv.historyPath([{ t: 0, v: 1 }, { t: 1, v: NaN }, { t: 2, v: 3 }, { t: 3, v: 4 }], t => t * 10, v => v, 'v');
  assert.equal(path, 'M0.0,1.0 M20.0,3.0 L30.0,4.0', 'a missing value breaks the line');

  assert.equal(lv.shotFigures(null), null, 'no process: no figures');
  let f = lv.shotFigures({ a: 1, s: 'brew', l: 'Bloom', e: 12340, pt: 8000, pp: 2500, tt: 'time' }, 1.234, 30);
  assert.deepEqual(f, { phase: 'Bloom', stepLabel: 'Phase left', step: '6 s', elapsed: '12.3 s', left: '18 s', barPct: 12.34 / 30 * 100, resistance: '1.23' });
  f = lv.shotFigures({ a: 1, s: 'brew', e: 31000, pt: 36, pp: 30.5, tt: 'volumetric' }, Infinity, 30);
  assert.equal(f.stepLabel, 'Weight to target'); assert.equal(f.step, '5.5 g'); assert.equal(f.phase, 'Brewing');
  assert.equal(f.left, '0 s', 'past the planned length: 0, not negative'); assert.equal(f.barPct, 100);
  assert.equal(f.resistance, null, 'no water through the puck (infinite resistance): hidden');
  f = lv.shotFigures({ a: 1, s: 'infusion' }, null, null);
  assert.deepEqual([f.phase, f.step, f.elapsed, f.left, f.barPct, f.resistance], ['Infusion', null, null, null, 0, null], 'nothing known: figures hidden');

  assert.deepEqual(lv.waterParts(40.5, 28.1, true), { parts: [28.1, 40.5 - 28.1], held: 40.5 - 28.1 });
  assert.deepEqual(lv.waterParts(20, 30, true), { parts: [20, 0], held: 0 }, 'more in the cup than pumped (scale drift): nothing held');
  assert.deepEqual(lv.waterParts(40, 28, false), { parts: [40, null], held: null }, 'nothing running: one bar');
  assert.deepEqual(lv.waterParts(null, 28, true), { parts: [null, null], held: null });
  assert.equal(lv.meterPct(4, 8), 50); assert.equal(lv.meterPct(12, 8), 100); assert.equal(lv.meterPct(-1, 8), 0); assert.equal(lv.meterPct(null, 8), 0);
  assert.equal(lv.profileSeconds({ phases: [{ duration: 8 }, { duration: 22 }, { duration: -3 }, {}] }), 30);
  assert.equal(lv.profileSeconds({ phases: [] }), null); assert.equal(lv.profileSeconds(null), null);
  assert.ok(lv.shotRunning({ process: { a: 1, s: 'brew' } }));
  assert.ok(!lv.shotRunning({ process: { a: 1, s: 'brew', u: 1 } }), 'a utility run (backflush) is not a shot');
  assert.ok(!lv.shotRunning({ process: { a: 1, s: 'steam' } })); assert.ok(!lv.shotRunning({ process: null })); assert.ok(!lv.shotRunning(null));
  assert.equal(lv.num(''), null); assert.equal(lv.num('2.5'), 2.5); assert.equal(lv.num(Infinity), null);
}

// --- Engines on a real shot and on odd input ----------------------------------
{
  const rawShot = JSON.parse(readFileSync(new URL('./fixtures/shot-000257.json', import.meta.url)));  // a real 1.9.0 shot (v7 log)
  const real = normalizeShot(rawShot);
  assert.equal(real.samples.length, 160); assert.equal(real.shot.final_weight_g, 42.9); assert.equal(real.shot.profile_name, 'Kirinyaga PB B68');
  const stop = findPumpStop(real);
  assert.equal(stop.reason, 'volumetric-stop'); assert.ok(stop.time_s > 37 && stop.time_s < 39, `pump stop at ${stop.time_s} s`);
  const brew = identifyBrewSamples(real);
  assert.ok(brew.length > 50 && brew.length < real.samples.length, 'the brew samples: a part of the shot');
  const d = diagnoseShot(real, null);
  assert.ok(Math.abs(d.scale.coast - 1.1) < 0.05, 'about 1.1 g arrived after the pump stopped');
  assert.ok(d.findings.some(x => x.title === 'Scale stable')); assert.ok(d.findings.some(x => x.title === 'Brew temperature is stable'));
  assert.ok(!d.findings.some(x => x.severity === 'critical'));
  assert.equal(d.confidence, 'medium', 'no profile: medium confidence');

  // Explain this shot: the summary that goes to Gemini - figures, a thinned curve, no raw samples
  const ctx = explainContext(real, d, { bean: { name: 'Kirinyaga PB', roaster: 'R', origins: [{ country: 'Kenya' }], roast_level: 2, bags: [{ status: 'open', roast_date: '2026-10-01' }], tasting_notes: ['blackcurrant'] } });
  assert.equal(ctx.shot.id, real.shot.id); assert.equal(ctx.shot.stopped_by, 'target_volumetric'); assert.equal(ctx.shot.final_weight_g, 42.9);
  assert.ok(ctx.curve.length > 30 && ctx.curve.length <= Math.ceil(real.shot.duration_s) + 2, `about one point a second (${ctx.curve.length})`);
  assert.ok(ctx.curve.every((pt, i) => i === 0 || pt.t >= ctx.curve[i - 1].t + 0.9), 'a second or more apart');
  assert.deepEqual(Object.keys(ctx.curve[0]), ['t', 'p', 'f', 'w', 'c']);
  assert.ok(ctx.phases.length >= 2 && ctx.phases.at(-1).ended_by === 'target_volumetric', 'the last phase: ended by the shot exit');
  assert.deepEqual(ctx.phases.map(ph => ph.ended_by), ['duration', 'duration', 'duration', 'duration', 'target_volumetric', 'target_volumetric'], 'each phase: the next transition, the last the shot exit');
  assert.equal(ctx.coffee.origins[0], 'Kenya'); assert.equal(ctx.diagnosis.findings.length, Math.min(12, d.findings.length));
  assert.ok(!('samples' in ctx) && JSON.stringify(ctx).length < 64 * 1024, 'small: well under the 64 KB the server takes');
  assert.equal(explainContext(real, d).coffee, null, 'no coffee: none');
  // the gear in use (Inventory -> Gear): with its notes, as the profile suggestion reads it; called "now", it is not a record of that shot
  const gear = { items: [{ id: 'g1', kind: 'grinder', name: 'DF64 v2', ai_notes: 'RPM 800-1800', created_at: 'x' }, { id: 'b1', kind: 'basket', name: 'IMS B682', dose_min_g: 16 }, { id: 'b2', kind: 'basket', name: 'Other' }], active: { grinder: 'g1', basket: 'b1', screen: '' } };
  const withGear = explainContext(real, d, { equipment: gear });
  assert.deepEqual(withGear.equipment, { grinder: { name: 'DF64 v2', ai_notes: 'RPM 800-1800' }, basket: { name: 'IMS B682', dose_min_g: 16 } }, 'only what is in use, no id or date');
  assert.equal(explainContext(real, d).equipment, null, 'no gear set up: none');
  // the basket and the puck screen the shot was saved with go in place of those in use now; a name no longer in Gear goes as the name alone
  const gear2 = { items: [{ id: 'g1', kind: 'grinder', name: 'DF64 v2' }, { id: 'b1', kind: 'basket', name: 'IMS B682', dose_min_g: 16 }, { id: 'b2', kind: 'basket', name: 'VST 18', dose_max_g: 18 },
    { id: 's1', kind: 'screen', name: 'Decent 1.7', thickness_mm: 1.7 }], active: { grinder: 'g1', basket: 'b1', screen: 's1' } };
  const own = explainContext({ ...real, notes: { ...real.notes, basket: 'VST 18', puckScreen: 'Old screen' } }, d, { equipment: gear2 });
  assert.deepEqual(own.equipment, { grinder: { name: 'DF64 v2' }, basket: { name: 'VST 18', dose_max_g: 18 }, puck_screen: { name: 'Old screen' } }, 'the shot\'s own basket and puck screen, the grinder as in use');
  assert.equal(own.rating.basket, 'VST 18'); assert.equal(own.rating.puck_screen, 'Old screen');
  assert.deepEqual(explainContext(real, d, { equipment: gear2 }).equipment.basket, { name: 'IMS B682', dose_min_g: 16 }, 'nothing saved with the shot: the basket in use now');
  assert.equal(explainContext(real, d).rating.basket, null);
  assert.notEqual(contextKey(own), contextKey(explainContext(real, d, { equipment: gear2 })), 'a basket saved with the shot makes a kept explanation out of date');
  assert.equal(contextKey(withGear), contextKey(explainContext(real, d)), 'the gear does not change the key: kept explanations stay current');
  // follow-up questions: the four buttons and the field under 8, the limit line at 8, every text escaped
  assert.deepEqual(FOLLOWUP_QUESTIONS, ['Why?', 'What should I change first?', 'Grind, dose or profile?', 'Explain it simpler']);
  assert.equal(FOLLOWUP_MAX, 8);
  const fu0 = followupHtml({ explanation: {} });
  assert.equal((fu0.match(/data-dx="followup"/g) || []).length, 4, 'four ready-made questions');
  assert.ok(fu0.includes('id="dxFuInput"') && fu0.includes('maxlength="300"') && fu0.includes('data-dx="followup-own"') && !fu0.includes('dx-fu-pair'));
  const evil = { followups: [{ question: '<b>q</b>"', answer: '<img src=x onerror=1>', model: 'gemini-x', created_at: 'x' }] };
  const fu1 = followupHtml(evil, { draft: '"><script>' });
  assert.ok(fu1.includes('&lt;b&gt;q&lt;/b&gt;&quot;') && fu1.includes('&lt;img src=x onerror=1&gt;') && !fu1.includes('<img') && !fu1.includes('<script>'), 'escaped');
  assert.ok(fu1.includes('value="&quot;&gt;&lt;script&gt;"'), 'the draft stays in the field, escaped');
  const busyFu = followupHtml(evil, { busy: true });
  assert.ok(busyFu.includes('Asking AI…') && (busyFu.match(/ disabled/g) || []).length === 6, 'busy: four buttons, the field and Ask disabled');
  assert.equal((followupHtml(evil, { blocked: true }).match(/ disabled/g) || []).length, 6, 'blocked while the explanation is asked');
  assert.ok(followupHtml(evil, { error: 'AI busy <now>' }).includes('role="status">AI busy &lt;now&gt;</p>'));
  assert.ok(!followupHtml(evil, { error: 'x', busy: true }).includes('dx-ai-error'), 'no old error while asking');
  const fullFu = followupHtml({ followups: Array.from({ length: 8 }, (_, i) => ({ question: `Q${i}`, answer: `A${i}` })) });
  assert.ok(fullFu.includes('8 questions asked: Ask again starts a fresh explanation.') && !fullFu.includes('data-dx="followup"') && !fullFu.includes('dxFuInput'));
  assert.equal((fullFu.match(/dx-fu-pair/g) || []).length, 8);
  assert.ok(!followupHtml({ followups: 'damaged' }).includes('dx-fu-pair'), 'a damaged list draws no pairs');
  assert.deepEqual(followupBody({ shot: { id: 273, timestamp_iso_utc: 'T' } }, { a: 1 }, '  Why?  '), { shot_id: 273, shot_ts: 'T', context: { a: 1 }, question: 'Why?' });
  assert.equal(followupBody({ shot: { id: 1 } }, {}, 'x'.repeat(400)).question.length, 300);
  assert.equal(followupBody({ shot: { id: 1 } }, {}, 'x').shot_ts, '');
  assert.equal(contextKey(ctx), contextKey(explainContext(real, d, { bean: { name: 'Kirinyaga PB' } })), 'the key: rating, notes, coffee name, diagnosis');
  assert.notEqual(contextKey(ctx), contextKey({ ...ctx, rating: { ...ctx.rating, stars_1_5: 5 } }), 'a new rating: another key');
  // the grinder RPM of the note goes to the AI with the grind setting, and a changed RPM makes a kept explanation out of date
  const withRpm = explainContext({ ...real, notes: { ...real.notes, grindSetting: '21', grindRpm: '1400' } }, d);
  assert.equal(withRpm.rating.grinder_rpm, 1400); assert.equal(withRpm.rating.grind, '21');
  assert.equal(explainContext(real, d).rating.grinder_rpm, null, 'no RPM noted: null');
  assert.notEqual(contextKey(withRpm), contextKey(explainContext({ ...real, notes: { ...real.notes, grindSetting: '21', grindRpm: '1200' } }, d)), 'another RPM: another key');
  assert.deepEqual(thinCurve([{ time_s: 0, pressure_bar: 1 }, { time_s: 0.4 }, { time_s: 1.1, pressure_bar: 2 }]).map(x => x.t), [0, 1.1]);
  assert.deepEqual(phaseFigures({ samples: [] }), []);
  // the weight is the scale's in the whole shot when it read anything (its zero before the first drop too), else the machine's estimate
  assert.equal(thinCurve(real.samples).find(x => x.t >= 6).w, 0, 'nothing in the cup at 6 s');
  assert.deepEqual(phaseFigures(real).map(x => x.weight_g).slice(0, 2), [0, 2.3], 'the first phases gave what the scale read');
  const noScale = real.samples.map(s => ({ ...s, scale_weight_g: 0 }));
  assert.ok(thinCurve(noScale).find(x => x.t >= 6).w > 10 && phaseFigures({ ...real, samples: noScale })[1].weight_g > 5, 'without a scale the estimate');

  // AI coach (coach-context.js): which shots, and the summary that goes to Gemini
  const bean = { id: 'huila-abc123', name: 'Huila', bags: [
    { status: 'empty', roast_date: '2026-09-01', usage: [{ shot: 1 }, { shot: 2 }] },
    { status: 'open', roast_date: '2026-10-02', weight_g: 250, usage: [{ shot: 3 }, { shot: 4 }, { shot: 5 }, { shot: 6 }, { shot: 7 }, { shot: 8 }, { shot: 9 }, { shot: 99 }] },
  ] };
  const other = { id: 'kenya-def456', name: 'Kenya', bags: [] };
  const row = (id, extra = {}) => ({ id, file: `shot-${String(id).padStart(6, '0')}.json`, timestamp_iso_utc: `2026-10-${String(id).padStart(2, '0')}T07:00:00Z`,
    duration_s: 28, final_weight_g: 38.5, rating: 4, tech_score: 90, profile_file: 'machine-p1.json',
    notes: { bean_id: 'huila-abc123', doseIn: 18, grindSetting: '12', ...extra } });
  const rows = [1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => row(i)).concat([row(10, { bean_id: 'kenya-def456' })]);
  const beans = [bean, other];

  assert.equal(coach.bagInUse(bean).roast_date, '2026-10-02');
  let p = coach.pickShots(rows, bean, beans, 'dial_in');
  assert.deepEqual(p.rows.map(r => r.id), [4, 5, 6, 7, 8, 9], 'the bag in use, the newest 6, oldest first; shot 99 is not a row');
  assert.equal(p.source, 'bag'); assert.equal(p.enough, true);
  p = coach.pickShots(rows.filter(r => r.id <= 4), bean, beans, 'dial_in');
  assert.deepEqual([p.source, p.rows.map(r => r.id), p.enough], ['bag', [3, 4], false], 'two shots of the bag: not enough');
  const noUsage = { ...bean, bags: [{ status: 'open', usage: [{ shot: 99 }] }] };
  p = coach.pickShots(rows, noUsage, [noUsage, other], 'dial_in');
  assert.deepEqual([p.source, p.rows.map(r => r.id)], ['coffee', [4, 5, 6, 7, 8, 9]], 'no row of the bag: the coffee\'s newest');
  p = coach.pickShots(rows, bean, beans, 'review');
  assert.deepEqual([p.source, p.rows.length, p.rows[0].id], ['coffee', 9, 1], 'review: every shot of the coffee, not Kenya');
  const many = Array.from({ length: 70 }, (_, i) => row(i + 1));
  assert.equal(coach.pickShots(many, bean, beans, 'review').rows.length, 60);
  assert.equal(coach.pickShots(many, bean, beans, 'review').rows[0].id, 11, 'the newest 60');
  // why the coffee's shots stand in for the bag's, and the shots whose technical score is still being worked out
  assert.equal(coach.pickShots(rows, bean, beans, 'dial_in').reason, 'bag');
  assert.equal(coach.pickShots(rows, noUsage, [noUsage, other], 'dial_in').reason, 'bag-shots-not-here', 'recorded, but not among the shots here');
  const closed = { ...bean, bags: [{ status: 'empty', usage: [{ shot: 4 }] }] };
  assert.equal(coach.pickShots(rows, closed, [closed, other], 'dial_in').reason, 'no-open-bag');
  const fresh = { ...bean, bags: [{ status: 'open', usage: [] }] };
  assert.equal(coach.pickShots(rows, fresh, [fresh, other], 'dial_in').reason, 'bag-empty-usage', 'an open bag with no shot recorded yet');
  assert.equal(coach.pickShots(rows, bean, beans, 'review').reason, 'coffee');
  assert.equal(coach.pickShots(rows, bean, beans, 'dial_in').pending, 0);
  assert.equal(coach.pickShots(rows.map(r => (r.id === 9 ? { ...r, scored: false } : r)), bean, beans, 'dial_in').pending, 1, 'shot 9 not scored yet');

  const s5 = coach.shotSummary(row(5, { doseOut: 40, ratio: '1:2.2', balanceTaste: 'sour', notes: 'lemony' }));
  assert.deepEqual(s5, { id: 5, when: '2026-10-05T07:00:00Z', duration_s: 28, dose_in_g: 18, yield_g: 40, yield_measured: false,
    ratio: '1:2.2', grind: '12', stars_1_5: 4, balance: 'sour', tasting_notes: 'lemony', technical_score_0_100: 90, profile: 'machine-p1.json' });
  const m = coach.shotSummary({ ...row(6), rating: 0, tech_score: null });
  assert.deepEqual([m.yield_g, m.yield_measured, m.stars_1_5, m.technical_score_0_100], [38.5, true, null, null], 'measured yield, unrated');

  const detail = coach.shotDetail(real, d);
  assert.ok(detail.phases.length >= 2 && detail.diagnosis.findings.length <= 6 && !('curve' in detail));
  const picked = coach.pickShots(rows, bean, beans, 'dial_in').rows;
  const details = new Map(picked.filter(r => r.id !== 6).map(r => [r.id, detail]));
  const prof = { label: 'Classic', phases: [{ name: 'Brew', phase: 'brew', duration: 30 }] };
  const ctx2 = coach.coachContext({ mode: 'dial_in', bean, rows: picked, details, profiles: new Map([['machine-p1.json', prof]]) });
  assert.deepEqual(ctx2.shots.map(x => x.id), [4, 5, 7, 8, 9], 'a shot that could not be loaded is left out');
  assert.ok(ctx2.shots.every(x => x.phases && x.diagnosis) && ctx2.coffee.bag.roast_date === '2026-10-02');
  assert.deepEqual(Object.keys(ctx2.profiles), ['machine-p1.json']); assert.equal(ctx2.profiles['machine-p1.json'].name, 'Classic');
  const rev = coach.coachContext({ mode: 'review', bean, rows: picked, details: new Map(), profiles: new Map() });
  assert.equal(rev.shots.length, 6); assert.ok(rev.shots.every(x => !('phases' in x)) && !('bag' in rev.coffee));
  assert.ok(JSON.stringify(coach.coachContext({ mode: 'review', bean, rows: many.slice(-60), details: new Map(), profiles: new Map() })).length < 128 * 1024);

  const k = coach.coachKey('dial_in', picked);
  assert.equal(k, coach.coachKey('dial_in', picked.map(r => ({ ...r }))));
  assert.notEqual(k, coach.coachKey('review', picked), 'the mode is in the key');
  assert.notEqual(k, coach.coachKey('dial_in', picked.map(r => (r.id === 9 ? { ...r, rating: 5 } : r))), 'a new rating');
  assert.notEqual(k, coach.coachKey('dial_in', [...picked.slice(1), row(11)]), 'a new shot');
  assert.equal(k, coach.coachKey('dial_in', picked.map(r => ({ ...r, file: 'renamed.json' }))), 'not the file name');
  assert.match(coach.sentLine('dial_in', coach.pickShots(rows, bean, beans, 'dial_in'), bean, 1), /^6 shots of the bag roasted 2 October 2026: summaries, phase figures, diagnosis · the coffee · 1 profile\./);
  assert.match(coach.sentLine('review', coach.pickShots(rows, bean, beans, 'review'), bean, 2), /^9 shots of this coffee: summaries · the coffee · 2 profiles\./);
  assert.match(coach.sentLine('review', coach.pickShots(rows, bean, beans, 'review'), bean, 0), /^9 shots of this coffee: summaries · the coffee\. No address/, 'no profile cached: not named');

  // whatever the shot looks like, a diagnosis comes back: a whole score 0-100, a recommendation, findings
  const variant = edit => { const r = structuredClone(rawShot); edit(r); return normalizeShot(r); };
  const odd = {
    'no scale at all': variant(r => { r.shot.final_weight_g = 0; r.samples.forEach(s => { Object.assign(s.system_info, { bluetooth_scale_connected: false, active_scale_connected: false, shot_started_volumetric: false, currently_volumetric: false }); s.scale_weight_g = 0; s.scale_flow_ml_s = 0; }); }),
    'three samples': variant(r => { r.samples = r.samples.slice(0, 3); r.shot.duration_s = 0.75; }),
    'one sample': variant(r => { r.samples = r.samples.slice(0, 1); }),
    'stopped early': variant(r => { r.samples = r.samples.slice(0, 50); r.shot.final_exit_reason_name = 'aborted'; }),
    'only time stamps': normalizeShot({ shot: { id: 9 }, samples: Array.from({ length: 20 }, (_, i) => ({ time_s: i * 0.25 })) }),
    'no system info': variant(r => { r.samples.forEach(s => { delete s.system_info; }); }),
    'rated, sour': variant(r => { r.notes = { rating: 2, balanceTaste: 'sour', doseIn: '19', doseOut: '42.9' }; }),
  };
  for (const [name, shot] of Object.entries(odd)) {
    for (const prof of [null, profile]) {
      const r = diagnoseShot(shot, prof);
      if (r.tooShort) assert.equal(r.technicalScore, null, `${name}: too short, no score`);
      else assert.ok(Number.isInteger(r.technicalScore) && r.technicalScore >= 0 && r.technicalScore <= 100, `${name}: score ${r.technicalScore}`);
      assert.ok(typeof r.recommendation?.action === 'string' && r.recommendation.action.length > 0, `${name}: a recommendation`);
      assert.ok(Array.isArray(r.findings) && r.findings.every(f => f.title && f.severity), `${name}: findings`);
    }
  }
  // a machine without a scale: "No scale", no warning and no points off (the same shot with its scale scores the same)
  {
    const ns = diagnoseShot(odd['no scale at all'], null);
    assert.ok(ns.scale.noScale);
    assert.ok(ns.findings.some(x => x.title === 'No scale' && x.severity === 'info'));
    assert.ok(!ns.findings.some(x => /Scale (stable|intermittent)/.test(x.title)));
    assert.equal(ns.technicalScore, d.technicalScore, 'no points off for a missing scale');
    assert.notEqual(ns.recommendation.action, 'Stabilize the scale connection');
    // ...but a profile that stops on weight still needs one
    const weighed = diagnoseShot(odd['no scale at all'], profile);
    assert.ok(!weighed.scale.noScale && weighed.findings.some(x => x.title === 'Brew-by-weight did not activate' && x.severity === 'critical'));
    // and a scale that drops out is still a warning, with points off
    const flaky = variant(r => { r.samples.forEach((s, i) => { s.system_info.bluetooth_scale_connected = s.system_info.active_scale_connected = i % 2 === 0; }); });
    const fd = diagnoseShot(flaky, null);
    assert.ok(!fd.scale.noScale && fd.findings.some(x => x.title === 'Scale intermittent') && fd.technicalScore < d.technicalScore);
  }
  assert.notEqual(diagnoseShot(odd['rated, sour'], null).recommendation.action, diagnoseShot(real, null).recommendation.action, 'the taste changes the advice');
  // too short to evaluate (under 10 s of shot): no score, one finding, one piece of advice; left out of repeatability and trends
  for (const name of ['three samples', 'one sample', 'only time stamps']) {
    const r = diagnoseShot(odd[name], profile);
    assert.ok(r.tooShort, `${name}: too short`);
    assert.deepEqual(r.findings.map(f => f.title), ['Too short to evaluate']);
    assert.equal(r.recommendation.action, 'Too short to evaluate');
  }
  assert.ok(!diagnoseShot(odd['stopped early'], null).tooShort, 'a 12 s shot is evaluated');
  assert.ok(!diagnoseShot(real, null).tooShort && diagnoseShot(real, null).durationS > 39);
  const at = s => variant(r => { r.samples = r.samples.filter(x => x.time_s <= s); r.shot.duration_s = s; });
  assert.ok(diagnoseShot(at(9.9), null).tooShort); assert.ok(!diagnoseShot(at(10.1), null).tooShort, 'the threshold is 10 s');
  const mixed = repeatabilityReport([real, odd['three samples'], odd['stopped early']]);
  assert.equal(mixed.count, 2); assert.equal(mixed.skipped, 1); assert.ok(mixed.rows.every(x => Number.isInteger(x.score)));
  assert.equal(repeatabilityReport([odd['three samples']]), null, 'nothing to compare');
  assert.equal(buildTrendSeries([{ shot: real }, { shot: odd['one sample'] }]).length, 1, 'trends leave it out');
  assert.throws(() => normalizeShot(null), /Invalid shot JSON/);
  assert.throws(() => normalizeShot({ shot: {}, samples: [] }), /no samples/);

  // repeatability and trends with too little to compare
  assert.equal(repeatabilityReport([]), null);
  const one = repeatabilityReport([real]);
  assert.equal(one.count, 1); assert.equal(one.finalWeightStd, 0);
  const two = repeatabilityReport([real, odd['stopped early']]);
  assert.equal(two.count, 2); assert.ok(two.finalWeightStd >= 0 && Number.isFinite(two.durationStd));
  assert.equal(summarizeTrend(buildTrendSeries([])), null);
  const t1 = summarizeTrend(buildTrendSeries([{ shot: real, profile: null }]));
  assert.equal(t1.count, 1); assert.equal(t1.scoreTrend, 'insufficient data');

  // the machine health check: unreachable, no history; and with a real shot no score is NaN
  const none = assessMachineHealth({ live: null, shots: [], profiles: [] });
  assert.equal(none.score, 0);
  const conn = none.items.find(i => i.label === 'GaggiMate connection');
  assert.equal(conn.severity, 'critical'); assert.equal(conn.score, 0);
  assert.ok(none.items.filter(i => i !== conn).every(i => i.score === null), 'nothing measurable: not tested, not 0');
  const withShot = assessMachineHealth({ live: null, shots: [real], profiles: [] });
  assert.ok(withShot.items.every(i => i.score === null || Number.isFinite(i.score)), 'no NaN scores');
  // the health check: recent shots without a scale -> "No scale", not scored; the total is the same as without the item
  const noScaleHealth = assessMachineHealth({ live: null, shots: [odd['no scale at all'], odd['no scale at all']], profiles: [] });
  const scaleItem = noScaleHealth.items.find(i => i.label === 'Scale');
  assert.equal(scaleItem.status, 'No scale'); assert.equal(scaleItem.score, null); assert.equal(scaleItem.severity, 'info');
  assert.equal(assessMachineHealth({ live: null, shots: [real], profiles: [] }).items.find(i => i.label === 'Scale').status, 'Stable');
  for (const p of [null, {}, { label: 'x', phases: [] }]) {
    const v = validateProfile(p);
    assert.equal(v.score, 0); assert.ok(v.findings.some(f => f.title === 'No phases' && f.severity === 'critical'));
  }
}

// --- Profiles: where to set the grinder (grind-start.js) -------------
{
  const beans = [{ id: 'a', name: 'Huila', roast: 'Light', process: 'washed', bags: [{ status: 'open', price: 9 }], price: 9 }, { id: 'b', name: 'Sidamo', roast: 'Medium' }, { id: 'c', name: 'New one' }];
  const row = (d, bean, prof, grind, more = {}, notes = {}) => ({ timestamp_iso_utc: `2026-11-${String(d).padStart(2, '0')}T07:00:00Z`, profile_name: prof, final_weight_g: 38, rating: 4, notes: { bean_id: bean, grindSetting: grind, doseIn: '19', ...notes }, ...more });
  const rows = [
    row(5, 'a', 'Nine', '10', {}, { basket: 'Wide', grindRpm: '900' }), row(2, 'a', 'Nine', '12', {}, { basket: 'Wide', puckScreen: 'Mesh' }), row(9, 'a', 'Nine', '9,5', {}, { basket: 'Small' }), row(20, 'a', 'Nine', '3', { deleted: true }),
    row(21, 'a', 'Nine', ''), row(12, 'a', 'Pour', '35', { final_weight_g: 100 }), row(11, 'b', 'Other', '17'), row(13, 'b', 'Pour', '38', { final_weight_g: 95 }),
  ];
  const nine = { label: 'Nine', shots: rows.filter(r => r.profile_name === 'Nine') }, fresh = { label: 'Fresh', shots: [], dose: 18, phases: [{ targets: [{ type: 'volumetric', value: 36 }] }] };
  const pour = { label: 'Big', shots: [], phases: [{ targets: [{ type: 'pressure', value: 3 }, { type: 'volumetric', value: 90 }] }] };
  const at = (beanId, profile, basket, screen) => { const g = grindStart({ rows, beans, beanId, profile, basket, screen }); return [g.from, g.shot && gear.shotGrind(g.shot), g.rows.length, g.unnamed.join(), g.rpm]; };
  assert.deepEqual(at('a', nine), ['pair', 9.5, 3, '', 900], 'the newest shot with a grind, not the first in the list, a deleted one or one without a setting');
  assert.deepEqual(at('a', nine, ' wide'), ['pair', 10, 3, '', 900], 'a shot with this basket goes first');
  assert.deepEqual(at('a', nine, 'Wide', ' mesh'), ['pair', 12, 3, '', 900], 'one with both the basket and the puck screen before a newer one');
  assert.deepEqual(at('a', nine, 'Small', 'Mesh'), ['pair', 9.5, 3, 'puck screen', 900], 'the basket counts before the puck screen');
  assert.deepEqual(at('a', nine, 'Third', 'Mesh'), ['pair', 12, 3, 'basket', 900], 'no shot with the basket: one with the puck screen');
  assert.deepEqual(at('a', nine, 'Third'), ['pair', 9.5, 3, 'basket', 900], 'no shot with it: the newest of all');
  assert.deepEqual(at('a', fresh), ['coffee', 9.5, 3, '', 900], 'another espresso profile, never the filter shot after it');
  assert.deepEqual(at('a', pour), ['coffee', 35, 1, '', null], 'a long drink goes by long drinks');
  assert.deepEqual(at('c', nine), ['none', null, 0, '', null]);
  const none = grindStart({ rows, beans, beanId: 'c', profile: nine });
  assert.deepEqual([none.brewed, none.others.map(o => [o.name, gear.shotGrind(o.shot)])], [false, [['Sidamo', 17], ['Huila', 9.5]]], 'the other coffees, each at its last espresso');
  const more = [...rows, row(3, 'a', 'Late', '11'), row(14, 'a', 'Late', '8', {}, { basket: 'Wide', puckScreen: 'Mesh' })], away = p => grindStart({ rows: more, beans, beanId: 'a', profile: p }).elsewhere;
  assert.deepEqual(away(fresh).map(e => [e.shot.profile_name, gear.shotGrind(e.shot), e.shots]), [['Late', 8, 2], ['Nine', 9.5, 3]], 'this coffee with each other profile: its last shot, the newest first, no filter shot');
  assert.deepEqual(away(nine).map(e => e.shot.profile_name), ['Late'], 'never the shots with this profile');
  const late = { label: 'Late', temperature: 92, phases: [{ name: 'Soak', duration: 8 }] };
  const own = grindContext({ bean: beans[0], beans, profile: fresh, gear: null, basket: '', screen: '', others: [], elsewhere: away(fresh), profiles: [{ label: 'Late', phases: [] }, late] }).this_coffee;
  assert.deepEqual([own[0].profile.temperature_c, own[0].profile.phases[0].name, own[1].profile], [92, 'Soak', { name: 'Nine' }], 'the phases of the profile, only its name when it is gone');
  assert.deepEqual({ ...own[0], profile: 0 }, { profile: 0, shots: 2, grind_setting: 8, rpm: null, dose_g: 19, ratio: 2, basket: 'Wide', puck_screen: 'Mesh' }, 'the setting, no date, taste or rating');
  assert.equal(grindStart({ rows: rows.filter(r => r.profile_name === 'Pour'), beans, beanId: 'a', profile: nine }).brewed, true, 'brewed, but only as filter');
  assert.deepEqual([longProfile(nine), longProfile(fresh), longProfile(pour), longProfile({ shots: [], phases: [] })], [false, false, true, false]);
  assert.match(tasteAdvice(row(1, 'a', 'x', 1, {}, { balanceTaste: 'Sour' })), /finer/);
  assert.match(tasteAdvice(row(1, 'a', 'x', 1, {}, { balanceTaste: 'bitter' })), /coarser/);
  assert.match(tasteAdvice(row(1, 'a', 'x', 1, { rating: 2 })), /2 stars/);
  assert.equal(tasteAdvice(row(1, 'a', 'x', 1, { rating: 0 })), 'Start there.');
  const gearList = { active: { grinder: 'g', basket: 'w', screen: 'n', scale: 's' }, items: [{ id: 'g', kind: 'grinder', name: 'Mill', grind_scale: '0-50', created_at: '2026-01-01' }, { id: 'h', kind: 'grinder', name: 'Hand' }, { id: 'w', kind: 'basket', name: 'Wide' }, { id: 'm', kind: 'basket', name: 'Small', dose_max_g: 18 }, { id: 's', kind: 'scale', name: 'Scale' }, { id: 'n', kind: 'screen', name: 'Mesh' }, { id: 'o', kind: 'screen', name: 'Fine', thickness_mm: 1 }] };
  const sent = screen => grindContext({ bean: beans[0], beans, profile: fresh, gear: gearList, basket: 'Small', screen, others: [] }).equipment.puck_screen;
  assert.deepEqual([sent('Fine'), sent('')], [{ name: 'Fine', thickness_mm: 1 }, undefined], 'the chosen puck screen, and with None not the one in use');
  assert.equal(grindContext({ bean: beans[0], beans, profile: fresh, gear: gearList, grinder: 'Hand', basket: '', screen: '', others: [] }).equipment.grinder.name, 'Hand', 'the chosen grinder');
  const ctx = grindContext({ bean: beans[0], beans, profile: { ...fresh, id: 'secret' }, gear: gearList, basket: 'Small', screen: '', others: none.others });
  assert.deepEqual([ctx.equipment, ctx.profile.name], [{ grinder: { name: 'Mill', grind_scale: '0-50' }, basket: { name: 'Small', dose_max_g: 18 } }, 'Fresh'], 'the chosen basket, not the one in use; no scale');
  assert.deepEqual(ctx.other_coffees[0], { name: 'Sidamo', process: null, roast: 'Medium', roast_level_0_5: null, profile: 'Other', grind_setting: 17, rpm: null, dose_g: 19, ratio: 2 });
  assert.ok(!/2026|rating|stars|price|secret/.test(JSON.stringify(ctx)), 'no date, rating or price leaves');
}

// --- Inventory -> Gear: what the shots say about a part (gear-engine.js) -------------
{
  const row = (d, notes, more = {}) => ({ id: d, timestamp_iso_utc: `2026-11-${String(d).padStart(2, '0')}T07:00:00Z`, notes, ...more });
  const wide = { kind: 'basket', name: 'Wide', dose_min_g: 16, dose_max_g: 22.5 }, small = { kind: 'basket', name: 'Small', dose_min_g: 14, dose_max_g: 18 };
  const rows = [
    row(1, { basket: 'Wide', puckScreen: 'Mesh', doseIn: '19', grindSetting: '10', grindRpm: '900', beanType: 'Huila' }, { rating: 5, tech_score: 90, final_weight_g: 38.4, target_g: 38 }),
    row(2, { basket: ' small ', puckScreen: 'Mesh', doseIn: 19, grindSetting: '10,5', beanType: 'Huila' }, { rating: 4, tech_score: 80, final_weight_g: 40, target_g: 38 }),
    row(3, { basket: 'Small', doseIn: '17', grindSetting: 'fine', beanType: 'Sidamo' }, { rating: 0, final_weight_g: 36, target_g: null }),
    row(4, {}),
  ];
  assert.deepEqual(gear.shotsWith(rows, small).map(r => r.id), [2, 3], 'the name decides, whatever its case and spaces');
  assert.deepEqual(gear.shotsWith(rows, { kind: 'screen', name: 'Mesh' }).map(r => r.id), [1, 2]);
  assert.deepEqual(gear.shotsWith(rows, { kind: 'grinder', name: 'Wide' }), [], 'a shot does not name its grinder');
  assert.deepEqual(gear.shotsWith(rows, { kind: 'basket', name: '' }), [], 'no name matches no shot');
  assert.deepEqual([gear.unnamed(rows, 'basket'), gear.unnamed(rows, 'screen')], [1, 2]);
  assert.deepEqual(gear.doseCounts(gear.shotsWith(rows, small), small), [{ value: 17, count: 1, out: false }, { value: 19, count: 1, out: true }]);
  assert.deepEqual(gear.doseCounts([rows[0]], { kind: 'basket', name: 'Wide' }), [{ value: 19, count: 1, out: false }], 'a basket without a range has no dose outside it');
  assert.deepEqual(gear.doseAxis(rows, [wide, small]), [13, 24]);
  assert.equal(gear.doseAxis([], [{ kind: 'basket', name: 'x' }]), null);
  const sum = gear.sumUp(gear.shotsWith(rows, small));
  assert.deepEqual([sum.count, sum.stars, sum.tech], [2, 4, 80], 'an unrated or unscored shot is not a zero');
  assert.deepEqual(gear.sumUp([]), { count: 0, stars: null, tech: null, first: null, last: null });
  assert.deepEqual(gear.ground(rows), { kg: 0.055, shots: 3 });
  assert.deepEqual(gear.grindLanes(rows, []).map(l => [l.name, l.settings]), [['Huila', [{ value: 10, count: 1 }, { value: 10.5, count: 1 }]]], 'a setting that is not a number is left out');
  assert.deepEqual(gear.speeds(rows), [{ value: 900, count: 1 }]);
  const stops = gear.weightStops(rows);
  assert.deepEqual([stops.near, stops.shots.map(s => s.off)], [1, [0.4, 2]], 'only shots with a target count');
}

// --- Shots -> Insights (insights-engine.js) and the map's shot counts -------------
{
  const at = (d, h = 9) => new Date(2026, 9, d, h).toISOString();  // October 2026, local time
  const now = new Date(2026, 9, 16, 18).getTime();
  const beans = [{ id: 'b1', name: 'Huila', origins: [{ country: 'Colombia' }] }, { id: 'b2', name: 'Yirga', origins: [{ country: 'Ethiopia' }] }];
  const row = (id, d, rating, extra = {}) => ({ id, file: `shot-${id}.json`, timestamp_iso_utc: at(d), rating, duration_s: 28, profile_name: 'Classic', notes: {}, ...extra });
  const rows = [
    row(1, 1, 3, { notes: { bean_id: 'b1', doseIn: 18, doseOut: 36, grindSetting: '12' } }),
    row(2, 10, 4, { tech_score: 80, notes: { beanType: 'yirga', doseIn: '18', grindSetting: '14' }, final_weight_g: 40 }),
    row(3, 14, 5, { tech_score: 90, notes: { bean_id: 'b1' } }),
    row(4, 15, 0, { tech_score: 70, profile_name: 'Turbo' }),
    row(5, 15, 5),
    row(6, 16, 4, { duration_s: 32 }),
  ];
  assert.equal(ins.starScore(4), 80); assert.equal(ins.starScore(0), null, 'unrated: no score');
  assert.equal(ins.beanForShot(rows[0], beans).id, 'b1', 'the linked bean');
  assert.equal(ins.beanForShot(rows[1], beans).id, 'b2', 'else the one bean of that name (any case)');
  assert.deepEqual(ins.filterShots(rows, { days: 7, now }).map(r => r.id), [2, 3, 4, 5, 6], 'the last 7 days, today included');
  assert.deepEqual(ins.filterShots(rows, { query: 'ethiop', now, beans }).map(r => r.id), [2], 'the origin country');
  assert.deepEqual(ins.filterShots(rows, { query: 'turbo', now, beans }).map(r => r.id), [4], 'the profile');
  assert.deepEqual(ins.filterShots(rows, { query: 'huila', now, beans }).map(r => r.id), [1, 3], 'the coffee');
  assert.deepEqual(ins.filterShots(rows, { beanId: 'b2', now, beans }).map(r => r.id), [2], 'a coffee picked from the library');
  assert.deepEqual(ins.filterShots(rows, { beanId: 'b1', query: 'turbo', now, beans }).map(r => r.id), [], 'both apply');
  assert.deepEqual(ins.beansWithShots(rows, beans).map(x => [x.bean.id, x.count]), [['b1', 2], ['b2', 1]], 'the picker: coffees with shots, by name');

  const h = ins.headline(rows, { days: 30, now });
  assert.equal(h.count, 6); assert.equal(h.rated, 5); assert.equal(h.starMean, 84); assert.equal(h.techMean, 80);
  assert.equal(Math.round(h.weekMean), 90); assert.equal(h.word, 'Improving.');
  assert.match(h.detail, /^6 shots in the last 30 days\. Your last week averaged 4\.5 stars, against 4\.2 overall\.$/);
  // a few points below a high average: still excellent (≥ 85) is "Holding high.", below it "Dipping."
  const high = [row(11, 1, 5), row(12, 2, 5), row(13, 3, 5), row(14, 4, 5), row(15, 14, 5), row(16, 15, 4)];
  assert.equal(ins.headline(high, { days: 30, now }).word, 'Holding high.');
  assert.equal(ins.headline([...high.slice(0, 4), row(15, 14, 4), row(16, 15, 3)], { days: 30, now }).word, 'Dipping.');
  assert.equal(ins.linkedCount(rows, beans), 3, 'the shots with a library coffee (the map sees only those)');
  assert.equal(ins.headline([], { days: 7, now }).word, 'No shots yet.');
  assert.equal(ins.headline([row(9, 16, 0)], { now }).word, 'Not rated yet.');
  assert.equal(ins.headline([row(9, 1, 4)], { days: 30, now }).word, 'Quiet week.');
  assert.deepEqual(ins.trendPoints(rows.slice(2, 4)).map(p => [p.star, p.tech]), [[100, 90], [null, 70]]);

  // the 7-day moving average at each shot: the shots of the 7 days up to it that have a value
  const day = ins.DAY_MS;
  const ma = ins.movingAverage([{ t: 0, tech: 80 }, { t: day, tech: null }, { t: 3 * day, tech: 90 }, { t: 7 * day, tech: 60 }, { t: 9 * day, tech: null }, { t: 20 * day, tech: null }], 'tech');
  assert.deepEqual(ma.map(p => p.techAvg), [80, 80, 85, 75, 75, null], 'the window drops the shots 7 days old');
  assert.deepEqual(ins.movingAverage([], 'tech'), []);

  const r = ins.recipe(rows);
  assert.equal(Math.round(r.brewTimeS * 10), 287); assert.equal(r.grind, '12–14'); assert.equal(r.doseG, 18);
  assert.equal(r.yieldG, 38, 'the entered yield, else the measured weight'); assert.equal(r.ratio.toFixed(2), '2.11');
  assert.equal(ins.recipe([row(1, 1, 0, { notes: { grindSetting: 'fine' } }), row(2, 1, 0, { notes: { grindSetting: 'fine' } }), row(3, 1, 0, { notes: { grindSetting: '3' } })]).grind, 'fine, 3', 'words: the most used');
  assert.deepEqual(ins.recipe([]), { brewTimeS: null, grind: null, doseG: null, yieldG: null, ratio: null });
  // one recipe per coffee, the most brewed first, the shots without a coffee last
  const per = ins.recipesByCoffee(rows, beans);
  assert.deepEqual(per.map(x => [x.name, x.count]), [['Huila', 2], ['Yirga', 1], ['', 3]]);
  assert.equal(per[0].grind, '12'); assert.equal(per[1].grind, '14');
  assert.deepEqual(ins.recipesByCoffee([], beans), []);
  assert.deepEqual(per.map(x => x.usualGrind), ['12', '14', null]);
  const g = (v, extra = {}) => ({ duration_s: 30, notes: { grindSetting: v, ...extra } });
  assert.equal(ins.usualGrind([g('12'), g('12,5'), g('12.5'), g('13')]), '12.5', 'the most used, a comma like a point');
  assert.equal(ins.usualGrind([g('12'), g('13')]), '13', 'a tie: the newer one');
  assert.deepEqual(ins.recipeSpread([g('1', { doseIn: '18,5', doseOut: 40 }), { ...g('1', { doseIn: 19 }), final_weight_g: 36, duration_s: 25 }]), { time: [25, 30], dose: [18.5, 19], yield: [36, 40] });
  assert.deepEqual(ins.recipeSpread([]), { time: null, dose: null, yield: null });
  assert.deepEqual(ins.grindSteps([g('12'), g('fine'), g('12,5'), g('')]).map(x => x.grind), [12, 12.5], 'words are no point in the chart');
  // the lanes: a coffee each, the most recently brewed first, the shots without one last; a typed name that is not in the library is a coffee too
  const typed = row(7, 9, 2, { tech_score: 60, notes: { beanType: 'Market blend' } });
  const lanes = ins.coffeeLanes([...rows, typed], beans);
  assert.deepEqual(lanes.map(l => [l.key, l.name, l.rows.map(r => r.id)]), [['b1', 'Huila', [1, 3]], ['b2', 'Yirga', [2]], ['name:market blend', 'Market blend', [7]], ['', '', [4, 5, 6]]]);
  assert.deepEqual([lanes[0].stars, lanes[0].tech, lanes[1].roaster], [4, 90, '']);
  const twins = [{ id: 't1', name: 'Kenya', roaster: 'A' }, { id: 't2', name: 'Kenya', roaster: 'B' }];
  assert.deepEqual(ins.coffeeLanes([row(1, 1, 4, { notes: { bean_id: 't1' } }), row(2, 2, 4, { notes: { bean_id: 't2' } })], twins).map(l => l.roaster), ['B', 'A'], 'two coffees of one name: told apart by the roaster');
  // the colours: by the order of the first shots, so the filter never repaints one; past the slots the oldest coffees lose theirs
  const nine = Array.from({ length: 9 }, (_, i) => row(50 + i, 1 + i, 4, { notes: { beanType: `c${i}` } }));
  assert.deepEqual([...ins.coffeeSlots(nine.slice(0, 7), [])].map(x => x[1]), [1, 2, 3, 4, 5, 6, 7]);
  assert.deepEqual([...ins.coffeeSlots([...nine].reverse(), [])].map(x => x[1]), [0, 0, 3, 4, 5, 6, 7, 1, 2], 'a new coffee takes the slot of the one that lost it');
  assert.deepEqual(ins.dayCoffees([rows[4], { ...rows[4], notes: { bean_id: 'b1' } }, { ...rows[4], notes: { bean_id: 'b1' } }], beans).get('2026-10-15'), [['Huila', 2], ['', 1]]);
  // what the coffee cost: dose (note, else recipe, else 18 g) × price ÷ pack (else the first bag), week by week
  const priced = [
    { id: 'p1', name: 'Huila', price: 9000, pack_weight_g: 500, currency: 'HUF', brew: { dose_g: 20 } },
    { id: 'p2', name: 'Yirga', price: 10, pack_weight_g: 250, currency: 'EUR' },
    { id: 'p3', name: 'Kenya', price: 6000, bags: [{ weight_g: 250 }] },  // no currency: the one in Settings
  ];
  assert.equal(ins.pricePerGram(priced[0]), 18); assert.equal(ins.pricePerGram(priced[2]), 24, 'the first bag stands in for the pack');
  assert.equal(ins.pricePerGram({ price: 10 }), null); assert.equal(ins.pricePerGram(null), null);
  assert.equal(ins.shotDose({ notes: { doseIn: '18,5' } }, priced[0]), 18.5);
  assert.equal(ins.shotDose({ notes: {} }, priced[0]), 20, 'the recipe dose');
  assert.equal(ins.shotDose({ notes: {} }, { ...priced[0], my_dose_g: 17 }), 17, 'the own dose before the recipe');
  const brew = ins.brewCost({ notes: { doseIn: '10' } }, { price: 1000, pack_weight_g: 100, currency: 'HUF' }, { cost: { HUF: 50 }, unpriced: false });
  assert.deepEqual([brew.sums, brew.missing], [{ HUF: 150 }, []]);
  assert.deepEqual(ins.brewCost({ notes: {} }, null, { cost: {}, unpriced: true }).missing, ['coffee', 'milk']);
  assert.equal(ins.shotDose({ notes: {} }, priced[1]), 18, 'else 18 g');
  const spendRows = [
    row(21, 15, 4, { notes: { bean_id: 'p1', doseIn: 18 } }),  // 18 g × 18 = 324
    row(22, 14, 4, { notes: { bean_id: 'p1' } }),              // 20 g × 18 = 360
    row(23, 6, 4, { notes: { bean_id: 'p3' } }),               // 18 g × 24 = 432
    row(24, 13, 4, { notes: { bean_id: 'p2' } }),              // EUR: not added to HUF
    row(25, 13, 4),                                            // no coffee: no price
    row(26, 1, 4, { timestamp_iso_utc: new Date(2026, 8, 1, 9).toISOString(), notes: { bean_id: 'p1' } }),  // before the weeks shown
  ];
  const sp = ins.weeklySpend(spendRows, priced, { now, days: 7, currency: 'HUF' });
  assert.equal(sp.weeks.length, 4, 'a 7-day range still shows 4 weeks');
  assert.deepEqual(sp.weeks.map(w => new Date(w.t).getDate()), [21, 28, 5, 12], 'Mondays, the last one this week');
  assert.deepEqual(sp.weeks.map(w => w.total), [0, 0, 432, 684]);
  assert.deepEqual(sp.weeks[3].byCoffee.Huila, { cost: 684, shots: 2, grams: 38 });
  assert.deepEqual(sp.weeks.map(w => w.grams), [0, 0, 18, 38], 'the coffee of the priced shots, in grams');
  assert.deepEqual(sp.weeks.map(w => [w.unpricedShots, w.unpricedGrams]), [[0, 0], [0, 0], [0, 0], [1, 18]], 'the shot without a coffee: no cost, 18 g all the same');
  assert.equal(sp.unpricedGrams, 18);
  assert.deepEqual([sp.total, sp.shots, sp.grams, sp.unpriced, sp.otherCurrency, sp.currency], [1116, 3, 56, 1, 1, 'HUF']);
  assert.deepEqual(sp.coffees, ['Huila', 'Kenya'], 'by cost, the biggest first');
  const allTime = ins.weeklySpend(spendRows, priced, { now, currency: 'HUF' });
  assert.equal(allTime.weeks.length, 7, 'All: from the first priced shot (1 September)'); assert.equal(allTime.total, 1116 + 360, 'the September shot: the recipe dose, 20 g');
  assert.equal(ins.weeklySpend([], priced, { now }).weeks.length, 4);
  const month = ins.weeklySpend(spendRows, priced, { now, days: 30, currency: 'HUF' });
  assert.deepEqual(month.weeks.map(w => new Date(w.t).getDate()), [21, 28, 5, 12], '30 days: the empty weeks before the first priced shot go, 4 stay');
  // the weeks start with the week of the range's first day (30 days from Fri 16 Oct: Thu 17 Sept, the week of 14 Sept);
  // a shot of the week before (10 Sept) is outside the range and is not counted
  const edge = [...spendRows, row(27, 10, 4, { timestamp_iso_utc: new Date(2026, 8, 10, 9).toISOString(), notes: { bean_id: 'p1' } }),
    row(28, 15, 4, { timestamp_iso_utc: new Date(2026, 8, 15, 9).toISOString(), notes: { bean_id: 'p1' } })];
  const month2 = ins.weeklySpend(edge, priced, { now, days: 30, currency: 'HUF' });
  assert.deepEqual(month2.weeks.map(w => new Date(w.t).getDate()), [14, 21, 28, 5, 12], '30 days: 5 weeks, none wholly before the range');
  assert.equal(month2.total, 1116 + 360, 'the 15 September shot counted, the 10 September one not');
  assert.equal(ins.weeklySpend([], priced, { now, days: 90 }).weeks.length, 4, 'empty weeks before the first shot still go');
  // Usage: the coffee and the milk on the same weeks (a first drink before the first shot keeps its week)
  const wk = i => ins.dayKey(month.weeks.at(-1 - i).t), milkLog = [
    { week: wk(2), ml: 100, count: 1, unpriced: 1, drinks: { Cortado: { count: 1, ml: 100 } }, cost: {} },
    { week: wk(0), ml: 300, count: 3, unpriced: 0, drinks: { Cappuccino: { count: 2, ml: 200 }, Cortado: { count: 1, ml: 100 } }, cost: { '': { amount: 40, drinks: 1 }, HUF: { amount: 60, drinks: 1 }, EUR: { amount: 1, drinks: 1 } } }];
  const milk = ins.milkUse(milkLog, month.weeks, 'HUF');
  assert.deepEqual(milk.weeks.map(w => w.ml), [0, 100, 0, 300]);
  assert.deepEqual([milk.ml, milk.count, milk.unpriced], [400, 4, 1]);
  assert.deepEqual(milk.cost, [{ currency: 'HUF', amount: 100, drinks: 2 }, { currency: 'EUR', amount: 1, drinks: 1 }], 'two currencies apart; none is the one in Settings');
  assert.deepEqual(milk.drinks, [{ name: 'Cappuccino', count: 2, ml: 200 }, { name: 'Cortado', count: 2, ml: 200 }]);
  assert.equal(ins.milkUse(milkLog.slice(0, 1), month.weeks.slice(-1)).ml, 0, 'milk outside the range is not counted');
  const early = now - 70 * 864e5;
  for (const days of [Infinity, 90]) assert.equal(ins.weeklySpend([], priced, { now, days, since: early }).weeks.length, 11, 'the weeks since the first drink stay');
  assert.equal(ins.weeklySpend([], priced, { now, days: 30, since: early }).weeks.length, 5, 'never more than the range');

  // a price with no currency at all (none on the coffee, none in Settings) is taken as the most used one, and said so
  const noCur = ins.weeklySpend(spendRows, priced, { now, days: 7 });
  assert.deepEqual([noCur.currency, noCur.total, noCur.assumedCurrency], ['HUF', 1116, 1]);
  assert.equal(sp.assumedCurrency, 0, 'Kenya in the Settings currency');

  // a bag's own price (the same coffee bought again at another price): used for the shots taken from that bag; without one, the coffee's price
  const two = [{ id: 'b1', name: 'Two bags', price: 5000, pack_weight_g: 250, currency: 'HUF', bags: [
    { weight_g: 250, usage: [{ shot: 31, g: 18 }, { shot: 33, g: 9 }, { shot: 34, g: 5, adj: true }] },
    { weight_g: 200, price: 6000, usage: [{ shot: 32, g: 18 }, { shot: 33, g: 9 }] }] }];
  assert.equal(ins.bagPricePerGram(two[0], two[0].bags[0]), 20, 'no price on the bag: the coffee');
  assert.equal(ins.bagPricePerGram(two[0], two[0].bags[1]), 30, "the bag's own price over its weight");
  const shotOf = id => row(id, 15, 4, { notes: { bean_id: 'b1', doseIn: 18 } });
  assert.equal(ins.shotPricePerGram(shotOf(31), two[0]), 20);
  assert.equal(ins.shotPricePerGram(shotOf(32), two[0]), 30);
  assert.equal(ins.shotPricePerGram(shotOf(33), two[0]), 25, 'a dose from two bags: by the grams of each');
  assert.equal(ins.shotPricePerGram(shotOf(34), two[0]), 20, 'a correction typed in the editor is not a dose; an unrecorded shot: the coffee');
  assert.equal(ins.weeklySpend([shotOf(31), shotOf(32)], two, { now, days: 7, currency: 'HUF' }).total, 18 * 20 + 18 * 30);
  const onlyBag = [{ id: 'b1', name: 'x', bags: [{ weight_g: 200, price: 6000, usage: [{ shot: 32, g: 18 }] }] }];
  assert.equal(ins.weeklySpend([shotOf(32), shotOf(35)], onlyBag, { now, days: 7, currency: 'HUF' }).unpriced, 1, 'no coffee price: only the recorded shot is priced');

  // an unrecorded shot (not rated): the bag open on its day (the latest one opened up to that day), else the coffee's price
  const dated = { id: 'b2', name: 'Dated', price: 5000, pack_weight_g: 250, currency: 'HUF', bags: [
    { weight_g: 250, price: 7500, opened_at: '2026-10-01', status: 'empty', usage: [] },
    { weight_g: 200, price: 8000, opened_at: '2026-10-10', status: 'open', usage: [{ shot: 41, g: 18 }] },
    { weight_g: 250, price: 9999, opened_at: '', status: 'unopened', usage: [] }] };
  const on = (id, day) => row(id, 15, 4, { timestamp_iso_utc: new Date(2026, 9, day, 9).toISOString(), notes: { bean_id: 'b2' } });
  assert.equal(ins.shotPricePerGram(on(42, 5), dated), 30, 'the first bag was the open one');
  assert.equal(ins.shotPricePerGram(on(43, 10), dated), 40, 'the day the second was opened: the second');
  assert.equal(ins.shotPricePerGram(on(44, 15), dated), 40);
  assert.equal(ins.shotPricePerGram({ ...on(45, 15), timestamp_iso_utc: new Date(2026, 8, 20, 9).toISOString() }, dated), 20, 'before any bag was opened: the coffee');
  assert.equal(ins.shotPricePerGram(on(41, 5), dated), 40, 'a recorded shot keeps the bag it was taken from, whatever the dates say');
  // the coffee year: a short history from its first shot's week (at least 9), else the last 53 weeks
  assert.equal(ins.yearWeeks(rows, { now }), 9);
  assert.equal(ins.yearWeeks([], { now }), 9);
  assert.equal(ins.yearWeeks([row(1, 1, 0, { timestamp_iso_utc: new Date(2026, 4, 4, 9).toISOString() })], { now }), 24, '4 May to the week of 12 October');
  assert.equal(ins.yearWeeks([row(1, 1, 0, { timestamp_iso_utc: new Date(2024, 0, 2).toISOString() })], { now }), 53);

  const y = ins.coffeeYear(rows, { now, weeks: 3 });
  assert.equal(y.cols.length, 3); assert.equal(y.max, 2);
  assert.equal(new Date(y.cols[0][0].t).getDay(), 1, 'columns start on a Monday');
  const cell = k => y.cols.flat().find(c => c.key === k);
  assert.deepEqual([cell('2026-10-15').count, cell('2026-10-15').perfect], [2, 1]);
  assert.ok(cell('2026-10-17').future && !cell('2026-10-16').future);

  const st = ins.streaks(rows, { now });
  assert.equal(st.current, 3, '14, 15 and 16 October');
  assert.deepEqual(st.longest, { days: 3, from: '2026-10-14', to: '2026-10-16' });
  assert.deepEqual(st.busiest, { key: '2026-10-15', count: 2 });
  assert.equal(st.perfect, 2); assert.equal(st.perfectShare, 2 / 6);
  assert.equal(ins.streaks(rows.slice(0, 5), { now }).current, 2, 'no shot today yet: counted from yesterday');
  assert.equal(ins.streaks([], { now }).busiest, null);

  // the map: 1 per bean on the Beans page, the shots per bean on Insights
  const countries = [{ name: 'Colombia', code: 'CO' }, { name: 'Ethiopia', code: 'ET' }];
  assert.deepEqual(originsOf(beans, countries, () => true).map(o => [o.name, o.count]), [['Colombia', 1], ['Ethiopia', 1]]);
  const shots = new Map([[beans[0], 2], [beans[1], 5]]);
  assert.deepEqual(originsOf(beans, countries, () => true, b => shots.get(b)).map(o => [o.name, o.count]), [['Ethiopia', 5], ['Colombia', 2]]);
}

// --- the world map: your country, from your location's point, else by name -------------
{
  const topo = JSON.parse(readFileSync(new URL('../web/world-110m.json', import.meta.url), 'utf8'));
  const arcs = decodeArcs(topo), features = topo.objects.countries.geometries;
  const name = f => f?.properties?.name ?? null;
  assert.equal(name(homeFeature(features, arcs, { country: 'Hungary', city: 'Budapest', lat: 47.5, lon: 19.05 })), 'Hungary');
  assert.equal(name(homeFeature(features, arcs, { country: 'Brazil', city: 'São Paulo', lat: -23.55, lon: -46.63 })), 'Brazil');
  assert.equal(name(homeFeature(features, arcs, { country: 'Czechia' })), 'Czechia', 'no point: by name');
  assert.equal(name(homeFeature(features, arcs, { country: 'Atlantis', lat: 30, lon: -40 })), null, 'the sea and an unknown name: none');
  assert.equal(homeFeature(features, arcs, null), null);

  // a flag for every coffee country on the map (its tooltip), none for others
  const coffee = [...readFileSync(new URL('../web/world-map.js', import.meta.url), 'utf8').matchAll(/\b([A-Z]{2}): \['\d{3}'/g)].map(m => m[1]);
  assert.equal(coffee.length, 42);
  assert.deepEqual([...FLAG_CODES].sort(), [...coffee].sort());
  assert.match(flagSvg('br'), /^<svg class="wm-flag" viewBox="0 0 30 20" width="24" height="16.0" aria-hidden="true">.*<\/svg>$/);
  assert.equal(flagSvg('HU'), ''); assert.equal(flagSvg(undefined), '');
}

// Profile suggestion (profile-suggest.js): the generator's settings to Gemini, the answer merged back
{
  const E = globalThis.GaggiMateProfileEngine;
  const flat = v => Object.fromEntries(E.AXES.map(a => [a, v]));
  const st = { rl: 1, ra: 1, baseProcess: 'Washed', fermentation: 'None', ratioTarget: 2.3, dose: 18, arch: 'Nordic Clarity',
    beanBp: { ...flat(5), Fruitiness: 9.5, Floral: 0.5 }, cupBp: flat(5) };
  const bean = { id: 'huila-abc123', name: 'Huila', roaster: 'Rösterei', tasting_notes: ['berry'], brew: { dose_g: 18 }, roast_level: 1,
    base_process: 'Washed', bags: [{ status: 'open', roast_date: '2026-10-02', weight_g: 250, usage: [{ shot: 3 }, { shot: 4 }, { shot: 5 }] }] };
  const row = id => ({ id, file: `shot-00000${id}.json`, timestamp_iso_utc: `2026-10-0${id}T07:00:00Z`, duration_s: 28, rating: 4,
    tech_score: null, scored: false, profile_file: 'machine-p1.json', notes: { bean_id: bean.id, doseIn: 18 } });
  const rows = [row(3), row(4), row(5)];

  const cur = sug.currentSettings(st, E);
  assert.equal(cur.roast, 'Light'); assert.equal(cur.age, 'Rested'); assert.equal(cur.archetype, 'Nordic Clarity');
  assert.deepEqual(Object.keys(cur.cup_flavour), E.AXES);

  let p = sug.pickForSuggestion(rows, bean, [bean]);
  assert.equal(p.basis, 'shots', 'three shots of the bag: from the shots, scores still pending do not matter');
  assert.equal(sug.pickForSuggestion(rows.slice(0, 2), bean, [bean]).basis, 'bean', 'two shots: from the coffee');
  // Settings -> AI: at most 3 to 6 of the newest shots go (6 when not set)
  const open6 = { ...bean, bags: [] }, rows6 = [3, 4, 5, 6, 7, 8].map(row);
  assert.equal(sug.pickForSuggestion(rows6, open6, [open6]).count, 6, 'default: all six');
  const pk = sug.pickForSuggestion(rows6, open6, [open6], 4);
  assert.deepEqual([pk.count, pk.rows.map(r => r.id), pk.basis], [4, [5, 6, 7, 8], 'shots'], 'the newest four');
  assert.equal(sug.pickForSuggestion(rows6, open6, [open6], 3).count, 3);
  assert.equal(sug.pickForSuggestion(rows6, open6, [open6], 1).count, 3, 'under 3: 3 (a suggestion needs three)');
  assert.equal(sug.pickForSuggestion(rows6, open6, [open6], 99).count, 6);
  assert.equal(sug.pickForSuggestion(rows6, open6, [open6], 'x').count, 6, 'not a number: 6');
  // the grinder advice for the profile's description: short, no scale, no note
  assert.equal(sug.grinderShort({ rpm: 650, grind_setting: 52.5, note: 'long reason' }), 'Grind 52.5, 650 RPM');
  assert.equal(sug.grinderShort({ rpm: 800 }), '800 RPM'); assert.equal(sug.grinderShort({ grind_setting: 40 }), 'Grind 40');
  assert.equal(sug.grinderShort({ note: 'x' }), ''); assert.equal(sug.grinderShort({}), ''); assert.equal(sug.grinderShort(null), '');
  // what the server left out of the answer, in one line
  assert.equal(sug.droppedLine({ dropped: ["dose_g: 25 g is outside the basket's 16-22.5 g", 'ratio: 9 is not 1-5'] }), "Left out of the answer: dose_g: 25 g is outside the basket's 16-22.5 g; ratio: 9 is not 1-5.");
  assert.equal(sug.droppedLine({ dropped: [] }), ''); assert.equal(sug.droppedLine({}), ''); assert.equal(sug.droppedLine(null), '');

  const details = new Map(rows.map(r => [r.id, { phases: [], diagnosis: null }]));
  let ctx = sug.suggestContext({ bean, state: st, engine: E, rows, details, profiles: new Map([['machine-p1.json', { label: 'P1', phases: [] }]]) });
  assert.equal(ctx.basis, 'shots'); assert.deepEqual(ctx.shots.map(s => s.id), [3, 4, 5]); assert.ok(ctx.profiles['machine-p1.json']);
  assert.equal(ctx.coffee.bag.roast_date, '2026-10-02');
  assert.deepEqual(ctx.choices.archetypes.map(a => a.id), E.ARCHETYPES.map(a => a.id));
  assert.equal(ctx.choices.ranked_for_this_coffee.length, E.ARCHETYPES.length);
  assert.ok(!JSON.stringify(ctx).includes('samples'), 'no curve, no raw samples');
  details.delete(4);
  ctx = sug.suggestContext({ bean, state: st, engine: E, rows, details });
  assert.equal(ctx.basis, 'bean', 'one shot unreadable: under 3 left, from the coffee'); assert.equal(ctx.shots, undefined);
  ctx = sug.suggestContext({ bean, state: st, engine: E });
  assert.equal(ctx.basis, 'bean'); assert.deepEqual(ctx.current, cur);

  const k = sug.suggestKey(bean, rows);
  assert.equal(k, sug.suggestKey(bean, rows));
  assert.notEqual(k, sug.suggestKey(bean, [...rows.slice(0, 2), { ...rows[2], rating: 5 }]), 'a new rating');
  assert.notEqual(k, sug.suggestKey(bean, [...rows, row(6)]), 'a new shot');
  assert.equal(k, sug.suggestKey(bean, rows.map(r => ({ ...r, tech_score: 90, scored: true }))), 'a score worked out later (Viewer, Insights): not out of date');
  assert.notEqual(sug.suggestKey(bean, []), sug.suggestKey({ ...bean, tasting_notes: ['berry', 'jasmine'] }, []), 'an edited roaster note');
  assert.equal(sug.suggestKey(bean, []), sug.suggestKey({ ...bean, name: 'Huila (renamed)' }, []), 'the name alone: same key');

  // the equipment in use goes along: only the kinds in use, their fields and notes, no ids; nothing in use: no block
  const gear = { items: [
    { id: 'grinder-aaaaaa', kind: 'grinder', name: 'DF64 v2', type: 'flat', burr_mm: 64, ai_notes: 'Low RPM: fewer fines.', created_at: '2026-10-30T09:00:00+01:00' },
    { id: 'basket-bbbbbb', kind: 'basket', name: 'IMS B682', dose_min_g: 16, dose_max_g: 18, created_at: 'x' },
    { id: 'basket-cccccc', kind: 'basket', name: 'The Single', created_at: 'x' },
    { id: 'screen-dddddd', kind: 'screen', name: 'Bare', created_at: 'x' }],
    active: { grinder: 'grinder-aaaaaa', basket: 'basket-bbbbbb', screen: '' } };
  const eq = sug.equipmentBlock(gear);
  assert.deepEqual(eq, { grinder: { name: 'DF64 v2', type: 'flat', burr_mm: 64, ai_notes: 'Low RPM: fewer fines.' },
    basket: { name: 'IMS B682', dose_min_g: 16, dose_max_g: 18 } }, 'in use only, no id, no date');
  assert.equal(sug.equipmentBlock({ items: [], active: {} }), null, 'nothing in use');
  assert.equal(sug.equipmentBlock(null), null, 'no answer');
  assert.deepEqual(sug.equipmentBlock({ items: [{ id: 'screen-dddddd', kind: 'screen', name: 'Bare' }], active: { screen: 'screen-dddddd' } }), { puck_screen: { name: 'Bare' } }, 'a name only still builds');
  assert.equal(sug.suggestContext({ bean, state: st, engine: E, equipment: eq }).equipment, eq);
  assert.equal('equipment' in sug.suggestContext({ bean, state: st, engine: E }), false, 'no equipment: no key');
  assert.equal(sug.suggestKey(bean, rows, null), k, 'no equipment: the old key');
  assert.notEqual(sug.suggestKey(bean, rows, eq), k, 'an equipment in use changes the key');
  assert.notEqual(sug.suggestKey(bean, rows, eq), sug.suggestKey(bean, rows, { ...eq, grinder: { ...eq.grinder, ai_notes: 'changed' } }), 'an edited note');
  // the grinder advice line: grind on the grinder's scale, RPM, the note; nothing: no line
  assert.equal(sug.grinderLine({ rpm: 650, grind_setting: 52.5, note: 'A starting point.' }, '0-90'), 'Grind 52.5 (scale 0-90) · 650 RPM — A starting point.');
  assert.equal(sug.grinderLine({ rpm: 800 }, ''), '800 RPM');
  // the dose as its own line: the grams, the basket's range beside them, the reason
  assert.equal(sug.doseLine({ dose_g: 19, dose_note: 'A dense light roast.' }, { name: 'IMS B682', dose_min_g: 16, dose_max_g: 22.5 }), '19 g (IMS B682: 16–22.5 g) — A dense light roast.');
  assert.equal(sug.doseLine({ dose_g: 18.5 }, { name: 'The Single', dose_min_g: 7 }), '18.5 g', 'half a range is no range');
  assert.equal(sug.doseLine({ dose_g: 19, dose_note: 'x' }, null), '19 g — x');
  assert.equal(sug.doseLine({ dose_g: null, dose_note: 'orphan' }, { dose_min_g: 16, dose_max_g: 22 }), '', 'no dose: no line');
  assert.equal(sug.doseLine(null, null), '');
  assert.equal(sug.grinderLine({ grind_setting: 40, note: 'Finer.' }, ''), 'Grind 40 — Finer.');
  assert.equal(sug.grinderLine({}, '0-90'), '');
  assert.equal(sug.grinderLine(null, '0-90'), '');
  const picked3 = { basis: 'bean', count: 0 };
  assert.match(sug.sentLine(picked3, bean, 0, eq), /generator's settings · your grinder and basket\. No shots of this coffee yet/);
  assert.match(sug.sentLine(picked3, bean, 0, { ...eq, puck_screen: { name: 'x' } }), /your grinder, basket and puck screen\./);
  assert.doesNotMatch(sug.sentLine(picked3, bean, 0, null), /your /);

  const answer = { archetype: 'Lever Style', ratio: 2.1, dose_g: null, cup_flavour: { Acidity: 7, Floral: 6.04 },
    bean_flavour_adjust: { Fruitiness: 2, Floral: -2, Body: 5 } };
  const next = sug.mergeSuggestion(st, answer, E);
  assert.equal(next.arch, 'Lever Style'); assert.equal(next.ratioTarget, 2.1); assert.equal(next.dose, 18, 'null keeps the current dose');
  assert.equal(next.cupBp.Acidity, 7); assert.equal(next.cupBp.Floral, 6); assert.equal(next.cupBp.Body, 5, 'not named: kept');
  assert.equal(next.beanBp.Fruitiness, 10, '9.5 + 2: clamped to 10'); assert.equal(next.beanBp.Floral, 0, '0.5 - 2: clamped to 0');
  assert.equal(next.beanBp.Body, 7, 'an adjustment over 2 is clipped to 2');
  assert.equal(st.beanBp.Fruitiness, 9.5, 'the state itself is not changed');
  assert.equal(sug.mergeSuggestion(st, { ...answer, archetype: 'Rocket Shot', ratio: 9 }, E).arch, 'Nordic Clarity', 'unknown archetype: kept');
  assert.equal(sug.mergeSuggestion(st, { ...answer, ratio: 9 }, E).ratioTarget, 2.3, 'out of range: kept');

  // the adjustment is against the bean flavour it was asked with: applying twice does not stack
  const asked = { ...st.beanBp };
  const once = sug.mergeSuggestion(st, answer, E, asked);
  const twice = sug.mergeSuggestion({ ...st, ...once }, answer, E, asked);
  assert.deepEqual(twice, once, 'Apply is idempotent');
  assert.deepEqual(sug.changeRows({ ...st, ...once }, twice, E), [], 'after Apply: nothing left to change');
  const changes = sug.changeRows(st, next, E);
  assert.deepEqual(changes.map(c => c.label), ['Archetype', 'Ratio', 'Cup · Acidity', 'Cup · Floral', 'Bean · Body', 'Bean · Fruitiness', 'Bean · Floral']);
  assert.deepEqual(changes[1], { label: 'Ratio', from: '1:2.30', to: '1:2.10' });
  assert.deepEqual(sug.changeRows(st, sug.mergeSuggestion(st, { archetype: 'Nordic Clarity' }, E), E), [], 'nothing changes: no rows');

  const undo = sug.snapshot(st), applied = sug.snapshot({ ...st, ...next });
  const now = { ...st, ...next };
  assert.ok(sug.sameSettings(applied, now));
  assert.ok(sug.undoValid(undo, applied, now), 'right after Apply');
  assert.ok(!sug.undoValid(undo, applied, { ...now, dose: 18.5 }), 'a manual change: no Undo');
  assert.ok(!sug.undoValid(null, applied, now));
  assert.deepEqual({ ...st, ...undo }, st, 'Undo restores exactly');

  assert.match(sug.sentLine(p, bean, 1), /3 shots of the bag roasted 2 October 2026.*1 profile.*No address, no raw samples/);
  assert.match(sug.sentLine(sug.pickForSuggestion([], bean, [bean]), bean, 0), /^The coffee .*generator's settings.*No shots of this coffee yet/);
}

// --- Beans -> Import -> Read with Gemini: the two drafts field by field (bean-merge.js) -------------------------
{
  const bm = globalThis.GaggiMateBeanMerge;
  const page = { name: 'Kenya Kirinyaga PB', roaster: 'Example Roasters', origins: [{ country: 'Kenya', percent: null }], species: 'Arabica',
    process: 'Mosott', base_process: 'Washed', fermentation: 'None', roast: '', roast_level: null, roast_profile: '',
    tasting_notes: ['fekete ribizli', 'grapefruit'], pack_weight_g: 250, price: 6900, currency: 'HUF',
    brew: { dose_g: null, yield_g: null, ratio: null, temperature_c: null, time_s: null, note: '' }, sources: { name: 'title' }, url: 'https://r.example/k' };
  const ai = { name: 'Kenya  kirinyaga pb', roaster: '', origins: [{ country: 'Kenya', percent: null }], species: '',
    process: 'Washed', base_process: 'Washed', fermentation: null, roast: 'Light', roast_level: 1, roast_profile: 'espresso',
    tasting_notes: ['Blackcurrant', 'Grapefruit'], pack_weight_g: 250, price: 6900, currency: 'HUF', altitude: '1700-1900 m',
    brew: { dose_g: 18, yield_g: 40, ratio: 2.22, temperature_c: null, time_s: 28, note: '' } };
  const rows = bm.compare(page, ai);
  const state = Object.fromEntries(rows.map(r => [r.key, r.state]));
  assert.deepEqual(state, { name: 'same', roaster: 'page', origins: 'same', altitude: 'ai', process: 'differ', roast: 'ai',
    tasting_notes: 'differ', pack_weight_g: 'same', price: 'same', brew: 'ai' }, 'case and spaces do not make a difference; empty on both sides: no row');
  assert.equal(rows.find(r => r.key === 'roast').ai, 'Light · level: Light · for espresso', 'every key of the field is shown');
  assert.equal(rows.find(r => r.key === 'process').page, 'Mosott · base: Washed');
  assert.equal(rows.find(r => r.key === 'origins').ai, 'Kenya · Arabica', "Gemini left the species empty: the first side's shown and kept");
  assert.equal(rows.find(r => r.key === 'brew').ai, '18 g → 40 g · 1:2.22 · 28 s');

  // nothing chosen: where they differ the page reader's stays; what only Gemini found is taken, marked 'gemini'
  const m0 = bm.merge(page, ai, {});
  assert.equal(m0.process, 'Mosott');
  assert.deepEqual(m0.tasting_notes, ['fekete ribizli', 'grapefruit']);
  assert.equal(m0.roast_level, 1); assert.equal(m0.roast_profile, 'espresso'); assert.equal(m0.altitude, '1700-1900 m');
  assert.equal(m0.brew.dose_g, 18);
  assert.equal(m0.roaster, 'Example Roasters', 'found by the page only: kept');
  assert.deepEqual(m0.sources, { name: 'title', altitude: 'gemini', roast: 'gemini', brew: 'gemini' });
  assert.equal(page.roast_level, null, 'the inputs are not changed');

  // Gemini chosen: the field with its companions; a companion Gemini left empty keeps the page's
  const m1 = bm.merge(page, ai, { process: 'ai', tasting_notes: 'ai' });
  assert.equal(m1.process, 'Washed'); assert.equal(m1.base_process, 'Washed'); assert.equal(m1.fermentation, 'None');
  assert.deepEqual(m1.tasting_notes, ['Blackcurrant', 'Grapefruit']);
  assert.equal(m1.sources.process, 'gemini');
  assert.equal(bm.merge(page, { ...ai, origins: [{ country: 'Colombia', percent: null }] }, { origins: 'ai' }).species, 'Arabica');
  assert.equal(bm.pick({ key: 'x', state: 'differ' }, { x: 'ai' }), 'ai');
  assert.equal(bm.pick({ key: 'x', state: 'differ' }, {}), 'page');
  // where only Gemini found a field the user may leave it empty
  assert.equal(bm.pick({ key: 'x', state: 'ai' }, {}), 'ai');
  assert.equal(bm.pick({ key: 'x', state: 'ai' }, { x: 'page' }), 'page');
  const m2 = bm.merge(page, ai, { roast: 'page', altitude: 'page' });
  assert.equal(m2.roast, ''); assert.equal(m2.roast_level, null); assert.equal(m2.altitude, undefined);
  assert.equal(m2.sources.roast, undefined); assert.equal(m2.brew.dose_g, 18, 'the others still taken');

  // Re-read a saved coffee: where they differ Gemini's (the English) is taken until the user keeps the saved one;
  // what only the saved coffee has stays; the description and the brew note are compared too
  const saved = { ...page, id: 'kenya-abc123', notes: 'mine', description: 'Lédús kenyai.', bags: [{ id: 'b1', usage: [{ g: 18 }] }] };
  const en = { ...ai, roaster: '', description: 'A juicy Kenyan.', brew: { ...ai.brew, note: 'Grind finer.' } };
  const r1 = bm.merge(saved, en, {}, 'ai');
  assert.equal(r1.process, 'Washed'); assert.deepEqual(r1.tasting_notes, ['Blackcurrant', 'Grapefruit']);
  assert.equal(r1.description, 'A juicy Kenyan.'); assert.equal(r1.brew.note, 'Grind finer.');
  assert.equal(r1.roaster, 'Example Roasters'); assert.equal(r1.notes, 'mine'); assert.equal(r1.id, 'kenya-abc123');
  assert.deepEqual(r1.bags, saved.bags, 'stock untouched');
  assert.equal(bm.merge(saved, en, { process: 'page' }, 'ai').process, 'Mosott', 'kept where the user chose Saved');
  assert.match(bm.compare(saved, en).find(r => r.key === 'brew').ai, /Grind finer\.$/);

  // found by Gemini's web search ('gemini-search'): the row says so, and the merged bean keeps the mark
  const webAi = { ...ai, farm: 'Kiamugumo', importer: 'Example Imports', sources: { altitude: 'gemini', farm: 'gemini-search', importer: 'gemini-search' } };
  const webRows = bm.compare(page, webAi);
  assert.deepEqual(webRows.filter(r => r.web).map(r => [r.key, r.state]), [['farm', 'ai'], ['importer', 'ai']]);
  assert.equal(webRows.find(r => r.key === 'altitude').web, false);
  const mw = bm.merge(page, webAi, {});
  assert.equal(mw.importer, 'Example Imports'); assert.equal(mw.sources.farm, 'gemini-search'); assert.equal(mw.sources.altitude, 'gemini');
  assert.equal(bm.merge(page, webAi, { importer: 'page' }).importer, undefined, 'a web find can be left out');
  assert.equal(bm.compare({ name: 'A', importer: 'X' }, { name: 'A', sources: { importer: 'gemini-search' } }).find(r => r.key === 'importer').web, false,
    'Gemini found nothing: no web mark');

  // a difference only in a companion (the roast level) is a difference, with a choice
  const lvl = bm.compare({ name: 'A', roast: 'Light', roast_level: null }, { name: 'A', roast: 'Light', roast_level: 1 });
  assert.equal(lvl.find(r => r.key === 'roast').state, 'differ');
  const lvl2 = bm.compare({ name: 'A', roast: 'Light', roast_level: 2 }, { name: 'A', roast: 'Light', roast_level: 1 });
  assert.equal(lvl2.find(r => r.key === 'roast').state, 'differ');
  assert.equal(bm.merge({ name: 'A', roast: 'Light', roast_level: 2 }, { name: 'A', roast: 'Light', roast_level: 1 }, {}, 'ai').roast_level, 1);
  // Gemini found nothing for a saved field: shown with a choice, kept unless the user empties it
  const gone = bm.compare(saved, { ...en, roaster: '' }).find(r => r.key === 'roaster');
  assert.deepEqual([gone.state, gone.page, gone.ai], ['page', 'Example Roasters', '']);
  assert.equal(bm.merge(saved, en, {}, 'ai').roaster, 'Example Roasters');
  assert.equal(bm.merge(saved, en, { roaster: 'ai' }, 'ai').roaster, '');
  const noBrew = bm.merge(saved, { ...en, brew: {} }, { brew: 'ai' }, 'ai').brew;
  assert.ok(Object.values(noBrew).every(v => v == null || v === ''), 'emptied recipe');
  // the same in both: one value, no choice
  assert.equal(bm.compare(saved, saved).every(r => r.state === 'same'), true);
}

{
  const { shotFromSearch } = globalThis.GaggiMateUrlShot;
  // the Viewer opens ?shot=<id> (links in the Telegram bot's messages)
  assert.equal(shotFromSearch('?shot=262'), 262);
  assert.equal(shotFromSearch('?x=1&shot=7'), 7);
  assert.equal(shotFromSearch(''), null);
  assert.equal(shotFromSearch('?shot=abc'), null);
  assert.equal(shotFromSearch('?shot=-3'), null);
}

// --- Execution score (execution-score.js) -----------------------------------
{
  assert.equal(ramp(0.5, 0, 1), 0.5); assert.equal(ramp(-1, 0, 1), 0); assert.equal(ramp(9, 0, 1), 1);
  assert.ok(Math.abs(ramp(0.94, 0.98, 0.90) - 0.5) < 1e-9, 'reversed range'); assert.equal(ramp(NaN, 0, 1), 0);
  assert.ok(Object.isFrozen(EXECUTION_CALIBRATION) && Object.isFrozen(EXECUTION_CALIBRATION.g1), 'frozen, deeply');
  assert.ok(isUtilityProfile('[Utility] Backflush') && isUtilityProfile('  [calibration] Pump flow') && !isUtilityProfile('9 Bar Espresso') && !isUtilityProfile(null));

  const ctx = (over = {}) => ({ requiresVolumetric: true, shotStartedVolumetric: true, connectedFraction: 1, noScale: false, finalTarget: 40, finalWeight: 40, ...over });
  const byId = (r, id) => r.components.find(c => c.id === id);
  const shot = makeShot(true);

  // G3 final weight: 0 up to 0.5 g, the full 15 from 3 g, linear between
  assert.equal(byId(scoreExecution(shot, null, ctx()), 'G3').deducted, 0);
  assert.equal(byId(scoreExecution(shot, null, ctx({ finalWeight: 40.5 })), 'G3').deducted, 0);
  assert.equal(byId(scoreExecution(shot, null, ctx({ finalWeight: 43 })), 'G3').deducted, 15);
  assert.equal(byId(scoreExecution(shot, null, ctx({ finalWeight: 36 })), 'G3').deducted, 15, 'under the target counts the same');
  assert.ok(Math.abs(byId(scoreExecution(shot, null, ctx({ finalWeight: 41.75 })), 'G3').deducted - 7.5) < 1e-9, 'halfway');
  const noTarget = byId(scoreExecution(shot, null, ctx({ finalTarget: null })), 'G3');
  assert.deepEqual([noTarget.deducted, noTarget.evaluable], [0, false]); assert.match(noTarget.reason, /target/);
  assert.equal(byId(scoreExecution(shot, null, ctx({ finalWeight: NaN })), 'G3').evaluable, false);

  // G4 scale: volumetric needed but not started is the full 10; else the connected share, 98 % -> 0, 90 % -> 10
  assert.equal(byId(scoreExecution(shot, null, ctx({ shotStartedVolumetric: false })), 'G4').deducted, 10);
  assert.equal(byId(scoreExecution(shot, null, ctx({ connectedFraction: 0.98 })), 'G4').deducted, 0);
  assert.ok(Math.abs(byId(scoreExecution(shot, null, ctx({ connectedFraction: 0.94 })), 'G4').deducted - 5) < 1e-9);
  assert.equal(byId(scoreExecution(shot, null, ctx({ connectedFraction: 0.5 })), 'G4').deducted, 10);
  const ns = byId(scoreExecution(shot, null, ctx({ noScale: true, requiresVolumetric: false, shotStartedVolumetric: false, connectedFraction: 0, finalTarget: null })), 'G4');
  assert.deepEqual([ns.deducted, ns.evaluable], [0, false]);

  // G2 temperature stability (14) and G5 offset (6): the share of brew samples (after the first 2 s) more than 1 °C from the shot's own median level; the median's distance from the target
  const mk = (n, over) => normalizeShot({ shot: { id: 5, profile_name: 'T', duration_s: n * 0.25, final_weight_g: 40 }, notes: {}, phase_transitions: [],
    samples: Array.from({ length: n }, (_, i) => ({ sample_index: i, time_s: i * 0.25, target_temperature_c: 93, temperature_c: 93, target_pressure_bar: 6, pressure_bar: 6,
      pump_flow_ml_s: 2, target_flow_ml_s: 2, puck_flow_ml_s: 2, scale_flow_ml_s: 2, scale_weight_g: i * 0.5, puck_resistance: 1, phase_name: 'Extraction',
      system_info: { shot_started_volumetric: true, currently_volumetric: true, bluetooth_scale_connected: true }, ...(over ? over(i) : {}) })) });
  {
    const steady = scoreExecution(mk(80), null, ctx());
    assert.deepEqual([byId(steady, 'G2').deducted, byId(steady, 'G5').deducted], [0, 0], 'on target all along');
    // 2 s skipped = 8 samples; of the other 72 one in four is 3 °C off: 18 of 72 = 25 % out; the median is on target
    const wobblyRes = scoreExecution(mk(80, i => (i >= 8 && i % 4 === 0 ? { temperature_c: 96 } : {})), null, ctx());
    const wobbly = byId(wobblyRes, 'G2');
    assert.ok(Math.abs(wobbly.deducted - 14 * ((18 / 72 - 0.05) / 0.45)) < 1e-9, `wobbly ${wobbly.deducted}`);
    assert.equal(byId(wobblyRes, 'G5').deducted, 0, 'the median is on target: no offset');
    // the first 2 s are not judged (a cold start is not a fault)
    assert.equal(byId(scoreExecution(mk(80, i => (i < 8 ? { temperature_c: 80 } : {})), null, ctx()), 'G2').deducted, 0);
    // a STEADY offset is not instability: 1.5 °C under all along is G2 0, and G5 takes 6 × (1.5 − 1) / 2 = 1.5
    const steadyUnder = scoreExecution(mk(80, () => ({ temperature_c: 91.5 })), null, ctx());
    assert.equal(byId(steadyUnder, 'G2').deducted, 0, 'steady offset: stable');
    assert.ok(Math.abs(byId(steadyUnder, 'G5').deducted - 1.5) < 1e-9, `offset ${byId(steadyUnder, 'G5').deducted}`);
    // 1.0 °C or less costs nothing, 3 °C or more the full 6
    assert.equal(byId(scoreExecution(mk(80, () => ({ temperature_c: 92 })), null, ctx()), 'G5').deducted, 0, '1 °C is free');
    assert.equal(byId(scoreExecution(mk(80, () => ({ temperature_c: 96 })), null, ctx()), 'G5').deducted, 6, '3 °C over is the full 6');
    assert.equal(byId(scoreExecution(mk(80, () => ({ temperature_c: 96 })), null, ctx()), 'G2').deducted, 0, '... and still stable');
    // NaN readings and no target: not evaluable, never NaN
    const nan = byId(scoreExecution(mk(80, () => ({ temperature_c: NaN })), null, ctx()), 'G2');
    assert.deepEqual([nan.deducted, nan.evaluable], [0, false]);
    assert.equal(byId(scoreExecution(mk(80, () => ({ temperature_c: NaN })), null, ctx()), 'G5').evaluable, false);
    const noTarget = byId(scoreExecution(mk(80, () => ({ target_temperature_c: 0 })), null, ctx()), 'G2');
    assert.equal(noTarget.evaluable, false);
    assert.ok(Number.isInteger(scoreExecution(mk(80, () => ({ temperature_c: NaN })), null, ctx()).total));
  }

  // G1 tracking: a sample is out of band when no pump target is reached (pressure within 1.0 bar below it, or flow within 0.3 ml/s) or one is exceeded; since 1.5.34 an
  // out-of-band sample counts by how far it is out: its miss beyond the tolerance as a share of the target, 0.2 (20 %) or more counts fully
  {
    const g1 = shot => byId(scoreExecution(shot, null, ctx()), 'G1');
    assert.equal(g1(mk(80)).deducted, 0, 'pressure and flow both on target');
    // a flow ceiling holds (flow at its target) while the pressure stays well under its target: that is correct
    assert.equal(g1(mk(80, () => ({ target_pressure_bar: 9, pressure_bar: 3 }))).deducted, 0, 'flow ceiling active');
    // the pressure tolerance is 1.0 bar (calibrated): 5.2 bar against a 6 bar target counts as reached, 4.8 does not
    assert.equal(g1(mk(80, () => ({ pressure_bar: 5.2, pump_flow_ml_s: 0.5 }))).deducted, 0, '0.8 bar under the target is reached');
    // 1.2 bar under (0.2 beyond the tolerance, 3.3 % of the 6 bar target) is only a small miss: it weighs 0.0333 / 0.2 = 1/6, the share of the shot is 1/6
    assert.ok(Math.abs(g1(mk(80, () => ({ pressure_bar: 4.8, pump_flow_ml_s: 0.5 }))).deducted - 25 * ((1 / 6 - 0.02) / 0.28)) < 1e-9, 'a near miss counts partly');
    // a pressure target met with the flow under its limit is also fine
    assert.equal(g1(mk(80, () => ({ target_flow_ml_s: 4, pump_flow_ml_s: 2 }))).deducted, 0, 'pressure binding');
    // neither reached: out of band for the whole shot after the first 1.5 s -> the full 25
    assert.equal(g1(mk(80, () => ({ pressure_bar: 2, pump_flow_ml_s: 0.5 }))).deducted, 25);
    // exceeded beyond the tolerance counts as out
    assert.equal(g1(mk(80, () => ({ pressure_bar: 8, pump_flow_ml_s: 3 }))).deducted, 25, 'both exceeded');
    // the first 1.5 s (6 samples at 4 Hz) after the start are not judged: bad samples there cost nothing
    assert.equal(g1(mk(80, i => (i < 6 ? { pressure_bar: 0, pump_flow_ml_s: 0 } : {}))).deducted, 0);
    // a target step is followed by 1.5 s of grace: the step at i = 70 (pressure 6 -> 9, flow 2 -> 6) is not answered, the
    // 6 samples 70..75 are not judged, the 4 after them (76..79) are out: 4 of 68 judged samples
    const grace = g1(mk(80, i => (i >= 70 ? { target_pressure_bar: 9, target_flow_ml_s: 6 } : {})));
    assert.ok(Math.abs(grace.deducted - 25 * ((4 / 68 - 0.02) / 0.28)) < 1e-9, `grace ${grace.deducted}`);
    // a phase with no pump target at all (bloom) is not judged; a shot with none is not evaluable
    const none = g1(mk(80, () => ({ target_pressure_bar: 0, target_flow_ml_s: 0 })));
    assert.deepEqual([none.deducted, none.evaluable], [0, false]); assert.match(none.reason, /pump target/);
    // NaN pressure and flow: skipped, never NaN
    const nan = g1(mk(80, () => ({ pressure_bar: NaN, pump_flow_ml_s: NaN })));
    assert.deepEqual([nan.deducted, nan.evaluable], [0, false]);
    // a missing reading is not a tracking failure: a pressure-only target with the pressure missing (flow present) and a
    // flow-only target with the flow missing are skipped, not counted out
    const noP = g1(mk(80, () => ({ target_flow_ml_s: 0, pressure_bar: NaN })));
    assert.deepEqual([noP.deducted, noP.evaluable], [0, false], 'pressure target, no pressure reading');
    const noF = g1(mk(80, () => ({ target_pressure_bar: 0, pump_flow_ml_s: NaN })));
    assert.deepEqual([noF.deducted, noF.evaluable], [0, false], 'flow target, no flow reading');
    assert.equal(g1(mk(80, () => ({ pressure_bar: NaN }))).deducted, 0, 'both targets, pressure missing, flow on target: in band');
    // a middle share: samples 8..19 (12 of the 74 judged) far out -> 25 × ((12/74 − 0.02) / 0.28)
    const part = g1(mk(80, i => (i >= 8 && i < 20 ? { pressure_bar: 2, pump_flow_ml_s: 0.5 } : {})));
    assert.ok(Math.abs(part.deducted - 25 * ((12 / 74 - 0.02) / 0.28)) < 1e-9, `part ${part.deducted}`);
    // the same samples out, but only just: they count by size, so a small miss costs less than a large one
    const near = g1(mk(80, i => (i >= 8 && i < 20 ? { pressure_bar: 4.8, pump_flow_ml_s: 0.5 } : {})));
    assert.ok(near.deducted > 0 && near.deducted < part.deducted / 10, `near ${near.deducted} against ${part.deducted}`);
    assert.ok(Math.abs(near.deducted - 25 * ((12 / 74 / 6 - 0.02) / 0.28)) < 1e-9, `near formula ${near.deducted}`);
    // an overshoot counts by size too: 0.5 bar over the tolerance of a 6 bar target (8.3 %) weighs 0.416, 3 bar over weighs fully
    const over = g1(mk(80, i => (i >= 8 && i < 20 ? { pressure_bar: 7.5, pump_flow_ml_s: 2 } : {})));
    assert.ok(Math.abs(over.deducted - 25 * ((12 / 74 * ((0.5 / 6) / 0.2) - 0.02) / 0.28)) < 1e-9, `over ${over.deducted}`);
  }

  // P1 channeling: late/early scale flow (1.10 -> 1.50) and late/early resistance (0.90 -> 0.60), averaged, × 18
  {
    const p1 = shot => byId(scoreExecution(shot, null, ctx()), 'P1');
    // 80 samples, early third = i 0..25, late third = i 54..79
    const flowRamp = k => i => ({ scale_flow_ml_s: i < 27 ? 2 : i >= 54 ? 2 * k : 2, puck_resistance: 1, target_flow_ml_s: 0 });   // no flow target: a pressure profile
    assert.equal(p1(mk(80, flowRamp(1))).deducted, 0, 'flat flow, flat resistance');
    const halfFlow = p1(mk(80, flowRamp(1.3)));   // sJ = 0.5, sR = 0: 18 × 0.25
    assert.ok(Math.abs(halfFlow.deducted - 4.5) < 1e-9, `one signal at half: ${halfFlow.deducted}`);
    const both = p1(mk(80, i => ({ scale_flow_ml_s: i >= 54 ? 3 : 2, puck_resistance: i >= 54 ? 0.5 : 1 })));
    assert.equal(both.deducted, 18, 'both signals full: the whole 18');
    const oneFull = p1(mk(80, i => ({ scale_flow_ml_s: i >= 54 ? 3 : 2, puck_resistance: 1, target_flow_ml_s: 0 })));
    assert.equal(oneFull.deducted, 9, 'one signal alone: at most half');
    // an early resistance near zero makes a huge ratio: bounded, finite, and no deduction from a rising resistance
    const huge = p1(mk(80, i => ({ puck_resistance: i < 27 ? 0.001 : 1 })));
    assert.ok(Number.isFinite(huge.deducted) && huge.deducted >= 0 && huge.deducted <= 18);
    // too few samples, no flow, no resistance: not evaluable
    assert.equal(p1(mk(6)).evaluable, false);
    const noFlow = p1(mk(80, () => ({ scale_flow_ml_s: 0 })));
    assert.deepEqual([noFlow.deducted, noFlow.evaluable], [0, false]);
    const nanR = p1(mk(80, () => ({ puck_resistance: NaN })));
    assert.deepEqual([nanR.deducted, nanR.evaluable], [0, false]);
    // the first drips climbing to an even flow are no channeling (the owner's shot #470, an even stream, lost 2.6 for them), for the score or the diagnosis
    const drips = (k, r = () => 1) => mk(80, i => ({ scale_flow_ml_s: k(i) * Math.min(1, 0.13 + i * 0.07), puck_resistance: r(i) }));
    assert.equal(p1(drips(() => 2)).deducted, 0, 'the climb of the first drips is not a rising flow');
    // a real jump is still seen after them, also in the first half of the extraction (the start is measured on its first third, not on the whole)
    for (const at of [30, 40, 60]) {
      const jump = drips(i => (i < at ? 1.3 : 2.4), i => (i < at ? 1 : 0.55));
      assert.equal(p1(jump).deducted, 18, `a jump at sample ${at}`);
      assert.equal(diagnoseShot(jump, null).channelingRisk.high, true, `the diagnosis names a jump at sample ${at}`);
    }
    // while the pump holds its flow target a cup flow that rises alone is the puck filling with water (the owner's even Costa Rica
    // shots, #309 to #334): it counts only as far as the resistance falls too
    const held = (r, over = {}) => p1(mk(80, i => ({ scale_flow_ml_s: 1.4 + i * 0.006, pump_flow_ml_s: 2.08, target_flow_ml_s: 2.08, puck_resistance: i < 40 ? 1 : r, ...over }))).deducted;
    assert.equal(held(1.03), 0, 'the pump holds its flow, the resistance does not fall');
    assert.ok(held(1.03, { target_flow_ml_s: 0 }) > 1, 'the same rise at a held pressure is a sign');
    assert.ok(held(1.03, { target_flow_ml_s: 3 }) > 1, 'and where the pump does not reach its flow target');
    assert.ok(held(0.5) > 9, 'with a falling resistance both count');
    // the drip after the pump stop does not hide one (shots #454, #455)
    const hidden = mk(80, i => ({ scale_flow_ml_s: i < 30 ? 1.6 : i < 62 ? 2.6 : 0.3, puck_resistance: i < 30 ? 1 : i < 62 ? 0.55 : 1.6, scale_weight_g: Math.min(40, i * 0.62),
      system_info: { shot_started_volumetric: true, currently_volumetric: i < 62, bluetooth_scale_connected: true } }));
    assert.equal(p1(hidden).deducted, 18, 'judged up to the pump stop');
    assert.equal(diagnoseShot(hidden, null).channelingRisk.high, true);
  }

  // P2 evenness: RMS of each sample's relative deviation from the ~2 s rolling median; 0.04 -> 0, 0.12 -> 12
  {
    const p2 = shot => byId(scoreExecution(shot, null, ctx()), 'P2');
    assert.equal(p2(mk(80, () => ({ scale_flow_ml_s: 2 }))).deducted, 0, 'perfectly even');
    // a slow, intended rise is not jitter: flow climbing 1.5 -> 2.5 steadily deducts nothing
    assert.equal(p2(mk(80, i => ({ scale_flow_ml_s: 1.5 + i * 0.0127 }))).deducted, 0, 'a smooth ramp is not jitter');
    // a repeatable noise pattern without alternation (a rolling median follows a strict high-low alternation, so that is not
    // used here); amplitude a gives a relative RMS of about 0.7 × a, measured: a = 0.05 -> 0.035, 0.10 -> 0.070, 0.30 -> 0.21
    const noise = i => ((i * 37) % 11 - 5) / 5;
    const shake = a => p2(mk(80, i => ({ scale_flow_ml_s: 2 * (1 + a * noise(i)) })));
    assert.equal(shake(0.05).deducted, 0, 'under 0.04 RMS: nothing');
    const mid = shake(0.1).deducted;   // RMS 0.0698 -> 12 × (0.0698 − 0.04) / 0.08 = 4.47
    assert.ok(mid > 4 && mid < 5, `mid ${mid}`);
    assert.equal(shake(0.3).deducted, 12, 'RMS 0.21: the full 12');
    // the flow that falls after the pump has stopped (the scale's tail, 1.5.99) is not jitter: 20 samples drop to 1.0 after the stop
    // (currently_volumetric true -> false at i = 60) and the shot is still even before it; with no stop in the log the same drop counts
    const sys = (i, stopped) => ({ shot_started_volumetric: true, currently_volumetric: !stopped || i < 60, bluetooth_scale_connected: true });
    const tail = stopped => p2(mk(80, i => ({ scale_flow_ml_s: i < 60 ? 2 : 1 - (i % 2) * 0.4, system_info: sys(i, stopped) })));
    assert.equal(tail(true).deducted, 0, 'the fall after the pump stop is not judged');
    // a stop found early (a filter profile whose pump flag flips at 5 s, weight 1 g of 40) is not the end of the shot: P2 still judges all of it
    const early = p2(mk(80, i => ({ scale_flow_ml_s: 2 * (1 + 0.3 * ((i * 37) % 11 - 5) / 5), system_info: { shot_started_volumetric: true, currently_volumetric: i < 4 || i > 20, bluetooth_scale_connected: true } })));
    assert.deepEqual([early.evaluable, early.deducted], [true, 12], 'an early pump stop does not cut the judged samples away');
    assert.ok(tail(false).deducted > 4, `no pump stop found: the whole extraction is judged as before (${tail(false).deducted})`);
    // the first drips climbing to the usual flow are not jitter
    assert.equal(p2(mk(80, i => ({ scale_flow_ml_s: [0.2, 0.7, 1.3, 0.9, 1.4][i] ?? 2 }))).deducted, 0, 'the climb of the first drips is not judged');
    // a knock on the scale or the cup (the owner's shot #464: 19 g, 33 g, 21 g within 2 s at a steady pump) is not jitter: the weight falls, which coffee in the cup cannot do
    const knock = (back, over = {}) => mk(80, i => ({ scale_weight_g: i * 0.5 + ([, 8, 14, 11, 3][i - 39] || 0) * back, scale_flow_ml_s: [, 7.5, 20, 19.6, 0.5, -15.9, -7.3, 0.9, 4.8][i - 39] ?? 2, ...over }));
    assert.equal(p2(knock(1)).deducted, 0, 'a knock on the scale is left out');
    assert.equal(byId(scoreExecution(knock(1), null, ctx()), 'P1').deducted, 0, 'and is no channeling');
    assert.equal(p2(knock(0)).deducted, 12, 'the same flow with a weight that only rises is judged');
    // too few samples, or none with flow: not evaluable
    assert.equal(p2(mk(8)).evaluable, false);
    assert.equal(p2(mk(80, () => ({ scale_flow_ml_s: 0 }))).evaluable, false);
    // a long shot stays fast (not quadratic): 6000 samples in well under a second
    const long = mk(6000, i => ({ scale_flow_ml_s: 2 + (i % 2) * 0.01 }));
    const t0 = Date.now(); const lp = p2(long); assert.ok(Date.now() - t0 < 1500, 'a long shot is scored quickly'); assert.ok(Number.isFinite(lp.deducted));
  }

  // diagnoseShot: the total is the score, the breakdown rides along, the sums agree
  {
    const dx = diagnoseShot(makeShot(true), profile);
    assert.ok(dx.scoreBreakdown && Array.isArray(dx.scoreBreakdown.components) && dx.scoreBreakdown.components.length === 7);
    assert.equal(dx.technicalScore, dx.scoreBreakdown.total);
    const lostTotal = dx.scoreBreakdown.components.reduce((a, c) => a + c.deducted, 0);
    const measuredMax = dx.scoreBreakdown.components.filter(c => c.evaluable).reduce((a, c) => a + c.max, 0);
    assert.equal(dx.technicalScore, Math.round(100 * (1 - lostTotal / measuredMax)), 'total = 100 × (1 − deducted / the maximum of what was measured)');
    assert.ok(Math.abs(dx.scoreBreakdown.machine + dx.scoreBreakdown.puck - (100 - lostTotal)) < 0.11, 'the two parts add up (in points of the full maxima)');
    const maxOf = g => dx.scoreBreakdown.components.filter(c => c.group === g).reduce((a, c) => a + c.max, 0);
    assert.deepEqual([maxOf('machine'), maxOf('puck')], [EXECUTION_CALIBRATION.machineMax, EXECUTION_CALIBRATION.puckMax], 'component maxima add up to 70 and 30');
    // confidence: high only with a profile and everything evaluable
    assert.equal(diagnoseShot(makeShot(true), null).confidence, 'medium', 'no profile');
    // a whole shot of NaN readings still gives an integer 0..100
    const broken = mk(60, () => ({ pressure_bar: NaN, pump_flow_ml_s: NaN, temperature_c: NaN, scale_flow_ml_s: NaN, puck_resistance: NaN }));
    const bd = diagnoseShot(broken, null);
    assert.ok(Number.isInteger(bd.technicalScore) && bd.technicalScore >= 0 && bd.technicalScore <= 100, `NaN shot: ${bd.technicalScore}`);
    assert.equal(bd.confidence, 'medium');
    // utility profiles are not scored; not an error, not too short
    const util = normalizeShot({ shot: { id: 9, profile_name: '[Utility] Backflush', duration_s: 40, final_weight_g: 0 }, notes: {}, phase_transitions: [], samples: makeShot(true).samples });
    const ud = diagnoseShot(util, null);
    assert.deepEqual([ud.technicalScore, ud.tooShort, ud.notScored], [null, false, 'utility profile']);
    assert.ok(ud.recommendation && Array.isArray(ud.findings) && ud.findings.some(f => /not scored/i.test(f.title)));
    const calShot = normalizeShot({ shot: { id: 10, profile_name: '[Calibration] Pump flow', duration_s: 40 }, notes: {}, phase_transitions: [], samples: makeShot(true).samples });
    assert.equal(diagnoseShot(calShot, null).notScored, 'utility profile');
    assert.equal(diagnoseShot(makeShot(true), { label: '[Utility] Descale', phases: [] }).notScored, 'utility profile', 'by the matched profile too');
    // the firmware marks its utility profiles with `utility: true` (and the built-in backflush has the id `flush`): no label prefix needed
    assert.equal(diagnoseShot(makeShot(true), { label: 'My cleaning cycle', utility: true, phases: [] }).notScored, 'utility profile', 'utility flag');
    assert.equal(diagnoseShot(makeShot(true), { id: 'flush', label: 'Flush', phases: [] }).notScored, 'utility profile', 'the flush id');
    assert.equal(diagnoseShot(makeShot(true), { label: '9 Bar', utility: false, phases: profile.phases }).notScored, null, 'an espresso profile is scored');
    // left out of repeatability and trends, like a too-short shot
    const rep = repeatabilityReport([makeShot(true), util]);
    assert.equal(rep.count, 1); assert.equal(rep.skipped, 1);
    assert.equal(buildTrendSeries([{ shot: makeShot(true) }, { shot: util }]).length, 1);
  }

  {
    const bd = scoreExecution(mk(80), null, ctx()), s = scoreSummary(bd);
    assert.match(s, /^Machine \d+(\.\d)?\/70 · Puck \d+(\.\d)?\/30$/); assert.equal(scoreSummary(null), '');
    const rows = breakdownRows(bd);
    assert.equal(rows.length, 7); assert.ok(rows.every(r => ['good', 'info', 'warning'].includes(r.level) && typeof r.text === 'string'));
    const bad = breakdownRows(scoreExecution(mk(80, () => ({ temperature_c: 99 })), null, ctx())).find(r => r.id === 'G5');
    assert.deepEqual([bad.lost, bad.max, bad.level], [6, 6, 'warning']);
    const skip = breakdownRows(scoreExecution(mk(80), null, ctx({ finalTarget: null }))).find(r => r.id === 'G3');
    assert.deepEqual([skip.evaluable, skip.level], [false, 'info']); assert.match(skip.text, /target/);
  }
}

// --- Explain this shot: a proposed profile (profile-proposal.js): numbers only, on a copy, with reasons for what does not apply
{
  const base = () => ({ id: 'abc', selected: true, favorite: true, label: 'Kirinyaga PB', temperature: 93, phases: [
    { name: 'Wetting', phase: 'preinfusion', duration: 6, temperature: 93, pump: { target: 'flow', pressure: 0, flow: 4 }, targets: [] },
    { name: 'Infusion', phase: 'preinfusion', duration: 20, temperature: 93, pump: { target: 'pressure', pressure: 6, flow: 0 }, targets: [{ type: 'volumetric', operator: 'gte', value: 36 }] },
    { name: 'Simple', phase: 'brew', duration: 10, temperature: 0, pump: 7, targets: [{ type: 'pumped', operator: 'gte', value: 50 }] },
  ] });
  const p = base();
  const r = applyProposal(p, [
    { phase: 2, field: 'pressure_bar', to: 7, why: 'More pressure.' },
    { phase: 1, field: 'flow_ml_s', to: 5, why: 'Faster wetting.' },
    { phase: 2, field: 'stop_weight_g', to: 38, why: 'A little more in the cup.' },
    { phase: 2, field: 'duration_s', to: 22, why: 'x' },
    { phase: 2, field: 'temperature_c', to: 94, why: 'x' },
    { phase: 3, field: 'stop_volume_ml', to: 55, why: 'x' },
  ]);
  assert.deepEqual(p, base(), 'the profile given is not touched');
  assert.equal(r.applied.length, 6); assert.equal(r.skipped.length, 0);
  assert.equal(r.profile.label, 'Kirinyaga PB (AI proposal)');
  for (const k of ['id', 'selected', 'favorite']) assert.ok(!(k in r.profile), `${k} removed from the copy`);
  assert.equal(r.profile.phases[1].pump.pressure, 7); assert.equal(r.profile.phases[0].pump.flow, 5);
  assert.equal(r.profile.phases[1].targets[0].value, 38); assert.equal(r.profile.phases[1].duration, 22);
  assert.equal(r.profile.phases[1].temperature, 94); assert.equal(r.profile.phases[2].targets[0].value, 55);
  assert.deepEqual(r.applied[0], { phase: 2, name: 'Infusion', field: 'pressure_bar', from: 6, to: 7, why: 'More pressure.' });
  assert.equal(describeChange(r.applied[0]), 'Phase 2 (Infusion) · pressure 6 → 7 bar');
  assert.equal(describeChange(r.applied[2]), 'Phase 2 (Infusion) · stop at weight 36 → 38 g');

  const s = applyProposal(base(), [
    { phase: 9, field: 'duration_s', to: 5, why: '' },                    // no such phase
    { phase: 0, field: 'duration_s', to: 5, why: '' },
    { phase: 3, field: 'pressure_bar', to: 8, why: '' },                  // a simple numeric pump has no pressure
    { phase: 1, field: 'pressure_bar', to: 8, why: '' },                  // a flow phase has no pressure target
    { phase: 2, field: 'flow_ml_s', to: 3, why: '' },                     // and a pressure phase no flow target
    { phase: 1, field: 'stop_weight_g', to: 30, why: '' },                // no weight stop in that phase: never created
    { phase: 3, field: 'temperature_c', to: 94, why: '' },                // the phase has no temperature of its own (0)
    { phase: 2, field: 'duration_s', to: 20, why: '' },                   // already 20: not a change
    { phase: 2, field: 'grind', to: 1, why: '' },                         // not an editable field
  ]);
  assert.equal(s.applied.length, 0); assert.equal(s.skipped.length, 9);
  assert.ok(s.skipped.every(k => typeof k.reason === 'string' && k.reason.length > 3 && k.change));
  assert.deepEqual(s.profile.phases, base().phases, 'nothing applied: the copy equals the original phases');
  assert.equal(applyProposal(base(), null).applied.length, 0); assert.equal(applyProposal({ label: 'x' }, [{ phase: 1, field: 'duration_s', to: 5 }]).skipped.length, 1);
  // an update of the profile itself (not a copy): it keeps its id and its name, selected / favorite are the machine's to say
  const u = applyProposal(base(), [{ phase: 2, field: 'pressure_bar', to: 7, why: 'More pressure.' }], { keepIdentity: true });
  assert.equal(u.profile.id, 'abc'); assert.equal(u.profile.label, 'Kirinyaga PB');
  for (const k of ['selected', 'favorite']) assert.ok(!(k in u.profile), `${k} removed from an update`);
  assert.equal(u.profile.phases[1].pump.pressure, 7); assert.equal(u.applied.length, 1);
  assert.equal(applyProposal(base(), [{ phase: 2, field: 'pressure_bar', to: 7 }], {}).profile.label, 'Kirinyaga PB (AI proposal)', 'no option: still a copy');
  // the picture of the difference: now (dashed) and proposed (solid), the touched phases marked, the figures that move
  const cv = (ps) => { let t = 0; const out = []; for (const ph of ps) { out.push({ t, p: ph.pump?.pressure || 0, fl: ph.pump?.flow || 0 }); t += ph.duration; out.push({ t, p: ph.pump?.pressure || 0, fl: ph.pump?.flow || 0 }); } return out; };
  const prop = applyProposal(base(), [{ phase: 2, field: 'pressure_bar', to: 9, why: 'x' }, { phase: 2, field: 'duration_s', to: 24, why: 'y' }]);
  const now = cv(base().phases), next = cv(prop.profile.phases);
  const svg = compareSvg({ before: now, after: next, phases: prop.profile.phases, applied: prop.applied });
  assert.ok(svg.startsWith('<svg') && svg.endsWith('</svg>') && svg.includes('role="img"'));
  assert.equal((svg.match(/class="dx-diff-now"/g) || []).length, 2, 'now: pressure and flow');
  assert.equal((svg.match(/class="dx-diff-new"/g) || []).length, 2, 'proposed: pressure and flow');
  assert.ok(svg.match(/class="dx-diff-now"[^>]*stroke-dasharray/g).length === 2 && !/class="dx-diff-new"[^>]*stroke-dasharray/.test(svg), 'now is dashed, proposed is solid');
  assert.deepEqual([...svg.matchAll(/class="dx-diff-band" data-phase="(\d+)"/g)].map(m => m[1]), ['2'], 'one band: the one phase the proposal touches (twice)');
  assert.ok(!svg.includes('NaN') && !svg.includes('undefined'));
  assert.equal(compareSvg({ before: [], after: next }), '', 'nothing to draw');
  assert.deepEqual(curveFacts(next), { total_s: 40, peak_pressure: 9, peak_flow: 4 });
  assert.deepEqual(diffFacts(now, next).map(f => [f.label, f.from, f.to, f.changed]), [['Total time', '36', '40', true], ['Peak pressure', '6', '9', true], ['Peak flow', '4', '4', false]]);
}

// --- a shot's profile_ref (profile_versions.py): the page uses it first, and says when it is not the current profile
{
  const shot = { shot: { profile_id: 'p1', profile_name: 'Burundi V4' } };
  assert.deepEqual(refRow({ file: 'versions/p1/abc123def456.json', current: false, deleted: false }, shot), { file: 'versions/p1/abc123def456.json', id: 'p1', label: 'Burundi V4' });
  assert.equal(refRow(null, shot), null); assert.equal(refRow(undefined, shot), null); assert.equal(refRow({ current: true }, shot), null, 'no file: no profile');
  assert.equal(refNote({ file: 'f', current: true, deleted: false }), '');
  assert.equal(refNote({ file: 'f', current: false, deleted: false }), 'an earlier version of this profile');
  assert.equal(refNote({ file: 'f', current: false, deleted: true }), 'deleted from GaggiMate');
  assert.equal(refNote({ file: 'f', current: true, deleted: true }), 'deleted from GaggiMate', 'deleted wins');
  assert.equal(refNote(null), ''); assert.equal(refNote({ file: 'f', version: null, current: true, deleted: false }), '', 'a profile not recorded yet: no note');
}

// --- "N profiles" of a set of shots: the profiles used, not the versions of them (profile_versions.py gives each version its own file)
{
  const rows = [
    { profile_id: 'p1', profile_file: 'versions/p1/aaaaaaaaaaaa.json' }, { profile_id: 'p1', profile_file: 'versions/p1/bbbbbbbbbbbb.json' },
    { profile_id: 'p2', profile_file: 'versions/p2/cccccccccccc.json' }, { profile_id: 'zzz', profile_file: null },   // not matched: not counted
    { profile_id: '', profile_file: 'machine-x.json' }, { profile_id: '', profile_file: 'machine-x.json' },          // no id: by its file
  ];
  assert.equal(coach.profileCount(rows), 3);
  assert.equal(coach.profileCount([]), 0); assert.equal(coach.profileCount(undefined), 0);
}

// --- coffee advice (Beans): the pure helpers of the panel; ratingsKey must equal what the server keeps (coffee_advice.py ratings_key)
{
  const b = (name, my_rating, my_aspects = {}, roaster = '') => ({ id: name, name, roaster, my_rating, my_aspects });
  const beans = [b('A', 9, { acidity: 7 }, 'Bagira'), b('B', 3, {}, 'Bagira'), b('C', null, {}, 'Tripple'), b('D', 8, {}, 'Tripple')];
  assert.equal(advice.ratedCount(beans), 3);
  assert.equal(advice.ratedCount([b('X', 0), b('Y', undefined)]), 0);
  const last = { ratings_key: advice.ratingsKey(beans) };
  assert.equal(advice.isOutdated(last, beans), false);
  assert.equal(advice.isOutdated(last, [b('A', 8, { acidity: 7 }), ...beans.slice(1)]), true, 'a changed rating');
  assert.equal(advice.isOutdated(last, [...beans, b('E', 6)]), true, 'a new rating');
  assert.equal(advice.isOutdated(null, beans), false);
  assert.deepEqual(advice.suggestedRoasters(beans, [{ name: 'Bagira', url: '' }]), [{ name: 'Tripple', url: '' }]);
  assert.match(advice.sendsLine([]), /properties of your coffees/);
  assert.match(advice.sendsLine([{ name: 'Bagira', url: '' }]), /Bagira/);
  assert.match(advice.sendsLine([]), /Not sent: price, pack size, bags, usage, shots/);
  // what to search for: labelled rows in a fixed order, only the filled ones; the avoid row is marked
  assert.deepEqual(advice.searchRows({ regions: ['Kirinyaga'], countries: ['Kenya', 'Ethiopia'], altitude: '1700-2000 m', avoid: ['Anaerobic'], processes: [] }), [
    { key: 'countries', label: 'Country', values: ['Kenya', 'Ethiopia'], avoid: false },
    { key: 'regions', label: 'Region', values: ['Kirinyaga'], avoid: false },
    { key: 'altitude', label: 'Altitude', values: ['1700-2000 m'], avoid: false },
    { key: 'avoid', label: 'Avoid', values: ['Anaerobic'], avoid: true }]);
  assert.deepEqual(advice.searchRows({}), []); assert.deepEqual(advice.searchRows(undefined), []);
  // why a list of products is missing
  assert.equal(advice.productsNote({ roasters_listed: true, searched: true, answer: { products: [] } }), '', 'searched and found none: the AI says so itself');
  assert.equal(advice.productsNote({ roasters_listed: true, searched: false, service: 'omniroute', answer: { products: [] } }), 'Products need Gemini with its web search; this answer came from OmniRoute.');
  assert.match(advice.productsNote({ roasters_listed: true, searched: false, service: 'groq', answer: {} }), /came from Groq/);
  assert.match(advice.productsNote({ roasters_listed: false, answer: { products: [] } }), /List a roaster/);
  assert.equal(advice.productsNote({ answer: { products: [] } }), '', 'an answer kept before the fields existed');
  assert.equal(advice.productsNote({ roasters_listed: true, searched: false, service: 'omniroute', answer: { products: [{ name: 'x' }] } }), '', 'with products there is nothing to explain');
  assert.equal(advice.siteNote({ site: 'ok' }), '');
  assert.equal(advice.siteNote({}), '', 'an answer kept before the check existed shows no mark');
  assert.match(advice.siteNote({ site: 'other' }), /not on the roaster's website/);
  assert.match(advice.siteNote({ site: 'unchecked' }), /not checked.*website/);
  assert.equal(advice.ratingsKey([{ id: 'A', my_rating: 9, my_aspects: { acidity: 7, body: null } }, { id: 'B', my_rating: 3 }, { id: 'C' }]),
    '[["A",9,{"acidity":7}],["B",3,{}]]', 'the same string the server keeps');
}

{ // the main extraction is the phase that ends by volume, not a Ramp with a pressure/pumped exit (it scored Puck 0/30)
  const { identifyMainExtractionSamples } = await import('../web/shot-parser.js');
  const names = ['Wetting', 'Ramp', 'Main', 'Decline'];
  const shot = { samples: names.flatMap((phase_name, i) => [0, 1].map(k => ({ phase_name, time_s: i * 2 + k }))) };
  const phase = (name, targets) => ({ name, phase: name === 'Wetting' ? 'preinfusion' : 'brew', targets });
  const profile = { phases: [phase('Wetting'), phase('Ramp', [{ type: 'pressure' }]), phase('Main', [{ type: 'volumetric' }]), phase('Decline', [{ type: 'volumetric' }])] };
  assert.deepEqual([...new Set(identifyMainExtractionSamples(shot, profile).map(s => s.phase_name))], ['Main']);
  profile.phases[2].targets = [{ type: 'pressure' }];
  profile.phases[3].targets = undefined;
  assert.deepEqual([...new Set(identifyMainExtractionSamples(shot, profile).map(s => s.phase_name))], ['Ramp'], 'no volumetric target: the first with targets, as before');
}

// standby: the machine keeps sending its last heater value, the Dashboard shows 0
assert.equal(lv.heaterDuty({ m: 0, hp: 37 }), 0);
assert.equal(lv.heaterDuty({ m: 1, hp: 37 }), 37);
assert.equal(lv.heaterDuty({ m: 1 }), null);
assert.equal(lv.heaterDuty({ hp: 12 }), 12, 'a status without a mode is shown as it comes');

// Profiles -> Your profiles (profile-library.js): the shots of each profile, the plan drawn and said
{
  await import('../web/profile-engine.js');
  await import('../web/profile-library.js');
  const L = globalThis.GaggiMateProfileLibrary;
  const plan = [{ name: 'Soak <i>', duration: 8, pump: { target: 'flow', flow: 4, pressure: 0 } }, { name: 'Hold', duration: 30, temperature: 90, pump: { target: 'pressure', pressure: 9, flow: 2.5 }, targets: [{ type: 'volumetric', operator: 'gte', value: 36 }, { type: 'flow', operator: 'lte', value: 1 }] }];
  const row = (id, profile_id, profile_name, more = {}) => ({ id, profile_id, profile_name, timestamp_iso_utc: `2026-10-${10 + id}T08:00:00Z`, duration_s: 25, final_weight_g: 36, rating: 0, tech_score: null, coffee: null, curve: { p: [0, 3, 6] }, ...more });
  const lib = { keys: { 'versions/x/a.json': 'K', 'versions/x/b.json': 'other' }, profiles: [
    { where: 'machine', id: 'm', label: 'On it', phases: plan }, { where: 'saved', id: 's.json', key: 'K', label: 'Same', phases: plan }, { where: 'saved', id: 't.json', key: 'K', label: 'Another name', phases: plan },
    { where: 'gone', id: 'x', label: 'Same', phases: plan, versions: 2 }, { where: 'gone', id: 'never', label: 'Never brewed', phases: plan }] };
  const all = L.matchShots(lib, [row(3, 'm', 'Renamed since'), row(1, 'x', 'Same', { profile_file: 'versions/x/a.json' }), row(2, 'x', 'Same', { profile_file: 'versions/x/b.json' }), row(4, 'x', 'Same', { deleted: true }),
    row(5, 'c', '[Calibration] PID'), row(6, null, 'Only a name'), row(7, null, null)]);
  assert.deepEqual(all.map(p => [p.uid, p.shots.map(r => r.id)]), [['machine:m', [3]], ['saved:s.json', [1]], ['saved:t.json', []], ['gone:x', [2]], ['gone:Only a name', [6]]]);
  assert.deepEqual([all[3].versions, all[3].phases.length, all[4].phases.length], [2, 2, 0]);
  assert.equal(L.yieldOf(plan), 36);
  assert.match(L.shotsSay(all[0]), /^1 shot, 13 Oct\. Usually done in 25 s, 13 s before the plan runs out.* The plan holds 9 bar, your shots usually peak at 6\.$/);
  assert.equal(L.pumpSay(plan[0]), 'Holds 4 ml/s');
  assert.equal(L.pumpSay(plan[1]), 'Holds 9 bar, up to 2.5 ml/s');
  assert.equal(L.pumpSay({ pump: 60 }), 'Pump at 60%');
  assert.equal(L.pumpSay({ pump: { target: 'pressure', pressure: 0, flow: 2 } }), 'Pump off');
  assert.equal(L.endsSay(plan[1]), 'Ends early at 36 g in the cup, or flow under 1 ml/s');
  const svg = L.planSvg(600, plan, [all[0].shots[0], { duration_s: 0, curve: { p: [1, 2] } }, { duration_s: 20, curve: null }]);
  assert.equal((svg.match(/class="pr-real/g) || []).length, 1, 'only a shot with a curve is drawn');
  assert.equal((svg.match(/pr-lim/g) || []).length, 1, 'a limit of 0 is no limit');
  assert.ok(!/NaN|<i>/.test(svg + L.stepsHtml(plan, 92)), 'no broken number, no markup from a name');
  assert.ok(!/NaN/.test(L.planSvg(0, [], [all[0].shots[0]]) + L.miniSvg([]) + L.miniSvg([{ name: 'a', pump: 100, duration: 5 }])), 'no phases, no width, only power');
}

console.log('All diagnostics tests passed.');

// a generated name uses only what the machine's display can draw
assert.equal(globalThis.GaggiMateProfileEngine.machineName('Kávé Főzde’s Chelchele · Modern – 1'), "Kave Fozde's Chelchele • Modern - 1");
