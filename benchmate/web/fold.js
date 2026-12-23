// @ts-check
// Collapsible sections and the anchor bar of the long pages (Shots -> Viewer, Diagnose, Profiles).
//
// foldSection(section, { id, open, head }) turns an existing card into one that folds: its first element (the head, with the title) stays,
// everything after it hides when the card is folded. A chevron button and a one-line summary go into the head's heading; the page sets the
// summary with fold.setSummary(text). The head may be drawn again by the page's own script: a MutationObserver puts the chevron back.
// The open / folded state of every section is kept per page in localStorage (a private window just starts from `open` every time).
// anchorBar({ host, items, after }) puts a sticky row of jump links at the top of `host` (or right after the element `after`); the link of the section in view is marked.
// Styles: theme.css (.gm-fold*, .gm-anchors); colours are tokens only.

const keyOf = id => `gm-fold:${(location.pathname.split('/').pop() || 'index.html').replace(/\.html$/, '')}:${id}`;
const saved = id => { try { const v = localStorage.getItem(keyOf(id)); return v === '1' ? true : v === '0' ? false : null; } catch { return null; } };
const keep = (id, open) => { try { localStorage.setItem(keyOf(id), open ? '1' : '0'); } catch { /* not kept */ } };

/** The remembered state wins; `fallback` is the page's own default. */
export const resolveOpen = (remembered, fallback) => (remembered === null || remembered === undefined ? !!fallback : !!remembered);

/** The id of the section being read: the one nearest above `offset` (px from the viewport's top), the first of two side by side, else the first one shown.
 *  `tops` is [{ id, top }] in page order; top is null for a section that is not shown. */
export function currentAnchor(tops, offset) {
  const shown = tops.filter(t => t.top !== null && t.top !== undefined);
  if (!shown.length) return null;
  let current = shown[0].id, best = -Infinity;
  for (const t of shown) if (t.top <= offset && t.top > best) { current = t.id; best = t.top; }   // two sections in one row: the first one
  return current;
}

const INTERACTIVE = 'button:not(.gm-fold-btn),a,input,select,textarea,label,summary,[role="button"]';

/** @param {any} section @param {any} [opts] */
export function foldSection(section, { id, open = true, head = 'first', title = '', persist = true } = {}) {
  let isOpen = resolveOpen(persist ? saved(id) : null, open);
  let summary = '';
  section.classList.add('gm-fold');

  const headOf = () => {
    let h = section.querySelector(':scope > .gm-fold-head');
    if (!h && head === 'create') {
      h = document.createElement('div');
      h.className = 'gm-fold-head';
      h.innerHTML = `<h2></h2>`;
      h.querySelector('h2').textContent = title;
      section.prepend(h);
    } else if (!h && head === 'first' && section.firstElementChild) {
      h = section.firstElementChild;
      h.classList.add('gm-fold-head');
    }
    return h;
  };

  function apply() {
    section.classList.toggle('gm-folded', !isOpen);
    const h = headOf();
    if (!h) return;
    const heading = h.querySelector('h2,h3') || h;
    let btn = heading.querySelector(':scope > .gm-fold-btn');
    if (!btn) {
      btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'gm-fold-btn';
      btn.innerHTML = '<span class="gm-fold-chev" aria-hidden="true"></span>';
      heading.prepend(btn);
    }
    const name = title || (heading.textContent || '').replace(/\s+/g, ' ').trim();
    const label = `${isOpen ? 'Fold' : 'Open'} ${name}`;
    if (btn.getAttribute('aria-label') !== label) btn.setAttribute('aria-label', label);
    if (btn.getAttribute('aria-expanded') !== String(isOpen)) btn.setAttribute('aria-expanded', String(isOpen));
    let sum = heading.querySelector(':scope > .gm-fold-sum');
    if (!sum) { sum = document.createElement('span'); sum.className = 'gm-fold-sum'; heading.append(sum); }
    if (sum.textContent !== summary) sum.textContent = summary;
  }

  function set(next, { remember = true } = {}) {
    if (next === isOpen) return;
    isOpen = next;
    if (remember && persist) keep(id, isOpen);
    apply();
    section.dispatchEvent(new CustomEvent('gm-fold', { bubbles: true, detail: { id, open: isOpen } }));
  }

  section.addEventListener('click', ev => {
    const h = section.querySelector(':scope > .gm-fold-head');
    if (!h || !ev.target.closest) return;
    const inHead = ev.target.closest('.gm-fold-head');
    if (inHead !== h) return;
    if (ev.target.closest('.gm-fold-btn') || !ev.target.closest(INTERACTIVE)) set(!isOpen);
  });
  new MutationObserver(apply).observe(section, { childList: true, subtree: true });
  apply();

  return {
    section,
    isOpen: () => isOpen,
    open: () => set(true, { remember: false }),   // a jump from the anchor bar opens it for now, it does not change what is kept
    close: opts => set(false, opts),
    toggle: () => set(!isOpen),
    setSummary(text) { summary = String(text ?? ''); apply(); },
  };
}

/** items: [{ id, label, section, fold? }]. A section that is hidden (a card the page has not shown yet) has no link. */
export function anchorBar({ host, items, label = 'On this page', after = null }) {
  const nav = document.createElement('nav');
  nav.className = 'gm-anchors';
  nav.setAttribute('aria-label', label);
  const links = items.map(it => {
    const a = document.createElement('a');
    a.href = `#${it.section.id}`;
    a.textContent = it.label;
    a.dataset.anchor = it.id;
    nav.append(a);
    return a;
  });
  if (after) after.after(nav); else host.prepend(nav);

  const shown = it => !it.section.hidden && it.section.getClientRects().length > 0;
  let frame = 0;
  function update() {
    frame = 0;
    const offset = nav.getBoundingClientRect().bottom + 12;
    const tops = items.map(it => ({ id: it.id, top: shown(it) ? it.section.getBoundingClientRect().top : null }));
    const now = currentAnchor(tops, offset);
    items.forEach((it, i) => {
      links[i].hidden = it.section.hidden;
      if (links[i].dataset.anchor === now) links[i].setAttribute('aria-current', 'true'); else links[i].removeAttribute('aria-current');
    });
  }
  const later = () => { if (!frame) frame = requestAnimationFrame(update); };
  addEventListener('scroll', later, { passive: true });
  addEventListener('resize', later);
  document.addEventListener('gm-fold', later);
  new MutationObserver(later).observe(host, { attributes: true, attributeFilter: ['hidden'], subtree: true });

  nav.addEventListener('click', ev => {
    const a = ev.target.closest('a[data-anchor]');
    if (!a) return;
    ev.preventDefault();
    const it = items.find(x => x.id === a.dataset.anchor);
    if (!it) return;
    it.fold?.open();
    it.section.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    later();
  });
  update();
  return { update, nav };
}
