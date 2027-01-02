// @ts-check
// The Shot Viewer's state: the shots synced here (server rows), the shots read from files (local), which one is open and its data.
// Pages subscribe and redraw; nothing here touches the DOM. Reads this server's routes only.
import { normalizeShot } from '../shot-parser.js';
import { rowFromShotFile } from './library.js';

import { api, post } from '../util.js';

export function createStore({ askAgain = [2000, 4000, 8000, 15000] } = {}) {
  const listeners = new Set();
  const state = { rows: [], local: new Map(), selected: null, shot: null, serverOk: false, error: '' };
  const emit = what => listeners.forEach(fn => fn(what, state));
  const store = {
    state,
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    /** server rows + the shots read from files */
    all: () => [...state.rows, ...[...state.local.values()].map(l => l.row)],
    rowOf: key => store.all().find(r => r.key === key) ?? null,
    keys: () => new Set([...state.local.values()].map(l => l.key)),

    async loadRows() {
      try {
        const rows = await api('/api/shots');
        state.rows = rows.filter(r => !r.deleted).map(r => ({ ...r, key: r.file }));
        state.serverOk = true;
      } catch (err) {
        state.serverOk = false;
        state.error = err.message;
      }
      emit('rows');
    },

    addLocal(shots) {
      for (const s of shots) state.local.set(`local:${s.key}`, { key: s.key, json: s.json, row: rowFromShotFile(s) });
      emit('rows');
    },

    /** Open one shot: from this server (its file name) or from a file read here (local:...). */
    async select(key) {
      const row = store.rowOf(key);
      if (!row) return;
      state.selected = key;
      state.error = '';
      try {
        // from this server's own copy at once (?fresh=0); the GaggiMate's current note is asked for afterwards (1.5.94: opening waited for the machine)
        const raw = row.local ? state.local.get(key).json : await api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`);
        if (state.selected !== key) return;   // another shot was picked meanwhile
        state.shot = { key, row, raw, norm: normalizeShot(raw) };
      } catch (err) {
        if (state.selected !== key) return;   // an error of an older pick must not blank the shot opened since
        state.shot = null;
        state.error = err.message;
      }
      emit('shot');
      if (!row.local && state.shot) { store.refreshNote(key, row); store.lateFirmware(key, row); }
    },

    /** A shot opened right after it was pulled: the server has asked the machine for its firmware but may not have the answer yet. Asked again a few times ('firmware' when it is there). */
    async lateFirmware(key, row) {
      const waiting = () => state.selected === key && state.shot?.key === key && !state.shot.raw.firmware;
      if (!(Math.abs(Date.now() - Date.parse(state.shot.raw.shot?.timestamp_iso_utc)) < 600000)) return;   // an older shot: not known for good
      for (const ms of askAgain) {
        if (!waiting()) return;
        await new Promise(r => setTimeout(r, ms));
        const raw = await api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`).catch(() => null);
        if (raw?.firmware && waiting()) { state.shot.raw.firmware = raw.firmware; emit('firmware'); return; }
      }
    },

    /** The machine's current note for the open shot: the page is drawn again only when it differs from what is shown. A machine that cannot be read changes nothing. */
    async refreshNote(key, row) {
      try {
        const raw = await api(`/api/shots/${encodeURIComponent(row.file)}`);
        const shown = state.shot?.raw;
        if (state.selected !== key || !shown || JSON.stringify([raw.notes, raw.local_notes]) === JSON.stringify([shown.notes, shown.local_notes])) return;
        state.shot = { key, row, raw, norm: normalizeShot(raw) };
        emit('shot');
      } catch { /* the copy shown stands */ }
    },

    /** Change what the list shows for a shot (a new rating, for instance) without reloading everything. */
    patchRow(key, fields) {
      const row = store.rowOf(key);
      if (row) Object.assign(row, fields);
      emit('rows');
    },

    /** Take shots away from the list (deleted here). */
    drop(keys) {
      const gone = new Set(keys);
      state.rows = state.rows.filter(r => !gone.has(r.key));
      for (const k of gone) state.local.delete(k);
      if (gone.has(state.selected)) { state.selected = null; state.shot = null; emit('shot'); }
      emit('rows');
    },
  };
  return store;
}
