// @ts-check
// Shot files from the computer (drag and drop, the file picker, a folder): which ones are shot logs, what to skip, and the status line.
// Pure apart from reading the file objects it is given (anything with name and text()).

/** A shot log has a non-empty list of samples; a profile, a bare array or any other JSON does not. */
export function isShotLog(json) {
  return !!json && typeof json === 'object' && !Array.isArray(json) && Array.isArray(json.samples) && json.samples.length > 0;
}

/** The identity of a shot: its number and time (the same shot read twice, or also on the server, is one shot). */
export function shotKey(json) {
  const s = json?.shot ?? {};
  return `${s.id ?? json?.index_entry?.id ?? ''}|${s.timestamp_iso_utc ?? s.timestamp ?? ''}`;
}

/**
 * Read files: { shots: [{ name, json, key }], skipped: [{ name, reason }] } with reason 'unreadable' (not JSON), 'not a shot log' or 'duplicate'.
 * `known` holds the keys already in the library, so a shot read before is not added twice.
 */
export async function readShotFiles(files, { known = new Set() } = {}) {
  const seen = new Set(known), shots = [], skipped = [];
  for (const file of files) {
    let json;
    try {
      json = JSON.parse(await file.text());
    } catch {
      skipped.push({ name: file.name, reason: 'unreadable' });
      continue;
    }
    if (!isShotLog(json)) { skipped.push({ name: file.name, reason: 'not a shot log' }); continue; }
    const key = shotKey(json);
    if (seen.has(key)) { skipped.push({ name: file.name, reason: 'duplicate' }); continue; }
    seen.add(key);
    shots.push({ name: file.name, json, key });
  }
  return { shots, skipped };
}

/** The line under the library after loading files: '2 shots loaded, 1 file skipped (not a shot log). Total: 5.' */
export function loadStatus({ loaded, skipped, total }) {
  const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  return `${plural(loaded, 'shot')} loaded${skipped ? `, ${plural(skipped, 'file')} skipped (not a shot log)` : ''}. Total: ${total}.`;
}
