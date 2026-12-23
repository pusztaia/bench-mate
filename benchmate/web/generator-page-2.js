// @ts-check
// Long page: on a narrow screen the four steps are an accordion (the finished one folds to a line of what was picked), the radar and the
// curve fold too, a bar jumps between the steps and a save bar stays above the tab bar. Wide screens: everything open, nothing sticky.
import { foldSection, anchorBar } from './fold.js';
const $ = id => document.getElementById(id);
const narrow = matchMedia('(max-width:1179px)');
const open = !narrow.matches;
const steps = ['coffee', 'flavour', 'name'];
const folds = {};
for (const id of [...steps, 'radar', 'curve']) folds[id] = foldSection($('sec-' + id), { id, open: id === 'coffee' || open, persist: false });
// one step at a time on a narrow screen
document.addEventListener('gm-fold', e => {
  const { id, open: nowOpen } = e.detail;
  if (!nowOpen || !narrow.matches || !steps.includes(id)) return;
  for (const other of steps) if (other !== id) folds[other].close({ remember: false });
});
anchorBar({ host: document.querySelector('main.shell') || document.body, after: document.querySelector('.gm-page-head'), items: [
  { id: 'coffee', label: 'Coffee', section: $('sec-coffee'), fold: folds.coffee },
  { id: 'flavour', label: 'Flavour', section: $('sec-flavour'), fold: folds.flavour },
  { id: 'name', label: 'Name', section: $('sec-name'), fold: folds.name },
  { id: 'profiles', label: 'Profiles', section: $('sec-profiles') },
] });

// the one-line summaries of the folded cards
const text = id => { const el = $(id); return el && el.selectedOptions ? (el.selectedOptions[0]?.textContent || '').trim() : ''; };
window.gmFoldSummaries = () => {
  const dose = $('dose')?.value, ratio = $('ratio')?.value;
  folds.coffee.setSummary([text('baseProcess'), text('roast'), dose ? `${dose} g` : '', ratio].filter(Boolean).join(' · '));
  const cup = [...document.querySelectorAll('.flavourRange[data-kind="cupBp"]')].map(r => [r.dataset.axis, Number(r.value)]).sort((a, b) => b[1] - a[1]).slice(0, 2);
  folds.flavour.setSummary(cup.length ? `Cup: ${cup.map(([a, v]) => `${a} ${v.toFixed(1)}`).join(', ')}` : '');
  folds.name.setSummary($('profileLabel')?.value || '');
  const phases = document.querySelectorAll('#phaseRows tr').length;
  folds.curve.setSummary(phases ? `${phases} ${phases === 1 ? 'phase' : 'phases'}` : '');
};
window.gmFoldSummaries();

// the profiles pop-up (every width, after 1.5.60): the "Profiles" link of the anchor bar opens it, Esc / Close / the scrim close it and focus goes back to the link
{
  const box = $('sec-profiles'), scrim = $('libScrim');
  const link = () => document.querySelector('.gm-anchors a[data-anchor="profiles"]');
  const setOpen = on => {
    box.dataset.open = on ? 'true' : 'false'; scrim.hidden = !on; link()?.setAttribute('aria-expanded', String(on));
    document.documentElement.classList.toggle('gen-lib-open', on);   // the page behind does not scroll
    if (on) $('libClose').focus(); else if (box.contains(document.activeElement)) link()?.focus();
  };
  // which list shows: the profiles kept here or the ones on the machine; remembered in this browser
  const tabs = [...box.querySelectorAll('[data-lib]')];
  const showList = which => {
    tabs.forEach(t => t.setAttribute('aria-checked', String(t.dataset.lib === which)));
    box.querySelectorAll('[data-libpane]').forEach(p => { p.hidden = p.dataset.libpane !== which; });
  };
  tabs.forEach(t => t.addEventListener('click', () => { showList(t.dataset.lib); try { localStorage.setItem('gm-lib-list', t.dataset.lib); } catch { /* private mode */ } }));
  let kept = '';
  try { kept = localStorage.getItem('gm-lib-list'); } catch { /* private mode */ }
  showList(kept === 'machine' ? 'machine' : 'saved');
  link()?.setAttribute('aria-haspopup', 'dialog');
  document.addEventListener('click', e => {
    if (!e.target.closest('.gm-anchors a[data-anchor="profiles"]')) return;
    e.preventDefault(); e.stopImmediatePropagation(); setOpen(box.dataset.open !== 'true');
  }, true);
  $('libClose').addEventListener('click', () => setOpen(false));
  scrim.addEventListener('click', () => setOpen(false));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && box.dataset.open === 'true' && !document.querySelector('dialog[open]')) setOpen(false); });
}

// the save bar (phone, upright): the same Save, one tap away wherever the page is scrolled
const bar = document.createElement('div');
bar.className = 'gen-savebar';
bar.hidden = true;
bar.innerHTML = '<div class="gen-savebar-st" id="genSaveSt" role="status"></div><div class="gen-savebar-bt"><button class="btn primary" id="genSave" type="button">Save</button></div>';
document.body.append(bar);
$('genSave').addEventListener('click', () => $('saveGenerated').click());
// the bar shows only while there is something to save (and for a moment after a save, to say it worked), so it does not take room on a phone otherwise
let changed = false, said = '', flash = false, flashTimer = 0;
const line = () => { $('genSaveSt').textContent = said || 'Unsaved changes'; $('genSaveSt').classList.toggle('dirty', !said && changed); };
const touched = () => { changed = true; flash = false; said = ''; line(); place(); };
document.querySelector('.layout').addEventListener('input', touched);
document.querySelector('.layout').addEventListener('change', touched);
new MutationObserver(() => {
  said = ($('status').textContent || '').trim();
  if (/^Saved/.test(said)) { changed = false; flash = true; clearTimeout(flashTimer); flashTimer = setTimeout(() => { flash = false; said = ''; line(); place(); }, 3500); }
  line(); place();
}).observe($('status'), { childList: true, characterData: true, subtree: true });
const upright = matchMedia('(max-width:760px) and (orientation:portrait)');
const place = () => {
  const shown = upright.matches && (changed || flash);
  bar.hidden = !shown;
  document.body.classList.toggle('has-savebar', shown);
  $('saveGenerated').classList.toggle('primary', !shown);   // one filled Save at a time: the bar's, while it shows
};
upright.addEventListener('change', place); addEventListener('resize', place);
line(); place();
