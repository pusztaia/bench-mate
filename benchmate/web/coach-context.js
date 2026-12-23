// @ts-check
// AI coach (Shots -> Insights): which shots of a coffee go to Google Gemini and what is sent about them, through this
// server (POST /api/coach, shot_coach.py), only when the user presses *Ask Gemini*. Pure functions, tested in
// tests/run-tests.mjs. Dial in this bag: the newest 3-6 shots of the bag in use (else of the coffee), each with its
// phase figures and diagnosis; Review this coffee: up to 60 shot summaries. No address, no raw samples, no curve.
import { beanForShot } from './insights-engine.js';
import { coffeeOf, profileOf, phaseFigures } from './shot-explain.js';

export const DIAL_MIN = 3, DIAL_MAX = 6, REVIEW_MAX = 60;
export const MODES = ['dial_in', 'review'];
const MAX_FINDINGS = 6;

const r1 = v => (v !== null && v !== '' && Number.isFinite(Number(v)) ? Math.round(Number(v) * 10) / 10 : null);
const text = (v, max = 300) => String(v ?? '').replace(/\s+/g, ' ').trim().slice(0, max);
const byTime = (a, b) => String(a.timestamp_iso_utc || '').localeCompare(String(b.timestamp_iso_utc || '')) || (a.id ?? 0) - (b.id ?? 0);

// The bag in use: the first open one (as inventory.js).
export const bagInUse = bean => (bean?.bags || []).find(b => b.status === 'open') || null;

// pending: picked shots whose technical score is still being worked out (scored: false) - asking now would send no
// score and make the answer look out of date as soon as the scores arrive.
const picks = (picked, source, reason) => ({ rows: picked, source, reason, enough: picked.length >= DIAL_MIN, count: picked.length,
  pending: picked.filter(r => r.scored === false).length });

/**
 * The shots to send, oldest first. Rows: the Insights rows (no deleted shots, no backflush runs). reason: 'bag' (the
 * bag in use), else why the coffee's shots stand in: 'no-open-bag', 'bag-empty-usage' (no shot recorded from it yet),
 * 'bag-shots-not-here' (its shots are not among these rows: deleted on the machine, or not synced); review: 'coffee'.
 */
export function pickShots(rows, bean, beans, mode) {
  const own = rows.filter(r => beanForShot(r, beans)?.id === bean.id).sort(byTime);
  if (mode === 'review') return picks(own.slice(-REVIEW_MAX), 'coffee', 'coffee');
  const bag = bagInUse(bean);
  const ids = new Set((bag?.usage || []).map(u => u.shot).filter(Number.isInteger));
  const ofBag = own.filter(r => ids.has(r.id));
  if (ofBag.length) return picks(ofBag.slice(-DIAL_MAX), 'bag', 'bag');
  return picks(own.slice(-DIAL_MAX), 'coffee', !bag ? 'no-open-bag' : ids.size ? 'bag-shots-not-here' : 'bag-empty-usage');
}

// One shot as an Insights row tells it: the recipe, the taste, the technical score; the profile by its file.
export function shotSummary(row) {
  const n = row.notes || {};
  const entered = r1(n.doseOut), measured = r1(row.final_weight_g);
  return {
    id: row.id, when: row.timestamp_iso_utc || null, duration_s: r1(row.duration_s),
    dose_in_g: r1(n.doseIn), yield_g: entered ?? measured, yield_measured: entered == null && measured != null,
    ratio: text(n.ratio, 20) || null, grind: text(n.grindSetting, 40) || null,
    stars_1_5: Number(row.rating) >= 1 ? Number(row.rating) : null, balance: text(n.balanceTaste, 40) || null,
    tasting_notes: text(n.notes, 300) || null,
    technical_score_0_100: Number.isFinite(row.tech_score) ? row.tech_score : null, profile: row.profile_file || null,
  };
}

// What dial-in adds per shot: its phases' figures and the app's diagnosis (no curve).
export function shotDetail(shot, d) {
  return {
    phases: phaseFigures(shot),
    diagnosis: d ? {
      technical_score_0_100: d.technicalScore ?? null, confidence: d.confidence || null, too_short: !!d.tooShort,
      recommendation: d.recommendation ? { action: text(d.recommendation.action, 200), detail: text(d.recommendation.detail, 400) } : null,
      findings: (d.findings || []).slice(0, MAX_FINDINGS).map(f => ({ severity: f.severity, title: text(f.title, 120), detail: text(f.detail, 240), phase: f.phase || null })),
    } : null,
  };
}

/** The summary for Gemini. Dial-in: rows without a detail (could not be loaded) are left out. */
export function coachContext({ mode, bean, rows, details = new Map(), profiles = new Map() }) {
  const used = mode === 'dial_in' ? rows.filter(r => details.has(r.id)) : rows;
  const coffee = coffeeOf(bean, {}) || { name: text(bean?.name, 120) };
  if (mode === 'dial_in') {
    const bag = bagInUse(bean);
    if (bag) coffee.bag = { roast_date: bag.roast_date || null, weight_g: r1(bag.weight_g), opened_at: bag.opened_at || null };
  }
  const files = [...new Set(used.map(r => r.profile_file).filter(f => f && profiles.get(f)))];
  return {
    mode, coffee,
    profiles: Object.fromEntries(files.map(f => [f, profileOf(profiles.get(f))])),
    shots: used.map(r => (mode === 'dial_in' ? { ...shotSummary(r), ...details.get(r.id) } : shotSummary(r))),
  };
}

// A short fingerprint of what the answer depends on: the mode, the shots and their rating, recipe and score. When it
// differs from the kept answer's, the panel says the shots changed since.
export function coachKey(mode, rows) {
  const basis = JSON.stringify([mode, rows.map(r => {
    const s = shotSummary(r);
    return [s.id, s.stars_1_5, s.balance, s.tasting_notes, s.dose_in_g, s.yield_g, s.ratio, s.grind, s.technical_score_0_100];
  })]);
  let h = 5381;
  for (let i = 0; i < basis.length; i++) h = ((h * 33) ^ basis.charCodeAt(i)) >>> 0;
  return h.toString(36);
}

const dateText = d => new Date(`${d}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;

// What goes, said before the first press.
/** How many profiles a set of shots used: those matched to a profile, counted by the profile's id (a profile edited since has
 *  more than one version file, and still counts once); a shot whose profile has no id counts by its file. */
export const profileCount = rows => new Set((rows || []).filter(r => r.profile_file).map(r => r.profile_id || r.profile_file)).size;

export function sentLine(mode, picked, bean, nProfiles) {
  const bag = bagInUse(bean);
  const whose = mode === 'dial_in' && picked.source === 'bag'
    ? `of the bag${bag?.roast_date ? ` roasted ${dateText(bag.roast_date)}` : ' in use'}` : 'of this coffee';
  const what = mode === 'dial_in' ? 'summaries, phase figures, diagnosis' : 'summaries';
  const profiles = nProfiles ? ` · ${plural(nProfiles, 'profile')}` : '';
  return `${plural(picked.count, 'shot')} ${whose}: ${what} · the coffee${profiles}. No address, no raw samples.`;
}
