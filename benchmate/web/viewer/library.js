// @ts-check
// The Shot Viewer's library: which shots are listed (search, filters, sort: pure functions) and the list (createLibrary; its rows: shotListHtml in shots/shot-table.js).
import { shotListHtml, sortRows, nextSort, tickAreaClick, keepFocus } from '../shots/shot-table.js';
const none = '(none)';
const finite = v => typeof v === 'number' && Number.isFinite(v);

/** The row's small curve, as the server's (shot_list.py `_curve`): pressure and yield at up to 32 even steps. */
export function curveOf(samples) {
  const list = Array.isArray(samples) ? samples : [], n = Math.min(32, list.length);
  if (n < 2) return null;
  const weight = list.some(s => s.scale_weight_g > 0) ? 'scale_weight_g' : 'estimated_weight_g', num = v => (finite(v) ? Math.max(0, Math.round(v * 10) / 10) : 0);
  const at = Array.from({ length: n }, (_, i) => list[Math.round(i * (list.length - 1) / (n - 1))]);
  return { p: at.map(s => num(s.pressure_bar)), w: at.map(s => num(s[weight])) };
}

/** A library row for a shot file read from the computer (no server copy). */
export function rowFromShotFile({ name, json, key }) {
  const s = json.shot ?? {}, last = json.samples?.[json.samples.length - 1];
  return {
    key: `local:${key}`, local: true, file: name, id: s.id ?? '?', profile_name: s.profile_name || 'Unknown profile',
    timestamp_iso_utc: s.timestamp_iso_utc || '', duration_s: finite(s.duration_s) ? s.duration_s : (last?.time_s ?? 0),
    final_weight_g: finite(s.final_weight_g) ? s.final_weight_g : (last?.scale_weight_g ?? null),
    rating: Number(json.notes?.rating) || 0, coffee: json.notes?.beanType || '', tech_score: null, curve: curveOf(json.samples),
  };
}

const SORTS = {
  newest: (a, b) => String(b.timestamp_iso_utc).localeCompare(String(a.timestamp_iso_utc)),
  score: (a, b) => (finite(b.tech_score) ? b.tech_score : -1) - (finite(a.tech_score) ? a.tech_score : -1),
  duration: (a, b) => (b.duration_s ?? 0) - (a.duration_s ?? 0),
  rating: (a, b) => (b.rating ?? 0) - (a.rating ?? 0),
};

/** The rows to list: { query (id, profile or coffee), profile, coffee ('(none)' = no coffee noted), unrated, sort } -> a new, sorted array. */
export function filterRows(rows, { query = '', profile = '', coffee = '', unrated = false, tests = false, sort = 'newest' } = {}) {   // tests: only the shots marked as a test; a test is never unrated (it needs no coffee)
  const q = query.trim().toLowerCase().replace(/^#/, '');
  const out = rows.filter(r => {
    if (profile && r.profile_name !== profile) return false;
    if (coffee && (r.coffee || none) !== coffee) return false;
    if (unrated && (r.rating > 0 || r.test)) return false;
    if (tests && !r.test) return false;
    return !q || `${(globalThis.gmShotNo?.(r.id) ?? r.id)} ${r.profile_name || ''} ${r.coffee || ''}`.toLowerCase().includes(q);
  });
  return out.sort((a, b) => (SORTS[sort] ?? SORTS.newest)(a, b) || String(b.timestamp_iso_utc).localeCompare(String(a.timestamp_iso_utc)));
}

/** How many shots there are per profile and per coffee, and how many are unrated (for the filter menus). */
export function groupCounts(rows) {
  const count = pick => { const m = new Map(); for (const r of rows) m.set(pick(r), (m.get(pick(r)) ?? 0) + 1); return [...m]; };
  return {
    profiles: count(r => r.profile_name || 'Unknown profile').sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])),
    coffees: count(r => r.coffee || none).sort((a, b) => /** @type {any} */ ((a[0] === none)) - /** @type {any} */ ((b[0] === none)) || b[1] - a[1] || a[0].localeCompare(b[0])),
    unrated: rows.filter(r => !(r.rating > 0) && !r.test).length,   // a test shot is not waiting for a rating
    tests: rows.filter(r => r.test).length,
  };
}

/** Fill a filter menu: "All profiles (141)" and one entry per name with its count; the chosen one stays chosen while it exists. */
export function fillMenu(select, all, entries) {
  const keep = select.value;
  select.replaceChildren(new Option(`${all} (${entries.reduce((n, e) => n + e[1], 0)})`, ''), ...entries.map(([name, n]) => new Option(`${name} (${n})`, name)));
  select.value = entries.some(e => e[0] === keep) ? keep : '';
}

/**
 * The list in the browser: the shots that pass the search and the filters, in the order of the sort menu.
 * root = { search, profile, coffee, sort, unrated, tests (optional: the Tests chip), count, list (#stList), selectBtn } elements; store = the viewer store; favorites() -> the Set of favourite files.
 * Returns { render(), rows() (as listed), chosen() (the keys ticked in selection mode), selecting(), setSelecting(on), clearTicks(), tickAll(), visibleKeys(), setSort(sort, dir) }.
 * @param {any} root @param {any} store @param {any} [opts]
 */
export function createLibrary(root, store, { onOpen, onSelectionChange, favorites = () => new Set() } = {}) {
  const view = { query: '', profile: '', coffee: '', unrated: false, tests: false, sort: 'newest', dir: 'desc', selecting: false, ticked: new Set() };
  const shown = () => sortRows(filterRows(store.all(), { ...view, sort: 'newest' }), view.sort, view.dir);
  function render() {
    const rows = store.all(), groups = groupCounts(rows);
    fillMenu(root.profile, 'All profiles', groups.profiles);
    fillMenu(root.coffee, 'All coffees', groups.coffees);
    view.profile = root.profile.value; view.coffee = root.coffee.value;
    const list = shown();
    root.count.textContent = `${list.length} / ${rows.length} shots`;
    root.sort.value = view.sort;
    root.unrated.textContent = `Unrated ${groups.unrated}`;
    root.unrated.setAttribute('aria-pressed', String(view.unrated));
    if (root.tests) { root.tests.textContent = `Tests ${groups.tests}`; root.tests.setAttribute('aria-pressed', String(view.tests)); }
    root.selectBtn.setAttribute('aria-pressed', String(view.selecting));
    keepFocus(root.list, () => { root.list.innerHTML = shotListHtml(list, { empty: !store.all().length, sort: view.sort, current: store.state.selected, ticks: view.selecting, ticked: view.ticked, favorites: favorites() }); });
  }
  const setSort = (sort, dir) => { view.sort = sort; view.dir = dir; render(); };
  const toggle = key => { view.ticked.has(key) ? view.ticked.delete(key) : view.ticked.add(key); };
  root.search.addEventListener('input', () => { view.query = root.search.value; render(); });
  root.profile.addEventListener('change', () => { view.profile = root.profile.value; render(); });
  root.coffee.addEventListener('change', () => { view.coffee = root.coffee.value; render(); });
  root.sort.addEventListener('change', () => { const s = nextSort('', 'desc', root.sort.value); setSort(s.sort, s.dir); });   // each sort its first way
  root.unrated.addEventListener('click', () => { view.unrated = !view.unrated; render(); });
  root.tests?.addEventListener('click', () => { view.tests = !view.tests; render(); });
  root.selectBtn.addEventListener('click', () => api.setSelecting(!view.selecting));
  root.list.addEventListener('click', e => {
    if (tickAreaClick(e.target)) return;   // beside the box: it ticks, the shot does not open
    const box = e.target.closest('.st-tick');
    if (box) { box.checked ? view.ticked.add(box.dataset.key) : view.ticked.delete(box.dataset.key); onSelectionChange?.([...view.ticked]); return; }
    const row = e.target.closest('[data-key]');
    if (!row) return;
    if (view.selecting) { toggle(row.dataset.key); render(); onSelectionChange?.([...view.ticked]); }
    else onOpen?.(row.dataset.key);
  });
  root.list.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-key][tabindex]')) { e.preventDefault(); e.target.click(); } });   // Enter or Space opens a focused row (Space would scroll)
  const api = {
    render, setSort, rows: shown, chosen: () => [...view.ticked], selecting: () => view.selecting,
    setSelecting(on) { view.selecting = on; if (!on) view.ticked.clear(); render(); onSelectionChange?.([...view.ticked]); },
    clearTicks() { view.ticked.clear(); render(); onSelectionChange?.([]); },
    tickAll() { for (const r of shown()) view.ticked.add(r.key); render(); onSelectionChange?.([...view.ticked]); },
    visibleKeys: () => shown().map(r => r.key),
  };
  return api;
}
