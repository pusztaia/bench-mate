// @ts-check
import { RANGES, beanForShot, beansWithShots, filterShots, headline, trendPoints, movingAverage, recipe, recipesByCoffee, linkedCount, weeklySpend, coffeeYear, yearWeeks, streaks, dayKey, dayLabel, scoreRange } from './insights-engine.js';
import { scoreShots } from './tech-scores.js';
import { niceTicks } from './charts/core.js';
import { pickShots, shotDetail, coachContext, coachKey, sentLine, profileCount } from './coach-context.js';
import { normalizeShot } from './shot-parser.js';
import { diagnoseShot } from './diagnostic-engine.js';
import { esc, api } from './util.js';

const $ = id => document.getElementById(id);
const state = { rows: [], beans: [], countries: [], home: null, query: '', beanId: '', range: '30', mapKey: null };
try { const saved = localStorage.getItem('gm-insights-range'); if (RANGES.some(r => r[0] === saved)) state.range = saved; } catch {}
const days = () => /** @type {any} */ (RANGES.find(r => r[0] === state.range)[2]);
const rangeText = () => (Number.isFinite(days()) ? `${days()} days` : 'all shots');

// --- the time range (remembered per browser) and the filter -----------------------
$('ranges').innerHTML = RANGES.map(([k, label]) => `<button type="button" data-range="${k}" aria-pressed="${k === state.range}">${label}</button>`).join('');
$('ranges').addEventListener('click', e => {
  const b = e.target.closest('[data-range]');
  if (!b) return;
  state.range = b.dataset.range;
  try { localStorage.setItem('gm-insights-range', state.range); } catch {}
  $('ranges').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  render();
});
let typing = 0;
$('beanPick').addEventListener('change', () => { state.beanId = $('beanPick').value; render(); });
// The coffees of the Beans library that have shots here, with their shot count.
function renderBeanPick() {
  const list = beansWithShots(state.rows, state.beans);
  if (state.beanId && !list.some(x => x.bean.id === state.beanId)) state.beanId = '';
  $('beanPick').innerHTML = '<option value="">All coffees</option>' + list.map(({ bean, count }) =>
    `<option value="${esc(bean.id)}"${bean.id === state.beanId ? ' selected' : ''}>${esc(bean.name)}${bean.roaster ? ` · ${esc(bean.roaster)}` : ''} (${count})</option>`).join('');
}
$('query').addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(() => { state.query = $('query').value; render(); }, 150); });

// --- AI coach: one coffee's shots to Google Gemini, only on *Ask AI* (coach-context.js, POST /api/coach) --------
// kept: 'beanId|mode' -> the answer kept on the server (null while none or not read yet); asking: the slot being asked.
const coach = { mode: 'dial_in', status: null, kept: new Map(), asking: '', error: null };
try { const m = localStorage.getItem('gm-insights-coach-mode'); if (m === 'dial_in' || m === 'review') coach.mode = m; } catch {}
const coachSlot = () => `${state.beanId}|${coach.mode}`;
$('coachModes').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === coach.mode)));
$('coachModes').addEventListener('click', e => {
  const b = e.target.closest('[data-mode]');
  if (!b) return;
  coach.mode = b.dataset.mode;
  try { localStorage.setItem('gm-insights-coach-mode', coach.mode); } catch {}
  $('coachModes').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  renderCoach();
});
const fmtNum = (v, unit) => (v == null ? '–' : `${Number.isInteger(v) ? v : v.toFixed(1)}${unit}`);

// "5 of 6 shots sent": rec.shot_ids is kept with the answer, rec.picked only while this page asked it
function sentCount(rec) {
  const n = rec.shot_ids?.length ?? 0;
  return `${n}${rec.picked > n ? ` of ${rec.picked}` : ''} shot${(rec.picked || n) === 1 ? '' : 's'} sent${rec.picked > n ? ' (the others could not be read)' : ''}`;
}

function coachAnswerHtml(rec, currentKey) {
  const a = rec.answer || {}, r = a.recipe || {}, ch = r.changed || 'none';
  const cell = (key, label, value) => `<td data-label="${label}"${ch === key ? ' class="changed"' : ''}>${esc(value)}</td>`;
  const when = rec.created_at ? new Date(rec.created_at).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '';
  const title = coach.mode === 'dial_in' ? 'Next shot' : 'Best recipe so far';
  return (a.headline ? `<p class="co-headline">${esc(a.headline)}</p>` : '')
    + (a.what_happened ? `<p>${esc(a.what_happened)}</p>` : '')
    + `<div><div class="co-eyebrow">${title}${ch !== 'none' ? ` · changed: ${esc(ch)}` : ''}</div>`
    + '<table class="co-recipe"><thead><tr><th>Grind</th><th>Dose</th><th>Yield</th><th>Ratio</th><th>Temperature</th></tr></thead><tbody><tr>'
    + cell('grind', 'Grind', r.grind || '–') + cell('dose', 'Dose', fmtNum(r.dose_g, ' g')) + cell('yield', 'Yield', fmtNum(r.yield_g, ' g'))
    + cell('ratio', 'Ratio', r.ratio == null ? '–' : `1:${r.ratio.toFixed(2)}`) + cell('temperature', 'Temperature', fmtNum(r.temperature_c, ' °C'))
    + '</tr></tbody></table>'
    + (r.based_on_shots?.length ? `<div class="co-based">Based on shot${r.based_on_shots.length === 1 ? '' : 's'} ${r.based_on_shots.map(i => `#${esc((globalThis.gmShotNo?.(i) ?? i))}`).join(', ')}</div>` : '')
    + '</div>'
    + (a.try_next?.length ? `<div><div class="co-eyebrow">Try next</div><ol class="co-try">${a.try_next.map(t => `<li>${esc(t)}</li>`).join('')}</ol></div>` : '')
    + (a.caveat ? `<p class="co-meta">${esc(a.caveat)}</p>` : '')
    + (rec.context_key !== currentKey ? '<p class="co-stale">New shots or ratings since this was written: ask again for an up-to-date answer.</p>' : '')
    + `<p class="co-meta">${sentCount(rec)} · ${esc(rec.model || 'Gemini')}${when ? ` · ${esc(when)}` : ''}${a.confidence ? ` · ${esc(a.confidence)} confidence` : ''} · a suggestion, not a measurement</p>`;
}

async function renderCoach() {
  const bean = state.beans.find(b => b.id === state.beanId);
  const ask = $('coachAsk'), answer = $('coachAnswer'), err = $('coachError'), slot = coachSlot();
  const error = coach.error?.slot === slot ? coach.error.text : '';
  err.hidden = !error; err.textContent = error;
  $('coach').classList.toggle('idle', !bean);
  if (!bean) {
    $('coachSent').textContent = 'Pick a coffee above to ask the coach.';
    ask.hidden = true; answer.hidden = true;
    return;
  }
  if (!coach.status) coach.status = await api('/api/explain/status').catch(() => ({ enabled: false, reason: 'the server did not say whether Gemini is set up.' }));
  if (coachSlot() !== slot) return;  // the coffee or mode changed meanwhile: that render shows it
  const picked = pickShots(state.rows, bean, state.beans, coach.mode);
  const profiles = profileCount(picked.rows);
  const fallback = coach.mode !== 'dial_in' ? '' : {
    'no-open-bag': 'No bag of this coffee is open, so the coffee\'s newest shots are used. ',
    'bag-empty-usage': 'No shot has been recorded from the bag in use yet, so the coffee\'s newest are used. ',
    'bag-shots-not-here': 'The bag\'s shots are not among the shots here (deleted on GaggiMate, or not synced yet), so the coffee\'s newest are used. ',
  }[picked.reason] || '';
  const whose = coach.mode === 'dial_in' && picked.source === 'bag' ? 'of this bag' : 'of this coffee';
  $('coachSent').textContent = !coach.status.enabled ? `Not set up: ${coach.status.reason || 'an AI is to be set up in Settings → AI.'} Nothing is sent anywhere without it.`
    : !picked.enough ? `${fallback}Only ${picked.count} shot${picked.count === 1 ? '' : 's'} ${whose}: at least 3 are needed.`
    : picked.pending ? `${fallback}Working out the technical score of ${picked.pending} of these shots first…`
    : `${fallback}Sends to the AI of Settings → AI ${sentLine(coach.mode, picked, bean, profiles)} Only when you press the button.`;
  const rec = coach.kept.get(slot);
  ask.hidden = !coach.status.enabled;
  ask.disabled = !picked.enough || picked.pending > 0 || !!coach.asking;
  ask.textContent = coach.asking === slot ? 'Asking AI…' : rec ? 'Ask again' : 'Ask AI';
  answer.hidden = !rec;
  if (rec) answer.innerHTML = coachAnswerHtml(rec, coachKey(coach.mode, picked.rows));
  if (!coach.kept.has(slot)) {
    coach.kept.set(slot, null);
    api(`/api/coach/${encodeURIComponent(bean.id)}?mode=${coach.mode}`)
      .then(found => { if (!coach.kept.get(slot)) coach.kept.set(slot, found); if (coachSlot() === slot) renderCoach(); })
      .catch(() => {});  // 404: none kept yet
  }
}

$('coachAsk').addEventListener('click', async () => {
  const bean = state.beans.find(b => b.id === state.beanId);
  if (!bean || coach.asking) return;
  const mode = coach.mode, slot = coachSlot(), picked = pickShots(state.rows, bean, state.beans, mode);
  if (!picked.enough || picked.pending) return;
  coach.asking = slot; coach.error = null; renderCoach();
  try {
    const profiles = new Map();
    for (const f of new Set(picked.rows.map(r => r.profile_file).filter(Boolean))) {
      profiles.set(f, await api(`/api/profiles/${encodeURIComponent(f)}`).catch(() => null));
    }
    const details = new Map();
    if (mode === 'dial_in') {
      for (const [i, r] of picked.rows.entries()) {
        $('coachMeta').textContent = `Loading shot ${i + 1} of ${picked.rows.length}…`;
        try {
          // the file as stored (no note read from the machine), with the rating and notes as Insights shows them
          const raw = await api(`/api/shots/${encodeURIComponent(r.file)}?raw=1`);
          raw.notes = { ...(raw.notes || {}), ...r.notes, rating: r.rating };
          const shot = normalizeShot(raw);
          details.set(r.id, shotDetail(shot, diagnoseShot(shot, profiles.get(r.profile_file) || null, {}, [])));
        } catch { /* left out, counted below */ }
      }
      if (details.size < 3) throw new Error(`Only ${details.size} of ${picked.rows.length} shots could be read: at least 3 are needed.`);
    }
    $('coachMeta').textContent = mode === 'dial_in' && details.size < picked.rows.length
      ? `${details.size} of ${picked.rows.length} shots could be read. Asking AI…` : 'Asking AI…';
    const rec = await api('/api/coach', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bean_id: bean.id, mode, context: coachContext({ mode, bean, rows: picked.rows, details, profiles }), context_key: coachKey(mode, picked.rows) }) });
    coach.kept.set(slot, { ...rec, picked: picked.rows.length });
  } catch (e) {
    coach.error = { slot, text: e.message };
  } finally {
    coach.asking = '';
    $('coachMeta').textContent = '';
    renderCoach();
  }
});

// --- drawing ---------------------------------------------------------------------
const fmtScore = v => (v == null ? '–' : String(Math.round(v)));
const shortDate = t => new Date(t).toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit' });
const plural = (n, w) => `${w}${n === 1 ? '' : 's'}`;

function renderHero(h) {
  $('heroWord').textContent = h.word;
  $('heroDetail').textContent = h.detail;
  $('starAvg').textContent = fmtScore(h.starMean);
  $('techAvg').textContent = fmtScore(h.techMean);
}

function showEmpty(svg, text) {
  let el = svg.parentElement.querySelector('.in-empty');
  svg.style.display = text ? 'none' : '';
  if (!text) { el?.remove(); return; }
  if (!el) { el = document.createElement('div'); el.className = 'in-empty'; svg.after(el); }
  el.textContent = text;
}

// The trend's lines, chosen in its legend (remembered per browser); by default the technical score, its
// 7-day moving average (a lighter blue, so it is not only told by its width) and the stars' average, the
// headline's first figure.
const TECH_AVG = 'color-mix(in srgb,var(--gm-info) 55%,var(--gm-text))';
const TREND_SERIES = [
  { key: 'tech', label: 'Technical', color: 'var(--gm-info)' },
  { key: 'techAvg', label: 'Technical · 7-day average', color: TECH_AVG, avg: true },
  { key: 'star', label: 'Stars', color: 'var(--gm-good)' },
  { key: 'starMean', label: 'Stars · average', color: 'var(--gm-good)', dashed: true },
];
const trendShown = new Set((() => {
  try { const v = JSON.parse(localStorage.getItem('gm-insights-trend') || 'null'); if (Array.isArray(v)) return v; } catch {}
  return ['tech', 'techAvg', 'starMean'];
})());

// Touch screens show no <title> tooltip: a tap on a trend point or a day shows its text, until the next tap.
function tapTips(svg) {
  svg.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse') return;
    const text = e.target.closest?.('circle,rect')?.querySelector('title')?.textContent;
    const tip = $('tapTip');
    if (!text) { tip.hidden = true; return; }
    tip.textContent = text; tip.hidden = false;
    const x = Math.min(window.innerWidth - tip.offsetWidth - 8, Math.max(8, e.clientX - tip.offsetWidth / 2));
    tip.style.left = `${x}px`; tip.style.top = `${Math.max(8, e.clientY - tip.offsetHeight - 14)}px`;
  });
}
document.addEventListener('pointerdown', e => { if (!e.target.closest?.('#trendChart,#heat,#spendChart,#gramsChart')) $('tapTip').hidden = true; });
document.addEventListener('scroll', () => { $('tapTip').hidden = true; }, { passive: true });
$('trendLegend').addEventListener('click', e => {
  const b = e.target.closest('[data-series]');
  if (!b) return;
  const key = b.dataset.series;
  if (trendShown.has(key)) trendShown.delete(key); else trendShown.add(key);
  try { localStorage.setItem('gm-insights-trend', JSON.stringify([...trendShown])); } catch {}
  render();
});

// One point per shot of the range, evenly spaced. The moving average is worked out over the filtered shots
// (`all`), so the range's first points have their full 7 days. Drawn at the chart's shown width.
function renderTrend(rows, h, all) {
  const svg = $('trendChart');
  state.trendArgs = [rows, h, all];  // redrawn at its new size when the card grows (the map beside it loads later)
  $('trendRange').textContent = rangeText();
  $('trendLegend').innerHTML = TREND_SERIES.map(d => `<button type="button" data-series="${d.key}" aria-pressed="${trendShown.has(d.key)}" style="color:${d.color}">`
    + `<i class="${d.dashed ? 'dashed' : d.avg ? 'thick' : ''}"></i>${esc(d.label)}${d.key === 'starMean' && h.starMean != null ? ` Ø ${Math.round(h.starMean)}` : ''}</button>`).join('');
  const inRange = new Set(rows.map(r => r.file));
  const pts = movingAverage(trendPoints(all), 'tech').filter((p, i) => inRange.has(all[i].file));
  const show = key => trendShown.has(key);
  const vals = [...(show('tech') ? pts.map(p => p.tech) : []), ...(show('techAvg') ? pts.map(p => p.techAvg) : []),
    ...(show('star') ? pts.map(p => p.star) : []), ...(show('starMean') && h.starMean != null ? [h.starMean] : [])].filter(v => v != null);
  if (!trendShown.size) { svg.innerHTML = ''; return showEmpty(svg, 'Choose a line above.'); }
  if (!vals.length) { svg.innerHTML = ''; return showEmpty(svg, 'No rated or scored shot in this range.'); }
  showEmpty(svg, null);
  const box = svg.getBoundingClientRect();
  const W = Math.max(280, Math.round(box.width || 600)), H = Math.max(230, Math.round(box.height || 230));
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const L = 34, R = 10, T = 10, B = 34;
  const [lo, hi] = scoreRange(vals);   // follows the data (80..100 when every shot scores 100), not a fixed 60..100
  const x = i => L + (pts.length === 1 ? (W - L - R) / 2 : i * (W - L - R) / (pts.length - 1));
  const y = v => T + (hi - v) / (hi - lo) * (H - T - B);
  let out = '';
  for (const v of niceTicks(lo, hi, 5)) {
    out += `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--gm-line)"/><text x="${L - 6}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${Math.round(v)}</text>`;
  }
  const every = Math.max(1, Math.ceil(pts.length / Math.max(2, Math.floor((W - L - R) / 56))));
  pts.forEach((p, i) => { if (i % every === 0) out += `<text x="${x(i).toFixed(1)}" y="${H - 12}" text-anchor="middle">${shortDate(p.t)}</text>`; });
  if (show('starMean') && h.starMean != null) out += `<line x1="${L}" x2="${W - R}" y1="${y(h.starMean).toFixed(1)}" y2="${y(h.starMean).toFixed(1)}" stroke="var(--gm-good)" stroke-opacity=".7" stroke-dasharray="5 4"/>`;
  const line = (key, color, width, opacity = 1) => {
    const d = pts.map((p, i) => [p, i]).filter(([p]) => p[key] != null).map(([p, i], n) => `${n ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join('');
    return d ? `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-opacity="${opacity}" stroke-linejoin="round" stroke-linecap="round"/>` : '';
  };
  // with its average shown, the technical score's own line steps back
  if (show('tech')) out += line('tech', 'var(--gm-info)', 1.4, show('techAvg') ? 0.45 : 1);
  if (show('techAvg')) out += line('techAvg', TECH_AVG, 3.2);
  if (show('star')) out += line('star', 'var(--gm-good)', 2.2);
  const r = pts.length > 80 ? 2 : 3.5;
  pts.forEach((p, i) => {
    const tip = `#${(globalThis.gmShotNo?.(p.id) ?? p.id) ?? '?'} · ${new Date(p.t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}`
      + `${p.star != null ? ` · ${'★'.repeat(p.star / 20)} (${p.star})` : ''}${p.tech != null ? ` · technical ${p.tech}` : ''}`
      + `${p.techAvg != null ? ` · 7-day average ${Math.round(p.techAvg)}` : ''}`;
    if (show('tech') && p.tech != null) out += `<circle cx="${x(i).toFixed(1)}" cy="${y(p.tech).toFixed(1)}" r="${(r * 0.7).toFixed(1)}" fill="var(--gm-info)"${show('techAvg') ? ' fill-opacity=".55"' : ''}><title>${esc(tip)}</title></circle>`;
    if (show('star') && p.star != null) out += `<circle cx="${x(i).toFixed(1)}" cy="${y(p.star).toFixed(1)}" r="${r}" fill="${p.star < 60 ? 'var(--gm-warn)' : 'var(--gm-good)'}"><title>${esc(tip)}</title></circle>`;
  });
  svg.innerHTML = out;
  // for a screen reader: what the chart shows
  const techs = pts.map(p => p.tech).filter(v => v != null);
  svg.setAttribute('aria-label', `Score per shot: ${pts.length} ${plural(pts.length, 'shot')}`
    + (techs.length ? `, technical ${Math.min(...techs)} to ${Math.max(...techs)}, the newest ${techs.at(-1)}` : '')
    + (h.starMean != null ? `, stars on average ${Math.round(h.starMean)}` : ''));
}

// The recipe: one coffee picked, its values; all coffees, one row per coffee (two coffees' grind range is no recipe).
function recipeVals(r) {
  const item = (k, v) => `<div><dt>${k}</dt><dd>${v == null ? '–' : esc(v)}</dd></div>`;
  return `<dl class="rc-vals">${item('Brew time', r.brewTimeS == null ? null : `${Math.round(r.brewTimeS)} s`)}`
    + item('Grind', r.grind)
    + item('Dose', r.doseG == null ? null : `${r.doseG.toFixed(1)} g`)
    + item('Yield', r.yieldG == null ? null : `${r.yieldG.toFixed(1)} g`)
    + `${item('Ratio', r.ratio == null ? null : `1:${r.ratio.toFixed(2)}`)}</dl>`;
}
function renderRecipe(rows) {
  $('recipeRange').textContent = rangeText();
  if (state.beanId || !rows.length) { $('recipe').innerHTML = `<div class="rc">${recipeVals(recipe(rows))}</div>`; return; }
  $('recipe').innerHTML = recipesByCoffee(rows, state.beans).map(r =>
    `<div class="rc"><div class="rc-name${r.name ? '' : ' none'}">${esc(r.name || 'No coffee noted')}<small>${r.count} ${plural(r.count, 'shot')}</small></div>${recipeVals(r)}</div>`).join('');
}

// The shots' coffees from the library by origin country, counted in shots; redrawn only when that changes.
async function renderMap(rows) {
  // the map sees only the shots whose coffee is in the library: say how many those are
  $('worldMap').hidden = !state.beans.length;   // no coffee in the library yet: no map of nothing
  const linked = linkedCount(rows, state.beans);
  $('mapCoverage').innerHTML = !rows.length || linked === rows.length ? ''
    : `${linked} of ${rows.length} ${plural(rows.length, 'shot')} have a coffee from the <a href="beans.html">library</a>; the others are not on the map. Pick the coffee when you rate a shot in the <a href="shot-viewer.html">Viewer</a>.`;
  const counts = new Map();
  for (const row of rows) { const b = beanForShot(row, state.beans); if (b) counts.set(b, (counts.get(b) || 0) + 1); }
  const beans = [...counts.keys()];
  const key = JSON.stringify([beans.map(b => [b.id, counts.get(b)]), state.home]);
  if (key === state.mapKey) return;
  state.mapKey = key;
  try {
    const m = await import('./world-map.js');
    await m.renderWorldMap($('worldMap'), { beans, countries: state.countries, inStock: () => true, home: state.home, unit: 'shot',
      weight: b => counts.get(b) || 0, onPick: name => { $('query').value = name; state.query = name; render(); } });
  } catch (e) { $('worldMap').querySelector('.wm-hint').textContent = `The map could not be drawn: ${e.message}`; }
}

// --- Coffee spend: what the coffee of the shots cost, week by week, stacked by coffee ---------------
// A coffee's colour follows the coffee (its place in the library by name), never its rank in the chart, so a
// filter does not repaint it; past the seventh, "Other" (grey).
const CAT_SLOTS = 7;
function coffeeColor(name) {
  const names = [...new Set(state.beans.map(b => b.name))].sort((a, b) => a.localeCompare(b));
  const i = names.indexOf(name);
  return i >= 0 && i < CAT_SLOTS ? `var(--gm-cat-${i + 1})` : 'var(--gm-cat-other)';
}
function money(v, cur) {
  const n = Math.abs(v) >= 100 ? Math.round(v).toLocaleString('en-US') : v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return cur ? `${n} ${cur}` : n;
}
// Four round steps from 0 that cover the biggest week closely (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8 × 10ⁿ).
function moneyTicks(max) {
  if (!(max > 0)) return [0, 1, 2, 3, 4];
  const raw = max / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map(m => m * mag).find(s => s * 4 >= max);
  return [0, 1, 2, 3, 4].map(k => k * step);
}
function renderSpend(rows) {
  const sp = weeklySpend(rows, state.beans, { now: Date.now(), days: days(), currency: state.currency });
  state.spend = sp;
  const cur = sp.currency, n = sp.weeks.length;
  // the weekly averages from the first week with a priced shot (cost), with any shot (grams); empty weeks before do not count
  const first = sp.weeks.findIndex(w => w.shots), avgWeeks = first < 0 ? n : n - first;
  const firstAny = sp.weeks.findIndex(w => w.shots || w.unpricedShots), gramWeeks = firstAny < 0 ? n : n - firstAny;
  $('spendRange').textContent = `${rangeText()} · ${n} weeks shown`;
  // how many of the shots have a cost: under the total, so a total of a few shots does not pass for the whole
  const allShots = sp.shots + sp.unpriced + sp.otherCurrency;
  const coverage = !allShots ? 'no shots in these weeks'
    : sp.shots === allShots ? `all ${allShots} ${plural(allShots, 'shot')} priced`
    : `<em class="part">${sp.shots} of ${allShots} shots priced</em>` + (sp.unpriced ? ` · <a href="beans.html">price ${sp.unpriced} more →</a>` : '');
  // the last full week (the newest is still running) against the weekly average
  const avg = sp.shots ? sp.total / avgWeeks : 0, lastFull = n - 2;
  let weekLine = sp.shots ? `${avgWeeks} ${plural(avgWeeks, 'week')} with priced shots` : '';
  if (avg > 0 && lastFull >= Math.max(0, first)) {
    const lw = sp.weeks[lastFull].total, pct = Math.round(100 * (lw - avg) / avg);
    weekLine = `last week ${esc(money(lw, ''))} · ` + (pct ? `<em>${pct > 0 ? '+' : '−'}${Math.abs(pct)}%</em> vs average` : 'same as average');
  }
  const allGrams = sp.grams + sp.unpricedGrams;
  // `small` is HTML: every value in it is a number or escaped
  const stat = (label, value, small) => `<div class="sp-stat"><span>${label}</span><b>${esc(value)}</b><small>${small || '&nbsp;'}</small></div>`;
  $('spendStats').innerHTML = stat('Total', sp.shots ? money(sp.total, cur) : '–', coverage)
    + stat('Per week', sp.shots ? money(avg, cur) : '–', weekLine)
    + stat('Per shot', sp.shots ? money(sp.total / sp.shots, cur) : '–', sp.shots ? `over ${sp.shots} priced ${plural(sp.shots, 'shot')}` : '')
    // the coffee drunk: every shot, priced or not — how many, the dose on average, and a week's worth
    + stat('Coffee', allGrams ? `${Math.round(allGrams).toLocaleString('en-US')} g` : '–', allGrams
      ? `${sp.shots + sp.unpriced} ${plural(sp.shots + sp.unpriced, 'shot')} (priced or not), ${(allGrams / (sp.shots + sp.unpriced)).toFixed(1)} g on average · ${Math.round(allGrams / gramWeeks)} g a week` : '');
  const left = [sp.unpriced ? `The ${sp.unpriced} ${plural(sp.unpriced, 'shot')} without a priced coffee ${sp.unpriced === 1 ? 'has' : 'have'} no cost (grey in Coffee a week): pick the coffee when you rate a shot in the <a href="shot-viewer.html">Viewer</a>, and give it a price on <a href="beans.html">Beans</a>` : '',
    sp.otherCurrency ? `${sp.otherCurrency} ${plural(sp.otherCurrency, 'shot')} priced in another currency than ${esc(cur || 'the most used one')} ${sp.otherCurrency === 1 ? 'is' : 'are'} not added` : '',
    sp.assumedCurrency ? `${sp.assumedCurrency} ${plural(sp.assumedCurrency, 'shot')} of a coffee whose price has no currency ${sp.assumedCurrency === 1 ? 'is' : 'are'} counted in ${esc(cur)} (set the currency on Beans, or a default in Settings → Coffee)` : ''].filter(Boolean);
  $('spendNote').innerHTML = left.length ? `${left.join('. ')}.` : '';
  // a legend for every coffee shown (with one coffee too, so its colour is named)
  $('spendLegend').innerHTML = sp.coffees.map(c => `<span><i style="background:${coffeeColor(c)}"></i>${esc(c)}</span>`).join('')
    + (sp.unpricedGrams ? '<span><i style="background:var(--gm-cat-other)"></i>No price (in grams only)</span>' : '');
  if (!sp.shots && !sp.unpriced) {
    [$('spendChart'), $('gramsChart')].forEach(svg => { svg.innerHTML = ''; showEmpty(svg, svg.id === 'spendChart' ? 'No shots in these weeks.' : ''); });
    $('spendTable').innerHTML = ''; return;
  }
  const label = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  const grams = v => `${Math.round(v).toLocaleString('en-US')}`;
  if (sp.shots) drawWeekStack($('spendChart'), sp, { total: w => w.total, part: x => x.cost, unit: cur, value: v => money(v, '') });
  else { $('spendChart').innerHTML = ''; showEmpty($('spendChart'), 'No shot in these weeks has a coffee with a price.'); }
  // grams: every shot; the ones without a price on top, grey
  drawWeekStack($('gramsChart'), sp, { total: w => w.grams + w.unpricedGrams, part: x => x.grams, extra: w => w.unpricedGrams, unit: 'g', value: grams });
  $('spendChart').setAttribute('aria-label', `Coffee spend per week, the last ${n} weeks: ${money(sp.total, cur)} in all, ${money(sp.total / avgWeeks, cur)} a week on average`);
  $('gramsChart').setAttribute('aria-label', `Coffee per week, the last ${n} weeks: ${grams(allGrams)} g in all (${grams(sp.unpricedGrams)} g without a price), ${grams(allGrams / gramWeeks)} g a week on average`);
  // the same numbers as a table (a light-theme colour can be faint: the table reads without it)
  $('spendTable').innerHTML = `<table><thead><tr><th>Week of</th><th>Shots</th>${sp.coffees.map(c => `<th>${esc(c)}</th>`).join('')}<th>Coffee (all)</th><th>Total</th></tr></thead><tbody>`
    + [...sp.weeks].reverse().map(w => `<tr><td>${esc(label(w.t))}</td><td>${w.shots}</td>${sp.coffees.map(c => `<td>${w.byCoffee[c] ? esc(money(w.byCoffee[c].cost, '')) : '–'}</td>`).join('')}<td>${w.grams + w.unpricedGrams ? `${grams(w.grams + w.unpricedGrams)} g` : '–'}</td><td>${w.total ? esc(money(w.total, cur)) : '–'}</td></tr>`).join('')
    + '</tbody></table>';
}
// One week-by-week stacked bar chart of `sp` (weeklySpend): `total(week)` the bar, `part(byCoffee entry)` a coffee's
// share, `extra(week)` an optional grey part on top (the grams without a price), `unit` over the axis, `value(v)` a
// figure as text. Each week is at most 120 px, the plot left-aligned; an empty week is a faint dash.
/** @param {any} svg @param {any} sp @param {any} opts */
function drawWeekStack(svg, sp, { total, part, extra = () => 0, unit, value }) {
  showEmpty(svg, null);
  const n = sp.weeks.length, box = svg.getBoundingClientRect();
  const W = Math.max(260, Math.round(box.width || 600)), H = 200, L = 56, R = 10, T = 22, B = 26;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const ticks = moneyTicks(Math.max(...sp.weeks.map(total))), top = ticks.at(-1);
  const y = v => T + (1 - v / top) * (H - T - B);
  // a few weeks: at most 120 px a week, the plot then left-aligned and only as wide as its weeks (not spread thin)
  const band = Math.min(120, (W - L - R) / n), bw = Math.max(6, Math.min(88, band * 0.74)), PR = L + band * n;
  let out = '';
  // the axis in whole numbers unless its step is below one (a price in euros a shot)
  const tick = v => (ticks[1] >= 1 ? Math.round(v).toLocaleString('en-US') : v.toLocaleString('en-US', { maximumFractionDigits: 2 }));
  for (const v of ticks) out += `<line x1="${L}" x2="${PR.toFixed(1)}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--gm-line)"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${esc(tick(v))}</text>`;
  out += `<text x="${L - 8}" y="10" text-anchor="end">${esc(unit)}</text>`;
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor((PR - L) / 52))));
  const label = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  sp.weeks.forEach((w, i) => {
    const cx = L + band * (i + 0.5), x0 = cx - bw / 2;
    if (i % every === 0 || i === n - 1) out += `<text x="${cx.toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(label(w.t))}</text>`;
    // the stack from the baseline up: the coffees in the legend's order, a 2 px gap between them, the top rounded
    const parts = sp.coffees.filter(c => w.byCoffee[c]).map(c => ({ fill: coffeeColor(c), v: part(w.byCoffee[c]) }));
    if (extra(w) > 0) parts.push({ fill: 'var(--gm-cat-other)', v: extra(w) });
    let base = 0;
    parts.forEach((p, k) => {
      const yTop = y(base + p.v), yBot = y(base) - (k ? 2 : 0), h = Math.max(0, yBot - yTop);
      base += p.v;
      if (h <= 0) return;
      const r = k === parts.length - 1 ? Math.min(4, h, bw / 2) : 0;
      out += r ? `<path d="M${x0},${yBot} V${yTop + r} Q${x0},${yTop} ${x0 + r},${yTop} H${x0 + bw - r} Q${x0 + bw},${yTop} ${x0 + bw},${yTop + r} V${yBot} Z" fill="${p.fill}"/>`
        : `<rect x="${x0}" y="${yTop}" width="${bw}" height="${h}" fill="${p.fill}"/>`;
    });
    // the week's figure above its bar: every week when they are few, else only this week's
    const tw = total(w);
    if (!(tw > 0)) out += `<text class="sp-empty" x="${cx.toFixed(1)}" y="${(y(0) - 4).toFixed(1)}" text-anchor="middle">–</text>`;
    if (tw > 0 && (n <= 10 || i === n - 1)) out += `<text class="sp-total" x="${cx.toFixed(1)}" y="${(y(tw) - 6).toFixed(1)}" text-anchor="middle">${esc(value(tw))}</text>`;
    // the hover / tap target: the whole column, wider than the bar
    out += `<rect class="sp-hit" data-week="${i}" x="${(cx - band / 2).toFixed(1)}" y="${T}" width="${band.toFixed(1)}" height="${H - T - B}"/>`;
  });
  svg.innerHTML = out;
}
function spendTip(i) {
  const sp = state.spend, w = sp?.weeks[i];
  if (!w) return '';
  const head = `Week of ${new Date(w.t).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}`;
  const none = w.unpricedShots ? `No price: ${Math.round(w.unpricedGrams)} g (${w.unpricedShots} ${plural(w.unpricedShots, 'shot')})` : '';
  if (!w.shots) return [`${head}`, none || 'No shot'].join('\n');
  return `${head}: ${money(w.total, sp.currency)} · ${Math.round(w.grams + w.unpricedGrams)} g · ${w.shots + w.unpricedShots} ${plural(w.shots + w.unpricedShots, 'shot')}\n`
    + [...sp.coffees.filter(c => w.byCoffee[c]).map(c => { const x = w.byCoffee[c]; return `${c}: ${money(x.cost, sp.currency)} · ${Math.round(x.grams)} g (${x.shots} ${plural(x.shots, 'shot')})`; }), none].filter(Boolean).join('\n');
}
// hover with a mouse, a tap on a touch screen: the week's breakdown beside the pointer (both charts)
function spendPointer(e) {
  const hit = e.target.closest?.('.sp-hit'), tip = $('tapTip');
  document.querySelectorAll('.sp-chart .sp-hit.on').forEach(x => x !== hit && x.classList.remove('on'));
  if (!hit) { tip.hidden = true; tip.classList.remove('sp-tip'); return; }
  hit.classList.add('on');
  tip.classList.add('sp-tip'); tip.textContent = spendTip(Number(hit.dataset.week)); tip.hidden = false;
  const x = Math.min(window.innerWidth - tip.offsetWidth - 8, Math.max(8, e.clientX + 14));
  tip.style.left = `${x}px`; tip.style.top = `${Math.max(8, e.clientY - tip.offsetHeight - 14)}px`;
}
for (const id of ['spendChart', 'gramsChart']) {
  $(id).addEventListener('pointermove', e => { if (e.pointerType === 'mouse') spendPointer(e); });
  $(id).addEventListener('pointerdown', spendPointer);
  $(id).addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') { $('tapTip').hidden = true; $('tapTip').classList.remove('sp-tip'); $(id).querySelectorAll('.sp-hit.on').forEach(x => x.classList.remove('on')); } });
}

function renderYear(rows) {
  const now = Date.now();
  // a short history starts at its first shot's week, not a year of empty cells
  const weeks = yearWeeks(rows, { now });
  const year = coffeeYear(rows, { now, weeks });
  $('yearRange').textContent = weeks >= 53 ? 'the last 12 months'
    : `since ${new Date(year.cols[0][0].t).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}`;
  // a cell at 1:1: a long history shrinks to the card's width, a short one (up to half a year) gets bigger cells
  const C = year.cols.length <= 26 ? 28 : 20, G = Math.round(C / 5), LEFT = 36, TOP = 20;
  const svg = $('heat');
  const vbW = LEFT + year.cols.length * (C + G);
  svg.setAttribute('viewBox', `0 0 ${vbW} ${TOP + 7 * (C + G)}`);
  svg.style.minWidth = vbW > 560 ? '560px' : '0';  // a long history scrolls on a phone, a short one shrinks to fit
  svg.style.maxWidth = `${vbW}px`;  // a few weeks: drawn at their own size, not stretched over the whole card
  svg.closest('.in-year-cal').style.setProperty('--cal-w', `${vbW}px`);  // the figures sit beside it while they fit
  svg.closest('.in-year-body').classList.toggle('short', year.cols.length <= 26);
  const level = n => (n <= 0 ? 0 : year.max <= 1 ? 4 : Math.min(4, Math.ceil(n / year.max * 4)));
  const share = lv => (0.15 + lv * 0.17).toFixed(2);
  const todayKey = dayKey(now);
  let out = year.months.map(m => `<text x="${LEFT + m.col * (C + G)}" y="13">${esc(m.label)}</text>`).join('');
  out += [[0, 'Mon'], [2, 'Wed'], [4, 'Fri']].map((/** @type {any} */ [d, l]) => `<text x="0" y="${TOP + d * (C + G) + C - 5}">${l}</text>`).join('');
  year.cols.forEach((col, w) => col.forEach((c, d) => {
    if (c.future) return;
    const lv = level(c.count), cx = LEFT + w * (C + G), cy = TOP + d * (C + G);
    const tip = `${dayLabel(c.key)}: ${c.count ? `${c.count} ${plural(c.count, 'shot')}${c.perfect ? `, ${c.perfect} with 5 stars` : ''}` : 'no shot'}`;
    out += `<rect class="cell${lv ? '' : ' none'}${c.key === todayKey ? ' today' : ''}" x="${cx}" y="${cy}" width="${C}" height="${C}" rx="2" style="--lv:${share(lv)}"><title>${esc(tip)}</title></rect>`;
    if (c.perfect) out += `<circle class="perfect" cx="${cx + C / 2}" cy="${cy + C / 2}" r="${(C / 7).toFixed(1)}" pointer-events="none"/>`;
  }));
  svg.innerHTML = out;
  const wrap = svg.parentElement;
  wrap.scrollLeft = wrap.scrollWidth;  // narrow screens: the recent weeks in view, and a word that there is more
  $('heatMore').hidden = wrap.scrollWidth <= wrap.clientWidth + 1;
  const total = rows.length, active = year.cols.flat().filter(c => c.count).length;
  svg.setAttribute('aria-label', `Shots per day ${$('yearRange').textContent}: ${total} ${plural(total, 'shot')} on ${active} ${plural(active, 'day')}`);
  const sw = lv => `<i style="background:${lv ? `color-mix(in srgb,var(--gm-text) ${Math.round(/** @type {any} */ (share(lv)) * 100)}%,var(--gm-surface-2))` : 'var(--gm-surface-2)'}"></i>`;
  $('heatLegend').innerHTML = `less ${[0, 1, 2, 3, 4].map(sw).join('')} more <span style="margin-left:12px"><span style="color:var(--gm-good)">●</span> a shot with 5 stars</span>`;

  const s = streaks(rows, { now });
  const stat = (n, unit, label) => `<div class="in-stat"><b>${n}<small>${unit}</small></b><span>${esc(label)}</span></div>`;
  $('stats').innerHTML = stat(s.current, plural(s.current, 'day'), 'Current streak')
    + stat(s.longest.days, plural(s.longest.days, 'day'), s.longest.days ? `Longest streak, ${dayLabel(s.longest.from)}${s.longest.days > 1 ? ` to ${dayLabel(s.longest.to)}` : ''}` : 'Longest streak')
    + stat(s.busiest ? s.busiest.count : 0, plural(s.busiest?.count ?? 0, 'shot'), s.busiest ? `Busiest day, ${dayLabel(s.busiest.key)}` : 'Busiest day')
    + stat(s.perfect, plural(s.perfect, 'shot'), `With 5 stars${s.perfectShare != null ? `, ${Math.round(s.perfectShare * 100)}% of all shots` : ''}`);
}

// The filter applies everywhere; the time range to the headline, the trend, the recipe and the map
// (the coffee year always shows the last 12 months).
function render() {
  const now = Date.now();
  const all = filterShots(state.rows, { query: state.query, beanId: state.beanId, now, beans: state.beans });
  const inRange = filterShots(all, { days: days(), now, beans: state.beans });
  const h = headline(inRange, { days: days(), now });
  renderHero(h);
  renderTrend(inRange, h, all);
  renderRecipe(inRange);
  renderMap(inRange);
  renderSpend(all);  // the filter, and the range as its weeks (at least 4, so a short range has something to compare)
  renderYear(all);
  renderCoach();
}
let resizeTimer = 0;
window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(render, 200); });

// --- technical scores: worked out once per shot (tech-scores.js, shared with the Viewer), kept by the server ---
function scoreMissing() {
  const byFile = new Map(state.rows.map(r => [r.file, r]));
  return scoreShots(state.rows, {
    onScore: (file, score) => { const r = byFile.get(file); if (r) { r.tech_score = score; r.scored = true; } },
    onProgress: (done, total) => { $('scoreStatus').textContent = done < total ? `Working out the technical score of each shot (only once): ${done} of ${total}…` : ''; },
    onBatch: render,
  });
}

async function load() {
  try {
    const [insights, beans, meta, settings] = await Promise.all([api('/api/insights'), api('/api/beans').catch(() => []),
      api('/api/beans/meta').catch(() => ({})), api('/api/settings').catch(() => ({}))]);
    state.rows = insights.shots || [];
    state.beans = Array.isArray(beans) ? beans : beans.beans || [];
    renderBeanPick();
    state.countries = meta.countries || [];
    state.home = settings.home_location || null;
    state.currency = settings.currency || '';  // a coffee's price without a currency of its own (Settings -> Coffee)
    render();
    scoreMissing();
  } catch (e) {
    $('heroWord').textContent = 'Could not load the shots.';
    $('heroDetail').textContent = e.message;
  }
}
document.addEventListener('gm-location-saved', e => { state.home = e.detail?.location || null; render(); });
document.addEventListener('gm-currency-saved', e => { state.currency = e.detail?.currency || ''; render(); });
tapTips($('trendChart')); tapTips($('heat'));
// the chart is drawn at its shown size: draw it again when that changes (by more than a rounding)
let trendSize = '';
new ResizeObserver(([entry]) => {
  const { width, height } = entry.contentRect, size = `${Math.round(width)}x${Math.round(height)}`;
  if (size !== trendSize && state.trendArgs) { trendSize = size; renderTrend(...state.trendArgs); }
}).observe($('trendChart'));
load();
