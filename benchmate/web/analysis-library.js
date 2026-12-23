// @ts-check
// The Analysis page's shot list: what a row says (pure, Node-tested). The page draws it; this module only decides the words.

const fin = v => typeof v === 'number' && Number.isFinite(v);
const clean = v => (v === null || v === undefined ? '' : String(v).trim());
const one = v => (Math.round(v * 10) / 10).toString();

const when = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); };

/** "19 g → 42.7 g": the dose in and the yield (the one entered, else the weight the machine measured); "42.7 g out" without a dose; '' without a yield. */
export function doseYield(row, notes) {
  const doseIn = Number(clean(notes?.doseIn)), doseOut = Number(clean(notes?.doseOut));
  const out = doseOut > 0 ? doseOut : fin(row?.final_weight_g) && row.final_weight_g > 0 ? row.final_weight_g : null;
  if (out === null) return '';
  return doseIn > 0 ? `${one(doseIn)} g → ${one(out)} g` : `${one(out)} g out`;
}

/**
 * The words of one list row: { title, line2 (date · duration · weight), line3 (coffee · dose → yield · grind), score, stars }.
 * `notes` are the shot's saved notes (beanType, doseIn, doseOut, grindSetting) when they are known; the taste and the ratio are not shown.
 */
export function rowLines(row, notes) {
  const r = row ?? {};
  const grind = clean(notes?.grindSetting);
  const coffee = clean(r.coffee) || clean(notes?.beanType);
  return {
    title: `#${(globalThis.gmShotNo?.(r.id) ?? r.id)} · ${clean(r.profile_name) || 'Unknown profile'}`,
    line2: [when(r.timestamp_iso_utc), fin(r.duration_s) ? `${one(r.duration_s)} s` : '', fin(r.final_weight_g) && r.final_weight_g > 0 ? `${one(r.final_weight_g)} g` : ''].filter(Boolean).join(' · '),
    line3: [coffee, doseYield(r, notes), grind ? `grind ${grind}` : ''].filter(Boolean).join(' · '),
    score: fin(r.tech_score) ? Math.round(r.tech_score) : null,
    stars: r.rating > 0 ? '★'.repeat(Math.min(5, r.rating)) : '',
  };
}

/** Is this row made with another profile than the chosen shot's (its profile name)? Nothing chosen: false. */
export const otherProfile = (row, chosenProfile) => !!clean(chosenProfile) && clean(row?.profile_name) !== clean(chosenProfile);
