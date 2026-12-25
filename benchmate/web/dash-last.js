// @ts-check
// The Dashboard's "Last shot" panel and the "Recent shots" tiles under it: the newest recorded shot with its figures, its chart (the Viewer's drawing, viewer/chart.js) and the one
// change the diagnosis recommends. Reads this server's own copies only (GET /api/shots, /api/shots/<file>?fresh=0): nothing is asked of the machine and nothing is written.
import { esc, api } from './util.js';
import { signatureHtml, shotName, shotFigures, figuresHtml, lowScore } from './shots/shot-table.js';
import { drawChart, tempChart } from './viewer/chart.js';
import { normalizeShot } from './shot-parser.js';

const fin = Number.isFinite;
const RECENT = 6;
const when = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); };
const shotNo = r => globalThis.gmShotNo?.(r.id) ?? r.id;

/** The newest recorded shots of the server's list, newest first. */
export const newestShots = rows => (Array.isArray(rows) ? rows : []).filter(r => r && !r.deleted && r.timestamp_iso_utc)
  .sort((a, b) => String(b.timestamp_iso_utc).localeCompare(String(a.timestamp_iso_utc)));

export function lastHeadHtml(row) {
  const { title, sub } = shotName(row);
  return `<div class="last-title"><p>Last shot, ${esc(when(row.timestamp_iso_utc))}</p><h2>${esc(title)}</h2><p>${sub ? `<span>${esc(sub)}</span>` : ''}<span>#${esc(shotNo(row))}</span></p></div>`
    + `<div class="gm-figs">${figuresHtml(shotFigures({ score: row.tech_score, duration_s: row.duration_s, yield_g: row.final_weight_g, dose_g: row.test ? null : row.dose_g, grind: row.test ? null : row.grind }))}</div>`;
}
export const recentHtml = rows => rows.map(r => `<a class="recent-tile" href="shot-viewer.html?shot=${encodeURIComponent(r.file)}" aria-label="Open shot ${esc(shotNo(r))}">${signatureHtml(r)}`
  + `<span class="rt-row"><b>${fin(r.duration_s) ? `${r.duration_s.toFixed(1)} s` : '–'}</b><b class="rt-score${lowScore(r.tech_score) ? ' low' : ''}">${fin(r.tech_score) ? Math.round(r.tech_score) : '–'}</b></span><span class="rt-name">${esc(shotName(r).title)}</span></a>`).join('');

/** els: { head, chart, next, open, recent }; onLoad(hasShot) after each load. Returns { load() }. */
export function createLastShot(els, { onLoad }) {
  let loaded = false, shot = null, shownKey = '', cursor = NaN, main = null, frame = 0;

  function draw() {
    const width = Math.round(els.chart.clientWidth), height = Math.round(els.chart.clientHeight);
    if (!shot || width < 50 || height < 50) return;
    const withTemp = height >= 300, tempH = withTemp ? Math.round(height * 0.26) : 0;
    const opts = { width, cursorT: cursor, stops: false };
    main = drawChart(shot, { ...opts, height: height - tempH, timeAxis: !withTemp });
    els.chart.innerHTML = main.svg + (withTemp ? tempChart(shot, { ...opts, height: tempH }).svg : '');
  }
  const later = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; draw(); }); };
  new ResizeObserver(later).observe(els.chart);
  const point = e => {
    if (!main?.scales) return;
    const [a, b] = main.domain;
    cursor = Math.min(b, Math.max(a, main.scales.tOf(e.clientX - els.chart.getBoundingClientRect().left)));
    later();
  };
  els.chart.addEventListener('pointermove', point);
  els.chart.addEventListener('pointerdown', point);
  for (const type of ['pointerleave', 'pointercancel']) els.chart.addEventListener(type, () => { cursor = NaN; later(); });

  // the change to try next, from the same diagnosis as the Viewer's; left out when it cannot be worked out
  async function advice(row, norm) {
    const [{ diagnoseShot }, profile] = await Promise.all([import('./diagnostic-engine.js'), row.profile_file ? api(`/api/profiles/${encodeURIComponent(row.profile_file)}`) : null]);
    const d = diagnoseShot(norm, profile, { descriptors: norm.notes?.notes || '' }, []);
    return d.tooShort || d.notScored ? '' : d.recommendation?.action || '';
  }

  async function load() {
    let rows;
    try { rows = newestShots(await api('/api/shots')); } catch { if (!loaded) onLoad(false); return; }   // the server is away: what is shown stays
    const row = rows[0];
    loaded = !!row;
    if (!row) { onLoad(false); return; }
    const show = () => { els.head.innerHTML = lastHeadHtml(row); els.recent.innerHTML = recentHtml(rows.slice(1, RECENT + 1)); };
    show();
    els.open.href = `shot-viewer.html?shot=${encodeURIComponent(row.file)}`;
    els.recent.hidden = rows.length < 2;
    onLoad(true);
    // a new shot has no score yet: worked out once and kept by the server, as on Shots
    const seen = rows.slice(0, RECENT + 1);
    if (seen.some(r => !r.scored)) import('./tech-scores.js').then(m => m.scoreShots(seen, { onScore: (file, score) => { const r = seen.find(x => x.file === file); if (r) { r.tech_score = score; r.scored = true; } } })).then(show).catch(() => { /* the score stays a dash */ });
    const key = `${row.file} ${row.timestamp_iso_utc}`;
    if (key === shownKey) return;
    try {
      const norm = normalizeShot(await api(`/api/shots/${encodeURIComponent(row.file)}?fresh=0`));
      shot = norm; shownKey = key; draw();
      els.next.textContent = '';
      const text = await advice(row, norm);
      if (shownKey === key && text) els.next.innerHTML = `<span>Next shot:</span> <b>${esc(text)}</b>`;
    } catch { if (shownKey !== key) { shot = null; els.chart.innerHTML = '<p class="empty">The chart of this shot could not be read.</p>'; } }
  }
  return { load };
}
