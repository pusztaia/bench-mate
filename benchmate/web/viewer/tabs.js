// @ts-check
// Tabs for the Shot Viewer's details (Phases · Diagnosis · PID), one panel at a time: the keyboard rules (pure, tests/run-viewer-tabs.mjs) and a small DOM part.
// WAI-ARIA tabs: role=tablist / tab / tabpanel, aria-selected, aria-controls, roving tabindex, arrow keys, Home and End. The last tab is remembered in this browser.

/** The tab a key moves to: ArrowRight / ArrowLeft wrap around, Home and End jump; any other key (or an unknown current tab) leaves it. */
export function nextTab(ids, current, key) {
  const i = ids.indexOf(current);
  if (i < 0 || !ids.length) return current;
  if (key === 'ArrowRight') return ids[(i + 1) % ids.length];
  if (key === 'ArrowLeft') return ids[(i - 1 + ids.length) % ids.length];
  if (key === 'Home') return ids[0];
  if (key === 'End') return ids[ids.length - 1];
  return current;
}

/**
 * list = the tablist element whose tabs are <button role="tab" data-tab="id" aria-controls="panelId">; panels = { id: panelElement }.
 * Returns { select(id, { focus }), current() }. `storageKey` remembers the choice; onSelect(id) is called after every change.
 * @param {any} opts
 */
export function createTabs({ list, panels, storageKey = '', onSelect = () => {} }) {
  const tabs = [...list.querySelectorAll('[role="tab"]')], ids = tabs.map(t => t.dataset.tab);
  let current = ids[0];
  const remembered = () => { try { return storageKey ? localStorage.getItem(storageKey) : null; } catch { return null; } };
  function select(id, { focus = false } = {}) {
    if (!ids.includes(id)) return;
    current = id;
    for (const t of tabs) {
      const on = t.dataset.tab === id;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      if (on && focus) t.focus();
    }
    for (const [pid, el] of Object.entries(panels)) el.hidden = pid !== id;
    try { if (storageKey) localStorage.setItem(storageKey, id); } catch { /* a private window: not kept */ }
    onSelect(id);
  }
  list.addEventListener('click', e => { const t = e.target.closest('[role="tab"]'); if (t) select(t.dataset.tab); });
  list.addEventListener('keydown', e => {
    const to = nextTab(ids, current, e.key);
    if (to !== current) { e.preventDefault(); select(to, { focus: true }); }
  });
  select(ids.includes(remembered()) ? remembered() : ids[0]);
  return { select, current: () => current };
}
