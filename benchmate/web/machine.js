// @ts-check
// Diagnose page (diagnose.html), health panel: the read-only machine health check (live /ws sample +
// recent synced shots) of the GaggiMate every page uses. Its address is set in Settings (the gear,
// shell.js), which fires gm-host-saved.
import { normalizeShot } from './shot-parser.js';
import { assessMachineHealth } from './machine-health-engine.js';
import { partsOf, worstPart, wayHtml, partHtml, restHtml, verdictOf, todosOf, todosHtml } from './health-view.js';
import { api } from './util.js';

const $ = id => document.getElementById(id);
const state = { serverAvailable: false, savedHost: '', report: null, cleaning: null, backups: null, part: '' };   // part: the one the reader chose

function setStatus(msg, error=false){ $('status').textContent=msg; $('status').style.color=error?'var(--gm-crit)':'var(--gm-muted)'; }


const postJson = (path, body) => api(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});

function drawPart(parts=partsOf(state.report, state.cleaning)){
  const chosen=state.part||worstPart(parts), host=$('healthPart');
  $('healthWay').innerHTML=wayHtml(parts, chosen);
  host.innerHTML=partHtml(parts.find(p=>p.id===chosen), innerWidth<=760?host.clientWidth-32:(host.clientWidth-72)*.54);
}
function draw(){
  const v=verdictOf(state.report);
  $('machineHealthScore').textContent=v.score; $('healthTitle').textContent=v.title; $('machineHealthSub').textContent=v.text;
  drawPart();
  $('healthRest').innerHTML=restHtml(state.report);
  $('todoList').innerHTML=todosHtml(todosOf(state));
}
// the button in the top row: filled until there is a result
function healthButton(){ const btn=$('healthBtn'); btn.textContent=state.report?'Check again':'Check machine health'; btn.classList.toggle('primary', !state.report); }
function renderMachineHealth(report){
  state.report=report;
  if(report) window.gmDiagnoseSum?.('health', `Checked at ${new Date().toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})}.`);   // a verdict is only worth what it says about now
  else window.gmDiagnoseSum?.('health', 'Not checked yet.');
  draw(); healthButton();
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
    renderMachineHealth({score:0,severity:'critical',tested:1,total:11,warnings:1,historyShots:0,items:[{label:'GaggiMate connection',score:0,severity:'critical',status:'Offline',detail:err.message,source:'live /ws',key:'connection'}]});
    setStatus(`Machine health check failed: ${err.message}`, true);
  }finally{
    stopTimer(); btn.disabled=false; healthButton();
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
$('healthWay').addEventListener('click', e=>{
  const b=e.target.closest('[data-part]'); if(!b) return;
  state.part=b.dataset.part; drawPart();
  $('healthWay').querySelector(`[data-part="${state.part}"]`).focus();   // the row was drawn again
});
// what the other views read (diagnose-page.js: cleaning, backup-page.js: backups) also stands here
document.addEventListener('gm-diagnose-facts', e=>{ Object.assign(state, e.detail); draw(); });
document.addEventListener('gm-diagnose-tab', e=>{ if(e.detail?.id==='health') drawPart(); });   // the chart takes the width it has when the view is open
let resized=0;
addEventListener('resize', ()=>{ clearTimeout(resized); resized=setTimeout(()=>{ if(!$('health').hidden) drawPart(); }, 150); });
renderMachineHealth(null);
init();
