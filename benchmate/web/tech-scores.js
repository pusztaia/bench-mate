// @ts-check
// Each shot's technical score (the Viewer's diagnosis: diagnoseShot(...).technicalScore), worked out once in the
// browser and kept by the server (POST /api/insights/scores, under the row's score_key). Used by Shots -> Viewer
// (the list) and Shots -> Insights. Rows come from GET /api/shots or /api/insights: {file, score_key,
// profile_file, scored}. Only one run at a time per page; a call during a run is taken up after it.
import { normalizeShot } from './shot-parser.js';
import { diagnoseShot } from './diagnostic-engine.js';
import { api } from './util.js';


// The score of one shot JSON (null: too short to evaluate).
export function technicalScore(shotJson, profile) {
  const d = diagnoseShot(normalizeShot(shotJson), profile || null, {}, []);
  return d.tooShort ? null : d.technicalScore;
}

let running = false, queued = null;

/**
 * Work out the rows without a current score, newest first.
 * onScore(file, score): one shot done (null = too short or unreadable); onProgress(done, total) before each
 * shot and (total, total) at the end; onBatch(): after every 10 saved.
 * @param {any} rows @param {any} [opts]
 */
export async function scoreShots(rows, { onScore, onProgress, onBatch } = {}) {
  if (running) { queued = { rows, opts: { onScore, onProgress, onBatch } }; return; }
  running = true;
  try {
    const todo = rows.filter(r => r.file && r.score_key && !r.scored).sort((a, b) => (b.id ?? 0) - (a.id ?? 0));
    const profiles = new Map();
    const profile = file => {
      if (!file) return Promise.resolve(null);
      if (!profiles.has(file)) profiles.set(file, api(`/api/profiles/${encodeURIComponent(file)}`));   // a failure rejects: the shot is tried again next time
      return profiles.get(file);
    };
    let batch = [], done = 0;
    const flush = async () => {
      if (!batch.length) return;
      const scores = batch; batch = [];
      try { await api('/api/insights/scores', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scores }) }); }
      catch { /* worked out again next time */ }
      onBatch?.();
    };
    for (const row of todo) {
      onProgress?.(done, todo.length);
      let score = null, shotJson, profileJson;
      try {
        // the file as stored (?raw=1): no note read from the machine, the score does not use it
        shotJson = await api(`/api/shots/${encodeURIComponent(row.file)}?raw=1`);
        profileJson = await profile(row.profile_file);
      } catch {
        // not readable now (network, server restart): nothing is kept, so the next run tries it again. A score worked out
        // without its profile would be wrong and stay under the profile's key.
        done++;
        continue;
      }
      try { score = technicalScore(shotJson, profileJson); } catch { score = null; }   // a shot that cannot be evaluated stays unscored
      done++;
      onScore?.(row.file, score);
      batch.push({ file: row.file, key: row.score_key, score });
      if (batch.length >= 10) await flush();
    }
    await flush();
    if (todo.length) onProgress?.(todo.length, todo.length);
  } finally {
    running = false;
    if (queued) { const next = queued; queued = null; scoreShots(next.rows, next.opts); }
  }
}
