// @ts-check
// Diagnose page (diagnose.html), health panel: the read-only machine health check (live /ws sample +
// recent synced shots) of the GaggiMate every page uses. Its address is set in Settings (the gear,
// shell.js), which fires gm-host-saved.
import { normalizeShot } from './shot-parser.js';
import { assessMachineHealth } from './machine-health-engine.js';
import { esc, api } from './util.js';

const $ = id => document.getElementById(id);
const state = { serverAvailable: false, savedHost: '' };

function setStatus(msg, error=false){ $('status').textContent=msg; $('status').style.color=error?'var(--gm-crit)':'var(--gm-muted)'; }


const postJson = (path, body) => api(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});

// The button sits in the empty result box until there is a result, then in the card head ("Run again").
function placeHealthButton(hasReport){
  const btn=$('healthBtn');
  if(btn.disabled) return;
  btn.textContent=hasReport?'Run again':'Check machine health';
  btn.className=hasReport?'btn':'btn primary';
  (hasReport?$('healthBtnSlot'):$('machineHealthItems')).appendChild(btn);
}

// 1.5 phase 7: where a figure comes from, in the project's provenance words: read from the machine just now (measured) or from the synced shots (observed)
function sourceTag(source){
  const live=/^live \/ws|^\/ws /.test(String(source||''));
  return live?'<span class="gm-tag" data-kind="measured" title="Read from the machine during this check">Measured</span>'
    :'<span class="gm-tag" data-kind="observed" title="From the shots synced to BenchMate, not from the machine now">Observed</span>';
}
function renderMachineHealth(report){
  const scoreEl=$('machineHealthScore'), subEl=$('machineHealthSub'), itemsEl=$('machineHealthItems');
  if(!report){
    scoreEl.textContent='–'; scoreEl.className='health-score'; subEl.textContent='Samples the machine for 8 s and looks at your recent shots.';
    $('healthBtnSlot').appendChild($('healthBtn'));  // keep the button while the box is cleared
    itemsEl.className='health-grid empty'; itemsEl.textContent='';
    placeHealthButton(false); return;
  }
  $('healthBtnSlot').appendChild($('healthBtn'));
  scoreEl.textContent=report.score==null?'–':report.score;
  scoreEl.className=`health-score ${report.severity}`;
  const at=new Date().toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'});   // when the check ran (a verdict is only worth what it says about now)
  subEl.textContent=`Checked ${at} · ${report.tested}/${report.total} tests scored · ${report.historyShots} recent shot${report.historyShots===1?'':'s'} · ${report.warnings} warning${report.warnings===1?'':'s'}`;
  placeHealthButton(true);
  // the items: anything not fine first; the state (lamp + word) leads, the score is small
  const ORDER={critical:0,warning:1,info:2,good:3};
  const items=[...report.items].sort((a,b)=>(ORDER[a.severity]??2)-(ORDER[b.severity]??2));
  const tiles=items.map(x=>`<div class="health-item ${esc(x.severity)}"><div class="health-head"><div class="health-label">${esc(x.label)}</div><div class="health-item-score" title="Score of this check">${x.score==null?'–':x.score}</div></div>`
    +`<div class="health-status">${esc(x.status)}</div><div class="health-detail">${esc(x.detail)}</div>${x.note?`<div class="health-note-item">${esc(x.note)}</div>`:''}<div class="health-source">${sourceTag(x.source)}<span>${esc(x.source)}</span></div></div>`).join('');
  // all fine: one line with every check's lamp, the tiles behind "Show details"; otherwise the tiles open
  const scored=report.items.filter(x=>x.score!=null);
  const allFine=scored.length>0&&report.items.every(x=>x.score==null||x.severity==='good');
  itemsEl.className='health-result';
  itemsEl.innerHTML=allFine
    ?`<details class="health-fold"><summary><span class="health-allfine">All ${scored.length} checks fine</span>`
      +`<span class="health-lamps">${report.items.map(x=>`<span class="health-lamp ${esc(x.severity)}" title="${esc(`${x.label}: ${x.status}`)}">${esc(x.label)}</span>`).join('')}</span>`
      +`<span class="health-more">Show details</span></summary><div class="health-grid">${tiles}</div></details>`
    :`<div class="health-grid">${tiles}</div>`;
}

// The shots and machine profiles this server has already synced (nothing is synced here).
async function recentHistory(limit=12){
  const shots=[];
  for(const row of (await api('/api/shots')).slice(-limit)){
    // ?fresh=0: the notes come from the synced copy (a dozen note reads would burden the machine)
    try{ shots.push(normalizeShot(await api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`))); }catch(_err){}
  }
  const profiles=[];
  for(const summary of await api('/api/profiles').catch(()=>[])){
    try{ profiles.push(await api(`/api/profiles/${encodeURIComponent(summary.file)}`)); }catch(_err){}
  }
  return {shots,profiles};
}

// the waiting picture of the health check: the activity indicator and the seconds left; stop(label) ends the countdown and shows the label
// (the indicator keeps turning while the shot history is read), stop() leaves the button text to the caller
function showHealthTimer(btn, seconds){
  const t0=performance.now(), spin=window.gmSpinner?gmSpinner.html():'';
  btn.innerHTML=`${spin}<span class="hc-left">Checking · ${seconds} s</span>`;
  const left=btn.querySelector('.hc-left');
  const id=setInterval(()=>{
    const done=Math.min(1,(performance.now()-t0)/(seconds*1000));
    left.textContent=done>=1?'Checking…':`Checking · ${Math.max(1,Math.ceil(seconds*(1-done)))} s`;
  },200);
  return label=>{ clearInterval(id); if(label) btn.innerHTML=`${spin}<span>${label}</span>`; };
}

async function runMachineHealth(){
  if(!state.serverAvailable){ setStatus('The health check needs the local server (server.py).', true); return; }
  const btn=$('healthBtn'); btn.disabled=true;
  const SAMPLE_S=8, stopTimer=showHealthTimer(btn, SAMPLE_S);   // a small ring that fills while the machine is sampled, with the seconds left
  document.dispatchEvent(new CustomEvent('gm-health-check', {detail:{running:true}}));
  try{
    setStatus(`Sampling ${state.savedHost} for ${SAMPLE_S} s (read-only)…`);
    const live=await postJson('/api/health/live', {sample_seconds:SAMPLE_S});
    stopTimer('Reading the shot history…');
    const history=await recentHistory(12).catch(()=>({shots:[],profiles:[]}));   // the machine answered: a failed shot read is not an offline machine
    const report=assessMachineHealth({live, shots:history.shots, profiles:history.profiles});
    renderMachineHealth(report);
    // the head says the score and the counts already: here only what to do when shots are missing
    setStatus(history.shots.length?'':'Sync shots (Shots → Viewer) for the flow, scale and temperature tests.');
  }catch(err){
    btn.disabled=false;
    renderMachineHealth({score:0,severity:'critical',tested:1,total:11,warnings:1,historyShots:0,items:[{label:'GaggiMate connection',score:0,severity:'critical',status:'Offline',detail:err.message,source:'live /ws'}]});
    setStatus(`Machine health check failed: ${err.message}`, true);
  }finally{
    stopTimer(); btn.textContent='Check machine health';
    btn.disabled=false; placeHealthButton($('machineHealthItems').className==='health-result');
    document.dispatchEvent(new CustomEvent('gm-health-check', {detail:{running:false}}));
  }
}

// a new address saved in Settings
document.addEventListener('gm-host-saved', e=>{
  state.savedHost=e.detail.host;
  renderMachineHealth(null);
  setStatus('');
});

async function init(){
  try{
    const settings=await api('/api/settings');
    state.serverAvailable=true;
    state.savedHost=settings.gaggimate_host||'';
    setStatus(settings.saved?'':`The GaggiMate's address is not saved yet (BenchMate uses ${state.savedHost} for now). Save it in Settings, the gear at the top right.`);
    // the check runs only when the button is pressed (1.5.18; 1.5 phase 7 had it start on opening): it samples the machine for 8 s and reads a dozen shots
  }catch(_err){
    setStatus('The local server is not running: start server.py to use this page.', true);
  }
}

$('healthBtn').addEventListener('click', runMachineHealth);
renderMachineHealth(null);
init();
