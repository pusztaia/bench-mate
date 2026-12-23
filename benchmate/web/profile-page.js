// @ts-check
// Profiles page logic (1.5, phase 5a): moved unchanged out of generator.html (it was the page's first inline classic script). Classic script, loaded after profile-engine.js.
'use strict';
const {
  ROAST_LABELS, AGE_LABELS, BASE_PROCESSING, FERMENTATIONS,
  AXES, ARCHETYPE_TENDencies, ARCHETYPES,
  clamp, r1, r2, beanFlavourDefaults, recommendedRatio, ratioRecommendationReason,
  rankedArchetypes, recommendedArchetype, buildProfile, buildCurveFromJsonPhases,
  applyHolisticTransitions
} = globalThis.GaggiMateProfileEngine;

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
  if ($('archetype')) $('archetype').value = next;
  if (showStatus) setStatus(`Recommended archetype: ${next}`);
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
  const label = s.bean ? `${s.bean.name} · ${s.arch}` : `${roast} · ${process} · ${s.arch}`;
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

function renderArchetypeOptions(){
  const select=$('archetype');
  if(!select) return;
  const ranked=rankedArchetypes(state.rl,state.baseProcess,state.fermentation);
  const top3=ranked.slice(0,3);
  const current=ranked.find(x=>x.id===state.arch);
  const visible=[...top3];
  if(current && !visible.some(x=>x.id===current.id)) visible.push(current);
  select.innerHTML=visible.map((x,index)=>{
    const rank=ranked.findIndex(r=>r.id===x.id)+1;
    const suffix=rank===1?' — Recommended':rank>3?' — Selected from more':'';
    return `<option value="${escapeHtml(x.id)}">${rank}. ${escapeHtml(x.id)}${suffix} · ${escapeHtml(x.tag)}</option>`;
  }).join('');
  select.value=state.arch;
}

function populateControls(){
  $('roast').innerHTML=ROAST_LABELS.map((x,i)=>`<option value="${i}">${x}</option>`).join('');
  $('age').innerHTML=AGE_LABELS.map((x,i)=>`<option value="${i}">${x}</option>`).join('');
  renderArchetypeOptions();
  $('baseProcess').innerHTML=BASE_PROCESSING.map(x=>`<option value="${escapeHtml(x.id)}">${escapeHtml(x.label)}</option>`).join('');
  $('fermentation').innerHTML=FERMENTATIONS.map(x=>`<option value="${escapeHtml(x.id)}">${escapeHtml(x.label)}</option>`).join('');
  $('roast').value=state.rl; $('age').value=state.ra; $('dose').value=state.dose; $('ratio').value=fmtRatioText(state.ratioTarget); $('bluetoothScale').checked=!!state.hasBluetoothScale;
  $('profileId').value=state.profileId; $('profileLabel').value=state.profileLabel; $('profileDescription').value=state.profileDescription;
  $('baseProcess').value=state.baseProcess; $('fermentation').value=state.fermentation;
  renderProcessTag();
}
function pullControls(){
  state.rl=+$('roast').value; state.ra=+$('age').value; state.dose=Math.min(30,Math.max(5,+$('dose').value||18)); state.ratioTarget=parseRatioText($('ratio').value)??state.ratioTarget??2; state.hasBluetoothScale=$('bluetoothScale').checked;
  $('ratio').value=fmtRatioText(state.ratioTarget);
  state.profileId=$('profileId').value.trim(); state.profileLabel=$('profileLabel').value.trim(); state.profileDescription=$('profileDescription').value.trim();
  state.baseProcess=$('baseProcess').value; state.fermentation=$('fermentation').value;
  renderAll();
}

// The ID, the name and (while it is automatic) the description from the settings now.
function syncIdentity(){
  const identity=generatedProfileIdentity(state);
  state.profileId=identity.id;
  state.profileLabel=identity.label;
  if (state.profileDescriptionAuto !== false) state.profileDescription=identity.description;
  if ($('profileId')) $('profileId').value=identity.id;
  if ($('profileLabel')) $('profileLabel').value=identity.label;
  if ($('profileDescription')) $('profileDescription').value=state.profileDescription;
}
function renderAll(){
  renderArchetypeOptions();
  syncIdentity();
  currentProfile=buildProfile(state);
  renderMetrics(); renderRadar(); renderFlavourRows(); renderCurve(); renderPhases(); renderArchTag(); renderArchetypeComparison(); renderProcessTag(); renderRatioRecommendation();
  window.gmSuggestRender?.();
  window.gmFoldSummaries?.();
}
function renderMetrics(){
  const p=currentProfile;
  const items=[['Base temp',fmt(p.baseTemp,1),'°C'],['Duration',fmt(p.total,0),'s'],['Peak pressure',fmt(p.peakP,2),'bar'],['Main flow',fmt(p.mainF,2),'ml/s'],['Yield',fmt(p.yv,1),'g']];
  $('metrics').innerHTML=items.map(([k,v,u])=>`<div class="metric"><div class="k">${k}</div><div class="v">${v}<span class="u">${u}</span></div></div>`).join('');
}
function renderRatioRecommendation(){
  const rec = recommendedRatio(state.rl,state.ra,state.baseProcess,state.fermentation);
  const yieldG = state.dose * rec;
  const isCurrent = Math.abs(state.ratioTarget - rec) < 0.001;
  const scaleLine = state.hasBluetoothScale && currentProfile
    ? `<br><b>Scale pump stop: ${fmt(currentProfile.scaleStopYield,1)} g</b> · desired final yield ${fmt(currentProfile.yv,1)} g · ${fmt(currentProfile.scaleCoastCompensation,1)} g coast allowance`
    : '';
  const recTag='<span class="gm-tag" data-kind="recommended" title="Recommended for this roast and process">Recommended</span> ';
  $('ratioRecommendation').innerHTML = recTag + (isCurrent
    ? `<b>Recommended ratio applied: 1:${fmt(rec,2)}</b> · ${fmt(state.dose,1)} g → ${fmt(yieldG,1)} g${scaleLine}<br><span style="opacity:.82">${escapeHtml(ratioRecommendationReason(state.rl,state.ra,state.baseProcess,state.fermentation))}</span>`
    : `<b>Manual ratio: 1:${fmt(state.ratioTarget,2)}</b> · Recommended: 1:${fmt(rec,2)}${scaleLine}<br><span style="opacity:.82">${escapeHtml(ratioRecommendationReason(state.rl,state.ra,state.baseProcess,state.fermentation))}</span>`);
}

function renderArchTag(){
  if(!$('archTag')) return;  // the archetype cards say it now
  const x=ARCHETYPES.find(x=>x.id===state.arch);
  const rec=recommendedArchetype(state.rl,state.baseProcess,state.fermentation);
  const suffix=state.arch===rec?' · Recommended for current roast + processing':' · Manual override · Recommended: '+rec;
  $('archTag').textContent=x?x.tag+suffix:'';
}

function archetypeFocus(id){
  const t=ARCHETYPE_TENDencies[id] ?? {};
  return Object.entries(t)
    .sort((a,b)=>b[1]-a[1])
    .slice(0,4)
    .map(([axis,value])=>`${axis} ${value}`)
    .join(' · ');
}

function archetypeDeltaMarkup(id, referenceId){
  if(id===referenceId) return '<span class="deltaNeutral">Reference profile for the current recommendation.</span>';
  const t=ARCHETYPE_TENDencies[id] ?? {};
  const r=ARCHETYPE_TENDencies[referenceId] ?? {};
  const deltas=AXES.map(axis=>({axis,delta:(t[axis]??5)-(r[axis]??5)}))
    .filter(x=>x.delta!==0)
    .sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta))
    .slice(0,5);
  if(!deltas.length) return '<span class="deltaNeutral">Very similar sensory tendency.</span>';
  return deltas.map(x=>{
    const cls=x.delta>0?'deltaPlus':'deltaMinus';
    const sign=x.delta>0?'+':'';
    return `<span class="${cls}">${escapeHtml(x.axis)} ${sign}${x.delta}</span>`;
  }).join(' · ');
}

// 1.5 phase 5b: a small pressure (solid) / flow (thin) curve on every archetype card, from the engine's own buildProfile with that archetype and the current inputs (nothing is written anywhere)
const thumbCache=new Map();
function archetypeThumb(id){
  const key=JSON.stringify([state,id]);
  if(thumbCache.has(key)) return thumbCache.get(key);
  let svg='';
  try{
    const pts=buildProfile({...state,arch:id}).curve||[];
    if(pts.length>1){
      const W=120,H=34,maxT=Math.max(...pts.map(p=>p.t),1);
      const path=fn=>pts.map((p,i)=>`${i?'L':'M'}${(p.t/maxT*W).toFixed(1)},${(2+(1-clamp(fn(p),0,12)/12)*(H-4)).toFixed(1)}`).join(' ');
      svg=`<svg class="archThumb" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true" focusable="false"><path class="tp" d="${path(p=>p.p)}"/><path class="tf" d="${path(p=>p.fl*12/9)}"/></svg>`;
    }
  }catch{ svg=''; }
  if(thumbCache.size>200) thumbCache.clear();
  thumbCache.set(key,svg);
  return svg;
}

function archetypeCardMarkup(x,index,rec){
  const isRec=x.id===rec, isCurrent=x.id===state.arch;
  return `<div class="archCard${isRec?' recommended':''}${isCurrent?' current':''}">
    <div class="archTop"><div><div class="archName">${index+1}. ${escapeHtml(x.id)}</div><div class="archStyle">${escapeHtml(x.tag)}</div></div>
    <div class="badges"><span class="badge">#${index+1}</span>${isRec?'<span class="badge rec">Recommended</span>':''}${isCurrent?'<span class="badge cur">Selected</span>':''}</div></div>
    ${archetypeThumb(x.id)}
    <div class="archFocus"><b>Focus:</b> ${escapeHtml(archetypeFocus(x.id))}</div>
    <div class="archDelta"><b>vs ${escapeHtml(rec)}:</b> ${archetypeDeltaMarkup(x.id,rec)}</div>
    ${isCurrent?'':`<div class="archActions"><button class="btn ghost archSelect" data-arch="${escapeHtml(x.id)}">Select</button></div>`}
  </div>`;
}

function renderArchetypeComparison(){
  const host=$('archetypeCompare');
  if(!host) return;
  const ordered=rankedArchetypes(state.rl,state.baseProcess,state.fermentation);
  const rec=ordered[0]?.id ?? recommendedArchetype(state.rl,state.baseProcess,state.fermentation);
  const top3=ordered.slice(0,3);
  const rest=ordered.slice(3);
  const topMarkup=top3.map((x,index)=>archetypeCardMarkup(x,index,rec)).join('');
  const moreMarkup=rest.length ? `<details class="moreArchetypes"><summary>Show ${rest.length} more archetypes</summary><div class="detailsBody archCompare">${rest.map((x,index)=>archetypeCardMarkup(x,index+3,rec)).join('')}</div></details>` : '';
  host.innerHTML=topMarkup+moreMarkup;
  host.querySelectorAll('.archSelect').forEach(btn=>btn.addEventListener('click',()=>{
    state.arch=btn.dataset.arch;
    renderAll();
    setStatus(`Archetype selected: ${state.arch}`);
  }));
}
function renderProcessTag(){
  const base=BASE_PROCESSING.find(x=>x.id===state.baseProcess);
  const ferm=FERMENTATIONS.find(x=>x.id===state.fermentation);
  const parts=[base?.note, ferm?.note].filter(Boolean);
  $('processTag').textContent=parts.join(' ');
}

function polar(i,val,r=210,cx=300,cy=300){ const a=-Math.PI/2+i*Math.PI*2/AXES.length; const rr=r*clamp(val,0,10)/10; return [cx+Math.cos(a)*rr,cy+Math.sin(a)*rr]; }
function polygon(vals){ return AXES.map((k,i)=>polar(i,vals[k]??5).map(x=>x.toFixed(1)).join(',')).join(' '); }
function renderRadar(){
  const svg=$('radar'); const css=getComputedStyle(document.documentElement);
  const C={text:css.getPropertyValue('--text').trim(),muted:css.getPropertyValue('--muted').trim(),border:css.getPropertyValue('--border').trim(),accent:css.getPropertyValue('--accent').trim(),teal:css.getPropertyValue('--teal').trim(),gold:css.getPropertyValue('--gold').trim(),brown:css.getPropertyValue('--brown').trim(),surface:css.getPropertyValue('--surface').trim(),bean:css.getPropertyValue('--radar-bean').trim(),cup:css.getPropertyValue('--radar-cup').trim(),arch:css.getPropertyValue('--radar-arch').trim(),pred:css.getPropertyValue('--radar-pred').trim()};
  let out='';
  [2,4,6,8,10].forEach(v=>{out+=`<circle cx="300" cy="300" r="${210*v/10}" fill="none" stroke="${C.border}" stroke-width="1"/>`;});
  AXES.forEach((k,i)=>{const [x,y]=polar(i,10);out+=`<line x1="300" y1="300" x2="${x}" y2="${y}" stroke="${C.border}" stroke-width="1"/>`; const a=-Math.PI/2+i*Math.PI*2/AXES.length; const lx=300+Math.cos(a)*268, ly=300+Math.sin(a)*268; const anchor=Math.cos(a)>.22?'start':Math.cos(a)<-.22?'end':'middle'; out+=`<text x="${lx}" y="${ly}" text-anchor="${anchor}" dominant-baseline="middle" fill="${C.text}" font-size="13" font-weight="700">${k}</text>`;});
  out+=`<polygon points="${polygon(currentProfile.archTend)}" fill="none" stroke="${C.arch}" stroke-width="2.5" stroke-dasharray="8 7"/>`;
  out+=`<polygon points="${polygon(currentProfile.predictedBp)}" fill="${C.pred}" fill-opacity=".12" stroke="${C.pred}" stroke-width="3"/>`;
  out+=`<polygon points="${polygon(state.beanBp)}" fill="${C.bean}" fill-opacity=".10" stroke="${C.bean}" stroke-width="3"/>`;
  out+=`<polygon points="${polygon(state.cupBp)}" fill="${C.cup}" fill-opacity=".12" stroke="${C.cup}" stroke-width="3"/>`;
  [['beanBp',C.bean],['cupBp',C.cup]].forEach(([key,color])=>AXES.forEach((axis,i)=>{const [x,y]=polar(i,state[key][axis]);out+=`<circle data-dataset="${key}" data-index="${i}" cx="${x}" cy="${y}" r="9" fill="${C.surface}" stroke="${color}" stroke-width="4" style="cursor:grab"/><circle cx="${x}" cy="${y}" r="3" fill="${color}" pointer-events="none"/>`; }));
  out+=`<text x="300" y="306" text-anchor="middle" fill="${C.muted}" font-size="12">0–10</text>`;
  svg.innerHTML=out;
  // only the handles take the finger; elsewhere a touch on the radar scrolls the page (iPad)
  svg.querySelectorAll('circle[data-dataset]').forEach(el=>{el.addEventListener('pointerdown',e=>{drag={dataset:el.dataset.dataset,index:+el.dataset.index};e.preventDefault();}); el.addEventListener('touchstart',e=>e.preventDefault(),{passive:false});});
}
function updateDrag(e){
  if(!drag)return; const rect=$('radar').getBoundingClientRect(); const x=-80+(e.clientX-rect.left)/rect.width*760, y=-10+(e.clientY-rect.top)/rect.height*620; const i=drag.index; const a=-Math.PI/2+i*Math.PI*2/AXES.length; const proj=(x-300)*Math.cos(a)+(y-300)*Math.sin(a); const val=Math.round(clamp(proj/210*10,0,10)*10)/10; state[drag.dataset][AXES[i]]=val; renderAll(); e.preventDefault();
}
document.addEventListener('pointermove',updateDrag,{passive:false}); document.addEventListener('pointerup',()=>drag=null); document.addEventListener('pointercancel',()=>drag=null);

function renderFlavourRows(){
  $('flavourRows').innerHTML=AXES.map(axis=>`<tr><td class="axisName">${axis}</td><td data-label="Bean"><div style="display:flex;align-items:center;gap:6px"><input class="miniRange flavourRange" data-kind="beanBp" data-axis="${axis}" type="range" min="0" max="10" step="0.1" value="${escapeHtml(String(state.beanBp[axis]))}"><span class="num">${fmt(state.beanBp[axis],1)}</span></div></td><td data-label="Cup"><div style="display:flex;align-items:center;gap:6px"><input class="miniRange flavourRange" data-kind="cupBp" data-axis="${axis}" type="range" min="0" max="10" step="0.1" value="${state.cupBp[axis]}"><span class="num">${fmt(state.cupBp[axis],1)}</span></div></td><td class="mono" data-label="Predicted">${fmt(currentProfile.predictedBp[axis],1)}</td></tr>`).join('');
  document.querySelectorAll('.flavourRange').forEach(el=>el.addEventListener('input',()=>{state[el.dataset.kind][el.dataset.axis]=+el.value;renderAll();}));
}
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
function renderCurve(){ drawCurveSvg($('curve'), currentProfile.curve||[]); }
function renderPhases(){
  $('phaseRows').innerHTML=currentProfile.json.phases.map(ph=>`<tr><td><b>${escapeHtml(ph.name)}</b></td><td>${escapeHtml(ph.phase)}</td><td class="mono">${ph.duration??''}</td><td class="mono">${fmt(ph.temperature??0,1)}</td><td>${escapeHtml(ph.pump?.target??'')}</td><td class="mono">${fmt(ph.pump?.pressure??0,2)}</td><td class="mono">${fmt(ph.pump?.flow??0,2)}</td><td>${escapeHtml(ph.transition?.type??'')}</td></tr>`).join('');
}

function resetAll(){const bp=beanFlavourDefaults(2,1,'Washed','None');Object.assign(state,{rl:2,ra:1,baseProcess:'Washed',fermentation:'None',ratioTarget:recommendedRatio(2,1,'Washed','None'),arch:recommendedArchetype(2,'Washed','None'),dose:18,hasBluetoothScale:false,profileLabel:'',profileDescription:'',profileDescriptionAuto:true,suggestedBy:'',bean:null,beanBp:bp,cupBp:{...bp}});$('beanTag').hidden=true;populateControls();renderAll();}

let savedRows=[];
// when a saved profile was last changed (its file's time): "17 Oct 2026, 09:42", in full with seconds for the tooltip
function fmtModified(iso,full=false){
  const d=new Date(iso);
  if(isNaN(/** @type {any} */ (d)))return '';
  return d.toLocaleString('en-GB',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',...(full?{second:'2-digit',weekday:'short'}:{})});
}
const openVersions=new Set();   // the groups whose older versions are shown (by the newest file), kept across a redraw
const PENCIL_SVG='<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#edit"/></svg>';
function savedRowHtml(r,name,cls,extra,toggle){
  return `<li${cls?` class="${cls}"`:''}${extra||''}>
    <span class="info"><span class="nameRow"><span class="f">${escapeHtml(name)}</span>${toggle||''}</span><span class="m" title="${escapeHtml(r.file)}${r.modified_utc?` · Last changed ${escapeHtml(fmtModified(r.modified_utc,true))}`:''}">${r.modified_utc?`<span class="when">${escapeHtml(fmtModified(r.modified_utc))}</span><span class="sep"> · </span>`:''}<span class="mono">${escapeHtml(r.file)}</span></span></span>
    <span class="rowActions">
      <button class="btn iconBtn savedEdit" type="button" data-file="${escapeHtml(r.file)}" aria-label="Edit ${escapeHtml(name)}" title="Edit, send, download, rename, delete">${PENCIL_SVG}</button>
    </span>
  </li>`;
}
function renderSavedList(rows){
  // newest change first (a row without a time last), then by name
  rows=(rows||[]).slice().sort((a,b)=>String(b.modified_utc||'').localeCompare(String(a.modified_utc||''))||String(a.label||a.file).localeCompare(String(b.label||b.file)));
  savedRows=rows;
  const host=$('savedList');
  if(!rows || !rows.length){ host.innerHTML='<div class="savedEmpty">No generated profiles saved yet.</div>'; return; }
  // by coffee (profile-groups.js): a heading per coffee, the same name once with its older versions folded; the flat list until that module has loaded
  const groups=window.gmProfileGroups?window.gmProfileGroups.groupProfiles(rows):rows.map(r=>({coffee:null,items:[{label:r.label||r.file,versions:[r]}]}));
  host.innerHTML=`<ul>${groups.map(g=>(g.coffee?`<li class="coffeeHead" role="presentation"><span>${escapeHtml(g.coffee)}</span><span class="n">${g.items.length} profile${g.items.length===1?'':'s'}</span></li>`:'')
    +g.items.map(it=>{
      const top=it.versions[0],many=it.versions.length>1,open=many&&openVersions.has(top.file);
      const toggle=many?`<button type="button" class="verToggle" data-of="${escapeHtml(top.file)}" aria-expanded="${open}" title="Show or hide the older versions">${it.versions.length} versions ${open?'▴':'▾'}</button>`:'';
      return savedRowHtml(top,it.label,g.coffee?'sub':'','',toggle)
        +it.versions.slice(1).map(v=>savedRowHtml(v,`${it.label} (older)`,`older${g.coffee?' sub':''}`,` data-of="${escapeHtml(top.file)}"${open?'':' hidden'}`)).join('');
    }).join('')).join('')}</ul>`;
  host.querySelectorAll('.verToggle').forEach(btn=>btn.addEventListener('click',()=>{
    const of=btn.dataset.of,open=btn.getAttribute('aria-expanded')!=='true';
    if(open)openVersions.add(of);else openVersions.delete(of);
    btn.setAttribute('aria-expanded',String(open));
    btn.textContent=btn.textContent.replace(/[▴▾]/,open?'▴':'▾');
    host.querySelectorAll('li.older').forEach(li=>{if(li.dataset.of===of)li.hidden=!open;});
  }));
  host.querySelectorAll('.savedEdit').forEach(btn=>btn.addEventListener('click',()=>openProfileEditor(btn.dataset.file)));
}
async function refreshSavedList(){
  try{
    const r=await fetch('/api/profiles/generated');
    if(!r.ok) return;
    renderSavedList(await r.json());
  }catch(_err){ /* no local server reachable; leave list as-is */ }
}
async function saveGenerated(){
  const identity=generatedProfileIdentity(state);
  const payload=profilePayload();
  const btn=$('saveGenerated'); const old=btn.textContent; btn.disabled=true; btn.textContent='Saving…';
  try{
    const r=await fetch('/api/profiles/generated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:identity.filename,profile:payload})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Saved as ${body.file} · see Profiles → Saved here`);
    await refreshSavedList();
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
function renderMachineList(rows){
  const host=$('machineList');
  if(!rows || !rows.length){ host.innerHTML='<div class="savedEmpty">No cached machine profiles — press Refresh.</div>'; return; }
  host.innerHTML=`<ul>${rows.map(r=>`<li>
    <span class="info"><span class="f">${escapeHtml(r.label||r.id||r.file)}${r.selected?'<span class="badge cur">selected</span>':''}${r.utility?'<span class="badge">utility</span>':''}</span><br><span class="m mono">${escapeHtml(r.id||'')}</span></span>
    <span class="rowActions">
      ${!r.selected&&r.id&&SYSTEM_PROFILE_IDS.includes(r.id)?`<button class="btn machineSelect" type="button" data-id="${escapeHtml(r.id)}" data-label="${escapeHtml(r.label||r.id)}">Select</button>`:''}
      <button class="btn iconBtn machineEdit" type="button" data-id="${escapeHtml(r.id||'')}" aria-label="Edit ${escapeHtml(r.label||r.id||'')}"${!r.id?' disabled':SYSTEM_PROFILE_IDS.includes(r.id)?' disabled title="Built-in GaggiMate profile, not edited here"':' title="Edit, select, delete from GaggiMate"'}>${PENCIL_SVG}</button>
    </span>
  </li>`).join('')}</ul>`;
  host.querySelectorAll('.machineSelect').forEach(btn=>btn.addEventListener('click',()=>selectMachineProfile(btn.dataset.id,btn.dataset.label,btn)));
  host.querySelectorAll('.machineEdit').forEach(btn=>btn.addEventListener('click',()=>openMachineProfileEditor(btn.dataset.id,btn)));
}
async function loadMachineProfiles(){
  try{
    const r=await fetch('/api/profiles');
    if(!r.ok) return;
    renderMachineList(await r.json());
  }catch(_err){ /* no local server reachable; leave list as-is */ }
}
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
    <td data-l="Name"><input class="wName" data-k="name" type="text" value="${escapeHtml(ph.name??'')}"></td>
    <td data-l="Phase"><select data-k="phase">${optionList(PHASE_TYPES,ph.phase)}</select></td>
    <td data-l="s"><input data-k="duration" type="number" min="0" step="1" value="${escapeHtml(String(ph.duration??0))}"></td>
    <td data-l="°C"><input data-k="temperature" type="number" min="0" max="110" step="0.1" value="${escapeHtml(String(ph.temperature??0))}"></td>
    <td data-l="Pump"><select data-k="pump.target">${optionList(PUMP_TARGETS,ph.pump?.target)}</select></td>
    <td data-l="P (bar)"><input data-k="pump.pressure" type="number" min="0" max="15" step="0.1" value="${escapeHtml(String(ph.pump?.pressure??0))}"></td>
    <td data-l="Flow (ml/s)"><input data-k="pump.flow" type="number" min="0" max="15" step="0.1" value="${escapeHtml(String(ph.pump?.flow??0))}"></td>
    <td data-l="Transition"><select data-k="transition.type">${optionList(TRANSITION_TYPES,ph.transition?.type)}</select></td>
    <td data-l="Tr. s"><input data-k="transition.duration" type="number" min="0" step="0.5" value="${escapeHtml(String(ph.transition?.duration??0))}"></td>
    <td class="tdTargets" data-l="Stop targets"><input class="wTargets" data-k="targets" type="text" value="${escapeHtml(targetsToText(ph.targets))}"></td>
    <td class="tdBtns"><span class="rowBtns"><button class="btn" type="button" data-act="up" title="Move up"${i===0?' disabled':''}>↑</button><button class="btn" type="button" data-act="down" title="Move down"${i===phases.length-1?' disabled':''}>↓</button><button class="btn danger" type="button" data-act="del" title="Remove phase">✕</button></span></td>
  </tr>`).join('');
}
// GaggiMate "simple" pump phases store pump power as a plain number; pressure/flow don't apply.
function simplePumpRow(ph,i,count){
  return `<tr data-idx="${i}">
    <td data-l="Name"><input class="wName" data-k="name" type="text" value="${escapeHtml(ph.name??'')}"></td>
    <td data-l="Phase"><select data-k="phase">${optionList(PHASE_TYPES,ph.phase)}</select></td>
    <td data-l="s"><input data-k="duration" type="number" min="0" step="1" value="${escapeHtml(String(ph.duration??0))}"></td>
    <td data-l="°C"><input data-k="temperature" type="number" min="0" max="110" step="0.1" value="${escapeHtml(String(ph.temperature??0))}"></td>
    <td class="tdPower" colspan="3" data-l="Pump power (%)"><input data-k="pump" type="number" min="0" max="100" step="1" value="${escapeHtml(String(ph.pump))}" title="Simple pump power (%)" aria-label="Pump power %"> <span class="m">% pump power</span></td>
    <td data-l="Transition"><select data-k="transition.type">${optionList(TRANSITION_TYPES,ph.transition?.type)}</select></td>
    <td data-l="Tr. s"><input data-k="transition.duration" type="number" min="0" step="0.5" value="${escapeHtml(String(ph.transition?.duration??0))}"></td>
    <td class="tdTargets" data-l="Stop targets"><input class="wTargets" data-k="targets" type="text" value="${escapeHtml(targetsToText(ph.targets))}"></td>
    <td class="tdBtns"><span class="rowBtns"><button class="btn" type="button" data-act="up" title="Move up"${i===0?' disabled':''}>↑</button><button class="btn" type="button" data-act="down" title="Move down"${i===count-1?' disabled':''}>↓</button><button class="btn danger" type="button" data-act="del" title="Remove phase">✕</button></span></td>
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
    renderMachineList(rows);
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
// A copy of the edited machine profile into Saved profiles (nothing is written to the machine).
async function saveEditedCopy(){
  let profile;
  try{ profile=collectEditedProfile(); }catch(err){ setEditorError(err.message); return; }
  const filename=`${slugify(profile.label)||'gaggimate-profile'}.json`;
  if(savedRows.some(r=>r.file===filename) && !await gmConfirm({title:`Overwrite ${filename}?`, confirm:'Overwrite', danger:true,
    body:'A saved profile with this file name already exists in data/profiles/generated/.'})) return;
  const copy={...profile}; delete copy.id; delete copy.selected; delete copy.favorite;
  const btn=$('editorSaveCopy'); const old=btn.textContent; btn.disabled=true; btn.textContent='Saving…';
  try{
    const r=await fetch('/api/profiles/generated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename,profile:copy})});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
    setStatus(`Copy saved as ${body.file} · see Profiles → Saved here`);
    setEditorError('');
    await refreshSavedList();
  }catch(err){
    setEditorError(`Copy failed: ${err.message}`);
  }finally{ btn.disabled=false; btn.textContent=old; }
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
$('resetAll').addEventListener('click',resetAll); $('saveGenerated').addEventListener('click',saveGenerated);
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
async function applyBeanFromLibrary(id){
  let bean;
  try {
    const res = await fetch(`/api/beans/${encodeURIComponent(id)}`);
    bean = await res.json();
    if (!res.ok) throw new Error(bean.error || `HTTP ${res.status}`);
  } catch (e) {
    $('beanTag').hidden = false;
    $('beanTag').textContent = `Could not load the bean from the coffee library: ${e.message}`;
    return;
  }
  const taken = [], missing = [];
  if (bean.base_process) { state.baseProcess = bean.base_process; state.fermentation = bean.fermentation || 'None'; taken.push('process'); }
  else missing.push('base process');
  if (Number.isInteger(bean.roast_level)) { state.rl = bean.roast_level; taken.push('roast'); } else missing.push('roast level');
  const bags = (bean.bags || []).filter(b => b.status !== 'empty');
  const bag = bags.find(b => b.status === 'open') || bags[0];
  const roastDate = bag?.roast_date || bean.roast_date;  // the bag in use, else the coffee's own date
  if (roastDate) {
    const days = Math.floor((/** @type {any} */ (new Date(new Date().toDateString())) - /** @type {any} */ (new Date(roastDate + 'T00:00:00'))) / 86400000);
    if (days >= 0) { state.ra = days < BEAN_AGE_DAYS[0] ? 0 : days <= BEAN_AGE_DAYS[1] ? 1 : 2; taken.push(`bean age (${days} d)`); }
  }
  if (+bean.brew?.dose_g) { state.dose = +bean.brew.dose_g; taken.push('dose'); }
  state.ratioTarget = +bean.brew?.ratio || recommendedRatio(state.rl, state.ra, state.baseProcess, state.fermentation);
  if (+bean.brew?.ratio) taken.push('ratio');
  state.bean = { id: bean.id, name: bean.name, roaster: bean.roaster || '' };
  applyBeanFlavourDefaults({ resetCup: true });
  applyRecommendedArchetype(false);
  populateControls(); renderAll();
  const notes = (bean.tasting_notes || []).slice(0, 6).join(', ');
  $('beanTag').hidden = false;
  $('beanTag').innerHTML = `<b>${escapeHtml(bean.name)}</b>${bean.roaster ? ` · ${escapeHtml(bean.roaster)}` : ''}${notes ? `<br>Tasting notes: ${escapeHtml(notes)}` : ''}`
    + `<br>From the coffee library: ${escapeHtml(taken.join(', ') || 'nothing usable')}.`
    + (missing.length ? ` Not set on the bean: ${escapeHtml(missing.join(', '))} — pick below.` : '');
  setStatus(`Bean ${bean.name} loaded`);
}

loadMachineProfiles();
state.beanBp=beanFlavourDefaults(state.rl,state.ra,state.baseProcess,state.fermentation); state.cupBp={...state.beanBp};
state.arch=recommendedArchetype(state.rl,state.baseProcess,state.fermentation);
populateControls();renderAll();
refreshSavedList();
const beanParam = new URLSearchParams(location.search).get('bean');
if (beanParam) applyBeanFromLibrary(beanParam);

document.addEventListener('gm-theme-changed', renderAll);
// a ⋯ / JSON menu closes after a choice or a click elsewhere
document.addEventListener('click', e => {
  document.querySelectorAll('details.menu[open]').forEach(m => { if (!m.contains(/** @type {any} */ (e.target)) || e.target.closest('.pop button')) m.open = false; });
});
