// @ts-check
// Groups the saved profiles (Profiles -> Saved here) by coffee. A label is cut at its first " · " or " - ": the coffee, then the style. The same coffee is one
// group, the same style within it one item whose older versions fold underneath. A label without a separator is a plain item. Pure: nothing is read or sent.
const squash = s => String(s ?? '').replace(/\s+/g, ' ').trim();
const same = s => squash(s).toLowerCase();
const SEPARATORS = [' · ', ' - '];

export function splitLabel(label) {
  const text = squash(label);
  let at = -1, len = 0;
  for (const sep of SEPARATORS) { const i = text.indexOf(sep); if (i > 0 && (at < 0 || i < at)) { at = i; len = sep.length; } }
  const coffee = at > 0 ? text.slice(0, at).trim() : '', style = at > 0 ? text.slice(at + len).trim() : '';
  return coffee && style ? { coffee, style } : { coffee: null, style: text };
}

// the newest change first, a row without a time last, then by name
const stamp = r => String(r.modified_utc || '');
const newest = (a, b) => stamp(b).localeCompare(stamp(a)) || String(a.file).localeCompare(String(b.file));
const latest = rows => rows.reduce((m, r) => (stamp(r) > m ? stamp(r) : m), '');

/** rows: the saved profiles ({file, label, modified_utc}). Returns [{coffee|null, items: [{label, versions: [row, ...newest first]}]}], the newest group first. */
export function groupProfiles(rows) {
  const groups = new Map();
  for (const row of Array.isArray(rows) ? rows : []) {
    const { coffee, style } = splitLabel(row.label || row.file);
    const gkey = coffee ? `c:${same(coffee)}` : `p:${same(style)}`;
    if (!groups.has(gkey)) groups.set(gkey, { coffee, items: new Map(), rows: [] });
    const g = groups.get(gkey);
    g.rows.push(row);
    const ikey = same(style);
    if (!g.items.has(ikey)) g.items.set(ikey, []);
    g.items.get(ikey).push(row);
  }
  const order = (a, b) => latest(b.rows ?? b).localeCompare(latest(a.rows ?? a));
  return [...groups.values()].map(g => {
    const items = [...g.items.values()].map(versions => {
      versions.sort(newest);
      return { label: splitLabel(versions[0].label || versions[0].file).style, versions, rows: versions };
    }).sort((a, b) => order(a, b) || a.label.localeCompare(b.label));
    const top = g.rows.slice().sort(newest)[0];
    return { coffee: g.coffee ? splitLabel(top.label).coffee : null, items: items.map(({ label, versions }) => ({ label, versions })), rows: g.rows };
  }).sort((a, b) => order(a, b) || String(a.coffee ?? a.items[0].label).localeCompare(String(b.coffee ?? b.items[0].label)))
    .map(({ coffee, items }) => ({ coffee, items }));
}
