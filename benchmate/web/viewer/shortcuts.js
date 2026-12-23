// @ts-check
// Keyboard shortcuts of the Shot Viewer and the help sheet that lists them. Keys do nothing while a field or a dialog has the focus.
export const KEYS = [
  ['← →', 'previous / next shot'],
  ['k j', 'previous / next shot'],
  ['Esc', 'close a dialog'],
  ['Esc', 'back to the list'],
  ['?', 'show or hide this'],
];

import { neighbours } from '../shots/shot-table.js';

/** The shot after (dir = 1) or before (dir = -1) the open one in the list as shown, as the bar's › and ‹: null at the ends; a shot not listed has only a next (the first). */
export function neighbour(keys, current, dir) {
  const n = neighbours(keys, current);
  return dir > 0 ? n.next : n.prev;
}

const typing = t => !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || ''));

/** The shot view's keys, on both Shots pages: ← or k the previous shot, → or j the next, Esc back to the list; ↑ ↓ are left to the browser (they scroll).
 *  Nothing while active() is false (the list view), a field has the focus, a dialog is open, the page is full screen, with a modifier, or for a key already used
 *  (the tabs' arrows, a chart popover's Esc). prev() / next() return true when they opened a shot (the key is then taken). doc: for the test. */
export function wireShotKeys({ active, prev, next, back }, doc = document) {
  const acts = { ArrowLeft: prev, k: prev, ArrowRight: next, j: next, Escape: back };
  doc.addEventListener('keydown', e => {
    const act = acts[e.key];
    if (!act || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || typing(e.target) || doc.querySelector('dialog[open]') || doc.fullscreenElement || !active()) return;
    if (act() && e.key !== 'Escape') e.preventDefault();
  });
}

/** deps: { keys() -> the keys of the listed shots, current() -> the open key, open(key), back() (to the list), active() (the shot view shows), help (a <dialog>), helpBtn }. */
export function wireShortcuts({ keys, current, open, back, active, help, helpBtn }) {
  const showHelp = () => {
    if (help.open) { help.close(); return; }
    help.innerHTML = '<div class="vw-form"><div class="vw-head"><h3>Keyboard shortcuts</h3><button type="button" class="gm-close" data-close aria-label="Close" title="Close">✕</button></div><dl class="keys">' + KEYS.map(([k, d]) => `<div><dt><kbd>${k}</kbd></dt><dd>${d}</dd></div>`).join('') + '</dl></div>';
    help.onclick = e => { if (e.target.closest('[data-close]')) help.close(); };
    help.showModal();
  };
  helpBtn.addEventListener('click', showHelp);
  document.addEventListener('keydown', e => {   // ? opens the help sheet, and closes it again; not while typing or in another dialog
    if (e.key !== '?' || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || typing(e.target) || document.querySelector('dialog[open]:not(#help)')) return;
    e.preventDefault(); showHelp();
  });
  const step = dir => { const k = neighbour(keys(), current(), dir); if (k) open(k); return !!k; };
  wireShotKeys({ active, prev: () => step(-1), next: () => step(1), back });   // Esc on the help sheet only closes it (the open dialog stops the keys)
}
