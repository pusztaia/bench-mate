// @ts-check
// AI suggestion (profile-suggest.js, profile_suggest.py): Google Gemini suggests the generator's settings for the
// library coffee loaded here, only on a press; Apply loads them, Undo restores. Never writes to the machine.
import * as ps from './profile-suggest.js';

// the scale in use on Inventory -> Gear: a Bluetooth one switches "Bluetooth scale available" on (once, when the page opens; the box is still yours to change)
fetch('/api/equipment').then(r=>r.ok?r.json():null).then(g=>{
  const sc=ps.equipmentBlock(g)?.scale;
  if(sc && sc.connection==='bluetooth' && !state.hasBluetoothScale){ state.hasBluetoothScale=true; populateControls(); renderAll(); }
}).catch(()=>{});
import { shotDetail, profileCount } from './coach-context.js';
import { normalizeShot } from './shot-parser.js';
import { diagnoseShot } from './diagnostic-engine.js';

const FOLLOWUP_MAX = 8;  // profile_suggest.FOLLOWUP_MAX: the server refuses the 9th
const E = globalThis.GaggiMateProfileEngine;
const ai = { beanId: '', ready: false, bean: null, beans: [], rows: [], status: null, rec: null, asking: false, error: '', draft: '', followError: '', open: false, undo: null, applied: null };

async function api(path, options) {
  const r = await fetch(path, options);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
  return body;
}
const when = t => new Date(t).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });

async function load(id) {
  Object.assign(ai, { beanId: id, ready: false, bean: null, rec: null, error: '', draft: '', followError: '', open: false, undo: null, applied: null });
  const [status, bean, beans, insights, rec, gear, aiOverview] = await Promise.all([
    api('/api/explain/status').catch(() => ({ enabled: false, reason: 'the server did not say whether Gemini is set up.' })),
    api(`/api/beans/${encodeURIComponent(id)}`).catch(() => null),
    api('/api/beans').catch(() => []),
    api('/api/insights').catch(() => ({ shots: [] })),
    api(`/api/profile-suggest/${encodeURIComponent(id)}`).catch(() => null),  // 404: none kept yet
    api('/api/equipment').catch(() => null),  // the Gear page's setup; none read: the suggestion goes without
    api('/api/ai').catch(() => null),  // Settings -> AI: how many shots a suggestion sends at most
  ]);
  if (ai.beanId !== id) return;  // another coffee meanwhile
  Object.assign(ai, { ready: true, status, bean, beans, rows: insights.shots || [], rec, equipment: ps.equipmentBlock(gear), gearFailed: !gear, maxShots: aiOverview?.suggest_shots || 6 });
  render();
}

// Why a suggestion carries no grinder advice (so the Description cannot get it): said in the answer and after Apply
const noGrinderWhy = () => (ai.equipment?.grinder
  ? 'this suggestion was made without it or the AI left it out: press Ask again'
  : 'no grinder is in use on Inventory → Gear: choose one there, then press Ask again');

// The questions about this suggestion and the field for the next one (POST /api/profile-suggest/followup)
function followupHtml(rec) {
  const list = Array.isArray(rec.followups) ? rec.followups : [];
  const pairs = list.map(f => `<div class="aiPair"><p class="aiQ">${escapeHtml(f.question || '')}</p><p>${escapeHtml(f.answer || '')}</p>${f.changed ? '<div class="aiLine">The suggestion was changed; see it above.</div>' : ''}</div>`).join('');
  if (list.length >= FOLLOWUP_MAX) return `${pairs}<div class="aiLine">${FOLLOWUP_MAX} questions asked: Ask again starts a fresh suggestion.</div>`;
  const off = ai.asking || !ai.status?.enabled ? ' disabled' : '';
  return `${pairs}<div class="aiOwn"><input type="text" id="aiQuestion" maxlength="300" aria-label="Question or change about this suggestion" placeholder="Ask, or ask for a change…" value="${escapeHtml(ai.draft)}"${off}>`
    + `<button class="btn ai-btn" type="button" data-ai="followup"${off}>${ai.asking ? 'Asking AI…' : 'Ask'}</button></div>`
    + `<div class="aiLine">Sends the summary again, this suggestion, the questions and answers so far and your question.</div>`
    + (ai.followError ? `<div class="aiLine warn" role="alert">${escapeHtml(ai.followError)}</div>` : '');
}

function answerHtml(rec, picked) {
  const a = rec.answer;
  const next = ps.mergeSuggestion(state, a, E, rec.current?.bean_flavour);
  const rows = ps.changeRows(state, next, E);
  const stale = rec.context_key !== ps.suggestKey(ai.bean, picked.basis === 'shots' ? picked.rows : [], ai.equipment);
  const moved = JSON.stringify(rec.current) !== JSON.stringify(ps.currentSettings(state, E));
  const canUndo = ps.undoValid(ai.undo, ai.applied, state);
  const basis = rec.basis === 'shots' ? `from ${rec.shot_ids.length} shots` : 'from the coffee';
  return `<h3>${escapeHtml(a.headline)}</h3>${rows.length || canUndo ? '' : '<div class="aiLine">The settings are as it suggests.</div>'}<details${canUndo || ai.open ? ' open' : ''}><summary>Read ${rows.length ? 'and apply' : 'it'}</summary><p>${escapeHtml(a.reasoning)}</p>`
    + `<div class="aiLine">${escapeHtml(rec.model)} · ${escapeHtml(when(rec.created_at))} · ${escapeHtml(basis)} · ${escapeHtml(a.confidence)} confidence</div>`
    + (stale ? '<div class="aiLine warn">Out of date: new shots, ratings or coffee details since this suggestion.</div>' : '')
    + (moved && !canUndo ? '<div class="aiLine">Your settings changed since this suggestion; the changes below are against the settings now.</div>' : '')
    + (ps.droppedLine(a) ? `<div class="aiLine warn">${escapeHtml(ps.droppedLine(a))}</div>` : '')
    + (ps.grinderShort(a.grinder) ? '' : `<div class="aiLine">No grinder advice in this suggestion: ${escapeHtml(noGrinderWhy())}.</div>`)
    + (rows.length
      ? `<table class="aiChanges"><tbody>${rows.map(r => `<tr><td>${escapeHtml(r.label)}</td><td>${escapeHtml(r.from)} → <span class="to">${escapeHtml(r.to)}</span></td></tr>`).join('')}</tbody></table>`
      : `<div class="aiLine">${canUndo ? 'These settings are in the generator now.' : 'The generator already has these settings.'}</div>`)
    + (ps.doseLine(a, ai.equipment?.basket) ? `<p><b>Dose:</b> ${escapeHtml(ps.doseLine(a, ai.equipment?.basket))}</p>` : '')
    + (a.grind_advice ? `<p><b>Grind:</b> ${escapeHtml(a.grind_advice)}</p>` : '')
    + (ps.grinderLine(a.grinder, ai.equipment?.grinder?.grind_scale) ? `<p><b>Grinder:</b> ${escapeHtml(ps.grinderLine(a.grinder, ai.equipment?.grinder?.grind_scale))}</p>` : '')
    + (a.based_on_shots?.length ? `<div class="aiLine">Based on shots ${a.based_on_shots.map(i => `#${escapeHtml(String((globalThis.gmShotNo?.(i) ?? i)))}`).join(', ')}</div>` : '')
    + (a.caveat ? `<div class="aiLine">${escapeHtml(a.caveat)}</div>` : '')
    + `<div class="actions">${rows.length ? '<button class="btn primary" type="button" data-ai="apply">Apply</button>' : ''}`
    + `${canUndo ? '<button class="btn" type="button" data-ai="undo">Undo</button>' : ''}`
    + '<button class="btn ghost ai-btn" type="button" data-ai="ask">Ask again</button></div>'
    + followupHtml(rec) + '</details>';
}

function render() {
  const sent = $('aiSent'), ask = $('aiAsk'), answer = $('aiAnswer');
  const id = state.bean?.id || '';
  const advice = id && ai.beanId === id && ai.rec ? ps.grinderShort(ai.rec.answer?.grinder) : '';
  if (advice !== (state.grinderAdvice || '')) { state.grinderAdvice = advice; syncIdentity(); }  // the Description follows the suggestion on screen
  if (!id) {
    sent.textContent = 'Choose one of your beans above to get a suggestion from the AI (Settings → AI).';
    ask.hidden = true; $('aiPrompt').hidden = true; answer.hidden = true; $('aiMeta').textContent = ''; return;
  }
  if (ai.beanId !== id) { sent.textContent = 'Loading the coffee…'; ask.hidden = true; answer.hidden = true; load(id); return; }
  if (!ai.ready) return;
  if (!ai.bean) { sent.textContent = 'This coffee could not be read from the library.'; ask.hidden = true; answer.hidden = true; return; }
  if (ai.undo && !ps.undoValid(ai.undo, ai.applied, state)) { ai.undo = null; ai.applied = null; }  // a manual change: Undo is gone
  const picked = ps.pickForSuggestion(ai.rows, ai.bean, ai.beans, ai.maxShots);
  const profiles = profileCount(picked.rows);
  sent.textContent = !ai.status?.enabled
    ? `Not set up: ${ai.status?.reason || 'an AI is to be set up in Settings → AI.'} Nothing is sent anywhere without it.`
    : `Sends to the AI of Settings → AI (Gemini, Groq or OmniRoute, in the order set there): ${ps.sentLine(picked, ai.bean, picked.basis === 'shots' ? profiles : 0, ai.equipment)} Only when you press the button.${ai.gearFailed ? ' The Gear list could not be read, so no equipment goes.' : ''}`;
  ask.hidden = !ai.status?.enabled || !!ai.rec;
  $('aiPrompt').hidden = false;   // a coffee is on screen: its prompt can be read (and pasted into any AI), also without an AI set up
  ask.disabled = ai.asking;
  ask.textContent = ai.asking ? 'Asking AI…' : 'Suggest with AI';
  if (ai.error) $('aiMeta').textContent = ai.error;
  answer.hidden = !ai.rec;
  if (ai.rec) {
    answer.innerHTML = answerHtml(ai.rec, picked);
    answer.querySelectorAll('[data-ai="ask"]').forEach(b => { b.disabled = ai.asking || !ai.status?.enabled; b.textContent = ai.asking ? 'Asking AI…' : 'Ask again'; });
  }
}

// The summary the AI gets: the coffee, the generator's settings, its equipment and the newest shots of the coffee (read from the stored files). Suggest sends
// it; the prompt button only shows it. `unread` says how many shots could not be read (under 3 left: the coffee alone goes).
async function gatherContext(meta) {
  try { ai.maxShots = (await api('/api/ai')).suggest_shots || 6; } catch { /* the number from the page load stays */ }
  const picked = ps.pickForSuggestion(ai.rows, ai.bean, ai.beans, ai.maxShots);
  const rows = picked.basis === 'shots' ? picked.rows : [];
  try { ai.equipment = ps.equipmentBlock(await api('/api/equipment')); ai.gearFailed = false; } catch { ai.equipment = null; ai.gearFailed = true; }  // current when pressed
  const profiles = new Map(), details = new Map();
  for (const f of new Set(rows.map(r => r.profile_file).filter(Boolean))) {
    profiles.set(f, await api(`/api/profiles/${encodeURIComponent(f)}`).catch(() => null));
  }
  for (const [i, r] of rows.entries()) {
    meta.textContent = `Loading shot ${i + 1} of ${rows.length}…`;
    try {
      // the file as stored (no note read from the machine), with the rating and notes as Insights shows them
      const raw = await api(`/api/shots/${encodeURIComponent(r.file)}?raw=1`);
      raw.notes = { ...(raw.notes || {}), ...r.notes, rating: r.rating };
      const shot = normalizeShot(raw);
      details.set(r.id, shotDetail(shot, diagnoseShot(shot, profiles.get(r.profile_file) || null, {}, [])));
    } catch { /* left out: under 3 left, the coffee alone goes */ }
  }
  const unread = rows.length && details.size < rows.length ? `${details.size} of ${rows.length} shots could be read. ` : '';
  return { context: ps.suggestContext({ bean: ai.bean, state, engine: E, rows, details, profiles, equipment: ai.equipment }), rows, unread };
}

async function suggest() {
  if (ai.asking || !ai.bean) return;
  ai.asking = true; ai.error = ''; render();
  const meta = $('aiMeta'), id = ai.bean.id;
  const left = () => state.bean?.id !== id;  // another coffee chosen meanwhile: nothing of this one goes with it or shows under it
  try {
    const { context, rows, unread } = await gatherContext(meta);
    if (left()) return;
    meta.textContent = `${unread}Asking AI…`;
    const rec = await api('/api/profile-suggest', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bean_id: id, context, context_key: ps.suggestKey(ai.bean, rows, ai.equipment) }) });
    if (left()) return;
    ai.rec = rec;  // Undo (if any) stays: it still brings back the settings from before the last Apply
    ai.followError = '';
    meta.textContent = '';
  } catch (e) {
    if (!left()) ai.error = `The AI did not answer: ${e.message} Try again in a moment.`;
    meta.textContent = '';
  } finally {
    if (left()) meta.textContent = '';
    ai.asking = false; render();
  }
}

async function followup() {
  const question = ai.draft.trim();
  if (ai.asking || !ai.bean || !question) return;
  ai.asking = true; ai.open = true; ai.followError = ''; ai.error = ''; render();
  const meta = $('aiMeta'), id = ai.bean.id;
  const left = () => state.bean?.id !== id;
  try {
    const { context, rows } = await gatherContext(meta);
    if (left()) return;
    meta.textContent = 'Asking AI…';
    const rec = await api('/api/profile-suggest/followup', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bean_id: id, context, question, context_key: ps.suggestKey(ai.bean, rows, ai.equipment) }) });
    if (!left()) { ai.rec = rec; ai.draft = ''; }
  } catch (e) {
    if (!left()) ai.followError = `The AI did not answer: ${e.message} Try again in a moment.`;
  } finally {
    meta.textContent = ''; ai.asking = false; render();
  }
}

// The prompt button: the text the AI would get (the server's instruction, then the summary as Suggest would send it), to read and copy. Nothing is sent.
async function showPrompt() {
  if (ai.asking || !ai.bean) return;
  const meta = $('aiMeta'), btn = $('aiPrompt');
  btn.disabled = true; ai.error = '';
  try {
    const { context, unread } = await gatherContext(meta);
    const { instruction } = await api('/api/profile-suggest/prompt');
    const data = JSON.stringify(context);
    $('aiPromptText').value = `${instruction}\n\nInput (JSON):\n${data}`;
    $('aiPromptMeta').textContent = `${unread}The instruction, then the summary of this coffee (${Math.max(1, Math.round(data.length / 1024))} KB). Nothing was sent.`;
    $('aiPromptStatus').textContent = '';
    $('aiPromptDialog').showModal();
    $('aiPromptText').scrollTop = 0;
    meta.textContent = '';
  } catch (e) {
    meta.textContent = `The prompt could not be prepared: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

async function copyPrompt() {
  const box = $('aiPromptText'), say = t => { $('aiPromptStatus').textContent = t; };
  try {
    await navigator.clipboard.writeText(box.value);
    say('Copied.');
  } catch {
    box.focus(); box.select();   // no clipboard API (a page on plain http): the old way, else the text stays selected for Ctrl+C
    say(document.execCommand && document.execCommand('copy') ? 'Copied.' : 'Select the text and copy it (Ctrl+C).');
  }
}

function apply() {
  const rec = ai.rec;
  if (!rec) return;
  ai.undo = { ...ps.snapshot(state), suggestedBy: state.suggestedBy || '' };
  Object.assign(state, ps.mergeSuggestion(state, rec.answer, E, rec.current?.bean_flavour));
  state.suggestedBy = `AI: ${(/ \((Groq|OmniRoute)\)$/.exec(rec.model || '') || [0, 'Gemini'])[1]}, ${new Date(rec.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}`;
  ai.applied = ps.snapshot(state);
  populateControls(); renderAll();
  setStatus(`Suggestion applied${ps.grinderShort(rec.answer?.grinder) ? '' : ' · no grinder advice in it (' + noGrinderWhy() + ')'} · Undo restores your settings`);
}

function undo() {
  if (!ps.undoValid(ai.undo, ai.applied, state)) return;
  Object.assign(state, ai.undo);
  ai.undo = null; ai.applied = null;
  populateControls(); renderAll();
  setStatus('Your settings are back');
}

$('aiAsk').addEventListener('click', suggest);
$('aiPrompt').addEventListener('click', showPrompt);
$('aiPromptCopy').addEventListener('click', copyPrompt);
$('aiPromptClose').addEventListener('click', () => $('aiPromptDialog').close());
$('aiAnswer').addEventListener('click', e => {
  const act = e.target.closest('button[data-ai]')?.dataset.ai;
  if (act === 'apply') apply();
  else if (act === 'undo') undo();
  else if (act === 'ask') suggest();
  else if (act === 'followup') followup();
});
$('aiAnswer').addEventListener('input', e => { if (e.target.id === 'aiQuestion') ai.draft = e.target.value; });
$('aiAnswer').addEventListener('keydown', e => { if (e.target.id === 'aiQuestion' && e.key === 'Enter' && !e.isComposing) followup(); });
$('aiAnswer').addEventListener('toggle', e => { if (e.target.isConnected) ai.open = e.target.open; }, true);
window.gmSuggestRender = render;
render();
