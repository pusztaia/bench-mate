// @ts-check
// This app's diagnosis of one shot, shown under the shot in the Shot Viewer (shot-viewer.html):
// technical score, the one change to try next, the findings, the profile check, repeatability across
// shots of the same profile, and trends. The taste comes from the shot's note (the Viewer's Rating &
// notes). Profiles are matched by id, then by label, never by a "similar" profile.
import { lastShotText, recentFirst, sheetSelect, shotFacts } from './viewer/coffee-picker.js';
import { normalizeShot } from './shot-parser.js';
import { diagnoseShot, repeatabilityReport } from './diagnostic-engine.js';
import { validateProfile } from './profile-analyzer.js';
import { breakdownRows, scoreSummary } from './execution-score.js';
import { buildTrendSeries, summarizeTrend } from './trend-engine.js';
import { explainContext, contextKey, followupHtml, followupBody } from './shot-explain.js';
import { applyProposal, describeChange } from './profile-proposal.js';
import { compareSvg, diffFacts } from './profile-diff.js';
import { refRow, refNote } from './profile-ref.js';
import { TREND_LIMITS, limitValue, limitFrom, profileChoices, pickTrendShots, rowsToLoad } from './trend-filter.js';
import { esc, api } from './util.js';

const fmt = (v, d = 1, suffix = '') => (Number.isFinite(Number(v)) ? `${Number(v).toFixed(d)}${suffix}` : '–');
const norm = s => String(s ?? '').trim().toLocaleLowerCase().replace(/\s+/g, ' ');
const shotKey = s => `${s.shot.id}|${s.shot.timestamp_iso_utc || ''}`;
const cssVar = (name, fallback = 'currentColor') => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;


const findingHtml = (f, withArea = true) => `<div class="dx-finding ${esc(f.severity)}"><div class="dx-dot"></div><div>`
  + (withArea && f.area ? `<div class="dx-area">${esc(f.area)} · ${esc(f.confidence)}</div>` : '')
  + `<h4>${esc(f.title)}${f.phase ? ` · ${esc(f.phase)}` : ''}</h4><div class="dx-detail">${esc(f.detail)}</div></div></div>`;

function trendSvg(points, field, opts = {}) {
  const pts = points.filter(p => Number.isFinite(Number(p[field])));
  if (!pts.length) return '';
  const W = 240, H = 90, L = 8, R = 8, T = 8, B = 8, PW = W - L - R, PH = H - T - B;
  const n = points.length;
  const x = i => (n <= 1 ? L + PW / 2 : L + (PW * i) / (n - 1));
  const values = pts.map(p => Number(p[field]));
  const lo = opts.min ?? Math.min(...values), hi = opts.max ?? Math.max(...values), span = hi - lo || 1;
  const y = v => T + (1 - (v - lo) / span) * PH;
  const color = opts.color;
  let path = '', dots = '', zero = '';
  points.forEach((p, i) => {
    const v = Number(p[field]);
    if (!Number.isFinite(v)) return;
    path += `${path ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `;
    dots += `<circle cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="2.4" fill="${color}"/>`;
  });
  if (opts.zeroLine && lo < 0 && hi > 0) zero = `<line x1="${L}" y1="${y(0).toFixed(1)}" x2="${W - R}" y2="${y(0).toFixed(1)}" stroke="${cssVar('--gm-line')}" stroke-width="1"/>`;
  return `${zero}<path d="${path}" fill="none" stroke="${color}" stroke-width="2"/>${dots}`;
}

/** The diagnosis section; show(data) renders it into #dxHost for a shot as the Viewer loads it. */
export function createShotDiagnosis() {
  const state = {
    current: null, profile: null, profileFile: '', manualProfile: false,
    profiles: [], profileDetails: new Map(), profilesLoaded: null,
    history: new Map(),  // shot key -> normalized shot: the shots seen here, for repeatability and trends
    trendLimit: 20, trendProfile: '', shotRows: [], loadingTrend: false, message: '',
    // Explain this shot (Gemini, on request): whether it is set up, the answers kept per shot, the coffees
    ai: null, explained: new Map(), explaining: '', explainError: '', beans: null, lastDiagnosis: null,
    asking: '', askError: '', fuDraft: '',  // follow-up questions: the shot key being asked, its error, the own-question field's text
  };

  // the two profile choices' rows for the sheet (the hidden selects keep the values)
  function profileRows() {
    const facts = shotFacts(state.shotRows, r => r.profile_name);
    const select = document.querySelector('#dxHost [data-dx="profile"]');
    return recentFirst([...select.options].map(o => {
      const p = state.profiles.find(x => x.file === o.value), f = facts.get(p?.label);
      const line = p ? [p.temperature && `${p.temperature} °C`, p.weight && `${p.weight} g`, p.phases && `${p.phases} phase${p.phases === 1 ? '' : 's'}`].filter(Boolean).join(' · ') : '';
      return { value: o.value, label: o.textContent, line, right: f ? `${f.n}×` : '', last: f?.last, top: !o.value };
    }));
  }
  function trendRows() {
    const facts = shotFacts(state.shotRows, r => r.profile_name);
    return recentFirst([{ value: '', label: 'All profiles', top: true }, ...profileChoices(state.shotRows, [...state.history.values()])
      .map(c => ({ value: c.name, label: c.name, line: lastShotText(facts.get(c.name)?.last), right: String(c.count), last: facts.get(c.name)?.last }))]);
  }

  function loadProfiles() {
    state.profilesLoaded ||= api('/api/profiles').then(rows => { state.profiles = rows; }).catch(() => { state.profiles = []; });
    return state.profilesLoaded;
  }
  async function profileDetail(file) {
    if (!file) return null;
    if (!state.profileDetails.has(file)) state.profileDetails.set(file, await api(`/api/profiles/${encodeURIComponent(file)}`));
    return state.profileDetails.get(file);
  }
  function matchProfile(shot) {
    const fromServer = refRow(shot?.profile_ref, shot);  // the version the server found for this shot (also a deleted or earlier one)
    if (fromServer) {
      const ref = shot.profile_ref;  // the current version is the profile on the machine: its own row (and the select's own option)
      const live = ref.current && !ref.deleted ? state.profiles.find(p => String(p.id ?? '') === String(fromServer.id ?? '')) : null;
      return live || fromServer;
    }
    const sid = String(shot?.shot?.profile_id ?? '').trim(), sname = norm(shot?.shot?.profile_name);
    if (sid) {
      const exact = state.profiles.find(p => String(p.id ?? '').trim() === sid);
      if (exact) return exact;
    }
    if (sname) {
      const byName = state.profiles.filter(p => norm(p.label) === sname);
      if (byName.length === 1) return byName[0];
    }
    return null;
  }
  const cachedProfileFor = shot => {
    const m = matchProfile(shot);
    return m ? state.profileDetails.get(m.file) || null : null;
  };

  // Explain this shot: set up or not (once), the coffees (once), and the explanation kept for a shot (per shot)
  function loadExplainStatus() {
    state.aiLoaded ||= api('/api/explain/status').then(st => { state.ai = st; }).catch(() => { state.ai = { enabled: false }; });
    return state.aiLoaded;
  }
  // the gear in use (Inventory -> Gear), read when an explanation is asked for: it goes to the AI with the shot
  function loadEquipment() {
    state.equipmentLoaded ||= api('/api/equipment').then(e => { state.equipment = e; }).catch(() => { state.equipment = null; });
    return state.equipmentLoaded;
  }
  async function loadKeptExplanation(shot) {
    const key = shotKey(shot);
    if (state.explained.has(key)) return;
    try {
      state.explained.set(key, await api(`/api/shots/explain/${encodeURIComponent(shot.shot.id)}?ts=${encodeURIComponent(shot.shot.timestamp_iso_utc || '')}`));
    } catch { state.explained.set(key, null); }  // 404: none kept yet
  }
  function beanFor(shot) {
    const n = shot.notes || {}, beans = state.beans || [];
    return beans.find(b => n.bean_id && b.id === n.bean_id)
      || (n.beanType ? beans.filter(b => norm(b.name) === norm(n.beanType)).at(0) : null) || null;
  }
  async function explain() {
    const s = state.current, d = state.lastDiagnosis;
    if (!s || !d || state.explaining || state.asking) return;
    const key = shotKey(s);
    state.explaining = key; state.explainError = ''; state.askError = ''; render();
    try {
      state.beans ||= await api('/api/beans').catch(() => []);
      await loadEquipment();
      const context = explainContext(s, d, { profile: state.profile, bean: beanFor(s), equipment: state.equipment });
      const r = await fetch('/api/shots/explain', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ shot_id: s.shot.id, shot_ts: s.shot.timestamp_iso_utc || '', context, context_key: contextKey(context) }) });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
      state.explained.set(key, body);
    } catch (err) {
      state.explainError = err.message;
    } finally {
      state.explaining = '';
      if (state.current && shotKey(state.current) === key) {
        render();
        // a phone: the page stays where it was while the AI thinks, then the answer is brought to the top of the screen
        if (!state.explainError && state.explained.has(key) && window.matchMedia('(max-width:900px)').matches) {
          document.querySelector('#dxHost .dx-ai')?.scrollIntoView({ block: 'start', behavior: 'smooth' });
        }
      }
    }
  }
  // a follow-up question about the explained shot: the summary is built now (the notes may have changed), sent with the question
  async function askFollowup(question) {
    const s = state.current, d = state.lastDiagnosis, q = String(question ?? '').trim();
    if (!s || !d || !q || state.asking || state.explaining) return;
    const key = shotKey(s), own = q === state.fuDraft.trim();
    state.asking = key; state.askError = ''; render();
    try {
      state.beans ||= await api('/api/beans').catch(() => []);
      await loadEquipment();
      const context = explainContext(s, d, { profile: state.profile, bean: beanFor(s), equipment: state.equipment });
      const r = await fetch('/api/shots/explain/followup', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(followupBody(s, context, q)) });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.error || `${r.status} ${r.statusText}`);
      state.explained.set(key, body);
      if (own) state.fuDraft = '';
    } catch (err) {
      state.askError = err.message;
    } finally {
      state.asking = '';
      if (state.current && shotKey(state.current) === key) render();
    }
  }

  const HISTORY_MAX = 200;   // a phone tab holds the shots' samples: keep the newest ones; an 'All' trend then covers the last 200
  function remember(shot) {
    state.history.set(shotKey(shot), shot);
    for (const key of state.history.keys()) {
      if (state.history.size <= HISTORY_MAX) break;
      if (state.current && key === shotKey(state.current)) continue;
      state.history.delete(key);
    }
  }

  async function show(data) {
    let shot;
    try { shot = normalizeShot(data); } catch { return; }
    shot.profile_ref = data.profile_ref ?? null;  // normalizeShot keeps only the shot's own fields: the server's profile (version) stays
    const sameShot = state.current && shotKey(state.current) === shotKey(shot);
    remember(shot);
    state.current = shot;
    // another shot: the previous shot's AI errors and typed question do not follow it
    if (!sameShot) { state.manualProfile = false; state.message = ''; state.showDiff = false; state.explainError = ''; state.askError = ''; state.fuDraft = ''; }
    await Promise.all([loadProfiles(), loadExplainStatus(), loadShotRows()]);
    if (state.ai?.enabled) await loadKeptExplanation(shot);
    if (!sameShot) state.explainError = '';
    if (!state.manualProfile) state.profileFile = matchProfile(shot)?.file || '';
    try { state.profile = await profileDetail(state.profileFile); } catch { state.profile = null; }
    if (state.current === shot) render();
  }

  /** The library's shot list (for the profiles to choose from in Trends); a failure leaves what there is. */
  async function loadShotRows() {
    try { state.shotRows = (await api('/api/shots')).filter(r => !r.deleted); } catch { /* the loaded shots still give their profiles */ }
  }

  async function loadTrendHistory() {
    state.loadingTrend = true; state.message = 'Loading trend history…'; render();
    try {
      const rows = await api('/api/shots');
      state.shotRows = rows.filter(r => !r.deleted);
      const recent = rowsToLoad(rows, state.trendProfile, state.trendLimit);
      for (const row of recent) {
        try {
          const s = normalizeShot(await api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`));
          if (!state.history.has(shotKey(s))) remember(s);
        } catch { /* one unreadable shot does not stop the trend */ }
      }
      await Promise.all(state.profiles.map(p => profileDetail(p.file).catch(() => null)));
      state.message = `Trend history: ${recent.length} shot${recent.length === 1 ? '' : 's'} loaded.`;
    } catch (err) {
      state.message = `Trend history failed: ${err.message}`;
    } finally {
      state.loadingTrend = false;
      render();
    }
  }

  function readoutHtml(s, d) {
    const dose = Number(d.taste.doseIn), out = Number(d.taste.doseOut || s.shot.final_weight_g);
    const dot = d.technicalScore == null ? 'var(--gm-line-strong)' : d.technicalScore >= 85 ? 'var(--gm-good)' : d.technicalScore >= 65 ? 'var(--gm-warn)' : 'var(--gm-crit)';
    const m = (k, v, sub, cls = '') => `<div class="dx-metric ${cls}"><div class="dx-k">${k}</div><div class="dx-v">${v}</div><div class="dx-s">${sub}</div></div>`;
    return `<div class="dx-readout">`
      + m('Execution score', `${d.technicalScore ?? '–'}<span class="dx-score-dot" style="background:${dot}"></span>`,
        // the machine against the profile, not the taste: the stars are the taste
        d.tooShort ? 'too short to evaluate' : d.notScored ? 'not scored · utility run' : `vs. the profile, not taste · ${esc(d.confidence)}`, 'dx-score')
      + m('Final weight', fmt(s.shot.final_weight_g, 1, ' g'), d.finalTarget != null ? `profile target ${d.finalTarget.toFixed(1)} g` : 'no profile target')
      + m('Ratio', Number.isFinite(dose) && dose > 0 ? `1:${(out / dose).toFixed(2)}` : '–', Number.isFinite(dose) ? `${dose.toFixed(1)} g in` : 'dose not recorded')
      + (d.scale.noScale ? m('Scale / brew by weight', 'No scale', 'none connected · not scored')
        : m('Scale / brew by weight', d.scale.shotStartedVolumetric ? 'Active' : d.scale.connectedFraction > 0.9 ? 'Connected' : 'Check',
          `scale ${(d.scale.connectedFraction * 100).toFixed(0)}% · coast ${fmt(d.scale.coast, 1, ' g')}`))
      + `</div>`;
  }

  // Where the points went: Machine and Puck, one row per component (points lost, what was measured)
  function breakdownHtml(d) {
    if (d.notScored) return `<div class="dx-panel-head"><h3>Score breakdown</h3></div><div class="dx-empty">Not scored: this is a utility run (backflush, descale or calibration).</div>`;
    if (!d.scoreBreakdown) return `<div class="dx-panel-head"><h3>Score breakdown</h3></div><div class="dx-empty">${d.tooShort ? 'Too short to evaluate: nothing is scored.' : 'No breakdown for this shot.'}</div>`;
    const rows = breakdownRows(d.scoreBreakdown);
    const part = (group, title, held, max) => `<div class="dx-bd-group"><div class="dx-bd-title"><b>${title}</b><span>${held}/${max}</span></div>`
      + rows.filter(r => r.group === group).map(r => `<div class="dx-bd-row ${r.level}"><span class="dx-bd-label">${esc(r.label)}</span>`
        + `<span class="dx-bd-pts">${r.evaluable ? (r.lost === 0 ? '0' : '−' + r.lost) : '–'}<small>/${r.max}</small></span>`
        + `<span class="dx-bd-text">${esc(r.text)}</span></div>`).join('') + `</div>`;
    const b = d.scoreBreakdown;
    return `<div class="dx-panel-head"><h3>Score breakdown</h3><span class="dx-pill">${esc(scoreSummary(b))}</span></div>`
      + `<div class="dx-bd">${part('machine', 'Machine', b.machine, 70)}${part('puck', 'Puck', b.puck, 30)}</div>`
      + `<p class="dx-note">Each line takes points off its maximum by how long the shot spent outside its band. A line that cannot be measured takes none off, lowers the confidence and is left out of the total, so the score stays comparable with a shot that has every line.</p>`;
  }

  function profileHtml(report) {
    if (!state.profile) return `<div class="dx-empty">No matching profile among the profiles read from GaggiMate. Telemetry diagnostics remain active; pick the profile above to check it.</div>`;
    const r = report || validateProfile(state.profile);
    const body = r.findings.length ? r.findings.map(f => findingHtml(f, false)).join('')
      : findingHtml({severity: 'good', title: 'Machine profile structure looks safe', detail: 'No validator issues detected in the GaggiMate profile.'}, false);
    return `<div class="dx-panel-head"><h3>Profile check</h3><span class="dx-pill ${r.score >= 90 ? 'good' : 'warning'}">${r.score}/100</span></div>${body}`;
  }

  function repeatHtml() {
    const all = [...state.history.values()];
    const same = all.filter(s => s.shot.profile_name === state.current.shot.profile_name);
    const r = same.length >= 2 ? repeatabilityReport(same, state.profile) : null;
    if (!r || r.count < 2) return `<div class="dx-empty">Need at least two shots of this profile: open more of them, or press Load history in Trends below.</div>`;
    return `<div class="dx-repeat-grid"><div class="dx-repeat-stat"><div class="dx-k">Shots</div><b>${r.count}</b></div>`
      + `<div class="dx-repeat-stat"><div class="dx-k">Final weight</div><b>${fmt(r.finalWeightMean, 1)} ± ${fmt(r.finalWeightStd, 1)} g</b></div>`
      + `<div class="dx-repeat-stat"><div class="dx-k">Duration</div><b>${fmt(r.durationMean, 1)} ± ${fmt(r.durationStd, 1)} s</b></div></div>`
      + `<div class="dx-table-wrap"><table class="dx-table"><thead><tr><th>ID</th><th>Weight</th><th>Time</th><th>Execution</th><th>Coast</th></tr></thead><tbody>`
      + r.rows.map(x => `<tr><td>#${esc((globalThis.gmShotNo?.(x.id) ?? x.id))}</td><td>${fmt(x.finalWeight, 1, 'g')}</td><td>${fmt(x.duration, 1, 's')}</td><td>${x.score}</td><td>${fmt(x.coast, 1, 'g')}</td></tr>`).join('')
      + `</tbody></table></div>`;
  }

  function trendHtml() {
    const shots = pickTrendShots([...state.history.values()], state.trendProfile, state.trendLimit);
    const points = buildTrendSeries(shots.map(shot => ({shot, profile: cachedProfileFor(shot)})));
    const choices = profileChoices(state.shotRows, [...state.history.values()]);
    const controls = `<div class="dx-trend-controls"><select class="dx-select" data-dx="trend-profile" aria-label="Profile">`
      + `<option value="">All profiles</option>${choices.map(c => `<option value="${esc(c.name)}"${c.name === state.trendProfile ? ' selected' : ''}>${esc(c.name)} (${c.count})</option>`).join('')}`
      + `</select><select class="dx-select" data-dx="trend-limit" aria-label="Number of shots">`
      + TREND_LIMITS.map(([v, l]) => `<option value="${v}"${limitValue(state.trendLimit) === v ? ' selected' : ''}>${l}</option>`).join('')
      + `</select><button type="button" class="dx-btn" data-dx="trend-load" data-icon="history" title="Read the shots of this choice from the library, to fill the trend"${state.loadingTrend ? ' disabled' : ''}>${state.loadingTrend ? 'Loading…' : 'Load history'}</button></div>`;
    const head = `<div class="dx-panel-head"><h3>Trends</h3>${controls}</div>`;
    if (points.length < 2) return `${head}<div class="dx-trend-summary">${points.length === 1 ? 'Load at least one more shot to see a trend.' : state.trendProfile ? 'No shot of this profile loaded yet: press Load history.' : 'No shot history loaded yet.'}</div>`;
    const sum = summarizeTrend(points);
    const chart = (label, field, opts) => `<div class="dx-trend-box"><div class="dx-k">${label}</div><svg class="dx-trend-chart" viewBox="0 0 240 90" preserveAspectRatio="none">${trendSvg(points, field, opts)}</svg></div>`;
    return `${head}<div class="dx-trend-summary">${sum.count} shots · score ${esc(sum.scoreTrend)} (avg ${sum.scoreMean.toFixed(0)}/100) · thermal offset ${esc(sum.thermalTrend)} · flow tracking ${esc(sum.flowTrend)}${sum.channelingCount ? ` · ${sum.channelingCount} channeling risk flag${sum.channelingCount === 1 ? '' : 's'}` : ''}</div>`
      + `<div class="dx-trend-grid">`
      + chart('Execution score', 'technicalScore', {min: 0, max: 100, color: cssVar('--gm-flow')})
      + chart('Temperature offset', 'thermalOffsetC', {color: cssVar('--gm-temp'), zeroLine: true})
      + chart('Flow tracking error', 'flowMae', {min: 0, color: cssVar('--gm-pressure')})
      + chart('Weight vs target', 'weightDeltaG', {color: cssVar('--gm-weight'), zeroLine: true})
      + `</div><div class="dx-table-wrap"><table class="dx-table"><thead><tr><th>ID</th><th>Time</th><th>Profile</th><th>Execution</th><th>Duration</th><th>Weight Δ</th><th>Channeling</th></tr></thead><tbody>`
      + points.slice().reverse().map(p => `<tr><td>#${esc((globalThis.gmShotNo?.(p.id) ?? p.id))}</td><td>${esc(p.timestamp ? new Date(p.timestamp).toLocaleString('en-GB', {dateStyle: 'medium', timeStyle: 'short'}) : '–')}</td><td>${esc(p.profileName || '–')}</td><td>${p.technicalScore}</td><td>${fmt(p.durationS, 1, 's')}</td><td>${p.weightDeltaG != null ? fmt(p.weightDeltaG, 1, 'g') : '–'}</td><td>${p.channelingHigh ? '⚠' : '–'}</td></tr>`).join('')
      + `</tbody></table></div>`;
  }

  // The AI's profile changes: what would change (worked out on the profile as it is now), and the button that opens the copy
  // the changes are for the phases of the profile the AI was shown: with another profile picked since, they are not offered
  const sameProfile = rec => !rec?.profile_name || !state.profile || rec.profile_name === (state.profile.label || '');

  function proposalHtml(changes, rec) {
    if (!changes?.length) return '';
    if (!sameProfile(rec)) return `<p class="dx-ai-note">The answer proposes profile changes for “${esc(rec.profile_name)}”; another profile is picked above now.</p>`;
    if (!state.profile || !state.profileFile) return '<p class="dx-ai-note">The answer proposes profile changes, but this shot has no profile read from the GaggiMate to apply them to.</p>';
    const r = applyProposal(state.profile, changes);
    if (!r.applied.length) return '<p class="dx-ai-note">The answer proposes profile changes, but none applies to the profile as it is now.</p>';
    // an update is offered only for a profile that is on the machine now (not a deleted one or an earlier version of it)
    const onMachine = state.profiles.some(p => p.file === state.profileFile && p.id);
    // the picture of the difference: the profile now (dashed) and as proposed (solid), the touched phases marked (needs profile-engine.js)
    const curveOf = ps => globalThis.GaggiMateProfileEngine?.buildCurveFromJsonPhases(ps) || [];
    const before = curveOf(state.profile.phases), after = curveOf(r.profile.phases);
    const canShow = before.length > 0 && after.length > 0;
    const diff = canShow && state.showDiff
      ? `<div class="dx-diff"><div class="dx-diff-legend"><span><i class="now"></i>Now</span><span><i class="new"></i>Proposed</span><span class="dx-p"><i></i>Pressure (bar)</span><span class="dx-f"><i></i>Flow (ml/s)</span><span class="dx-band"><i></i>Changed phase</span></div>`
        + compareSvg({ before, after, phases: r.profile.phases, applied: r.applied })
        + `<dl class="dx-diff-facts">${diffFacts(before, after).map(f => `<div class="${f.changed ? 'changed' : ''}"><dt>${esc(f.label)}</dt><dd>${f.changed ? `${esc(f.from)} → <b>${esc(f.to)}</b>` : esc(f.to)} ${esc(f.unit)}</dd></div>`).join('')}</dl></div>` : '';
    return `<div class="dx-eyebrow">Proposed profile changes</div><ul class="dx-ai-proposal">${r.applied.map(a => `<li><b>${esc(describeChange(a))}</b>${a.why ? `<span>${esc(a.why)}</span>` : ''}</li>`).join('')}</ul>`
      + (r.skipped.length ? `<p class="dx-ai-note">${r.skipped.length} more ${r.skipped.length === 1 ? 'change does' : 'changes do'} not apply to this profile.</p>` : '')
      + (canShow ? `<div class="dx-ai-actions"><button type="button" class="dx-btn" data-dx="proposal-diff" aria-expanded="${state.showDiff ? 'true' : 'false'}">${state.showDiff ? 'Hide the difference' : 'Show the difference'}</button><span class="dx-ai-meta">The profile now against the proposed one.</span></div>` : '') + diff
      + `<div class="dx-ai-actions"><button type="button" class="dx-btn" data-dx="proposal">Open the proposed profile</button>`
      + (onMachine ? `<button type="button" class="dx-btn" data-dx="proposal-update">Update this profile on the GaggiMate</button>` : '')
      + `<span class="dx-ai-meta">${onMachine ? 'Both open in Profiles; nothing is saved or sent until you confirm there. The first is a copy, the second changes the profile on the machine.' : 'Opens a copy in Profiles; nothing is saved or sent. An update is offered only for a profile that is on the machine as it is.'}</span></div>`;
  }

  function openProposal(update = false) {
    const rec = state.current && state.explained.get(shotKey(state.current));
    const changes = rec?.explanation?.profile_changes;
    if (!changes?.length || !state.profileFile || !sameProfile(rec)) return;
    try {
      sessionStorage.setItem('gm-profile-proposal', JSON.stringify({ file: state.profileFile, changes, shot_id: state.current.shot?.id ?? null, update }));
    } catch {
      state.explainError = 'This browser blocks the page from passing the proposal on (a private window?). Allow site data for this page and try again.';
      render();
      return;
    }
    location.href = 'generator.html?proposal=1';
  }

  // Explain this shot: what goes to Gemini (said before the first press), the answer kept for the shot, Ask again
  function explainHtml(s, d) {
    const ai = state.ai;
    if (!ai) return '';
    const head = '<div class="dx-panel-head"><h3>AI explanation</h3><span class="dx-ai-by">Settings → AI</span></div>';
    if (!ai.enabled) return `<div class="dx-panel dx-ai">${head}<div class="dx-empty">Not set up: an AI is to be set up in Settings → AI (see Info → How it works). Nothing is sent anywhere without it.</div></div>`;
    const open = !!state.showSends;
    const infoHead = `<div class="dx-panel-head"><span class="dx-ai-title"><h3>AI explanation</h3><button type="button" class="dx-ai-info" data-dx="ai-info" aria-expanded="${open}" aria-controls="dxAiSends" aria-label="What is sent to the AI" title="What is sent to the AI">ⓘ</button></span><span class="dx-ai-by">Settings → AI</span></div>`;
    const key = shotKey(s), rec = state.explained.get(key), busy = state.explaining === key;
    const btn = label => `<button type="button" class="dx-btn ai-btn" data-dx="explain"${busy || state.asking ? ' disabled' : ''}>${busy ? 'Asking AI…' : label}</button>`;
    const sends = !open ? '' : `<div class="dx-ai-sends" id="dxAiSends"><p>Sends this shot's summary to the AI of Settings → AI (Gemini, Groq or OmniRoute, in the order set there): the diagnosis, each phase's figures, the curve (a point a second), your rating and notes (with the grind setting and grinder RPM you noted), the coffee, the profile and the grinder, basket, puck screen and scale in use now (Inventory → Gear, with their notes). A follow-up question sends the same summary, the explanation and the questions and answers so far. Nothing else, and only when you press the button.</p></div>`;
    const err = state.explainError && !busy ? `<p class="dx-ai-error" role="status">${esc(state.explainError)}</p>` : '';
    if (!rec) return `<div class="dx-panel dx-ai">${infoHead}${sends}<div class="dx-ai-actions">${btn('Explain this shot')}</div>${err}</div>`;
    const x = rec.explanation || {};
    const stale = rec.context_key && d ? rec.context_key !== contextKey(explainContext(s, d, { profile: state.profile, bean: beanFor(s), equipment: state.equipment })) : false;
    const when = rec.created_at ? new Date(rec.created_at).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '';
    return `<div class="dx-panel dx-ai">${infoHead}${sends}`
      + (x.headline ? `<div class="dx-ai-headline">${esc(x.headline)}</div>` : '')
      + (x.what_happened ? `<p>${esc(x.what_happened)}</p>` : '')
      + (x.taste_link ? `<p>${esc(x.taste_link)}</p>` : '')
      + (x.options?.length ? `<div class="dx-eyebrow">What to try, by what you want</div><ol class="dx-ai-opts">${x.options.map(o => `<li><b>If you want ${esc(o.goal)}:</b> ${esc(o.advice)}</li>`).join('')}</ol>` : '')
      + (!x.options?.length && x.try_next?.length ? `<div class="dx-eyebrow">Try next</div><ol class="dx-ai-try">${x.try_next.map(t => `<li>${esc(t)}</li>`).join('')}</ol>` : '')
      + proposalHtml(x.profile_changes, rec)
      + (x.caveat ? `<p class="dx-ai-caveat">${esc(x.caveat)}</p>` : '')
      + followupHtml(rec, { busy: state.asking === key, blocked: busy, error: state.askError, draft: state.fuDraft })
      + (stale ? '<p class="dx-ai-stale">Your rating, notes or the diagnosis changed since this was written: ask again for an up-to-date answer.</p>' : '')
      + `<div class="dx-ai-actions"><span class="dx-ai-meta">${esc(rec.model || 'Gemini')}${when ? ` · ${esc(when)}` : ''}${x.confidence ? ` · ${esc(x.confidence)} confidence` : ''} · a suggestion, not a measurement</span>${btn('Ask again')}</div>${err}</div>`;
  }

  function render() {
    const host = document.getElementById('dxHost');
    const s = state.current;
    if (!host || !s) return;
    // the taste is the shot's note; its tasting notes are the descriptors
    const d = diagnoseShot(s, state.profile, {descriptors: s.notes?.notes || ''}, [...state.history.values()]);
    state.lastDiagnosis = d;  // what Explain this shot sends
    const note = refNote(state.current?.profile_ref);
    const extra = note && state.profileFile && !state.profiles.some(p => p.file === state.profileFile)  // a deleted or earlier version of the shot's profile
      ? `<option value="${esc(state.profileFile)}" selected>${esc(state.current?.shot?.profile_name || 'Profile')} (${esc(note)})</option>` : '';
    const options = `<option value="">Auto match / telemetry only</option>` + state.profiles.map(p => `<option value="${esc(p.file)}"${p.file === state.profileFile ? ' selected' : ''}>${esc(p.label || p.file)}</option>`).join('') + extra;
    const keepY = window.scrollY;  // rebuilding the panel must not move the page (Safari has no scroll anchoring)
    host.innerHTML = `<section class="dx" aria-label="Diagnosis of this shot">
      <div class="dx-title-row"><h2>Diagnosis</h2>
        <label class="dx-profile">Profile <select class="dx-select" data-dx="profile">${options}</select></label></div>
      ${readoutHtml(s, d)}
      <div class="dx-panel">${breakdownHtml(d)}</div>
      <div class="dx-grid">
        <div class="dx-col">
          <div class="dx-panel dx-recommend"><div class="dx-eyebrow">Next shot: change one thing</div>
            <div class="dx-action">${esc(d.recommendation.action)}</div><p>${esc(d.recommendation.detail)}</p>
            ${d.recommendation.falsify ? `<p>Falsify: ${esc(d.recommendation.falsify)}</p>` : ''}<span class="dx-confidence">${esc(d.recommendation.confidence)}</span></div>
          <div class="dx-panel"><div class="dx-panel-head"><h3>Findings</h3></div>${d.findings.map(f => findingHtml(f)).join('') || '<div class="dx-empty">No findings.</div>'}</div>
        </div>
        <div class="dx-col">
          <div class="dx-panel">${profileHtml(d.profileReport)}</div>
          <div class="dx-panel"><div class="dx-panel-head"><h3>Repeatability</h3></div>${repeatHtml()}</div>
        </div>
      </div>
      <div class="dx-panel">${trendHtml()}</div>
      ${explainHtml(s, d)}
      ${state.message ? `<p class="dx-note" role="status">${esc(state.message)}</p>` : ''}
      <p class="dx-note">The taste comes from this shot's rating and notes. Diagnostic guidance is probabilistic: confirm with 2–3 repeatable shots before changing a profile for good.</p>
    </section>`;
    sheetSelect(host.querySelector('[data-dx="profile"]'), 'Profile', profileRows);
    sheetSelect(host.querySelector('[data-dx="trend-profile"]'), 'Profile', trendRows);
    if (Math.abs(window.scrollY - keepY) > 1) window.scrollTo(0, keepY);
    host.dispatchEvent(new CustomEvent('dx:rendered', { detail: { score: d.technicalScore, findings: d.findings.length, tooShort: !!d.tooShort, notScored: d.notScored || '',
      sub: d.scoreBreakdown ? scoreSummary(d.scoreBreakdown) : '', action: d.recommendation?.action || '' } }));  // (the folded card's summary line and the Viewer's result card)
  }

  // document-wide listeners of this instance: the Viewer makes ONE (viewer/main.js); a second instance would add its own set
  document.addEventListener('change', async ev => {
    const t = ev.target.closest?.('[data-dx]');
    if (!t || !document.getElementById('dxHost')?.contains(t)) return;
    if (t.dataset.dx === 'profile') {
      state.manualProfile = true;
      state.profileFile = t.value;
      try { state.profile = await profileDetail(t.value); } catch { state.profile = null; }
      render();
    } else if (t.dataset.dx === 'trend-limit') {
      state.trendLimit = limitFrom(t.value);
      render();
    } else if (t.dataset.dx === 'trend-profile') {
      state.trendProfile = t.value;
      render();
    }
  });
  document.addEventListener('click', ev => {
    const t = ev.target.closest?.('[data-dx="trend-load"]');
    if (t && document.getElementById('dxHost')?.contains(t) && !state.loadingTrend) loadTrendHistory();
    const e = ev.target.closest?.('[data-dx="explain"]');
    if (e && document.getElementById('dxHost')?.contains(e)) explain();
    const pr = ev.target.closest?.('[data-dx="proposal"]');
    if (pr && document.getElementById('dxHost')?.contains(pr)) openProposal();
    const sd = ev.target.closest?.('[data-dx="proposal-diff"]');
    if (sd && document.getElementById('dxHost')?.contains(sd)) { state.showDiff = !state.showDiff; render(); }
    const ai = ev.target.closest?.('[data-dx="ai-info"]');
    if (ai && document.getElementById('dxHost')?.contains(ai)) { state.showSends = !state.showSends; render(); document.querySelector('#dxHost [data-dx="ai-info"]')?.focus(); }
    const up = ev.target.closest?.('[data-dx="proposal-update"]');
    if (up && document.getElementById('dxHost')?.contains(up)) openProposal(true);
    const fu = ev.target.closest?.('[data-dx="followup"]');
    if (fu && document.getElementById('dxHost')?.contains(fu)) askFollowup(fu.dataset.q);
    const fo = ev.target.closest?.('[data-dx="followup-own"]');
    if (fo && document.getElementById('dxHost')?.contains(fo)) askFollowup(document.getElementById('dxFuInput')?.value);
  });
  // the own-question field: its text survives a redraw; Enter sends it
  document.addEventListener('input', ev => { if (ev.target?.id === 'dxFuInput') state.fuDraft = ev.target.value; });
  document.addEventListener('keydown', ev => {
    if (ev.target?.id !== 'dxFuInput' || ev.key !== 'Enter' || ev.isComposing) return;
    ev.preventDefault();
    askFollowup(ev.target.value);
  });
  document.addEventListener('gm-theme-changed', render);

  return { show };
}
