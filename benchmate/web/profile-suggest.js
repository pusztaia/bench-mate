// @ts-check
// Profile suggestion (Profiles generator): what goes to Google Gemini about one library coffee and the generator's
// settings, through this server (POST /api/profile-suggest, profile_suggest.py), only when *Suggest with Gemini* is
// pressed; and how the answer goes back into the generator. Pure functions, tested in tests/run-tests.mjs. With 3 or
// more readable shots of the coffee (the AI coach's dial-in pick) the newest 3-6 go too; else the coffee alone.
// No address, no raw samples, no curve. The profile itself is always built by profile-engine.js.
import { pickShots, shotSummary, bagInUse } from './coach-context.js';
import { coffeeOf, profileOf, equipmentBlock } from './shot-explain.js';
export { equipmentBlock };  // the gear in use, as the suggestion and Explain this shot read it (defined in shot-explain.js)

export const MIN_SHOTS = 3, MAX_SHOTS = 6, MAX_BEAN_ADJUST = 2;
export const SETTINGS = ['arch', 'ratioTarget', 'dose', 'beanBp', 'cupBp'];

const r1 = v => Math.round(Number(v) * 10) / 10;
const r2 = v => Math.round(Number(v) * 100) / 100;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const inRange = (v, lo, hi) => (typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi ? v : null);
const axesOf = (bp, axes) => Object.fromEntries(axes.map(a => [a, r1(bp?.[a] ?? 5)]));
const num1 = v => r1(v).toFixed(1).replace(/\.0$/, '');

/** The dose as one line: the grams, the basket's range beside them when it has one, the reason; '' when the answer has no dose. */
export function doseLine(a, basket = null) {
  if (!a || !Number.isFinite(a.dose_g)) return '';
  const lo = Number(basket?.dose_min_g), hi = Number(basket?.dose_max_g);
  const range = Number.isFinite(lo) && Number.isFinite(hi) && lo > 0 && hi > 0 ? ` (${basket.name ? `${basket.name}: ` : ''}${num1(lo)}–${num1(hi)} g)` : '';
  return `${num1(a.dose_g)} g${range}${a.dose_note ? ` — ${a.dose_note}` : ''}`;
}

/** The grinder advice as one line: the grind on the grinder's own scale, the RPM, the reason; '' when there is nothing. */
export function grinderLine(g, scale = '') {
  if (!g || typeof g !== 'object') return '';
  const parts = [];
  if (Number.isFinite(g.grind_setting)) parts.push(`Grind ${num1(g.grind_setting)}${scale ? ` (scale ${scale})` : ''}`);
  if (Number.isFinite(g.rpm)) parts.push(`${g.rpm} RPM`);
  const head = parts.join(' · ');
  return head && g.note ? `${head} — ${g.note}` : head || (g.note || '');
}


/** The generator's settings now, as Gemini reads them. */
export function currentSettings(state, engine) {
  return {
    roast: engine.ROAST_LABELS[state.rl] ?? null, age: engine.AGE_LABELS[state.ra] ?? null,
    base_process: state.baseProcess, fermentation: state.fermentation,
    ratio: r2(state.ratioTarget), dose_g: r1(state.dose), archetype: state.arch,
    bean_flavour: axesOf(state.beanBp, engine.AXES), cup_flavour: axesOf(state.cupBp, engine.AXES),
  };
}

/** The coach's dial-in pick; basis 'shots' with 3 or more (a technical score still pending does not hold it up). */
export function pickForSuggestion(rows, bean, beans, maxShots = MAX_SHOTS) {
  const picked = pickShots(rows, bean, beans, 'dial_in');
  const cap = Number.isFinite(Number(maxShots)) ? Math.min(MAX_SHOTS, Math.max(MIN_SHOTS, Math.round(Number(maxShots)))) : MAX_SHOTS;  // Settings -> AI: 3 to 6
  const kept = picked.rows.slice(-cap);  // the newest
  return { ...picked, rows: kept, count: kept.length, pending: kept.filter(r => r.scored === false).length, basis: picked.enough ? 'shots' : 'bean' };
}

/** The grinder advice for a profile's description: `Grind 52.5, 650 RPM` (what is there), '' when nothing. */
export function grinderShort(g) {
  if (!g || typeof g !== 'object') return '';
  const parts = [];
  if (Number.isFinite(g.grind_setting)) parts.push(`Grind ${num1(g.grind_setting)}`);
  if (Number.isFinite(g.rpm)) parts.push(`${g.rpm} RPM`);
  return parts.join(', ');
}

/** What the server left out of the answer (a dose outside the basket, a number out of range), in one line; '' when nothing. */
export function droppedLine(answer) {
  const list = Array.isArray(answer?.dropped) ? answer.dropped.filter(x => typeof x === 'string' && x) : [];
  return list.length ? `Left out of the answer: ${list.join('; ')}.` : '';
}

/** The summary for Gemini. Rows without a detail (could not be read) are left out; under 3 left: the coffee alone. */
export function suggestContext({ bean, state, engine, rows = [], details = new Map(), profiles = new Map(), equipment = null }) {
  const used = rows.filter(r => details.has(r.id));
  const basis = used.length >= MIN_SHOTS ? 'shots' : 'bean';
  const coffee = coffeeOf(bean, {}) || { name: String(bean?.name || '') };
  const bag = bagInUse(bean);
  if (bag) coffee.bag = { roast_date: bag.roast_date || null, weight_g: bag.weight_g ?? null, opened_at: bag.opened_at || null };
  const ctx = {
    basis, coffee, current: currentSettings(state, engine),
    choices: {
      archetypes: engine.ARCHETYPES.map(a => ({ id: a.id, tag: a.tag })),
      ranked_for_this_coffee: engine.rankedArchetypes(state.rl, state.baseProcess, state.fermentation).map(a => ({ id: a.id, score: a.score })),
      axes: [...engine.AXES],
    },
  };
  if (equipment) ctx.equipment = equipment;
  if (basis === 'shots') {
    const files = [...new Set(used.map(r => r.profile_file).filter(f => f && profiles.get(f)))];
    ctx.profiles = Object.fromEntries(files.map(f => [f, profileOf(profiles.get(f))]));
    ctx.shots = used.map(r => ({ ...shotSummary(r), ...details.get(r.id) }));
  }
  return ctx;
}

/** A short fingerprint of what the answer depends on: the shots (rating, recipe) and the roaster's facts. Not the
 * technical score: the generator works none out, so one scored later on Shots would make every answer look out of date. */
export function suggestKey(bean, rows, equipment = null) {
  const b = bean || {};
  const basis = JSON.stringify([
    rows.map(r => { const s = shotSummary(r); return [s.id, s.stars_1_5, s.balance, s.tasting_notes, s.dose_in_g, s.yield_g, s.ratio, s.grind]; }),
    b.tasting_notes || [], b.brew || {}, b.roast_level ?? null, b.base_process || '', b.fermentation || '', b.process || '',
    bagInUse(b)?.roast_date || b.roast_date || '',
    ...(equipment ? [equipment] : []),
  ]);
  let h = 5381;
  for (let i = 0; i < basis.length; i++) h = ((h * 33) ^ basis.charCodeAt(i)) >>> 0;
  return h.toString(36);
}

/** The settings the answer gives, against the state now (which is not changed): unknown or out of range keeps the
 * current value; a bean adjustment is at most ±2 from the bean flavour it was asked with (askedBean, the record's
 * current.bean_flavour; else the state's), so applying twice does not stack, and the result stays within 0-10. */
export function mergeSuggestion(state, answer, engine, askedBean = null) {
  const a = answer || {};
  const beanBp = { ...state.beanBp }, cupBp = { ...state.cupBp };
  for (const axis of engine.AXES) {
    const d = inRange(a.bean_flavour_adjust?.[axis], -Infinity, Infinity);
    if (d != null) beanBp[axis] = clamp(r1((askedBean?.[axis] ?? beanBp[axis] ?? 5) + clamp(d, -MAX_BEAN_ADJUST, MAX_BEAN_ADJUST)), 0, 10);
    const c = inRange(a.cup_flavour?.[axis], 0, 10);
    if (c != null) cupBp[axis] = r1(c);
  }
  return {
    arch: engine.ARCHETYPES.some(x => x.id === a.archetype) ? a.archetype : state.arch,
    ratioTarget: inRange(a.ratio, 1, 5) ?? state.ratioTarget,
    dose: inRange(a.dose_g, 5, 30) ?? state.dose,
    beanBp, cupBp,
  };
}

export const snapshot = state => JSON.parse(JSON.stringify(Object.fromEntries(SETTINGS.map(k => [k, state[k]]))));
export const sameSettings = (a, b) => JSON.stringify(snapshot(a)) === JSON.stringify(snapshot(b));
/** Undo stays only while the generator still has exactly the applied settings. */
export const undoValid = (undo, applied, state) => !!undo && !!applied && sameSettings(applied, state);

/** The rows of the changes table: only what changes. */
export function changeRows(state, next, engine) {
  const out = [];
  const add = (label, from, to) => { if (from !== to) out.push({ label, from, to }); };
  add('Archetype', state.arch, next.arch);
  add('Ratio', `1:${Number(state.ratioTarget).toFixed(2)}`, `1:${Number(next.ratioTarget).toFixed(2)}`);
  add('Dose', `${num1(state.dose)} g`, `${num1(next.dose)} g`);
  for (const axis of engine.AXES) add(`Cup · ${axis}`, num1(state.cupBp[axis] ?? 5), num1(next.cupBp[axis] ?? 5));
  for (const axis of engine.AXES) add(`Bean · ${axis}`, num1(state.beanBp[axis] ?? 5), num1(next.beanBp[axis] ?? 5));
  return out;
}

const dateText = d => new Date(`${d}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;

/** What goes, said before the press. */
export function sentLine(picked, bean, profileCount, equipment = null) {
  const names = equipment ? [equipment.grinder && 'grinder', equipment.basket && 'basket', equipment.puck_screen && 'puck screen', equipment.scale && 'scale'].filter(Boolean) : [];
  const gear = names.length ? ` · your ${names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0]}` : '';
  const head = `The coffee (the roaster's notes and recipe) · the generator's settings${gear}`;
  if (picked.basis !== 'shots') {
    const why = picked.count ? `Only ${plural(picked.count, 'shot')} of this coffee: at least ${MIN_SHOTS} are needed to use them` : 'No shots of this coffee yet';
    return `${head}. ${why}. No address.`;
  }
  const bag = bagInUse(bean);
  const whose = picked.source === 'bag' ? `of the bag${bag?.roast_date ? ` roasted ${dateText(bag.roast_date)}` : ' in use'}` : 'of this coffee';
  const profiles = profileCount ? ` · ${plural(profileCount, 'profile')}` : '';
  return `${head} · ${plural(picked.count, 'shot')} ${whose}: summaries, phase figures, diagnosis${profiles}. No address, no raw samples.`;
}
