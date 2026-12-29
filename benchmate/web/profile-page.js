// @ts-check
// Profiles page logic: the new profile (settings, taste, result), the editor, and every write to the server or the machine. Your profiles is profile-view.js. Classic script, loaded after
// profile-engine.js and profile-library.js.
'use strict';
const {
  ROAST_LABELS, AGE_LABELS, BASE_PROCESSING, FERMENTATIONS,
  AXES, ARCHETYPE_TENDencies, ARCHETYPES,
  clamp, r1, r2, beanFlavourDefaults, recommendedRatio, ratioRecommendationReason,
  rankedArchetypes, recommendedArchetype, buildProfile, buildCurveFromJsonPhases,
  applyHolisticTransitions
} = globalThis.GaggiMateProfileEngine;
const lib = globalThis.GaggiMateProfileLibrary;   // profile-library.js: the curves, the phases in words, the figures

function applyBeanFlavourDefaults({ resetCup = false } = {}) {
  const previousBean = state.beanBp ?? neutral();
  const previousCup = state.cupBp ?? previousBean;
  const nextBean = beanFlavourDefaults(state.rl, state.ra, state.baseProcess, state.fermentation);
  const nextCup = {};
  AXES.forEach(axis => {
    const targetDelta = resetCup ? 0 : (previousCup[axis] ?? 5) - (previousBean[axis] ?? 5);
    nextCup[axis] = clamp(r1((nextBean[axis] ?? 5) + targetDelta), 0, 10);
  });
  state.beanBp = nextBean;
  state.cupBp = nextCup;
}
function applyRecommendedArchetype(showStatus = false) {
  const next = recommendedArchetype(state.rl, state.baseProcess, state.fermentation);
  state.arch = next;
  if (showStatus) setStatus(`Best shape for this coffee: ${next}`);
  return next;
}

const $ = id => document.getElementById(id);
const neutral = () => Object.fromEntries(AXES.map(k => [k,5]));
const state = {
  rl:2, ra:1, baseProcess:'Washed', fermentation:'None', ratioTarget:recommendedRatio(2,1,'Washed','None'), arch:'Nordic Clarity',
  dose:18.0, hasBluetoothScale:false,
  profileId:'standalone-' + Math.random().toString(36).slice(2,8), profileLabel:'', profileDescription:'', profileDescriptionAuto:true, suggestedBy:'', grinderAdvice:'',
  beanBp:neutral(), cupBp:neutral()
};
let currentProfile = null;
let drag = null;

function profilePayload(){
  const p = currentProfile;
  return {
    label:p.json.label,
    type:'pro',
    description:p.json.description ?? '',
    temperature:r1(p.baseTemp),
    dose:state.dose,
    utility:false,
    phases:p.json.phases
  };
}
function fmt(v,d=1){ return Number(v).toFixed(d).replace(/\.0$/,''); }
function compactNumber(v){ return Number(v).toFixed(1).replace(/\.0$/,''); }
function slugify(value){
  return String(value)
    .normalize('NFKD').replace(/[\u0300-\u036f]/g,'')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g,'-')
    .replace(/^-+|-+$/g,'')
    .replace(/-+/g,'-');
}
function generatedProfileIdentity(s){
  const roast = ROAST_LABELS[s.rl] ?? 'Unknown roast';
  const age = AGE_LABELS[s.ra] ?? 'Unknown age';
  const process = s.fermentation && s.fermentation !== 'None'
    ? `${s.baseProcess} + ${s.fermentation}`
    : s.baseProcess;
  const yieldG = s.dose * s.ratioTarget;
  const doseText = compactNumber(s.dose);
  const yieldText = compactNumber(yieldG);
  const ratioText = Number(s.ratioTarget).toFixed(2);
  // Keep the visible profile name short; Description is one compact line with only the values actually selected in the
  // controls (no recommendations or ranking commentary): the bean, process (and fermentation), roast, age, dose and ratio,
  // the archetype, and what is not the default: a Bluetooth scale, an AI suggestion.
  const label = globalThis.GaggiMateProfileEngine.machineName(s.bean ? `${s.bean.name} • ${s.arch}` : `${roast} • ${process} • ${s.arch}`);
  const descriptionParts = [
    ...(s.bean ? [`${s.bean.name}${s.bean.roaster ? ` (${s.bean.roaster})` : ''}`] : []),
    s.fermentation && s.fermentation !== 'None' ? `${s.baseProcess}, ${s.fermentation}` : s.baseProcess,
    roast,
    age,
    `${doseText} g, 1:${ratioText}`,
    s.arch,
    ...(s.grinderAdvice ? [s.grinderAdvice] : []),
    ...(s.hasBluetoothScale ? ['BT scale'] : []),
    ...(s.suggestedBy ? [s.suggestedBy] : [])
  ];
  const description = descriptionParts.join(' · ');

  const idParts = [roast, age, s.baseProcess];
  if (s.fermentation && s.fermentation !== 'None') idParts.push(s.fermentation);
  idParts.push(s.arch, `${doseText}g`, `${yieldText}g`);
  if (s.hasBluetoothScale) idParts.push('scale');
  const id = slugify(idParts.join('-'));
  return { id, label, description, filename: `${id}.json` };
}
// The ratio as the Beans page writes it (inventory.js parseRatio/fmtRatio): 1:2.30; kept within the generator's 1–5
const parseRatioText=v=>{const m=String(v??'').trim().replace(',','.').match(/^(?:1\s*[:/]\s*)?(\d+(?:\.\d+)?)$/);return m?Math.min(5,Math.max(1,+m[1])):null;};
const fmtRatioText=r=>Number.isFinite(+r)&&+r>0?`1:${(+r).toFixed(2)}`:'';
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function setStatus(msg){ $('status').textContent=msg; clearTimeout(setStatus.t); setStatus.t=setTimeout(()=>{ $('status').textContent=''; },Math.max(2200,String(msg).length*45)); }

function populateControls(){
  $('roast').innerHTML=ROAST_LABELS.map((x,i)=>`<option value="${i}">${x}</option>`).join('');
  $('age').innerHTML=AGE_LABELS.map((x,i)=>`<option value="${i}">${x}</option>`).join('');
  $('baseProcess').innerHTML=BASE_PROCESSING.map(x=>`<option value="${escapeHtml(x.id)}">${escapeHtml(x.id)}</option>`).join('');
  $('fermentation').innerHTML=FERMENTATIONS.map(x=>`<option value="${escapeHtml(x.id)}">${escapeHtml(x.label)}</option>`).join('');
  $('roast').value=state.rl; $('age').value=state.ra; $('dose').value=state.dose; $('ratio').value=fmtRatioText(state.ratioTarget); $('bluetoothScale').checked=!!state.hasBluetoothScale;
  $('profileDescription').value=state.profileDescription;
  $('baseProcess').value=state.baseProcess; $('fermentation').value=state.fermentation;
  $('genBean').value=state.bean?.id??'';
}
function pullControls(){
  state.rl=+$('roast').value; state.ra=+$('age').value; state.dose=Math.min(30,Math.max(5,+$('dose').value||18)); state.ratioTarget=parseRatioText($('ratio').value)??state.ratioTarget??2; state.hasBluetoothScale=$('bluetoothScale').checked;
  $('ratio').value=fmtRatioText(state.ratioTarget);
  state.profileDescription=$('profileDescription').value.trim();
  state.baseProcess=$('baseProcess').value; state.fermentation=$('fermentation').value;
  renderAll();
}

// The ID, the name and (while it is automatic) the description from the settings now.
function syncIdentity(){
  const identity=generatedProfileIdentity(state);
  state.profileId=identity.id;
  state.profileLabel=identity.label;
  if (state.profileDescriptionAuto !== false) state.profileDescription=identity.description;
  $('profileDescription').value=state.profileDescription;
}
function renderAll(){
  syncIdentity();
  currentProfile=buildProfile(state);
  renderAmounts(); renderShapes(); renderRadar(); renderFlavourRows(); renderResult();
  window.gmSuggestRender?.();
}
// what the dose and the ratio come to, and the ratio suggested for this coffee when it is another one
function renderAmounts(){
  const rec=recommendedRatio(state.rl,state.ra,state.baseProcess,state.fermentation);
  $('amounts').innerHTML=`${fmt(state.dose)} g in, ${fmt(state.dose*state.ratioTarget)} g in the cup.${Math.abs(state.ratioTarget-rec)>=.005?` For this coffee ${fmtRatioText(rec)} is suggested.`:''}`
    +(state.hasBluetoothScale?` The pump stops at ${fmt(currentProfile.scaleStopYield)} g and the rest drips.`:'');
  $('amounts').title=ratioRecommendationReason(state.rl,state.ra,state.baseProcess,state.fermentation);
}
// the shapes (archetypes): the three that fit the coffee best and the chosen one, or all of them; each with its own curve from the settings now
let allShapes=false;
const thumbCache=new Map();
function shapeCurve(id){
  const key=JSON.stringify([state,id]);
  if(!thumbCache.has(key)){
    if(thumbCache.size>200) thumbCache.clear();
    thumbCache.set(key,lib.miniSvg(buildProfile({...state,arch:id}).json.phases,200,72));
  }
  return thumbCache.get(key);
}
function renderShapes(){
  const ranked=rankedArchetypes(state.rl,state.baseProcess,state.fermentation);
  const show=ranked.filter((x,i)=>allShapes||i<3||x.id===state.arch);
  const focus=document.activeElement?.closest?.('.pr-shape')?.dataset.arch;
  $('shapes').innerHTML=show.map(x=>`<button type="button" class="pr-shape" data-arch="${escapeHtml(x.id)}" aria-pressed="${x.id===state.arch}">${shapeCurve(x.id)}<b>${escapeHtml(x.id)}</b>${x.id===ranked[0].id?'<small class="use">Fits this coffee best</small>':''}<small>${escapeHtml(x.tag.replaceAll(' · ',', '))}</small></button>`).join('');
  $('shapesAll').textContent=allShapes?'Show the best three':`Show all ${ranked.length}`;
  if(focus) $('shapes').querySelector(`[data-arch="${CSS.escape(focus)}"]`)?.focus({preventScroll:true});
}
$('shapes').addEventListener('click',e=>{ const b=e.target.closest('[data-arch]'); if(b){ state.arch=b.dataset.arch; renderAll(); } });
$('shapesAll').addEventListener('click',()=>{ allShapes=!allShapes; renderShapes(); });
function renderResult(){
  const p=currentProfile,phases=p.json.phases;
  $('genName').textContent=state.profileLabel;
  $('genFacts').innerHTML=lib.factsHtml([['Water',fmt(p.baseTemp),'°C'],['Longest',fmt(p.total,0),'s'],['Peak',fmt(p.peakP),'bar'],['Main flow',fmt(p.mainF),'ml/s'],['In the cup',fmt(p.yv),'g']]);
  if($('curve').clientWidth) $('curve').innerHTML=lib.planSvg($('curve').clientWidth,phases);
  $('curveKeys').innerHTML=lib.keysHtml(phases);
  $('genSteps').innerHTML=`<h3>${lib.count(phases.length,'phase')}</h3>${lib.stepsHtml(phases,p.baseTemp)}`;
}

// the taste: the bean as a filled shape, the cup you want as a line with points to drag, what the profile gives dashed
const RADAR_C=170,RADAR_R=112;
const axisAngle=i=>-Math.PI/2+i*Math.PI*2/AXES.length;
const polar=(i,val)=>[RADAR_C+Math.cos(axisAngle(i))*RADAR_R*val/10,RADAR_C+Math.sin(axisAngle(i))*RADAR_R*val/10];
const polygon=vals=>AXES.map((k,i)=>polar(i,clamp(vals[k]??5,0,10)).map(x=>x.toFixed(1)).join(',')).join(' ');
function renderRadar(){
  $('radar').innerHTML=[2.5,5,7.5,10].map(v=>`<polygon class="ring" points="${polygon(Object.fromEntries(AXES.map(a=>[a,v])))}"/>`).join('')
    +`<polygon class="bean" points="${polygon(state.beanBp)}"/><polygon class="pred" points="${polygon(currentProfile.predictedBp)}"/><polygon class="cup" points="${polygon(state.cupBp)}"/>`
    +AXES.map((axis,i)=>{
      const [x,y]=polar(i,12),[u,v]=polar(i,clamp(state.cupBp[axis]??5,0,10)),c=Math.cos(axisAngle(i));
      return `<text x="${x.toFixed(1)}" y="${(y+4).toFixed(1)}" text-anchor="${Math.abs(c)<.2?'middle':c>0?'start':'end'}">${axis}</text><circle class="pt" cx="${u.toFixed(1)}" cy="${v.toFixed(1)}" r="6"/><circle class="hit" data-index="${i}" cx="${u.toFixed(1)}" cy="${v.toFixed(1)}" r="20"/>`;
    }).join('');
}
// only the points take the finger; elsewhere a touch on the radar scrolls the page (iPad)
$('radar').addEventListener('pointerdown',e=>{ const i=e.target.dataset.index; if(i==null) return; drag=+i; $('radar').setPointerCapture(e.pointerId); e.preventDefault(); });
$('radar').addEventListener('touchstart',e=>{ if(e.target.dataset.index!=null) e.preventDefault(); },{passive:false});
$('radar').addEventListener('pointermove',e=>{
  if(drag==null) return;
  const rect=$('radar').getBoundingClientRect(),k=408/rect.width,a=axisAngle(drag);
  const x=(e.clientX-rect.left)*k-34-RADAR_C,y=(e.clientY-rect.top)*k-RADAR_C;
  state.cupBp[AXES[drag]]=r1(clamp((x*Math.cos(a)+y*Math.sin(a))/RADAR_R*10,0,10));
  renderAll();
});
['pointerup','pointercancel'].forEach(t=>$('radar').addEventListener(t,()=>{ drag=null; }));

function renderFlavourRows(){
  const host=$('flavourRows');
  if(!host.children.length) host.innerHTML=AXES.map(axis=>`<div class="pr-num"><b>${axis}</b>${[['cupBp','Cup'],['beanBp','Bean']].map(([kind,name])=>`<label>${name}<input class="flavourRange" data-kind="${kind}" data-axis="${axis}" type="range" min="0" max="10" step="0.1" aria-label="${axis}, ${name.toLowerCase()}"><output></output></label>`).join('')}<span class="pred"></span></div>`).join('');
  host.querySelectorAll('.flavourRange').forEach(el=>{ const v=state[el.dataset.kind][el.dataset.axis]; if(+el.value!==v) el.value=v; el.nextElementSibling.textContent=fmt(v); });
  host.querySelectorAll('.pr-num').forEach((row,i)=>{ row.querySelector('.pred').textContent=`gives ${fmt(currentProfile.predictedBp[AXES[i]]??0)}`; });
}
$('flavourRows').addEventListener('input',e=>{ const el=e.target; if(!el.dataset.kind) return; state[el.dataset.kind][el.dataset.axis]=+el.value; renderAll(); });
// Pressure/flow curve (from the engine's buildCurveFromJsonPhases). With `phases`, phase
// boundaries are marked and labelled — used by the saved-profile editor preview.
function drawCurveSvg(svg, pts, phases, ghost){
  if(!pts.length){ svg.innerHTML=''; return; }
  const css=getComputedStyle(document.documentElement);
  const border=css.getPropertyValue('--border').trim(), muted=css.getPropertyValue('--muted').trim(), pressure=css.getPropertyValue('--pressure').trim(), flow=css.getPropertyValue('--flow').trim();
  const W=760,H=250,L=42,R=20,T=phases?30:14,B=34, PW=W-L-R,PH=H-T-B, maxT=Math.max(...pts.concat(ghost||[]).map(p=>p.t),1); const X=t=>L+t/maxT*PW, YP=p=>T+(1-clamp(p,0,12)/12)*PH, YF=f=>T+(1-clamp(f,0,9)/9)*PH;
  let out=''; [0,3,6,9,12].forEach(v=>{const y=YP(v);out+=`<line x1="${L}" y1="${y}" x2="${W-R}" y2="${y}" stroke="${border}"/><text x="${L-8}" y="${y+4}" text-anchor="end" fill="${muted}" font-size="10">${v}</text>`;});
  [0,.25,.5,.75,1].forEach(f=>{const x=L+f*PW;out+=`<line x1="${x}" y1="${T}" x2="${x}" y2="${H-B}" stroke="${border}" stroke-dasharray="2 5"/><text x="${x}" y="${H-10}" text-anchor="middle" fill="${muted}" font-size="10">${Math.round(maxT*f)}s</text>`;});
  if(phases){
    let t=0;
    phases.forEach((ph,i)=>{
      const x=X(t), w=Math.max(0,X(t+Math.max(0,Number(ph.duration)||0))-x);
      if(i%2) out+=`<rect x="${x.toFixed(1)}" y="${T}" width="${w.toFixed(1)}" height="${PH}" fill="${muted}" opacity=".07"/>`;
      if(i) out+=`<line x1="${x.toFixed(1)}" y1="${T-4}" x2="${x.toFixed(1)}" y2="${H-B}" stroke="${muted}" stroke-opacity=".55"/>`;
      // label shortened to the phase width (~5.6 units per character); full name on hover
      const full=`${i+1}. ${ph.name||''}`, fit=Math.floor((w-6)/5.6);
      const label=fit>=full.length?full:fit>=4?full.slice(0,fit-1)+'…':fit>=1?String(i+1):'';
      if(label) out+=`<text x="${(x+4).toFixed(1)}" y="${T-10}" fill="${muted}" font-size="10" font-weight="600">${escapeHtml(label)}<title>${escapeHtml(full)}</title></text>`;
      t+=Math.max(0,Number(ph.duration)||0);
    });
  }
  const path=(fn)=>pts.map((p,i)=>`${i?'L':'M'}${X(p.t).toFixed(1)},${fn(p).toFixed(1)}`).join(' ');
  if(ghost&&ghost.length){
    const gpath=(fn)=>ghost.map((p,i)=>`${i?'L':'M'}${X(p.t).toFixed(1)},${fn(p).toFixed(1)}`).join(' ');
    out+=`<path d="${gpath(p=>YP(p.p))}" fill="none" stroke="${pressure}" stroke-width="2" stroke-opacity=".3" stroke-dasharray="4 4"/><path d="${gpath(p=>YF(p.fl))}" fill="none" stroke="${flow}" stroke-width="2" stroke-opacity=".3" stroke-dasharray="4 4"/>`;
  }
  out+=`<path d="${path(p=>YP(p.p))}" fill="none" stroke="${pressure}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><path d="${path(p=>YF(p.fl))}" fill="none" stroke="${flow}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>`;
  svg.innerHTML=out;
}
function resetAll(){const bp=beanFlavourDefaults(2,1,'Washed','None');Object.assign(state,{rl:2,ra:1,baseProcess:'Washed',fermentation:'None',ratioTarget:recommendedRatio(2,1,'Washed','None'),arch:recommendedArchetype(2,'Washed','None'),dose:18,profileLabel:'',profileDescription:'',profileDescriptionAuto:true,suggestedBy:'',bean:null,beanBp:bp,cupBp:{...bp}});$('beanTag').hidden=true;$('genBean').value='';populateControls();renderAll();}

let savedRows=[];
// when a saved profile was last changed (its file's time): "17 Oct 2026, 09:42"
function fmtModified(iso){
  const d=new Date(iso);
  if(isNaN(/** @type {any} */ (d)))return '';
  return d.toLocaleString('en-GB',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
}
async function refreshSavedList(file=''){
  try{
    const r=await fetch('/api/profiles/generated');
    if(r.ok) savedRows=await r.json();
  }catch(_err){ /* no local server reachable; the list stays as it is */ }
  await window.gmProfilesReload?.(file?`saved:${file}`:'');
}
async function saveGenerated(andSend=false){
  const identity=generatedProfileIdentity(state);
  const payload=profilePayload();
  const btn=$(andSend?'saveSend':'saveGenerated'); const old=btn.textContent; btn.disabled=true; btn.textContent='Saving…';
  try{
    const r=await fetch('/api/profiles/generated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:identity.filename,profile:payload})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Saved in BenchMate: ${payload.label}`);
    await refreshSavedList(body.file);
    if(andSend) await sendProfile(payload,btn);
  }catch(err){
    setStatus(`Save failed: ${err.message}`);
  }finally{ btn.disabled=false; btn.textContent=old; }
}
async function postSendProfile(payload, overwriteId){
  const r=await fetch('/api/profiles/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile:payload,overwrite_id:overwriteId||undefined})});
  return {status:r.status, body:await r.json().catch(()=>({}))};
}
async function sendSavedProfile(file, btn){
  try{
    const r=await fetch(`/api/profiles/generated/${encodeURIComponent(file)}`);
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    const problem=profileShapeProblem(body);
    if(problem) throw new Error(problem);
    await sendProfile(body, btn);
  }catch(err){
    setStatus(`Send failed: ${err.message}`);
  }
}
async function sendProfile(payload, btn){
  if(!await gmConfirm({title:`Send "${payload.label}" to the GaggiMate?`, confirm:'Send to GaggiMate',
    body:'It is saved as a profile on the machine. It is not brewed; you can select it afterwards.'})) return;
  const old=btn.textContent; btn.disabled=true; btn.textContent='Sending…';
  try{
    let {status,body}=await postSendProfile(payload);
    if(status===409 && body.conflict){
      if(!await gmConfirm({title:`Overwrite "${body.label}" on the GaggiMate?`, confirm:'Overwrite', danger:true,
        body:`A profile with this name already exists on the machine (id ${body.existing_id}). Its phases are replaced by this one.`})){ setStatus('Send cancelled — the machine profile was left unchanged.'); return; }
      ({status,body}=await postSendProfile(payload, body.existing_id));
    }
    if(status<200 || status>=300) throw new Error(body.error || `${status}`);
    setStatus(`${body.overwritten?'Overwritten':'Sent'} on GaggiMate: ${body.label}${body.id?` (id ${body.id})`:''}`);
    await loadMachineProfiles();
    if(body.id) await offerSelect(body);
  }catch(err){
    setStatus(`Send failed: ${err.message}`);
  }finally{ btn.disabled=false; btn.textContent=old; }
}
// After a send: make it the active profile right away (asked; nothing is brewed).
async function offerSelect(sent){
  if(!await gmConfirm({title:`Select "${sent.label}" on the GaggiMate now?`, confirm:'Select it', cancel:'Not now',
    body:'It becomes the active profile on the machine, ready for the next shot. Nothing is brewed.'})) return;
  try{
    const r=await fetch('/api/profiles/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:sent.id})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error||`${r.status} ${r.statusText}`);
    setStatus(`Selected on GaggiMate: ${sent.label}`);
    await loadMachineProfiles();
  }catch(err){
    setStatus(`Sent, but not selected: ${err.message}`);
  }
}
function profileShapeProblem(p){
  if(!p || typeof p!=='object' || Array.isArray(p)) return 'not a JSON profile object';
  if(typeof p.label!=='string' || !p.label.trim()) return 'profile has no label';
  if(typeof p.type!=='string' || !p.type.trim()) return 'profile has no type (e.g. "pro")';
  if(!Array.isArray(p.phases) || !p.phases.length) return 'profile has no phases';
  if(typeof p.temperature!=='number' || p.temperature<60 || p.temperature>110) return 'profile temperature must be a number between 60 and 110 °C';
  return null;
}
async function uploadProfileFiles(files){
  const results=[];
  for(const file of files){
    try{
      let profile;
      try{ profile=JSON.parse(await file.text()); }catch{ throw new Error('invalid JSON'); }
      const problem=profileShapeProblem(profile);
      if(problem) throw new Error(problem);
      const name=file.name.toLowerCase().endsWith('.json')?file.name:`${file.name}.json`;
      if(savedRows.some(r=>r.file===name) && !await gmConfirm({title:`Overwrite ${name}?`, confirm:'Overwrite', danger:true,
        body:'A saved profile with this file name already exists in data/profiles/generated/.'})){ results.push(`${file.name}: skipped`); continue; }
      const r=await fetch('/api/profiles/generated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:name,profile})});
      const body=await r.json().catch(()=>({}));
      if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
      results.push(`${body.file}: uploaded`);
      await refreshSavedList();
    }catch(err){
      results.push(`${file.name}: ${err.message}`);
    }
  }
  setStatus(results.join(' · '));
}
// Built-in utility profiles GaggiMate 1.9.0 refuses to delete.
const SYSTEM_PROFILE_IDS=['flush','descale'];
async function loadMachineProfiles(){ await window.gmProfilesReload?.(); }
async function refreshMachineProfiles(){
  const btn=$('refreshMachineProfiles'); const old=btn.textContent; btn.disabled=true; btn.textContent='Refreshing…';
  try{
    const r=await fetch('/api/sync/profiles',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    await loadMachineProfiles();
    setStatus(`Loaded ${body.profiles?.count ?? 0} profiles from GaggiMate.`);
  }catch(err){
    setStatus(`Refresh failed: ${err.message}`);
  }finally{ btn.disabled=false; btn.textContent=old; }
}
// Make a profile on the machine the active one (confirmed; nothing is brewed).
async function selectMachineProfile(id, label, btn){
  if(!await gmConfirm({title:`Select "${label||id}" on the GaggiMate?`, confirm:'Select it', cancel:'Cancel',
    body:'It becomes the active profile on the machine, ready for the next shot. Nothing is brewed.'})) return false;
  const old=btn.textContent; btn.disabled=true; btn.textContent='Selecting…';
  try{
    const r=await fetch('/api/profiles/select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error||`${r.status} ${r.statusText}`);
    setStatus(`Selected on GaggiMate: ${label||id}`);
    await loadMachineProfiles();
    btn.disabled=false; btn.textContent=old;
    return true;
  }catch(err){
    setStatus(`Select failed: ${err.message}`);
    btn.disabled=false; btn.textContent=old;
  }
  return false;
}
async function deleteMachineProfile(id, label, btn){
  if(!await gmConfirm({title:`Delete "${label||id}" from the GaggiMate?`, confirm:'Delete from GaggiMate', danger:true,
    body:`The profile (id ${id}) is removed from the machine itself.`, warning:'This cannot be undone.'})) return false;
  const old=btn.textContent; btn.disabled=true; btn.textContent='Deleting…';
  try{
    const r=await fetch('/api/profiles/machine/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Deleted from GaggiMate: ${body.label||id}`);
    await loadMachineProfiles();
    btn.disabled=false; btn.textContent=old;
    return true;
  }catch(err){
    setStatus(`Delete failed: ${err.message}`);
    btn.disabled=false; btn.textContent=old;
  }
  return false;
}
const PHASE_TYPES=['preinfusion','brew'];
const PUMP_TARGETS=['pressure','flow'];
const TRANSITION_TYPES=['instant','linear','ease-in','ease-out','ease-in-out'];
const TARGET_TYPES=['volumetric','ratio','pumped','pressure','flow'];
const editor={file:null,machine:null,profile:null,raw:false,proposal:null,ghost:null,orig:null};  // machine: {id,label} when editing a profile on the GaggiMate
function optionList(values,current){
  const list=current!=null && current!=='' && !values.includes(current)?[...values,current]:values;
  return list.map(v=>`<option value="${escapeHtml(v)}"${v===current?' selected':''}>${escapeHtml(v)}</option>`).join('');
}
function targetsToText(targets){
  return (Array.isArray(targets)?targets:[]).map(t=>`${t.type}${t.operator==='lte'?'<=':'>='}${t.value}`).join(', ');
}
function textToTargets(text){
  const parts=String(text).split(',').map(x=>x.trim()).filter(Boolean);
  return parts.map(part=>{
    const m=part.match(/^([a-z]+)\s*(>=|<=)\s*(-?\d+(?:\.\d+)?)$/i);
    if(!m || !TARGET_TYPES.includes(m[1].toLowerCase())) throw new Error(`invalid stop target "${part}"`);
    return {type:m[1].toLowerCase(),operator:m[2]==='<='?'lte':'gte',value:Number(m[3])};
  });
}
function numOrZero(v){ const n=Number(v); return Number.isFinite(n)?n:0; }
function renderEditorPhases(){
  const phases=editor.profile.phases;
  const simplePump=ph=>typeof ph.pump==='number';
  $('editPhaseRows').innerHTML=phases.map((ph,i)=>simplePump(ph)?simplePumpRow(ph,i,phases.length):`<tr data-idx="${i}">
    <td data-l="Name"><input class="wName" data-k="name" aria-label="Phase ${i+1} name" type="text" value="${escapeHtml(ph.name??'')}"></td>
    <td data-l="Phase"><select data-k="phase" aria-label="Phase ${i+1} type">${optionList(PHASE_TYPES,ph.phase)}</select></td>
    <td data-l="s"><input data-k="duration" aria-label="Phase ${i+1} duration in seconds" type="number" inputmode="numeric" min="0" step="1" value="${escapeHtml(String(ph.duration??0))}"></td>
    <td data-l="°C"><input data-k="temperature" aria-label="Phase ${i+1} temperature in °C" type="number" inputmode="decimal" min="0" max="110" step="0.1" value="${escapeHtml(String(ph.temperature??0))}"></td>
    <td data-l="Pump"><select data-k="pump.target" aria-label="Phase ${i+1} pump target">${optionList(PUMP_TARGETS,ph.pump?.target)}</select></td>
    <td data-l="P (bar)"><input data-k="pump.pressure" aria-label="Phase ${i+1} pressure in bar" type="number" inputmode="decimal" min="0" max="15" step="0.1" value="${escapeHtml(String(ph.pump?.pressure??0))}"></td>
    <td data-l="Flow (ml/s)"><input data-k="pump.flow" aria-label="Phase ${i+1} flow in ml/s" type="number" inputmode="decimal" min="0" max="15" step="0.1" value="${escapeHtml(String(ph.pump?.flow??0))}"></td>
    <td data-l="Transition"><select data-k="transition.type" aria-label="Phase ${i+1} transition">${optionList(TRANSITION_TYPES,ph.transition?.type)}</select></td>
    <td data-l="Tr. s"><input data-k="transition.duration" aria-label="Phase ${i+1} transition seconds" type="number" inputmode="decimal" min="0" step="0.5" value="${escapeHtml(String(ph.transition?.duration??0))}"></td>
    <td class="tdTargets" data-l="Stop targets"><input class="wTargets" data-k="targets" aria-label="Phase ${i+1} stop targets" type="text" value="${escapeHtml(targetsToText(ph.targets))}"></td>
    <td class="tdBtns"><span class="rowBtns"><button class="btn" type="button" data-act="up" title="Move up" aria-label="Move up"${i===0?' disabled':''}>↑</button><button class="btn" type="button" data-act="down" title="Move down" aria-label="Move down"${i===phases.length-1?' disabled':''}>↓</button><button class="btn danger" type="button" data-act="del" title="Remove phase" aria-label="Remove phase">✕</button></span></td>
  </tr>`).join('');
}
// GaggiMate "simple" pump phases store pump power as a plain number; pressure/flow don't apply.
function simplePumpRow(ph,i,count){
  return `<tr data-idx="${i}">
    <td data-l="Name"><input class="wName" data-k="name" aria-label="Phase ${i+1} name" type="text" value="${escapeHtml(ph.name??'')}"></td>
    <td data-l="Phase"><select data-k="phase" aria-label="Phase ${i+1} type">${optionList(PHASE_TYPES,ph.phase)}</select></td>
    <td data-l="s"><input data-k="duration" aria-label="Phase ${i+1} duration in seconds" type="number" inputmode="numeric" min="0" step="1" value="${escapeHtml(String(ph.duration??0))}"></td>
    <td data-l="°C"><input data-k="temperature" aria-label="Phase ${i+1} temperature in °C" type="number" inputmode="decimal" min="0" max="110" step="0.1" value="${escapeHtml(String(ph.temperature??0))}"></td>
    <td class="tdPower" colspan="3" data-l="Pump power (%)"><input data-k="pump" type="number" inputmode="numeric" min="0" max="100" step="1" value="${escapeHtml(String(ph.pump))}" title="Simple pump power (%)" aria-label="Pump power %"> <span class="m">% pump power</span></td>
    <td data-l="Transition"><select data-k="transition.type" aria-label="Phase ${i+1} transition">${optionList(TRANSITION_TYPES,ph.transition?.type)}</select></td>
    <td data-l="Tr. s"><input data-k="transition.duration" aria-label="Phase ${i+1} transition seconds" type="number" inputmode="decimal" min="0" step="0.5" value="${escapeHtml(String(ph.transition?.duration??0))}"></td>
    <td class="tdTargets" data-l="Stop targets"><input class="wTargets" data-k="targets" aria-label="Phase ${i+1} stop targets" type="text" value="${escapeHtml(targetsToText(ph.targets))}"></td>
    <td class="tdBtns"><span class="rowBtns"><button class="btn" type="button" data-act="up" title="Move up" aria-label="Move up"${i===0?' disabled':''}>↑</button><button class="btn" type="button" data-act="down" title="Move down" aria-label="Move down"${i===count-1?' disabled':''}>↓</button><button class="btn danger" type="button" data-act="del" title="Remove phase" aria-label="Remove phase">✕</button></span></td>
  </tr>`;
}
function fillEditorForm(){
  const p=editor.profile;
  $('editLabel').value=p.label??'';
  $('editTemperature').value=p.temperature??'';
  $('editDescription').value=p.description??'';
  renderEditorPhases();
}
// Copies the form back into editor.profile; throws on unparsable stop targets.
function readEditorForm(){
  const p=editor.profile;
  p.label=$('editLabel').value.trim();
  if($('editTemperature').value==='' || !Number.isFinite(Number($('editTemperature').value))) throw new Error('The temperature is not a number.');
  p.temperature=Number($('editTemperature').value);
  p.description=$('editDescription').value;
  $('editPhaseRows').querySelectorAll('tr').forEach(tr=>{
    const ph=p.phases[Number(tr.dataset.idx)];
    tr.querySelectorAll('[data-k]').forEach(input=>{
      if(input.dataset.k==='targets'){
        const targets=textToTargets(input.value);
        if(targets.length) ph.targets=targets; else delete ph.targets;
        return;
      }
      applyPhaseInput(ph,input,Number(tr.dataset.idx));
    });
  });
}
function applyPhaseInput(ph,input,strictAt){
  const key=input.dataset.k;
  if(strictAt!=null && input.type==='number' && (input.value==='' || !Number.isFinite(Number(input.value)))) throw new Error(`Phase ${strictAt+1}: ${key} is not a number.`);
  const value=input.type==='number'?numOrZero(input.value):input.value;
  const [a,b]=key.split('.');
  if(b){ ph[a]=ph[a]&&typeof ph[a]==='object'?ph[a]:{}; ph[a][b]=value; } else ph[a]=value;
}
// Live preview: the phases as currently typed, without touching editor.profile and without
// failing on a half-typed stop target (targets don't affect the curve).
function editorPreviewPhases(){
  if(editor.raw){
    try{ const parsed=JSON.parse($('editorRaw').value); return Array.isArray(parsed?.phases)?parsed.phases:null; }catch{ return null; }
  }
  const phases=JSON.parse(JSON.stringify(editor.profile.phases));
  $('editPhaseRows').querySelectorAll('tr').forEach(tr=>{
    const ph=phases[Number(tr.dataset.idx)];
    if(ph) tr.querySelectorAll('[data-k]').forEach(input=>{ if(input.dataset.k!=='targets') applyPhaseInput(ph,input); });
  });
  return phases;
}
let editorCurveFrame=0;
function renderEditorCurve(){
  cancelAnimationFrame(editorCurveFrame);
  editorCurveFrame=requestAnimationFrame(()=>{
    const phases=editorPreviewPhases();
    if(!phases){ $('editorCurveNote').textContent='Raw JSON is not valid yet — the chart shows the last valid version.'; return; }
    const pts=buildCurveFromJsonPhases(phases);
    const total=phases.reduce((t,ph)=>t+Math.max(0,Number(ph.duration)||0),0);
    const simple=phases.some(ph=>typeof ph.pump==='number');
    drawCurveSvg($('editorCurve'),pts,phases,editor.ghost);
    $('editorCurveNote').textContent=pts.length
      ? `${phases.length} phase${phases.length===1?'':'s'} · ${fmt(total,1)} s maximum (phase durations; stop targets can end phases earlier)${simple?' · simple-pump phases have no pressure/flow target and are drawn at 0':''}`
      : 'No phases to draw.';
    if(editor.ghost) $('editorCurveNote').textContent+=' · dashed: the profile as it is now';
  });
}
function setEditorError(msg){ $('editorError').textContent=msg||''; }
function setEditorRaw(on){
  if(on===editor.raw) return true;
  try{
    if(on){ readEditorForm(); $('editorRaw').value=JSON.stringify(editor.profile,null,2); }
    else{
      const parsed=JSON.parse($('editorRaw').value);
      if(!parsed || typeof parsed!=='object' || Array.isArray(parsed)) throw new Error('not a JSON profile object');
      if(!Array.isArray(parsed.phases)) parsed.phases=[];
      editor.profile=parsed; fillEditorForm();
    }
  }catch(err){ setEditorError(`${on?'Form':'Raw JSON'}: ${err.message}`); return false; }
  editor.raw=on; setEditorError('');
  $('editorForm').hidden=on; $('editorRaw').hidden=!on;
  $('editorRawToggle').setAttribute('aria-pressed',String(on)); $('editorRawToggle').title=on?'Back to the form':'Raw JSON'; $('editorRawToggle').setAttribute('aria-label',on?'Back to the form':'Raw JSON');
  renderEditorCurve();
  return true;
}
// Which actions the dialog offers: a saved profile (Send, Download, Rename, Delete) or one on the machine (Select, Delete from GaggiMate); an AI proposal only Save.
function syncEditorActions(){
  const m=editor.machine, pending=!!editor.proposal, saved=!m&&!pending, onMachine=!!m&&!pending;
  const sel=!!(m&&editor.profile&&editor.profile.selected), builtin=!!(m&&SYSTEM_PROFILE_IDS.includes(m.id));
  $('editorMenu').hidden=pending;
  ['editorDownload','editorRename','editorDelete'].forEach(id=>{ $(id).hidden=!saved; });
  const del=$('editorMachineDelete'); del.hidden=!onMachine; del.disabled=sel||builtin;
  del.title=sel?'Select another profile on the machine first':builtin?'Built-in GaggiMate profile, cannot be deleted':'';
  $('editorSelect').hidden=!onMachine||sel;
  $('editorSend').hidden=!!m;
  $('editorSaveCopy').hidden=!m;
}
function showEditor(profile, {file=null, machine=null, proposal=null}){
  if(!profile || typeof profile!=='object' || Array.isArray(profile)) throw new Error('not a JSON profile object');
  if(!Array.isArray(profile.phases)) profile.phases=[];
  Object.assign(editor,{file,machine,profile,raw:false,proposal,ghost:proposal?proposal.ghost:null});
  $('editorTitle').textContent=proposal&&machine?'AI update of the profile on GaggiMate':proposal?'AI-proposed profile':machine?'Edit profile on GaggiMate':'Edit saved profile';
  $('editorFile').textContent=proposal&&machine?`GaggiMate · id ${machine.id} · not saved yet: the machine keeps the current version until you save`:proposal?`Not saved yet · changed from “${proposal.original.label||'the profile'}”`:machine?`GaggiMate · id ${machine.id}${profile.selected?' · selected':''}`:`data/profiles/generated/${file}`;
  const strip=$('editorProposal');
  strip.hidden=!proposal;
  strip.innerHTML=proposal?`<b>What the AI proposes (from Explain this shot)</b><ul>${proposal.applied.map(a=>`<li><b>${escapeHtml(proposal.describe(a))}</b>${a.why?` <span>— ${escapeHtml(a.why)}</span>`:''}</li>`).join('')}</ul>`:'';
  $('editorSave').textContent=machine?'Save to GaggiMate':'Save';
  $('editorForm').hidden=false; $('editorRaw').hidden=true; $('editorRawToggle').setAttribute('aria-pressed','false'); $('editorRawToggle').title='Raw JSON'; $('editorRawToggle').setAttribute('aria-label','Raw JSON');
  setEditorError(''); fillEditorForm();
  try{ readEditorForm(); editor.orig=JSON.stringify(editor.profile); }catch(_e){ editor.orig=null; }
  $('editorMenu').open=false; syncEditorActions();
  $('profileEditor').showModal();
  renderEditorCurve();
}
async function openProfileEditor(file){
  try{
    const r=await fetch(`/api/profiles/generated/${encodeURIComponent(file)}`);
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    showEditor(body,{file});
  }catch(err){
    setStatus(`Open failed: ${err.message}`);
  }
}
// A profile on the machine: the list is refreshed first, so the editor starts from what the machine has now.
async function openMachineProfileEditor(id, btn){
  const old=btn.textContent; btn.disabled=true; btn.textContent='Loading…';
  try{
    const r=await fetch('/api/sync/profiles',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    const sync=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(sync.error || `${r.status} ${r.statusText}`);
    const rows=await (await fetch('/api/profiles')).json();
    await loadMachineProfiles();
    const row=rows.find(x=>x.id===id);
    if(!row) throw new Error('the profile is no longer on the GaggiMate');
    const pr=await fetch(`/api/profiles/${encodeURIComponent(row.file)}`);
    const profile=await pr.json().catch(()=>({}));
    if(!pr.ok) throw new Error(profile.error || `${pr.status} ${pr.statusText}`);
    showEditor(profile,{machine:{id,label:profile.label||row.label||id}});
  }catch(err){
    setStatus(`Open failed: ${err.message}`);
  }finally{ if(btn.isConnected){ btn.disabled=false; btn.textContent=old; } }
}
function collectEditedProfile(){
  if(editor.raw){
    const parsed=JSON.parse($('editorRaw').value);
    editor.profile=parsed;
  }else readEditorForm();
  const problem=profileShapeProblem(editor.profile);
  if(problem) throw new Error(problem);
  return editor.profile;
}
async function saveEditedProfile(andSend){
  let profile;
  try{ profile=collectEditedProfile(); }catch(err){ setEditorError(err.message); return; }
  if(editor.machine) return saveEditedMachineProfile(profile);
  if(editor.proposal && savedRows.some(r=>r.file===editor.file) && !await gmConfirm({title:`Overwrite ${editor.file}?`, confirm:'Overwrite', danger:true,
    body:'A saved profile with this file name already exists in data/profiles/generated/ (an earlier proposal for the same profile?).'})) return;
  const btn=andSend?$('editorSend'):$('editorSave'); const old=btn.textContent; btn.disabled=true; btn.textContent='Saving…';
  try{
    const r=await fetch('/api/profiles/generated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:editor.file,profile})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    $('profileEditor').close();
    setStatus(`Saved data/profiles/generated/${body.file}`);
    await refreshSavedList();
    if(andSend) await sendProfile(profile, btn);
  }catch(err){
    setEditorError(`Save failed: ${err.message}`);
  }finally{ btn.disabled=false; btn.textContent=old; }
}
// The edited machine profile back onto the machine under its own id (asked; nothing is brewed).
async function saveEditedMachineProfile(profile){
  const {id,label}=editor.machine;
  const renamed=profile.label.trim()!==label;
  if(!await gmConfirm({title:`Save "${profile.label}" on the GaggiMate?`, confirm:'Save to GaggiMate',
    body:`The profile ${renamed?`"${label}" `:''}(id ${id}) on the machine is replaced by this version${renamed?` and renamed to "${profile.label}"`:''}. Nothing is brewed.${profile.selected?' It is the selected profile: the next shot uses the new version.':''}`,
    warning:'The version it has now stays in the BenchMate history, so older shots keep the profile they were pulled with. Save a copy here first if you want that version in your own files.'})) return;
  const btn=$('editorSave'); const old=btn.textContent; btn.disabled=true; btn.textContent='Saving…';
  try{
    const r=await fetch('/api/profiles/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({profile,edit_id:id})});
    const body=await r.json().catch(()=>({}));
    if(r.status===409 && body.conflict) throw new Error(`another profile on the GaggiMate is already called "${body.label}" (id ${body.existing_id}); choose another name`);
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    $('profileEditor').close();
    setStatus(`Saved on GaggiMate: ${body.label} (id ${body.id})`);
    await loadMachineProfiles();
  }catch(err){
    setEditorError(`Save failed: ${err.message}`);
  }finally{ btn.disabled=false; btn.textContent=old; }
}
// A copy of a profile into Saved in BenchMate (nothing is written to the machine): its file name, or null when the user kept the file that is there.
async function saveCopy(profile){
  const filename=`${slugify(profile.label)||'gaggimate-profile'}.json`;
  if(savedRows.some(r=>r.file===filename) && !await gmConfirm({title:`Overwrite ${filename}?`, confirm:'Overwrite', danger:true,
    body:'A saved profile with this file name already exists in data/profiles/generated/.'})) return null;
  const copy={...profile}; delete copy.id; delete copy.selected; delete copy.favorite;
  try{
    const r=await fetch('/api/profiles/generated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename,profile:copy})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Copy saved in BenchMate: ${profile.label}`);
    await refreshSavedList();
    return body.file;
  }catch(err){
    setStatus(`Copy failed: ${err.message}`); setEditorError(`Copy failed: ${err.message}`);
    return null;
  }
}
async function saveEditedCopy(){
  let profile;
  try{ profile=collectEditedProfile(); }catch(err){ setEditorError(err.message); return; }
  const btn=$('editorSaveCopy'); btn.disabled=true;
  setEditorError('');
  if(await saveCopy(profile)) setEditorError('Copy saved in BenchMate.');
  btn.disabled=false;
}
function editPhaseAction(act, idx){
  try{ readEditorForm(); }catch(err){ setEditorError(err.message); return; }
  const phases=editor.profile.phases;
  if(act==='del'){ if(phases.length<=1){ setEditorError('a profile needs at least one phase'); return; } phases.splice(idx,1); }
  if(act==='up' && idx>0) [phases[idx-1],phases[idx]]=[phases[idx],phases[idx-1]];
  if(act==='down' && idx<phases.length-1) [phases[idx+1],phases[idx]]=[phases[idx],phases[idx+1]];
  if(act==='add'){
    const last=phases[phases.length-1];
    phases.push({name:`Phase ${phases.length+1}`,phase:'brew',valve:1,duration:10,temperature:last?.temperature??editor.profile.temperature??93,transition:{type:'instant',duration:0,adaptive:true},pump:{target:'pressure',pressure:9,flow:0}});
  }
  setEditorError(''); renderEditorPhases(); renderEditorCurve();
}
async function downloadSavedProfile(file){
  try{
    const r=await fetch(`/api/profiles/generated/${encodeURIComponent(file)}`);
    if(!r.ok) throw new Error((await r.json().catch(()=>({}))).error || `${r.status} ${r.statusText}`);
    const txt=JSON.stringify(await r.json(),null,2);
    const blob=new Blob([txt],{type:'application/json;charset=utf-8'});
    const url=URL.createObjectURL(blob);
    const a=document.createElement('a');
    a.href=url; a.download=file;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),0);
    setStatus(`Downloaded ${file}`);
  }catch(err){
    setStatus(`Download failed: ${err.message}`);
  }
}
async function renameSavedProfile(file){
  const next=prompt('Rename saved profile file:',file);
  if(!next || next.trim()==='' || next.trim()===file) return null;
  try{
    const r=await fetch('/api/profiles/generated/rename',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({from:file,to:next.trim()})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Renamed to ${body.file}`);
    await refreshSavedList();
    return body.file;
  }catch(err){
    setStatus(`Rename failed: ${err.message}`);
  }
  return null;
}
async function deleteSavedProfile(file){
  if(!await gmConfirm({title:`Delete ${file}?`, confirm:'Delete', danger:true,
    body:'The saved profile is removed from data/profiles/generated/. Profiles on the machine are not touched.', warning:'This cannot be undone.'})) return false;
  try{
    const r=await fetch(`/api/profiles/generated/${encodeURIComponent(file)}`,{method:'DELETE'});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Deleted ${file}`);
    await refreshSavedList();
    return true;
  }catch(err){
    setStatus(`Delete failed: ${err.message}`);
  }
  return false;
}

['dose','ratio','bluetoothScale'].forEach(id=>$(id).addEventListener('change',pullControls));
$('profileDescription').addEventListener('input',()=>{
  state.profileDescriptionAuto=false;
  state.profileDescription=$('profileDescription').value;
  currentProfile=buildProfile(state);
});

function pullCoffeeCharacteristicsAndApplyDefaults(sourceLabel){
  state.rl=+$('roast').value;
  state.ra=+$('age').value;
  state.dose=Math.min(30,Math.max(5,+$('dose').value||18));
  state.baseProcess=$('baseProcess').value;
  state.fermentation=$('fermentation').value;
  // Coffee-characteristic changes always load the newly recommended ratio.
  // The Ratio field remains editable afterward as a manual override.
  state.ratioTarget=recommendedRatio(state.rl,state.ra,state.baseProcess,state.fermentation);
  $('ratio').value=fmtRatioText(state.ratioTarget);
  applyBeanFlavourDefaults();
  applyRecommendedArchetype(false);
  renderAll();
  setStatus(`${sourceLabel} applied · recommended ratio 1:${fmt(state.ratioTarget,2)} loaded`);
}
$('roast').addEventListener('change',()=>pullCoffeeCharacteristicsAndApplyDefaults('Roast'));
$('age').addEventListener('change',()=>pullCoffeeCharacteristicsAndApplyDefaults('Bean age'));
$('baseProcess').addEventListener('change',()=>pullCoffeeCharacteristicsAndApplyDefaults('Processing'));
$('fermentation').addEventListener('change',()=>pullCoffeeCharacteristicsAndApplyDefaults('Fermentation'));
$('neutralBean').addEventListener('click',()=>{state.beanBp=neutral();renderAll();});
$('matchCup').addEventListener('click',()=>{state.cupBp={...state.beanBp};renderAll();});
$('resetAll').addEventListener('click',resetAll); $('saveGenerated').addEventListener('click',()=>saveGenerated()); $('saveSend').addEventListener('click',()=>saveGenerated(true));
$('uploadProfiles').addEventListener('click',()=>$('uploadProfilesInput').click());
$('uploadProfilesInput').addEventListener('change',async e=>{ const files=[...e.target.files]; e.target.value=''; if(files.length) await uploadProfileFiles(files); });
$('refreshMachineProfiles').addEventListener('click',refreshMachineProfiles);
$('editPhaseRows').addEventListener('click',e=>{ const b=e.target.closest('button[data-act]'); if(b) editPhaseAction(b.dataset.act, Number(b.closest('tr').dataset.idx)); });
$('editAddPhase').addEventListener('click',()=>editPhaseAction('add'));
$('editorRawToggle').addEventListener('click',()=>setEditorRaw(!editor.raw));
$('editPhaseRows').addEventListener('input',renderEditorCurve);
$('editPhaseRows').addEventListener('change',renderEditorCurve);
$('editorRaw').addEventListener('input',renderEditorCurve);
$('editorCancel').addEventListener('click',()=>$('profileEditor').close());
$('editorSave').addEventListener('click',()=>saveEditedProfile(false));
$('editorSend').addEventListener('click',async()=>{
  let profile;
  try{ profile=collectEditedProfile(); }catch(err){ setEditorError(err.message); return; }
  // unchanged and already saved: sent as it is; otherwise it is saved first (as Save & send did)
  if(editor.proposal || editor.orig===null || JSON.stringify(profile)!==editor.orig) return saveEditedProfile(true);
  $('profileEditor').close();
  await sendProfile(profile,$('editorSend'));
});
$('editorSelect').addEventListener('click',async()=>{
  if(!editor.machine) return;
  if(await selectMachineProfile(editor.machine.id,editor.machine.label,$('editorSelect'))){ editor.profile.selected=true; syncEditorActions(); }
});
$('editorMachineDelete').addEventListener('click',async()=>{
  if(editor.machine && await deleteMachineProfile(editor.machine.id,editor.machine.label,$('editorMachineDelete'))) $('profileEditor').close();
});
$('editorDownload').addEventListener('click',()=>{ if(editor.file) downloadSavedProfile(editor.file); });
$('editorRename').addEventListener('click',async()=>{
  const next=editor.file&&await renameSavedProfile(editor.file);
  if(next){ editor.file=next; $('editorFile').textContent=`data/profiles/generated/${next}`; }
});
$('editorDelete').addEventListener('click',async()=>{ if(editor.file && await deleteSavedProfile(editor.file)) $('profileEditor').close(); });
$('editorSaveCopy').addEventListener('click',saveEditedCopy);
// Coffee library (beans.html "Create profile"): generator.html?bean=<id> starts from that bean.
// Only the values the generator understands are taken over; the rest stays as the user picked.
const BEAN_AGE_DAYS = [14, 45]; // Fresh < 14 d <= Rested <= 45 d < Old (generator heuristic)
let beanAsked = '';   // two picks in a row: only the last one is applied
async function applyBeanFromLibrary(id,{quiet=false}={}){
  beanAsked = id;
  let bean;
  try {
    const res = await fetch(`/api/beans/${encodeURIComponent(id)}`);
    bean = await res.json();
    if (!res.ok) throw new Error(bean.error || `HTTP ${res.status}`);
  } catch (e) {
    if (beanAsked !== id) return;
    $('beanTag').hidden = false;
    $('beanTag').textContent = `Could not load the bean from the coffee library: ${e.message}`;
    return;
  }
  if (beanAsked !== id) return;
  const missing = [];
  Object.assign(state, { rl: 2, ra: 1, baseProcess: 'Washed', fermentation: 'None', dose: 18, suggestedBy: '', profileDescriptionAuto: true });   // nothing of the coffee before stays
  if (bean.base_process) { state.baseProcess = bean.base_process; state.fermentation = bean.fermentation || 'None'; }
  else missing.push('base process');
  if (Number.isInteger(bean.roast_level)) { state.rl = bean.roast_level; } else missing.push('roast level');
  const bags = (bean.bags || []).filter(b => b.status !== 'empty');
  const bag = bags.find(b => b.status === 'open') || bags[0];
  const roastDate = bag?.roast_date || bean.roast_date;  // the bag in use, else the coffee's own date
  if (roastDate) {
    const days = Math.floor((/** @type {any} */ (new Date(new Date().toDateString())) - /** @type {any} */ (new Date(roastDate + 'T00:00:00'))) / 86400000);
    if (days >= 0) { state.ra = days < BEAN_AGE_DAYS[0] ? 0 : days <= BEAN_AGE_DAYS[1] ? 1 : 2; }
  }
  if (+bean.brew?.dose_g) { state.dose = +bean.brew.dose_g; }
  state.ratioTarget = +bean.brew?.ratio || recommendedRatio(state.rl, state.ra, state.baseProcess, state.fermentation);
  state.bean = { id: bean.id, name: bean.name, roaster: bean.roaster || '' };
  applyBeanFlavourDefaults({ resetCup: true });
  applyRecommendedArchetype(false);
  populateControls(); renderAll();
  const notes = (bean.tasting_notes || []).slice(0, 6).join(', ');
  $('beanTag').hidden = !notes && !missing.length;
  $('beanTag').textContent = [notes && `Tasting notes: ${notes}.`, missing.length && `Not set on the bean: ${missing.join(', ')}. Choose below.`].filter(Boolean).join(' ');
  if(!quiet) setStatus(`Bean ${bean.name} loaded`);
}

state.beanBp=beanFlavourDefaults(state.rl,state.ra,state.baseProcess,state.fermentation); state.cupBp={...state.beanBp};
state.arch=recommendedArchetype(state.rl,state.baseProcess,state.fermentation);
populateControls();renderAll();
refreshSavedList();
// the coffees to start from: the one in the address (Beans -> Create profile), else the first with an open bag
async function loadBeans() {
  let beans = [];
  try { const r = await fetch('/api/beans'), d = r.ok ? await r.json() : []; beans = Array.isArray(d) ? d : d.beans || []; } catch { /* the settings can be made by hand */ }
  const asked = new URLSearchParams(location.search).get('bean');
  beans = beans.filter(b => b.enabled !== false || b.id === asked).sort((a, b) => a.name.localeCompare(b.name));
  $('genBean').innerHTML = '<option value="">None, set by hand</option>' + beans.map(b => `<option value="${escapeHtml(b.id)}">${escapeHtml(b.name)}</option>`).join('');
  const first = asked || beans.find(b => (b.bags || []).some(g => g.status === 'open'))?.id;
  if (first) await applyBeanFromLibrary(first, { quiet: !asked });
}
$('genBean').addEventListener('change', () => { const id = $('genBean').value; if (id) applyBeanFromLibrary(id); else { beanAsked = ''; resetAll(); } });
loadBeans();

document.addEventListener('gm-theme-changed', renderAll);
// a ⋯ / JSON menu closes after a choice or a click elsewhere
document.addEventListener('click', e => {
  document.querySelectorAll('details.menu[open]').forEach(m => { if (!m.contains(/** @type {any} */ (e.target)) || e.target.closest('.pop button')) m.open = false; });
});
