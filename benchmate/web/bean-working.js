// @ts-check
// Beans -> What works, without the DOM: from one coffee's shots, the favourites as "good shots", where their recipe lies and how the
// execution score moves with the age of the beans. The rows are those of GET /api/insights (insights-engine.js); the card is bean-working-card.js.
// Tested by tests/run-bean-working.mjs. The execution score says how well the machine did what the profile asked, not how it tasted.
import { DAY_MS, dayKey, shotTime } from './insights-engine.js';

export const GOOD_MIN = 3;        // favourites needed before the recipe window means anything
export const IQR_FROM = 5;        // from this many favourites the window is the middle half, below it min to max
export const BUCKET_DAYS = 7;     // the age windows
export const BUCKET_MIN = 3;      // shots a window needs to be shown (and scored shots to count for the peak)
export const PEAK_BUCKETS = 3;    // windows with enough scored shots before a peak is named
export const PEAK_MARGIN = 5;     // points the best window must lead the weakest by

const num = v => { const n = typeof v === 'string' ? parseFloat(v.replace(',', '.')) : Number(v); return Number.isFinite(n) ? n : null; };
const isNum = v => /^\d+([.,]\d+)?$/.test(String(v ?? '').trim());
const mean = xs => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The p-quantile (0..1) of an ascending list, interpolated; null for an empty list. */
export function quantile(sorted, p) {
  if (!sorted.length) return null;
  const pos = (sorted.length - 1) * p, lo = Math.floor(pos), hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

const yieldOf = r => num(r.notes?.doseOut) ?? num(r.final_weight_g);
export const FIGURES = [
  { key: 'dose', label: 'Dose in', unit: 'g', digits: 1, of: r => num(r.notes?.doseIn) },
  { key: 'yield', label: 'Yield', unit: 'g', digits: 1, of: yieldOf },
  { key: 'ratio', label: 'Ratio', unit: '', digits: 2, of: r => { const d = num(r.notes?.doseIn), y = yieldOf(r); return d > 0 && y > 0 ? y / d : null; } },
  { key: 'time', label: 'Brew time', unit: 's', digits: 0, of: r => num(r.duration_s) },
  { key: 'grind', label: 'Grind setting', unit: '', digits: 1, of: r => (isNum(r.notes?.grindSetting) ? num(r.notes.grindSetting) : null) },
];
const usable = (key, v) => v != null && (key === 'grind' ? v >= 0 : v > 0);

function range(values) {
  const v = values.slice().sort((a, b) => a - b);
  if (!v.length) return null;
  return v.length >= IQR_FROM ? { lo: quantile(v, 0.25), hi: quantile(v, 0.75), n: v.length, iqr: true } : { lo: v[0], hi: v[v.length - 1], n: v.length, iqr: false };
}

function figures(sorted, good) {
  const latest = sorted[sorted.length - 1];
  return FIGURES.map(f => {
    const of = rows => rows.map(r => f.of(r)).filter(v => usable(f.key, v));
    const goodRange = range(of(good)), allRange = range(of(sorted));
    const value = latest ? f.of(latest) : null, last = usable(f.key, value) ? value : null;
    const inside = goodRange && last != null ? last >= goodRange.lo && last <= goodRange.hi : null;
    return { key: f.key, label: f.label, unit: f.unit, digits: f.digits, good: goodRange, all: allRange, last, inside };
  }).filter(f => f.good);
}

function grindWords(good) {
  const words = good.map(r => String(r.notes?.grindSetting ?? '').trim()).filter(Boolean);
  if (!words.length || words.every(isNum)) return [];
  const counts = new Map();
  words.forEach(w => counts.set(w, (counts.get(w) || 0) + 1));
  return [...counts].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([w]) => w);
}

// The days from the latest roast date not after the shot (a shot dated before every roast date has no age).
function ageDays(t, roastDays) {
  const day = dayKey(t);
  let roast = null;
  for (const d of roastDays) if (d <= day && (roast === null || d > roast)) roast = d;
  return roast === null ? null : Math.round((Date.parse(`${day}T12:00:00Z`) - Date.parse(`${roast}T12:00:00Z`)) / DAY_MS);
}

function ageModel(sorted, fav, roastDays) {
  const groups = new Map();
  let aged = 0;
  for (const r of sorted) {
    const age = ageDays(shotTime(r), roastDays);
    if (age === null || age < 0) continue;
    aged++;
    const i = Math.floor(age / BUCKET_DAYS);
    if (!groups.has(i)) groups.set(i, []);
    groups.get(i).push(r);
  }
  const buckets = [...groups].sort((a, b) => a[0] - b[0]).filter(([, rows]) => rows.length >= BUCKET_MIN).map(([i, rows]) => {
    const scores = rows.map(r => r.tech_score).filter(Number.isFinite), good = rows.filter(r => fav.has(r.file)).length;
    return { from: i * BUCKET_DAYS, to: i * BUCKET_DAYS + BUCKET_DAYS - 1, n: rows.length, scored: scores.length, meanScore: mean(scores), good, goodShare: good / rows.length };
  });
  const ranked = buckets.filter(b => b.scored >= BUCKET_MIN);
  let note = 'few', peakFrom = null;
  if (!roastDays.length) note = 'no-roast';   // no bag has a roast date; with one but no usable shots the note stays 'few'
  else if (ranked.length >= PEAK_BUCKETS) {
    const best = ranked.reduce((a, b) => (b.meanScore > a.meanScore ? b : a)), worst = ranked.reduce((a, b) => (b.meanScore < a.meanScore ? b : a));
    if (best.meanScore - worst.meanScore >= PEAK_MARGIN) { note = 'peak'; peakFrom = best.from; } else note = 'flat';
  }
  return { aged, buckets, peakFrom, note };
}

/** One coffee's rows (insights rows), the favourite file names (Set or array) and the roast dates of its bags ('YYYY-MM-DD'). */
export function analyse(rows, favorites, roastDays) {
  const fav = favorites instanceof Set ? favorites : new Set(favorites || []);
  const days = (roastDays || []).filter(d => typeof d === 'string' && ISO_DAY.test(d));
  const sorted = (rows || []).filter(r => r && shotTime(r) != null).sort((a, b) => shotTime(a) - shotTime(b));
  const good = sorted.filter(r => fav.has(r.file));
  return {
    counts: { shots: sorted.length, good: good.length, scored: sorted.filter(r => Number.isFinite(r.tech_score)).length },
    recipe: good.length >= GOOD_MIN ? { enough: true, need: GOOD_MIN, have: good.length, figures: figures(sorted, good), grindWords: grindWords(good) }
      : { enough: false, need: GOOD_MIN, have: good.length, figures: [], grindWords: [] },
    age: ageModel(sorted, fav, days),
  };
}
