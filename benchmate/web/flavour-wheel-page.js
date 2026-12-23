// @ts-check
// The Library page: the SCA flavour wheel, big, searchable in English and Hungarian, with a card for the picked wedge (flavor-card.js).
// Read only: the page's modules only; nothing is fetched, sent or written.
import { findNode, crumbs, searchNodes, wheelSvg, nameOf, toneVar } from './flavor-wheel.js';
import { matchNotes, litIds } from './flavor-match.js';
import { cardHtml } from './flavor-card.js';
import { esc } from './util.js';

const $ = id => document.getElementById(id);
const LANG_KEY = 'gm-flavour-lang';
/** @returns {'en' | 'hu'} */
const readLang = () => { try { return localStorage.getItem(LANG_KEY) === 'hu' ? 'hu' : 'en'; } catch { return 'en'; } };   // a private window may refuse the storage: English
const keepLang = l => { try { localStorage.setItem(LANG_KEY, l); } catch { /* not kept */ } };

// the page's own words (the markup's data-t, data-t-ph and data-t-aria); tests/check_flavor_wheel.py looks at both
const TEXT = {
  en: { title: 'Flavour wheel · BenchMate', h1: 'Flavour wheel', barLabel: 'Search', search: 'Search a flavour: raspberry, málna…', searchLabel: 'Search the wheel',
    credit: "Hierarchy and colours: SCA Coffee Taster's Flavor Wheel (2016, SCA and World Coffee Research). The Hungarian names are an unofficial translation.",
    pick: 'Pick a wedge or a result to see where it sits and which words land on it.', matches: 'Matches', nothing: 'Nothing found for that word.', level: 'Wheel level',
    wheelName: 'Flavour wheel', coffee: 'Coffee' },
  hu: { title: 'Íztérkép · BenchMate', h1: 'Íztérkép', barLabel: 'Keresés', search: 'Keress egy ízt: málna, raspberry…', searchLabel: 'Keresés a kerékben',
    credit: 'A hierarchia és a színek: SCA Coffee Taster\'s Flavor Wheel (2016, SCA és World Coffee Research). A magyar nevek nem hivatalos fordítások.',
    pick: 'Válassz egy szeletet vagy találatot: látod, hol van, és milyen szavak tartoznak hozzá.', matches: 'Találatok', nothing: 'Erre a szóra nincs találat.', level: 'A kerék szintje',
    wheelName: 'Íztérkép', coffee: 'Kávé' },
};
const LEVEL = { en: ['Category', 'Group', 'Note'], hu: ['Kategória', 'Csoport', 'Íz'] };

/** @type {{ lang: 'en' | 'hu', pick: string, query: string }} */
const st = { lang: readLang(), pick: '', query: '' };
const t = key => TEXT[st.lang][key];
function translateStatic() {
  document.documentElement.lang = st.lang;
  document.title = t('title');
  document.querySelectorAll('[data-t]').forEach(e => { e.textContent = t(e.dataset.t); });
  document.querySelectorAll('[data-t-ph]').forEach(e => { e.placeholder = t(e.dataset.tPh); });
  document.querySelectorAll('[data-t-aria]').forEach(e => { e.setAttribute('aria-label', t(e.dataset.tAria)); });
}
const pathOf = id => crumbs(id, undefined, st.lang).slice(1).map(c => c.name).filter((n, i, all) => n !== all[i - 1]).join(' › ');   // a group that only stands for its one note is not said twice
/** The wheel ids a search lights: nodes by name (English or Hungarian) and the node a roaster's word would land on (an alias). */
function hits() {
  if (st.query.trim().length < 2) return [];
  const ids = new Set(searchNodes(st.query));
  for (const m of matchNotes([st.query]).matched) ids.add(m.id);
  return [...ids];
}

function drawCard() {
  const node = st.pick ? findNode(st.pick) : null;
  $('wpCard').innerHTML = node ? cardHtml({ node, path: pathOf(st.pick), lang: st.lang, tone: toneVar(node) }) : `<p class="hint">${esc(t('pick'))}</p>`;
}
/** What the disc in the hole of the wheel says: the level, the name and the way down to a wedge (the pointer's, else the selected one), or the whole wheel. */
function centreText(id) {
  const n = id && findNode(id);
  if (!n) return { badge: t('wheelName'), name: t('coffee'), path: '' };
  return { badge: LEVEL[st.lang][n.level - 1] || '', name: nameOf(n, st.lang), path: n.level > 1 ? pathOf(id) : '' };
}
function drawCentre(id) {
  const box = document.querySelector('.wp-centre');
  if (!box) return;
  const c = centreText(id || st.pick);
  box.querySelector('.wp-centre-badge').textContent = c.badge;
  box.querySelector('.wp-centre-name').textContent = c.name;
  box.querySelector('.wp-centre-path').textContent = c.path;
}
/** The way down to a wedge stays in colour and the rest of the wheel steps back (an id is its parents' ids and its own slug, so the chain is the id's prefixes). Not while a search lights the wheel. */
function paint(id) {
  const svg = document.querySelector('#wpMain svg.fw');
  if (!svg) return;
  const chain = new Set(), parts = String(id || '').split('/');
  parts.forEach((_, i) => chain.add(parts.slice(0, i + 1).join('/')));
  const on = !!id && hits().length === 0;
  svg.classList.toggle('fw-dim', on);
  svg.querySelectorAll('path[data-id]').forEach(w => w.classList.toggle('fw-on', on && chain.has(w.dataset.id)));
  svg.querySelectorAll('text[data-for]').forEach(w => w.classList.toggle('fw-on', on && chain.has(w.dataset.for)));
}

function drawWheelView(box) {
  const found = hits();
  const trail = crumbs(st.pick, undefined, st.lang);
  const crumbHtml = trail.map((c, i) => `<button type="button" class="wp-crumb" data-focus="${esc(c.id)}"${i === trail.length - 1 ? ' aria-current="true"' : ''}>${esc(c.name)}</button>`).join('<span aria-hidden="true"> › </span>');
  const lit = found.length ? litIds(found.map(id => ({ id }))) : new Set();
  const none = st.query.trim().length >= 2 && !found.length ? `<p class="hint">${esc(t('nothing'))}</p>` : '';
  const svg = wheelSvg({ lit, labels: 'full', lang: st.lang, inside: true });   // no outline on the pick: the way down stays in colour and the rest steps back (paint)
  const width = Number(svg.match(/viewBox="\S+ \S+ (\S+)/)?.[1]) || 200, hole = Math.round(60 / width * 92 * 10) / 10;   // the hole is 60 units across, the disc a little less
  const c = centreText(st.pick);
  const disc = found.length ? '' : `<div class="wp-centre" style="--hole:${hole};width:${hole}%" aria-hidden="true"><span class="wp-centre-badge">${esc(c.badge)}</span><span class="wp-centre-name">${esc(c.name)}</span><span class="wp-centre-path">${esc(c.path)}</span></div>`;
  // a search puts its matches first, as a list (the wheel lights them too, but on a phone the wheel is a full screen and the card is below it)
  const results = found.length ? `<div class="wp-also wp-matches"><h3>${esc(t('matches'))}</h3><ul class="wp-items">${found.slice(0, 12).map(id => `<li><button type="button" class="wp-item wp-res" data-focus="${esc(id)}" aria-pressed="${id === st.pick}">${esc(nameOf(findNode(id) || { name: id }, st.lang))} <small>${esc(pathOf(id))}</small></button></li>`).join('')}</ul></div>` : '';
  box.innerHTML = `${results}<nav class="wp-crumbs" aria-label="${esc(t('level'))}">${crumbHtml}</nav><div class="wp-wheel">${svg}${disc}</div>${none}`;
}

function draw() {
  translateStatic();
  document.querySelectorAll('[data-lang-toggle]').forEach(b => b.setAttribute('aria-checked', String(st.lang === 'hu')));   // EN ◯ HU (after 1.5.67)
  drawWheelView($('wpMain'));
  paint(st.pick);
  drawCard();
}

const narrow = () => matchMedia('(max-width:1000px)').matches;
const toCard = () => { if (narrow()) $('wpCard').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); };
document.addEventListener('click', e => {
  const target = /** @type {Element} */ (e.target);
  if (target.closest('[data-lang-toggle]')) { st.lang = st.lang === 'hu' ? 'en' : 'hu'; keepLang(st.lang); return draw(); }
  const focus = target.closest('.wp-crumb, .wp-res, .fc-kid');
  if (focus) { st.pick = /** @type {HTMLElement} */ (focus).dataset.focus || ''; draw(); if (!focus.classList.contains('wp-crumb')) toCard(); return; }
  const wedge = target.closest('#wpMain path[data-id]');
  if (wedge) { st.pick = /** @type {HTMLElement} */ (wedge).dataset.id || ''; draw(); toCard(); }
});
document.addEventListener('keydown', e => {
  const wedge = /** @type {Element} */ (e.target).closest?.('#wpMain path[data-id]');
  if (wedge && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); wedge.dispatchEvent(new MouseEvent('click', { bubbles: true })); }
});
// the pointer over a wedge shows its way down and its name in the disc; leaving the wheel goes back to the selected wedge
document.addEventListener('pointerover', e => { const w = /** @type {Element} */ (e.target).closest?.('#wpMain path[data-id]'); if (w) { drawCentre(/** @type {HTMLElement} */ (w).dataset.id); paint(/** @type {HTMLElement} */ (w).dataset.id); } });
document.addEventListener('pointerout', e => { if (/** @type {Element} */ (e.target).closest?.('#wpMain path[data-id]') && !(/** @type {Element | null} */ (e.relatedTarget))?.closest?.('#wpMain path[data-id]')) { drawCentre(st.pick); paint(st.pick); } });
$('wpSearch').addEventListener('input', e => { st.query = String(/** @type {HTMLInputElement} */ (e.target).value).slice(0, 60); draw(); });

draw();
