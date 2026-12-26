// @ts-check
// Knowledge -> Flavour wheel: the wheel in English and Hungarian with the coffees of the library on it. A coffee keeps its own flavours in colour, a wedge shows which
// coffees have it, a search lights its matches. Read only: it reads /api/beans, nothing is sent or written.
import { findNode, crumbs, searchNodes, wheelSvg, nameOf, toneVar } from './flavor-wheel.js';
import { matchNotes, litIds } from './flavor-match.js';
import { coffeesOf, coffeesWith, noteCounts, familyCounts, branchIds, librarySentence, coffeeSentence } from './flavor-coffees.js';
import { suggestWater, recipe } from './water-recipes.js';
import { esc, api } from './util.js';

const $ = id => /** @type {HTMLElement} */ (document.getElementById(id));
const LANG_KEY = 'gm-flavour-lang';
/** @returns {'en' | 'hu'} */
const readLang = () => { try { return localStorage.getItem(LANG_KEY) === 'hu' ? 'hu' : 'en'; } catch { return 'en'; } };   // a private window may refuse the storage: English
const keepLang = l => { try { localStorage.setItem(LANG_KEY, l); } catch { /* not kept */ } };
const ROOM_FOR_NAMES = 560;   // px: a smaller wheel has no names on it, and a tap opens the family (its flavours are buttons under it)
const FIRST = 9;              // coffees shown before "Show all"

// the page's own words (the markup's data-t, data-t-ph and data-t-aria among them)
const TEXT = {
  en: { title: 'Flavour wheel · BenchMate', h1: 'Flavour wheel', search: 'Search a flavour', searchLabel: 'Search the wheel', card: 'Flavour', yours: 'Your coffees', families: 'Families', off: 'Not on the wheel',
    notOn: 'not on the wheel', notes: 'flavours', who: 'Your coffees with it', nobody: 'None of your coffees has it.', also: 'Also written as', inside: 'Inside it', near: 'Next to it', whole: 'Whole wheel', nothing: 'Nothing found for that word.',
    found: 'Matches', rim: 'A number on the rim is how many of your coffees have that flavour.', tap: 'Tap a colour on the wheel to open its family.', suits: 'Water that suits it', all: n => `Show all ${n} coffees`, fewer: 'Show fewer',
    of: n => `${n} of yours`, failed: 'Your coffees could not be read, so the wheel stands without them.', credit: 'The flavours are what the roasters wrote. The Hungarian names are an unofficial translation.' },
  hu: { title: 'Íztérkép · BenchMate', h1: 'Íztérkép', search: 'Keress egy ízt', searchLabel: 'Keresés a kerékben', card: 'Íz', yours: 'A kávéid', families: 'Ízcsaládok', off: 'Nincs a térképen',
    notOn: 'nincs a térképen', notes: 'íz', who: 'Ezekben a kávéidban van', nobody: 'Egyik kávédban sincs.', also: 'Így is írják', inside: 'Benne', near: 'Mellette', whole: 'Az egész térkép', nothing: 'Erre a szóra nincs találat.',
    found: 'Találatok', rim: 'A peremen a szám: hány kávédban van az az íz.', tap: 'Koppints egy színre, és megnyílik a családja.', suits: 'Hozzá illő víz', all: n => `Mind a ${n} kávé`, fewer: 'Kevesebb',
    of: n => `${n} kávéd`, failed: 'A kávéidat nem sikerült beolvasni, a térkép nélkülük látszik.', credit: 'Az ízeket a pörkölők írták. A magyar nevek nem hivatalos fordítások.' },
};

/** @type {{ lang: 'en' | 'hu', pick: string, coffee: string, query: string, coffees: any[], failed: boolean, all: boolean, small: boolean }} */
const st = { lang: readLang(), pick: '', coffee: '', query: '', coffees: [], failed: false, all: false, small: false };
const t = key => TEXT[st.lang][key];
const name = node => nameOf(node, st.lang);
const dot = node => (node ? `<i class="kn-dot" style="--c:var(${toneVar(node)})"></i>` : '<i class="kn-dot no"></i>');
const chosen = () => st.coffees.find(c => c.id === st.coffee) || null;
const pathOf = id => crumbs(id, undefined, st.lang).slice(1).map(c => c.name).filter((n, i, all) => n !== all[i - 1]).join(' › ');   // a group that only stands for its one note is not said twice

/** The wheel ids a search lights: nodes by name (English or Hungarian) and the node a roaster's word would land on (an alias); a group that stands for its one note is not named twice. */
function hits() {
  if (st.query.trim().length < 2) return [];
  const ids = new Set(searchNodes(st.query));
  for (const m of matchNotes([st.query]).matched) ids.add(m.id);
  return [...ids].filter(id => ![...ids].some(o => o.startsWith(`${id}/`) && name(findNode(o)) === name(findNode(id))));
}

const coffeeRow = c => `<button type="button" class="kn-row" data-coffee="${esc(c.id)}" aria-pressed="${c.id === st.coffee}"><b>${esc(c.name)}</b><span class="kn-notes">${c.notes.map(n => { const m = matchNotes([n]).matched[0]; return `<span>${dot(m && findNode(m.id))}${esc(n)}</span>`; }).join('')}</span></button>`;
const chip = node => { const n = coffeesWith(st.coffees, node.id).length; return `<button type="button" class="kn-chip" data-id="${esc(node.id)}" aria-pressed="${node.id === st.pick}">${dot(node)}${esc(name(node))}${n ? `<small>${n}</small>` : ''}</button>`; };
const way = trail => `<nav class="kn-way" aria-label="${esc(t('whole'))}"><button type="button" data-id="">${esc(t('whole'))}</button>${trail.map(c => `<button type="button" data-id="${esc(c.id)}">${esc(c.name)}</button>`).join('')}</nav>`;

function hub(id) {   // the hole of the wheel: what the pointer is over, else the picked wedge, else how many flavours
  const box = document.querySelector('.kn-hub'), node = id ? findNode(id) : null, c = chosen();
  if (!box) return;
  const n = node ? coffeesWith(st.coffees, id).length : 0, count = c ? c.matched.length : [...noteCounts(st.coffees).values()].reduce((a, b) => a + b, 0);
  box.innerHTML = node ? `<b>${esc(name(node))}</b><span>${n ? esc(t('of')(n)) : ''}</span>` : count ? `<b>${count}</b><span>${esc(t('notes'))}</span>` : '';
}

function drawWheel() {
  const box = $('wpMain'), counts = noteCounts(st.coffees), c = chosen(), found = hits();
  st.small = box.clientWidth < ROOM_FOR_NAMES;
  const lit = c ? litIds(c.matched) : st.pick ? branchIds(st.pick) : litIds(found.map(id => ({ id })));
  box.classList.toggle('small', st.small);
  // the small wheel is a picture with nothing to Tab to: the families and flavours are buttons beside it
  box.innerHTML = `${wheelSvg({ lit, labels: 'full', lang: st.lang, inside: true, dimRest: true, interactive: !st.small, marks: counts, markR: st.small && counts.size <= 40 ? 9 : 5.6 })}<div class="kn-hub" aria-hidden="true"></div>`;
  hub(st.pick);
}

function cardOfCoffee(c) {
  const w = recipe(suggestWater(c.bean).id);
  return `${way([])}<h2>${esc(c.name)}</h2><div class="kn-list">${c.matched.map(m => `<button type="button" class="kn-row" data-id="${esc(m.id)}"><b>${dot(findNode(m.id))}${esc(m.note)}</b><span class="kn-notes">${esc(pathOf(m.id))}</span></button>`).join('')}${c.unmatched.map(n => `<p class="kn-row"><b>${dot(null)}${esc(n)}</b><span class="kn-notes">${esc(t('notOn'))}</span></p>`).join('')}</div>
    ${w ? `<h3>${esc(t('suits'))}</h3><a class="kn-btn" href="coffee-water.html?water=${w.id}">${esc(w.name)}, ${w.gh} / ${w.kh}</a>` : ''}`;
}
function cardOfFamilies() {
  const fam = familyCounts(st.coffees), top = fam[0].n;
  return `<h2>${esc(t('families'))}</h2>${fam.map(({ node, n }) => `<button type="button" class="kn-fam${n || !top ? '' : ' none'}" data-id="${esc(node.id)}">${top ? '' : dot(node)}<span>${esc(name(node))}</span>${top ? `<i>${n ? `<u style="--c:var(${toneVar(node)});width:${Math.round(n / top * 100)}%"></u>` : ''}</i><span class="n">${n}</span>` : ''}</button>`).join('')}
    <p class="kn-dim">${top ? esc(t('rim')) : ''} ${st.small ? esc(t('tap')) : ''}</p>`;
}
function cardOfNode(node) {
  const other = st.lang === 'hu' ? node.name : node.nameHu, parts = node.id.split('/'), up = parts.length > 1 ? findNode(parts.slice(0, -1).join('/')) : null;
  const trail = crumbs(node.id, undefined, st.lang).slice(1, -1).filter(c => c.name !== name(node)), beside = up ? up.children.filter(n => n.id !== node.id) : [];
  const mine = coffeesWith(st.coffees, node.id), alone = node.children.length === 1 && node.children[0].name === node.name;
  return `${way(trail)}<div class="kn-swatch" style="--c:var(${toneVar(node)})"></div><h2>${esc(name(node))}</h2>${other && other !== name(node) ? `<p class="kn-other">${esc(other)}</p>` : ''}
    ${st.coffees.length ? `<h3>${esc(t('who'))}</h3>${mine.length ? mine.map(coffeeRow).join('') : `<p class="kn-dim">${esc(t('nobody'))}</p>`}` : ''}
    ${node.aliases.length ? `<h3>${esc(t('also'))}</h3><p>${esc(node.aliases.join(', '))}</p>` : ''}
    ${node.children.length && !alone ? `<h3>${esc(t('inside'))}</h3><div class="kn-chips">${node.children.map(chip).join('')}</div>` : ''}
    ${beside.length ? `<h3>${esc(t('near'))}</h3><div class="kn-chips">${beside.map(chip).join('')}</div>` : ''}`;
}

function draw() {
  document.documentElement.lang = st.lang;
  document.title = t('title');
  document.querySelectorAll('[data-t]').forEach(e => { e.textContent = t(/** @type {HTMLElement} */ (e).dataset.t); });
  document.querySelectorAll('[data-t-ph]').forEach(e => { /** @type {HTMLInputElement} */ (e).placeholder = t(/** @type {HTMLElement} */ (e).dataset.tPh); });
  document.querySelectorAll('[data-t-aria]').forEach(e => { e.setAttribute('aria-label', t(/** @type {HTMLElement} */ (e).dataset.tAria)); });
  document.querySelectorAll('[data-lang-toggle]').forEach(b => b.setAttribute('aria-checked', String(st.lang === 'hu')));   // EN ◯ HU (after 1.5.67)
  const c = chosen(), said = c ? coffeeSentence(c, st.lang) : librarySentence(st.coffees, st.lang), node = st.pick ? findNode(st.pick) : null, found = hits();
  $('say').textContent = said.title;
  $('sub').textContent = st.failed ? t('failed') : said.text;
  $('hits').innerHTML = st.query.trim().length < 2 ? '' : found.length ? `<div class="kn-chips" role="group" aria-label="${esc(t('found'))}">${found.slice(0, 12).map(id => chip(findNode(id))).join('')}</div>` : `<p class="kn-dim">${esc(t('nothing'))}</p>`;
  $('coffeesBox').hidden = !st.coffees.length;
  $('coffees').innerHTML = (st.all ? st.coffees : st.coffees.slice(0, FIRST)).map(coffeeRow).join('');
  $('coffeesMore').hidden = st.coffees.length <= FIRST;
  $('coffeesMore').textContent = st.all ? t('fewer') : t('all')(st.coffees.length);
  const off = [...new Set(st.coffees.flatMap(x => x.unmatched))];
  $('credit').textContent = `${off.length ? `${t('off')}: ${off.slice(0, 20).join(', ')}${off.length > 20 ? '…' : ''}. ` : ''}${t('credit')}`;
  drawWheel();
  $('wpCard').innerHTML = c ? cardOfCoffee(c) : node ? cardOfNode(node) : cardOfFamilies();
}

const narrow = () => matchMedia('(max-width:899px) and (min-height:481px)').matches;
const show = (id, block) => { if (narrow()) $(id).scrollIntoView({ block, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); };
/** Draws after a press and keeps the keyboard's place: on the same button when it is still there, else on the card. */
function drawFrom(button) {
  const box = button.closest('#coffees, #hits, #wpMain, #wpCard')?.id || '', at = button.dataset.coffee !== undefined ? ['data-coffee', button.dataset.coffee] : ['data-id', button.dataset.id || ''], held = button === document.activeElement;
  draw();
  if (!held) return;
  const again = box && box !== 'wpCard' ? document.querySelector(`#${box} [${at[0]}="${CSS.escape(at[1])}"]`) : null, card = $('wpCard');
  if (again) return /** @type {HTMLElement} */ (again).focus({ preventScroll: true });
  card.tabIndex = -1;
  card.focus({ preventScroll: true });
}
document.addEventListener('click', e => {
  const target = /** @type {Element} */ (e.target), b = /** @type {HTMLElement | null} */ (target.closest('[data-lang-toggle], [data-coffee], [data-id], #coffeesMore'));
  if (!b) return;
  if (b.id === 'coffeesMore') { st.all = !st.all; return draw(); }
  if (b.hasAttribute('data-lang-toggle')) { st.lang = st.lang === 'hu' ? 'en' : 'hu'; keepLang(st.lang); return draw(); }
  if (b.dataset.coffee !== undefined) {
    st.coffee = st.coffee === b.dataset.coffee ? '' : b.dataset.coffee; st.pick = '';
    drawFrom(b);
    return show('say', 'center');
  }
  let id = b.dataset.id || '';
  if (st.small && b.closest('#wpMain')) id = id.split('/')[0];
  st.pick = id === st.pick ? '' : id; st.coffee = '';
  drawFrom(b);
  show('wpCard', 'start');
});
document.addEventListener('keydown', e => {
  const wedge = /** @type {Element} */ (e.target).closest?.('#wpMain path[data-id]');
  if (wedge && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); wedge.dispatchEvent(new MouseEvent('click', { bubbles: true })); }
});
$('wpMain').addEventListener('pointerover', e => { const w = /** @type {HTMLElement | null} */ (/** @type {Element} */ (e.target).closest('path[data-id]')); if (w && e.pointerType === 'mouse') hub(w.dataset.id); });
$('wpMain').addEventListener('pointerleave', () => hub(st.pick));
$('wpSearch').addEventListener('input', e => { st.query = String(/** @type {HTMLInputElement} */ (e.target).value).slice(0, 60); st.pick = ''; st.coffee = ''; draw(); });
addEventListener('resize', () => { if ($('wpMain').clientWidth < ROOM_FOR_NAMES !== st.small) draw(); });

draw();
try { st.coffees = coffeesOf(await api('/api/beans')); } catch { st.failed = true; }
draw();
