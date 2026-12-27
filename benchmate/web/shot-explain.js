// @ts-check
// Explain this shot (Shot viewer): the summary of one shot that goes to Google Gemini through this server
// (POST /api/shots/explain, shot_explain.py), only when the user presses the button. Pure functions, tested in
// tests/run-tests.mjs: what is sent is exactly what explainContext returns - the shot, its phases' figures, a thinned
// curve (one point a second), the app's diagnosis, the rating and notes, the coffee, the profile's phases and the gear in use now.
// No address, no names of people, no raw samples.

import { esc, weightIn } from './util.js';

const r1 = v => (Number.isFinite(Number(v)) ? Math.round(Number(v) * 10) / 10 : null);
const text = (v, max = 400) => String(v ?? '').replace(/\s+/g, ' ').trim().slice(0, max);
const MAX_CURVE = 240;   // points (4 minutes at one a second)
const MAX_FINDINGS = 12;

// One point a second (the sample nearest each whole second), rounded to a tenth.
export function thinCurve(samples, step = 1) {
  const out = [], weightOf = weightIn(samples || []);
  let next = 0;
  for (const s of samples || []) {
    if (!Number.isFinite(s.time_s) || s.time_s < next) continue;
    out.push({ t: r1(s.time_s), p: r1(s.pressure_bar), f: r1(s.pump_flow_ml_s), w: r1(weightOf(s)), c: r1(s.temperature_c) });
    next = Math.floor(s.time_s / step) * step + step;
    if (out.length >= MAX_CURVE) break;
  }
  return out;
}

// The phases as the samples show them, in order: start, length, pressure start/end/max, mean flow, weight gained,
// mean temperature, and how the phase ended (the next transition's reason, the shot's own exit for the last).
export function phaseFigures(shot) {
  const groups = [], weightOf = weightIn(shot.samples || []);
  for (const s of shot.samples || []) {
    const key = `${s.phase_number ?? '?'}|${s.phase_name || ''}`;
    if (!groups.length || groups.at(-1).key !== key) groups.push({ key, name: s.phase_name || `Phase ${s.phase_number ?? '?'}`, rows: [] });
    groups.at(-1).rows.push(s);
  }
  const transitions = shot.phase_transitions || [];
  const mean = xs => { const v = xs.filter(Number.isFinite); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  return groups.map((g, i) => {
    const rows = g.rows, first = rows[0], last = rows.at(-1);
    const ended = i + 1 < groups.length ? transitions[i + 1]?.transition_reason_name : shot.shot?.final_exit_reason_name;
    return {
      name: text(g.name, 60), start_s: r1(first.time_s), duration_s: r1(last.time_s - first.time_s),
      pressure_bar: { start: r1(first.pressure_bar), end: r1(last.pressure_bar), max: r1(Math.max(...rows.map(s => s.pressure_bar).filter(Number.isFinite))) },
      flow_ml_s_mean: r1(mean(rows.map(s => s.pump_flow_ml_s))),
      weight_g: r1(weightOf(last) - weightOf(first)),
      temperature_c_mean: r1(mean(rows.map(s => s.temperature_c))),
      ended_by: ended && ended !== 'none' ? text(ended, 40) : null,
    };
  });
}

// The coffee from the library (the shot's linked bean, else the one of that name): what a barista would ask about.
export function coffeeOf(bean, notes) {
  if (!bean) return notes?.beanType ? { name: text(notes.beanType, 120) } : null;
  const bag = (bean.bags || []).find(b => b.status === 'open') || (bean.bags || [])[0];
  const roast = bag?.roast_date || bean.roast_date;
  const ageDays = roast ? Math.floor((Date.now() - Date.parse(`${roast}T00:00:00`)) / 86400000) : null;
  return {
    name: text(bean.name, 120), roaster: text(bean.roaster, 120) || null,
    origins: (bean.origins || []).map(o => text(o.country, 60)).filter(Boolean),
    process: text(bean.process || bean.base_process, 120) || null, fermentation: text(bean.fermentation, 40) || null,
    roast: text(bean.roast, 40) || null, roast_level_0_5: Number.isInteger(bean.roast_level) ? bean.roast_level : null,
    days_since_roast: Number.isFinite(ageDays) && ageDays >= 0 ? ageDays : null,
    roaster_tasting_notes: (bean.tasting_notes || []).map(n => text(n, 40)).slice(0, 8),
    roaster_recipe: bean.brew ? { dose_g: bean.brew.dose_g ?? null, ratio: bean.brew.ratio ?? null, temperature_c: bean.brew.temperature_c ?? null, time_s: bean.brew.time_s ?? null } : null,
  };
}

// The profile's phases as written (what the machine was asked to do).
export function profileOf(profile) {
  if (!profile) return null;
  return {
    name: text(profile.label, 120), temperature_c: profile.temperature ?? null,
    phases: (profile.phases || []).slice(0, 16).map(p => ({
      name: text(p.name, 60), type: p.phase || null, duration_s: p.duration ?? null, temperature_c: p.temperature || null,
      pump: p.pump ? { target: p.pump.target || null, pressure_bar: p.pump.pressure ?? null, flow_ml_s: p.pump.flow ?? null } : null,
      stop_when: (p.targets || []).map(t => `${t.type} ${t.operator || ''} ${t.value}`.trim()).slice(0, 4),
    })),
  };
}

const EQUIPMENT_KEYS = { grinder: 'grinder', basket: 'basket', screen: 'puck_screen', scale: 'scale' };
const SAVED_FIELD = { grinder: 'grinder', basket: 'basket', screen: 'puckScreen' };   // the note fields that hold the gear a shot was pulled with; `grinder` is only passed by grind-start.js, a shot does not name its own

/** The equipment (GET /api/equipment), as Gemini reads it: only the kinds named, only their fields and notes; no id, no date. The basket and the puck screen are
 *  those the shot was saved with (`notes`: basket, puckScreen; a name that is not in Gear any more is passed as the name alone), otherwise those in use now; the grinder and the scale are those in use now. */
export function equipmentBlock(data, notes = null) {
  const items = Array.isArray(data?.items) ? data.items : [];
  const out = {};
  for (const [kind, key] of Object.entries(EQUIPMENT_KEYS)) {
    const saved = String(notes?.[SAVED_FIELD[kind]] ?? '').trim();
    const item = items.find(i => i && i.kind === kind && (saved ? i.name === saved : i.id === data?.active?.[kind]));
    if (saved && !item) { out[key] = { name: text(saved, 40) }; continue; }
    if (!item) continue;
    out[key] = Object.fromEntries(Object.entries(item).filter(([k, v]) => !['id', 'kind', 'created_at'].includes(k) && v !== '' && v != null));
  }
  return Object.keys(out).length ? out : null;
}

/** The summary of one shot for Gemini: `shot` normalized (shot-parser.js), `d` its diagnosis (diagnostic-engine.js). */
export function explainContext(shot, d, { profile = null, bean = null, equipment = null } = {}) {
  const s = shot.shot || {}, n = shot.notes || {};
  return {
    shot: {
      id: s.id, when: s.timestamp_iso_utc || null, duration_s: r1(s.duration_s), final_weight_g: r1(s.final_weight_g),
      profile: text(s.profile_name, 120), stopped_by: text(s.final_exit_reason_name, 40) || null,
    },
    rating: {
      stars_1_5: Number(n.rating) >= 1 ? Number(n.rating) : null, balance: text(n.balanceTaste, 40) || null,
      dose_in_g: r1(n.doseIn), dose_out_g: r1(n.doseOut), ratio: text(n.ratio, 20) || null, grind: text(n.grindSetting, 40) || null, grinder_rpm: n.grindRpm === '' || n.grindRpm == null ? null : r1(n.grindRpm),
      tasting_notes: text(n.notes, 600) || null,
      basket: text(n.basket, 40) || null, puck_screen: text(n.puckScreen, 40) || null,   // saved with the shot (Inventory -> Gear names)
    },
    coffee: coffeeOf(bean, n),
    equipment: equipmentBlock(equipment, n),   // the basket and the puck screen of this shot when saved with it, otherwise Inventory -> Gear as it is now (an older shot may have been pulled with other gear)
    profile: profileOf(profile),
    diagnosis: d ? {
      technical_score_0_100: d.technicalScore ?? null, confidence: d.confidence || null, too_short: !!d.tooShort,
      recommendation: d.recommendation ? { action: text(d.recommendation.action, 200), detail: text(d.recommendation.detail, 500) } : null,
      findings: (d.findings || []).slice(0, MAX_FINDINGS).map(f => ({ severity: f.severity, title: text(f.title, 120), detail: text(f.detail, 300), phase: f.phase || null })),
    } : null,
    phases: phaseFigures(shot),
    curve: thinCurve(shot.samples),
  };
}

// A short fingerprint of what the explanation depends on (the rating, notes, coffee and diagnosis): when it differs
// from the kept explanation's, the page says the notes changed since.
export function contextKey(ctx) {
  const basis = JSON.stringify([ctx.shot?.id, ctx.rating, ctx.coffee?.name, ctx.diagnosis?.technical_score_0_100, ctx.diagnosis?.recommendation?.action]);
  let h = 5381;
  for (let i = 0; i < basis.length; i++) h = ((h * 33) ^ basis.charCodeAt(i)) >>> 0;
  return h.toString(36);
}

// --- follow-up questions about an explained shot (POST /api/shots/explain/followup): the conversation and its controls
export const FOLLOWUP_MAX = 8;          // the server refuses the 9th; Ask again starts a fresh conversation
export const FOLLOWUP_MAX_CHARS = 300;
export const FOLLOWUP_QUESTIONS = ['Why?', 'What should I change first?', 'Grind, dose or profile?', 'Explain it simpler'];

/** The kept conversation, then the four buttons and the own-question field (or, after FOLLOWUP_MAX, one line).
 *  busy: this shot's question is with the AI; blocked: the explanation itself is being asked; draft: the field's text. */
export function followupHtml(rec, { busy = false, blocked = false, error = '', draft = '' } = {}) {
  const list = Array.isArray(rec?.followups) ? rec.followups.filter(f => f && typeof f === 'object') : [];
  const pairs = list.map(f => `<div class="dx-fu-pair"><div class="dx-fu-q">${esc(f.question)}</div><p class="dx-fu-a">${esc(f.answer)}</p>`
    + (f.model ? `<div class="dx-fu-by">${esc(f.model)}</div>` : '') + '</div>').join('');
  if (list.length >= FOLLOWUP_MAX) return `<div class="dx-fu">${pairs}<p class="dx-fu-limit">${FOLLOWUP_MAX} questions asked: Ask again starts a fresh explanation.</p></div>`;
  const dis = busy || blocked ? ' disabled' : '';
  const buttons = FOLLOWUP_QUESTIONS.map(q => `<button type="button" class="dx-btn dx-fu-btn" data-noicon data-dx="followup" data-q="${esc(q)}"${dis}>${esc(q)}</button>`).join('');
  const err = error && !busy ? `<p class="dx-ai-error" role="status">${esc(error)}</p>` : '';
  return `<div class="dx-fu">${pairs}<div class="dx-eyebrow">Ask about this shot</div><div class="dx-fu-btns">${buttons}</div>`
    + `<div class="dx-fu-own"><input type="text" class="dx-fu-input" id="dxFuInput" maxlength="${FOLLOWUP_MAX_CHARS}" aria-label="Your own question about this shot" placeholder="Your own question…" value="${esc(draft)}"${dis}>`
    + `<button type="button" class="dx-btn" data-dx="followup-own"${dis}>${busy ? 'Asking AI…' : 'Ask'}</button></div>${err}</div>`;
}

/** The POST body of one follow-up question: the shot, the summary built now (explainContext) and the question. */
export function followupBody(shot, context, question) {
  return { shot_id: shot.shot.id, shot_ts: shot.shot.timestamp_iso_utc || '', context, question: String(question ?? '').trim().slice(0, FOLLOWUP_MAX_CHARS) };
}
