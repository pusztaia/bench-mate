// @ts-check
// The Trends card's choices (Diagnosis tab): how many shots, which profile. Pure: arrays in, arrays out (tests/run-trend-filter.mjs).

/** The "Last N" choices, in order: [value, label]. 'all' has no number. */
export const TREND_LIMITS = [['10', 'Last 10'], ['20', 'Last 20'], ['40', 'Last 40'], ['all', 'All']];
export const limitValue = limit => (limit === Infinity ? 'all' : String(limit));
export const limitFrom = value => (value === 'all' ? Infinity : Number(value) || 20);

const nameOf = x => String(x?.profile_name ?? x?.shot?.profile_name ?? '').trim();

/** The profiles to choose from: every profile named by a shot of the library (rows, as /api/shots lists them) or by a shot already loaded, with how many shots each has;
 *  alphabetical. [{ name, count }] */
export function profileChoices(rows, shots) {
  const byName = new Map();
  const seen = new Set();
  for (const r of Array.isArray(rows) ? rows : []) {
    const n = nameOf(r);
    if (!n || r.deleted) continue;
    seen.add(r.file ?? `${r.id}:${r.timestamp_iso_utc}`);
    byName.set(n, (byName.get(n) ?? 0) + 1);
  }
  for (const s of Array.isArray(shots) ? shots : []) {   // a loaded shot the library list does not have (a file opened here): counted too
    const n = nameOf(s);
    if (!n) continue;
    if (!byName.has(n)) byName.set(n, 1);
  }
  return [...byName].map(([name, count]) => ({ name, count })).sort((a, b) => a.name.localeCompare(b.name));
}

/** The shots the trend shows: those of the chosen profile ('' = every profile), oldest first, the newest `limit` of them. */
export function pickTrendShots(shots, profile, limit) {
  const stamp = s => String(s?.shot?.timestamp_iso_utc || '');
  const list = (Array.isArray(shots) ? shots : []).filter(s => !profile || nameOf(s) === profile).sort((a, b) => stamp(a).localeCompare(stamp(b)));
  return Number.isFinite(limit) && limit > 0 ? list.slice(-limit) : list;
}

/** The rows of the library to load for a trend: of the chosen profile, the newest `limit`. */
export function rowsToLoad(rows, profile, limit) {
  const list = (Array.isArray(rows) ? rows : []).filter(r => !r.deleted && (!profile || nameOf(r) === profile));
  return Number.isFinite(limit) && limit > 0 ? list.slice(-limit) : list;
}
