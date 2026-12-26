// @ts-check
// What the shots say about a piece of gear (Inventory -> Gear): pure figures from the rows of GET /api/insights, tested in
// tests/run-tests.mjs. A shot names its basket and puck screen (notes.basket, notes.puckScreen) but not its grinder or scale.
import { coffeeLanes, shotTime } from './insights-engine.js';

const num = v => { const s = String(v ?? '').trim().replace(',', '.'); return /^\d+(\.\d+)?$/.test(s) ? Number(s) : null; };
const mean = list => (list.length ? list.reduce((a, b) => a + b, 0) / list.length : null);
const fold = s => String(s ?? '').trim().toLowerCase();
const counted = list => [...list.reduce((m, v) => m.set(v, (m.get(v) || 0) + 1), new Map())].sort((a, b) => a[0] - b[0]).map(([value, count]) => ({ value, count }));

export const NOTE_KEY = { basket: 'basket', screen: 'puckScreen' };
export const shotDoseIn = row => num(row?.notes?.doseIn);
export const shotGrind = row => num(row?.notes?.grindSetting);

/** The shots whose note names this basket or puck screen. */
export const shotsWith = (rows, item) => { const key = NOTE_KEY[item?.kind], name = fold(item?.name); return key && name ? rows.filter(r => fold(r.notes?.[key]) === name) : []; };
/** The shots whose note names no basket / puck screen. */
export const unnamed = (rows, kind) => rows.filter(r => !fold(r.notes?.[NOTE_KEY[kind]])).length;

/** { count, stars, tech, first, last } of some shots; the means null without a rated / scored one. */
export function sumUp(rows) {
  const times = rows.map(shotTime).filter(t => t != null);
  return { count: rows.length, stars: mean(rows.filter(r => Number(r.rating) >= 1).map(r => Number(r.rating))), tech: mean(rows.map(r => r.tech_score).filter(Number.isFinite)),
    first: times.length ? Math.min(...times) : null, last: times.length ? Math.max(...times) : null };
}

/** The doses used in a basket: [{ value, count, out }], `out` outside the basket's own range. */
export const doseCounts = (rows, item) => counted(rows.map(shotDoseIn).filter(v => v)).map(d => ({ ...d, out: (item.dose_max_g > 0 && d.value > item.dose_max_g) || (item.dose_min_g > 0 && d.value < item.dose_min_g) }));
/** The gram axis shared by all the baskets: a gram or two around every range and every dose; null with neither. */
export function doseAxis(rows, baskets) {
  const all = [...baskets.flatMap(b => [b.dose_min_g, b.dose_max_g, ...shotsWith(rows, b).map(shotDoseIn)])].filter(v => v > 0);
  return all.length ? [Math.floor(Math.min(...all) - 1), Math.ceil(Math.max(...all) + 1)] : null;
}

/** The coffee ground so far: { kg, shots } over the shots with a dose. */
export const ground = rows => { const doses = rows.map(shotDoseIn).filter(v => v); return { kg: doses.reduce((a, b) => a + Number(b), 0) / 1000, shots: doses.length }; };
/** Where each coffee landed on the grinder, the newest coffee first: [{ name, rows, settings: [{ value, count }] }]. */
export const grindLanes = (rows, beans) => coffeeLanes(rows.filter(r => shotGrind(r) != null), beans).filter(l => l.key).map(l => ({ name: l.name, rows: l.rows, settings: counted(l.rows.map(shotGrind)) }));
export const speeds = rows => counted(rows.map(r => num(r.notes?.grindRpm)).filter(v => v));

/** The shots that stopped by weight against the weight their profile asked for: { shots: [{ row, off, near }], near }. */
export function weightStops(rows, within = 0.5) {
  const shots = rows.filter(r => r.target_g > 0 && r.final_weight_g > 0 && shotTime(r) != null)
    .map(row => { const off = Math.round((row.final_weight_g - row.target_g) * 10) / 10; return { row, off, near: Math.abs(off) <= within }; });
  return { shots, near: shots.filter(s => s.near).length };
}
