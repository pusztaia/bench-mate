// @ts-check
// The shot navigator's bar (1.5, phase 4): the search, sort, profile and coffee filters, the count and the chips above the shot list of Shots -> Viewer and Shots -> Analysis,
// written once. The two pages keep their own list rows (they differ: the Viewer selects and deletes, Analysis compares and pins) and their own scripts; they read the bar's elements by
// the same ids as before: libSearch, libSort, libProfile, libCoffee, libCount, libUnrated (+ selectBtn, helpBtn for the Viewer). Pure string in `navigatorHtml` (tests/run-navigator.mjs).

import { icon } from '../util.js';
import { SORTS } from './shot-table.js';
export { SORTS };   // the phone's sort menu: every sort key of the table's headings (a heading sort sets it, a menu change sorts that key its first way)

/** opts.select: the Viewer's "Select" chip (rate or delete several shots); opts.help: the Viewer's "?" chip (keyboard shortcuts);
 *  opts.tests: the Viewer's "Tests" chip (only the shots marked as a test, libTests). */
export function navigatorHtml({ select = false, help = false, tests = false } = {}) {
  return `<div class="nv-tools">
        <input id="libSearch" type="search" placeholder="Search profile, coffee, #id" aria-label="Search shots" autocomplete="off">
        <select id="libSort" aria-label="Sort shots">${SORTS.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select>
      </div>
      <div class="nv-filters">
        <select id="libProfile" aria-label="Show the shots of one profile"></select>
        <select id="libCoffee" aria-label="Show the shots of one coffee"></select>
      </div>
      <div class="nv-meta">
        <span id="libCount" class="nv-count"></span>
        <button id="libUnrated" class="chip" type="button" aria-pressed="false" title="Show only shots without a rating">Unrated 0</button>${tests ? `
        <button id="libTests" class="chip" type="button" aria-pressed="false" title="Show only the shots marked as a test (left out of Insights)">Tests 0</button>` : ''}${help ? `
        <button id="helpBtn" class="chip" type="button" title="Keyboard shortcuts" aria-label="Keyboard shortcuts">?</button>` : ''}${select ? `
        <button id="selectBtn" class="chip" type="button" aria-pressed="false" title="Pick several shots and rate them together">Select</button>` : ''}
      </div>`;
}

/** Fills <div class="nv-bar" data-select data-help>; call it before the page script looks for the bar's elements. */
export function mountNavigator(host) {
  host.innerHTML = navigatorHtml({ select: host.hasAttribute('data-select'), help: host.hasAttribute('data-help'), tests: host.hasAttribute('data-tests') });
  return host;
}

const SYNC_SVG = icon('refresh');
/** The Shots pages' head actions (2026-11-27): the Sync icon and, on the Viewer, the ⋯ menu with Open files / Open folder. */
export function headActionsHtml({ files = false } = {}) {
  return `<div class="st-actions"><button id="syncBtn" class="btn st-sync" type="button" aria-label="Sync with GaggiMate" title="Sync with GaggiMate: fetch new and changed shots (read only)">${SYNC_SVG}</button>`
    + (files ? '<details class="st-more"><summary class="btn" aria-label="More" title="More">⋯</summary><div class="st-menu">'
      + '<button id="openFiles" class="btn" type="button" title="Open shot files from this computer">Open files</button>'
      + '<button id="openFolder" class="btn" type="button" title="Open a folder of shot files">Open folder</button></div></details>' : '')
    + '</div>';
}

/** Closes the ⋯ menu when one of its buttons is clicked (a <details> stays open otherwise, behind the file picker). */
export function wireHeadActions(root) {
  const more = root.querySelector('.st-more');
  more?.addEventListener('click', e => { if (e.target.closest('.st-menu button')) more.open = false; });
}

/** The Sync button while a sync runs (on) and after it: disabled; the icon button spins (busy, aria-busy) instead of changing its text, which would wipe its SVG;
 *  a text button says Syncing… and gets its own text back. */
export function setSyncBusy(button, on) {
  button.disabled = on;
  if (button.classList.contains('st-sync')) {
    if (on) { button.classList.add('busy'); button.setAttribute('aria-busy', 'true'); } else { button.classList.remove('busy'); button.removeAttribute('aria-busy'); }
  } else if (on) { button.dataset.idleText = button.textContent; button.textContent = 'Syncing…'; } else button.textContent = button.dataset.idleText ?? button.textContent;
}
