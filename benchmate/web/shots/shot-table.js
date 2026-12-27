// @ts-check
// The Viewer's shot list and the shot view's bar, and what other pages take from them (a shot's name, figures and shape; how rows sort, also in Analysis' table).
// Pure: the pages put the HTML in and listen to clicks (tests/run-shot-table.mjs). Rows are /api/shots rows (plus the Viewer's key and local); every text goes through esc.
import { esc, icon } from '../util.js';

const fin = v => typeof v === 'number' && Number.isFinite(v);
const one = v => (Math.round(v * 10) / 10).toFixed(1);
const dash = '–';
const keyOf = r => r.key ?? r.file;
const ratio = r => (fin(r.dose_g) && r.dose_g > 0 && fin(r.final_weight_g) && r.final_weight_g > 0 ? r.final_weight_g / r.dose_g : null);
const date = (iso, withTime) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? dash : d.toLocaleString('en-GB', withTime ? { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' } : { day: 'numeric', month: 'short' }); };
const stars = r => (r.rating > 0 ? '★'.repeat(Math.min(5, r.rating)) : '');

/** A shot's name in two lines: the coffee as the heading and the profile under it (without the coffee's name repeated); no coffee (or a test): the profile is the heading. */
export function shotName(r) {
  const profile = r.profile_name || dash, coffee = r.test ? '' : r.coffee || '';
  if (!coffee) return { title: profile, sub: '' };
  return { title: coffee, sub: profile.startsWith(`${coffee} · `) ? profile.slice(coffee.length + 3) : profile };
}

/** An execution score that asks for attention. */
export const lowScore = score => fin(score) && score < 80;

/** The figures of a shot, the score first: [{ label, value, unit?, cls? }]; a figure that is not known is a dash. Shared with the Viewer's head. */
export function shotFigures({ score, duration_s, yield_g, dose_g, grind }) {
  const g = Number(yield_g), dose = Number(dose_g), s = Number(duration_s);
  return [
    { label: 'Execution', value: score != null && fin(score) ? String(Math.round(score)) : '–', cls: `score${lowScore(score) ? ' low' : ''}`, title: 'Execution score, calculated by this app’s diagnosis' },
    { label: 'Time', value: s > 0 ? s.toFixed(1) : '–', unit: s > 0 ? 's' : '' },
    { label: 'Yield', value: g > 0 ? g.toFixed(1) : '–', unit: g > 0 ? 'g' : '' },
    { label: 'Ratio', value: g > 0 && dose > 0 ? `1:${(g / dose).toFixed(2)}` : '–' },
    { label: 'Grind', value: grind != null && grind !== '' ? String(grind) : '–' },
  ];
}
export const figuresHtml = figs => figs.map(f => `<div class="gm-fig ${f.cls || ''}"${f.title ? ` title="${esc(f.title)}"` : ''}><span>${esc(f.label)}</span><b>${esc(f.value)}${f.unit ? `<i>${esc(f.unit)}</i>` : ''}</b></div>`).join('');

/** The shot's shape from the row's `curve` ({ p: bar, w: g }, shot_list.py): the yield as a filled area, the pressure as a line. No curve (a file from the computer): an empty box of the same size. */
export function signatureHtml(r) {
  const p = r.curve?.p ?? [], w = r.curve?.w ?? [], W = 100, H = 44, n = p.length;
  if (n < 2) return '<svg class="st-sig" viewBox="0 0 100 44" aria-hidden="true"></svg>';
  const X = i => one(i / (n - 1) * W), Y = (v, max) => one(H - 1 - Math.min(v, max) / max * (H - 4)), top = Math.max(...w, 1);
  return `<svg class="st-sig" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="sig-w" d="M0 ${H}${w.map((v, i) => `L${X(i)} ${Y(v, top)}`).join('')}L${W} ${H}Z"/>`
    + `<path class="sig-p" d="M${p.map((v, i) => `${X(i)} ${Y(v, 10)}`).join('L')}"/></svg>`;
}

// sort keys: how a row is compared (null = missing, always last), which way a first click goes, and the phone menu's label
const KEYS = {
  newest: { get: r => (Number.isNaN(Date.parse(r.timestamp_iso_utc)) ? null : String(r.timestamp_iso_utc)), first: 'desc', label: 'Newest' },
  profile: { get: r => (r.profile_name || '').toLowerCase() || null, first: 'asc', label: 'Profile' },
  coffee: { get: r => (r.coffee || '').toLowerCase() || null, first: 'asc', label: 'Coffee' },
  time: { get: r => (fin(r.duration_s) ? r.duration_s : null), first: 'desc', label: 'Time' },
  yield: { get: r => (fin(r.final_weight_g) && r.final_weight_g > 0 ? r.final_weight_g : null), first: 'desc', label: 'Yield' },
  ratio: { get: ratio, first: 'desc', label: 'Ratio' },
  grind: { get: r => (r.grind != null && r.grind !== '' && Number.isFinite(Number(r.grind)) ? Number(r.grind) : null), first: 'asc', label: 'Grind' },
  score: { get: r => (fin(r.tech_score) ? r.tech_score : null), first: 'desc', label: 'Execution' },
  rating: { get: r => (r.rating > 0 ? r.rating : null), first: 'desc', label: 'Rating' },
};
/** [key, label] of every sort (the phone's #libSort, shots/navigator.js). */
export const SORTS = Object.entries(KEYS).map(([k, v]) => [k, v.label]);

export function sortRows(rows, sort, dir) {
  const k = KEYS[sort] ?? KEYS.newest, sign = dir === 'asc' ? 1 : -1;
  const newest = (a, b) => String(b.timestamp_iso_utc || '').localeCompare(String(a.timestamp_iso_utc || ''));
  return [...rows].sort((a, b) => {
    const x = k.get(a), y = k.get(b);
    if (x === null && y === null) return newest(a, b);
    if (x === null) return 1;
    if (y === null) return -1;
    const c = typeof x === 'string' ? x.localeCompare(y) : x - y;
    return c * sign || newest(a, b);
  });
}

export function nextSort(current, dir, clicked) {
  if (clicked === current) return { sort: clicked, dir: dir === 'asc' ? 'desc' : 'asc' };
  return { sort: clicked, dir: (KEYS[clicked] ?? KEYS.newest).first };
}

// the owner's mark: a test, not coffee (left out of Insights). A flask in the ♥'s line style; its lower part tinted (--ico-part, shots.css). The same drawing is the Viewer's #ntTest.
export const FLASK_SVG = icon('flask', 'gm-icon-s');
const TEST_MARK = `<span class="st-test" title="Test shot" role="img" aria-label="Test shot">${FLASK_SVG}</span>`;

// the tick sits in a label (.st-tickhit, 44 px on a finger): a tap beside the box ticks it, it never opens the shot (the pages' click handlers skip the label)
const tickBox = (r, o) => `<label class="st-tickhit"><input type="checkbox" class="st-tick" data-key="${esc(keyOf(r))}" aria-label="Select shot #${esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id)}"${o.ticked?.has(keyOf(r)) ? ' checked' : ''}></label>`;
// a test shot shows none of its note's details (coffee, dose, ratio, grind, taste): a copy without them, the measured yield stays, the row itself is not changed
const shown = r => (r.test ? { ...r, coffee: '', dose_g: null, grind: null, balance: null, taste: null } : r);

/** The Viewer's list (every width): one row per shot with its shape, time and yield, date, grind and ratio, score and stars. Sorted by date the rows stand under the coffee and
 *  profile they share with their neighbours; in any other order each row names its own coffee. opts: { sort, current, ticks, ticked, favorites (Set of files), empty (there is no shot at all) }. */
export function shotListHtml(rows, o) {
  if (!rows.length) return `<p class="st-empty">${o.empty ? 'No shots yet. Sync with the GaggiMate (at the top right) brings them here.' : 'No shot matches.'}</p>`;
  const list = rows.map(shown), grouped = o.sort === 'newest';
  const group = r => `${shotName(r).title}|${shotName(r).sub}`;
  let out = '';
  list.forEach((r, i) => {
    const { title, sub } = shotName(r), no = esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id), x = ratio(r);
    if (grouped && (!i || group(list[i - 1]) !== group(r))) {
      let n = 1;
      while (list[i + n] && group(list[i + n]) === group(r)) n++;
      out += `<li class="st-head"><h2>${esc(title)}</h2><p>${sub ? `<span>${esc(sub)}</span>` : ''}<span>${n} shot${n === 1 ? '' : 's'}</span></p></li>`;
    }
    const facts = [grouped ? '' : title, date(r.timestamp_iso_utc, true), r.grind ? `grind ${r.grind}` : '', x === null ? '' : `1:${x.toFixed(2)}`].filter(f => f && f !== dash).join(', ');
    const main = [fin(r.duration_s) && r.duration_s > 0 ? `${one(r.duration_s)} s` : '', fin(r.final_weight_g) && r.final_weight_g > 0 ? `${one(r.final_weight_g)} g` : ''].filter(Boolean).join(', ') || dash;
    const marks = (o.favorites?.has(r.file) ? '<span class="st-fav" title="Favourite" role="img" aria-label="Favourite">♥</span> ' : '') + (r.test ? TEST_MARK : r.rating > 0 ? `<span class="st-stars" role="img" aria-label="${r.rating} of 5 stars">${stars(r)}</span>` : 'not rated');
    out += `<li class="st-shot" data-key="${esc(keyOf(r))}" tabindex="0"${keyOf(r) === o.current ? ' aria-current="true"' : ''}>${o.ticks ? tickBox(r, o) : ''}${signatureHtml(r)}`
      + `<div class="st-what"><b>${esc(main)}</b><span title="#${no} · ${esc(r.profile_name || dash)}">${r.local ? '<em class="st-file">file</em> ' : ''}${esc(facts)}</span></div>`
      + `<div class="st-how"><b data-score${lowScore(r.tech_score) ? ' class="low"' : ''}>${fin(r.tech_score) ? Math.round(r.tech_score) : dash}</b><span>${marks}</span></div></li>`;
  });
  return `<ul class="st-list">${out}</ul>`;
}

export function shotBarHtml({ title, prev, next }) {
  const btn = (cls, key, label, sign) => `<button type="button" class="vw-icon ${cls}"${key ? ` data-key="${esc(key)}"` : ' disabled'} aria-label="${label}" title="${label}">${sign}</button>`;
  return `<div class="st-bar"><button type="button" class="btn st-back">‹ List</button>${title ? `<h2 class="st-title">${esc(title)}</h2>` : '<span class="st-title"></span>'}${btn('st-prev', prev, 'Previous shot', '‹')}${btn('st-next', next, 'Next shot', '›')}</div>`;
}

export function neighbours(keys, key) {
  const at = keys.indexOf(key);
  if (at < 0) return { prev: null, next: keys[0] ?? null };
  return { prev: keys[at - 1] ?? null, next: keys[at + 1] ?? null };
}

/** A click in the tick's label but not on the box: the label ticks it, and the page must not open the shot. Returns true when the click was such a one. */
export const tickAreaClick = target => !!target.closest?.('.st-tickhit') && !target.closest('.st-tick');

/** Runs redraw() (the list's innerHTML) and gives the keyboard focus back to the same tick or row (by data-key). */
export function keepFocus(root, redraw) {
  const a = document.activeElement, inside = a !== root && root.contains(a) && a.dataset.key != null;
  const sel = inside && `${a.matches('.st-tick') ? '.st-tick' : '[tabindex]'}[data-key="${CSS.escape(a.dataset.key)}"]`;
  redraw();
  if (sel) root.querySelector(sel)?.focus({ preventScroll: true });
}
