// @ts-check
// The Shots pages' list view and the shot view's bar (2026-11-27, docs/superpowers/specs/2026-11-27-shots-table-layout-design.md): which columns a
// width shows, how the rows sort, the table (wide, mid) or the cards (phone) as HTML, and the bar above one shot. Pure: the pages put the HTML in and
// listen to clicks (tests/run-shot-table.mjs). Rows are /api/shots rows (plus the Viewer's key and local); every text goes through esc.
import { esc, icon } from '../util.js';

const fin = v => typeof v === 'number' && Number.isFinite(v);
const one = v => (Math.round(v * 10) / 10).toFixed(1);
const dash = '–';
const keyOf = r => r.key ?? r.file;
const ratio = r => (fin(r.dose_g) && r.dose_g > 0 && fin(r.final_weight_g) && r.final_weight_g > 0 ? r.final_weight_g / r.dose_g : null);
const date = (iso, withTime) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? dash : d.toLocaleString('en-GB', withTime ? { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' } : { day: 'numeric', month: 'short' }); };
const taste = r => [r.balance, r.taste].filter(Boolean).join(' · ');
const stars = r => (r.rating > 0 ? '★'.repeat(Math.min(5, r.rating)) : '');
const doseYield = r => (fin(r.final_weight_g) && r.final_weight_g > 0 ? `${fin(r.dose_g) && r.dose_g > 0 ? `${Math.round(r.dose_g * 10) / 10} → ` : ''}${one(r.final_weight_g)} g` : dash);

/** A shot's name in two lines: the coffee as the heading and the profile under it (without the coffee's name repeated); no coffee (or a test): the profile is the heading. */
export function shotName(r) {
  const profile = r.profile_name || dash, coffee = r.test ? '' : r.coffee || '';
  if (!coffee) return { title: profile, sub: '' };
  return { title: coffee, sub: profile.startsWith(`${coffee} · `) ? profile.slice(coffee.length + 3) : profile };
}

/** A technical score that asks for attention. */
export const lowScore = score => fin(score) && score < 80;

/** The figures of a shot, the score first: [{ label, value, unit?, cls? }]; a figure that is not known is a dash. Shared with the Viewer's head. */
export function shotFigures({ score, duration_s, yield_g, dose_g, grind }) {
  const g = Number(yield_g), dose = Number(dose_g), s = Number(duration_s);
  return [
    { label: 'Score', value: score != null && fin(score) ? String(Math.round(score)) : '–', cls: `score${lowScore(score) ? ' low' : ''}`, title: 'Technical score, calculated by this app’s diagnosis' },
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

export const widthClass = px => (px >= 1180 ? 'wide' : px >= 761 ? 'mid' : 'phone');

// sort keys: how a row is compared (null = missing, always last), which way a first click goes, and the phone menu's label
const KEYS = {
  newest: { get: r => (Number.isNaN(Date.parse(r.timestamp_iso_utc)) ? null : String(r.timestamp_iso_utc)), first: 'desc', label: 'Newest' },
  profile: { get: r => (r.profile_name || '').toLowerCase() || null, first: 'asc', label: 'Profile' },
  coffee: { get: r => (r.coffee || '').toLowerCase() || null, first: 'asc', label: 'Coffee' },
  time: { get: r => (fin(r.duration_s) ? r.duration_s : null), first: 'desc', label: 'Time' },
  yield: { get: r => (fin(r.final_weight_g) && r.final_weight_g > 0 ? r.final_weight_g : null), first: 'desc', label: 'Yield' },
  ratio: { get: ratio, first: 'desc', label: 'Ratio' },
  grind: { get: r => (r.grind != null && r.grind !== '' && Number.isFinite(Number(r.grind)) ? Number(r.grind) : null), first: 'asc', label: 'Grind' },
  score: { get: r => (fin(r.tech_score) ? r.tech_score : null), first: 'desc', label: 'Score' },
  rating: { get: r => (r.rating > 0 ? r.rating : null), first: 'desc', label: 'Rating' },
};
/** [key, label] of every sort (the phone's #libSort, shots/navigator.js). */
export const SORTS = Object.entries(KEYS).map(([k, v]) => [k, v.label]);

export const COLUMNS = {
  wide: [
    { id: 'id', label: '#', sort: 'newest', cls: 'num' }, { id: 'date', label: 'Date', sort: 'newest' }, { id: 'profile', label: 'Profile', sort: 'profile', cls: 'cut' },
    { id: 'coffee', label: 'Coffee', sort: 'coffee', cls: 'cut' }, { id: 'time', label: 'Time', sort: 'time', cls: 'num' }, { id: 'doseYield', label: 'Dose → yield', sort: 'yield', cls: 'num' },
    { id: 'ratio', label: 'Ratio', sort: 'ratio', cls: 'num' }, { id: 'grind', label: 'Grind', sort: 'grind', cls: 'num' }, { id: 'taste', label: 'Taste', sort: null, cls: 'cut wide-cut' },
    { id: 'score', label: 'Score', sort: 'score', cls: 'num' }, { id: 'stars', label: '★', name: 'Rating', sort: 'rating' }, { id: 'fav', label: '♥', name: 'Favourite', sort: null },
  ],
  mid: [
    { id: 'id', label: '#', sort: 'newest', cls: 'num' }, { id: 'dateShort', label: 'Date', sort: 'newest' }, { id: 'profileCoffee', label: 'Profile · coffee', sort: 'profile', cls: 'cut' },
    { id: 'time', label: 'Time', sort: 'time', cls: 'num' }, { id: 'yield', label: 'Yield', sort: 'yield', cls: 'num' }, { id: 'ratio', label: 'Ratio', sort: 'ratio', cls: 'num' },
    { id: 'starsFav', label: '★ ♥', name: 'Rating and favourite', sort: 'rating' },
  ],
};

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

/** The order said after the count when no heading of this width shows it (" · by grind ▲"), else ''. The phone: its menu shows it. */
export function sortNote(cls, sort, dir) {
  if (!COLUMNS[cls] || COLUMNS[cls].some(c => c.sort === sort)) return '';
  return ` · by ${(KEYS[sort] ?? KEYS.newest).label.toLowerCase()} ${dir === 'asc' ? '▲' : '▼'}`;
}

export function nextSort(current, dir, clicked) {
  if (clicked === current) return { sort: clicked, dir: dir === 'asc' ? 'desc' : 'asc' };
  return { sort: clicked, dir: (KEYS[clicked] ?? KEYS.newest).first };
}

// the owner's mark: a test, not coffee (left out of Insights). A flask in the ♥'s line style; its lower part tinted (--ico-part, shots.css). The same drawing is the Viewer's #ntTest.
export const FLASK_SVG = icon('flask', 'gm-icon-s');
const TEST_MARK = `<span class="st-test" title="Test shot" role="img" aria-label="Test shot">${FLASK_SVG}</span>`;

function cell(col, r, o) {
  const fav = [o.favorites?.has(r.file) ? '<span class="st-fav" title="Favourite">♥</span>' : '', r.test ? TEST_MARK : ''].filter(Boolean).join(' ');
  switch (col.id) {
    case 'id': return `#${esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id)}${r.local ? ' <em class="st-file">file</em>' : ''}`;
    case 'date': return esc(date(r.timestamp_iso_utc, true));
    case 'dateShort': return esc(date(r.timestamp_iso_utc, false));
    case 'profile': return esc(r.profile_name || dash);
    case 'coffee': return esc(r.coffee || dash);
    case 'profileCoffee': return `${esc(r.profile_name || dash)}${r.coffee ? `<small>${esc(r.coffee)}</small>` : ''}`;
    case 'time': return fin(r.duration_s) && r.duration_s > 0 ? `${one(r.duration_s)} s` : dash;
    case 'doseYield': return esc(doseYield(r));
    case 'yield': return fin(r.final_weight_g) && r.final_weight_g > 0 ? `${one(r.final_weight_g)} g` : dash;
    case 'ratio': { const x = ratio(r); return x === null ? dash : `1:${x.toFixed(2)}`; }
    case 'grind': return esc(r.grind || dash);
    case 'taste': { const t = taste(r); return t ? `<span title="${esc(t)}">${esc(t)}</span>` : dash; }
    case 'score': return fin(r.tech_score) ? String(Math.round(r.tech_score)) : dash;
    case 'stars': return stars(r) || dash;
    case 'fav': return fav;
    case 'starsFav': return [stars(r), fav].filter(Boolean).join(' ') || dash;
    default: return dash;
  }
}

// the tick sits in a label (.st-tickhit, 44 px on a finger): a tap beside the box ticks it, it never opens the shot (the pages' click handlers skip the label)
const tickBox = (r, o) => `<label class="st-tickhit"><input type="checkbox" class="st-tick" data-key="${esc(keyOf(r))}" aria-label="Select shot #${esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id)}"${o.ticked?.has(keyOf(r)) ? ' checked' : ''}></label>`;
const lead = (r, o) => (o.ticks ? `<td class="st-tickcell">${tickBox(r, o)}</td>` : '');
const tail = (r, o) => (o.pins ? `<td class="st-pincell"><button type="button" class="st-pin" data-key="${esc(keyOf(r))}" aria-pressed="${o.pins.has(keyOf(r))}" aria-label="${o.pins.has(keyOf(r)) ? 'Unpin' : 'Pin'} shot #${esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id)}">${o.pins.has(keyOf(r)) ? '★' : '☆'}</button></td>` : '');

/** opts: { cls ('wide'|'mid'|'phone'), sort, dir, current (key), ticks (bool), ticked (Set), pins (Set|undefined: no pin column), favorites (Set of files), dim (row -> bool),
 *  groups ([{ caption, rows }] instead of rows: one table with a caption row per group that has rows, as Analysis' Pinned / All shots) } */
// a test shot shows none of its note's details (coffee, dose, ratio, grind, taste): a copy without them, the measured yield stays, the row itself is not changed
const shown = r => (r.test ? { ...r, coffee: '', dose_g: null, grind: null, balance: null, taste: null } : r);

export function listHtml(rows, o) {
  const groups = (o.groups ?? [{ caption: '', rows }]).map(g => ({ ...g, rows: g.rows.map(shown) })).filter(g => g.rows.length);
  if (!groups.length) return '<p class="st-empty">No shot matches.</p>';
  const attrs = r => `${o.dim?.(r) ? ' dim' : ''}" data-key="${esc(keyOf(r))}" tabindex="0"${keyOf(r) === o.current ? ' aria-current="true"' : ''}`;
  if (o.cls === 'phone') {
    return `<ul class="st-cards">${groups.map(g => (g.caption ? `<li class="st-group">${esc(g.caption)}</li>` : '') + g.rows.map(r => {
      const fav = (o.favorites?.has(r.file) ? ' <span class="st-fav">♥</span>' : '') + (r.test ? ` ${TEST_MARK}` : '');
      const l3 = [fin(r.duration_s) && r.duration_s > 0 ? `${one(r.duration_s)} s` : '', doseYield(r) === dash ? '' : doseYield(r), ratio(r) === null ? '' : `1:${ratio(r).toFixed(2)}`, r.grind ? `grind ${r.grind}` : ''].filter(Boolean).join(' · ');
      return `<li class="st-card${attrs(r)}>${o.ticks ? tickBox(r, o) : ''}`
        + `<div class="st-c1"><b>#${esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id)} · ${esc(r.profile_name || dash)}${r.local ? ' <em class="st-file">file</em>' : ''}</b><span class="st-stars">${stars(r)}${fav}</span></div>`
        + `<div class="st-c2">${esc([r.coffee, date(r.timestamp_iso_utc, true)].filter(Boolean).join(' · '))}</div><div class="st-c3">${esc(l3)}</div>`
        + `${o.pins ? `<button type="button" class="st-pin" data-key="${esc(keyOf(r))}" aria-pressed="${o.pins.has(keyOf(r))}" aria-label="${o.pins.has(keyOf(r)) ? 'Unpin' : 'Pin'} shot #${esc(r.local ? r.id : globalThis.gmShotNo?.(r.id) ?? r.id)}">${o.pins.has(keyOf(r)) ? '★' : '☆'}</button>` : ''}</li>`;
    }).join('')).join('')}</ul>`;
  }
  const cols = COLUMNS[o.cls] ?? COLUMNS.wide;
  let marked = false;   // # and Date share the newest sort: only the first of them shows the direction
  const head = cols.map(c => {
    const on = !!c.sort && c.sort === o.sort && !marked;
    if (on) marked = true;
    const aria = on ? ` aria-sort="${o.dir === 'asc' ? 'ascending' : 'descending'}"` : '';
    const named = c.name ? ` aria-label="${esc(c.name)}"` : '';   // a symbol heading (★, ♥) gets a spoken name; the th's aria-sort tells the direction
    const plain = c.name ? `<span aria-hidden="true">${esc(c.label)}</span><span class="sr-only">${esc(c.name)}</span>` : esc(c.label);
    return `<th scope="col" class="${c.cls || ''}"${aria}>${c.sort ? `<button type="button" class="st-sort" data-sort="${c.sort}"${named}>${esc(c.label)}${on ? (o.dir === 'asc' ? ' ▲' : ' ▼') : ''}</button>` : plain}</th>`;
  }).join('');
  return `<table class="st st-${o.cls}"><thead><tr>${o.ticks ? '<th scope="col" class="st-tickcell"><span class="sr-only">Select</span></th>' : ''}${head}${o.pins ? '<th scope="col" class="st-pincell"><span class="sr-only">Pin</span></th>' : ''}</tr></thead>`
    + `<tbody>${groups.map(g => (g.caption ? `<tr class="st-group"><th scope="rowgroup" colspan="${cols.length + (o.ticks ? 1 : 0) + (o.pins ? 1 : 0)}">${esc(g.caption)}</th></tr>` : '')
      + g.rows.map(r => `<tr class="st-row${attrs(r)}>${lead(r, o)}${cols.map(c => `<td class="${c.cls || ''}"${c.id === 'score' ? ' data-score' : ''}>${cell(c, r, o)}</td>`).join('')}${tail(r, o)}</tr>`).join('')).join('')}</tbody></table>`;
}

/** The Viewer's list (every width): one row per shot with its shape, time and yield, date, grind and ratio, score and stars. Sorted by date the rows stand under the coffee and
 *  profile they share with their neighbours; in any other order each row names its own coffee. opts: { sort, current, ticks, ticked, favorites } as in listHtml. */
export function shotListHtml(rows, o) {
  if (!rows.length) return '<p class="st-empty">No shot matches.</p>';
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

/** A click in the tick's area (the label or the rest of its table cell) but not on the box: the box is ticked instead (the label does that itself), and
 *  the page must not open the shot. Returns true when the click was such a one. */
export function tickAreaClick(target) {
  const area = target.closest?.('.st-tickcell, .st-tickhit');
  if (!area || target.closest('.st-tick')) return false;
  if (!target.closest('.st-tickhit')) area.querySelector('.st-tick')?.click();
  return true;
}

/** Runs redraw() (the list's innerHTML) and gives the keyboard focus back to the same tick, pin, row (by data-key) or heading (by its place: # and Date share a sort). */
export function keepFocus(root, redraw) {
  const a = document.activeElement, heads = () => [...root.querySelectorAll('.st-sort')];
  const inside = a !== root && root.contains(a), head = inside && a.matches('.st-sort') ? heads().indexOf(a) : -1;
  const kind = !inside || head >= 0 || a.dataset.key == null ? null : a.matches('.st-tick') ? '.st-tick' : a.matches('.st-pin') ? '.st-pin' : '[tabindex]';
  const sel = kind && `${kind}[data-key="${CSS.escape(a.dataset.key)}"]`;
  redraw();
  (head >= 0 ? heads()[head] : sel ? root.querySelector(sel) : null)?.focus({ preventScroll: true });
}

export function tick(ticked, key, max) {
  const out = new Set(ticked);
  if (out.has(key)) { out.delete(key); return { ticked: out, refused: false }; }
  if (out.size >= max) return { ticked: out, refused: true };
  out.add(key);
  return { ticked: out, refused: false };
}
