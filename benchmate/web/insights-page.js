// @ts-check
import { RANGES, beanForShot, coffeeKey, coffeeLanes, coffeeSlots, coffeeName, filterShots, headline, trendPoints, movingAverage, recipe, recipesByCoffee, recipeSpread, usualGrind, grindSteps, linkedCount, weeklySpend, coffeeYear, yearWeeks, dayCoffees, streaks, shotTime, dayKey, dayLabel, scoreRange } from './insights-engine.js';
import { scoreShots } from './tech-scores.js';
import { niceTicks } from './charts/core.js';
import { pickShots, shotDetail, coachContext, coachKey, sentLine, profileCount } from './coach-context.js';
import { normalizeShot } from './shot-parser.js';
import { diagnoseShot } from './diagnostic-engine.js';
import { esc, api } from './util.js';

const $ = id => document.getElementById(id);
// coffee: the picked lane (coffeeKey), it applies to the whole page; shot: the file of the shot picked in the chart
const state = { rows: [], beans: [], countries: [], home: null, currency: '', query: '', coffee: '', shot: '', range: '30', unit: 'cost', allLanes: false, mapKey: null };
try { const saved = localStorage.getItem('gm-insights-range'); if (RANGES.some(r => r[0] === saved)) state.range = saved; } catch {}
try { if (localStorage.getItem('gm-insights-unit') === 'grams') state.unit = 'grams'; } catch {}
const days = () => /** @type {any} */ (RANGES.find(r => r[0] === state.range)[2]);
const pickedBean = () => state.beans.find(b => b.id === state.coffee);

// --- the time range (remembered per browser), the filter and the picked coffee ------------
function renderRanges() {
  $('ranges').innerHTML = RANGES.map(([k, label]) => `<button type="button" data-range="${k}" aria-pressed="${k === state.range}">${label}</button>`).join('');
}
renderRanges();
$('ranges').addEventListener('click', e => {
  const b = e.target.closest('[data-range]');
  if (!b) return;
  state.range = b.dataset.range;
  try { localStorage.setItem('gm-insights-range', state.range); } catch {}
  $('ranges').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  render();
});
let typing = 0;
$('query').addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(() => { state.query = $('query').value; render(); }, 150); });
function pickCoffee(key) { state.coffee = key; state.shot = ''; render(); }
$('allCoffees').addEventListener('click', () => { pickCoffee(''); $('lanes').querySelector('button')?.focus({ preventScroll: true }); });
$('lanes').addEventListener('click', e => {
  if (e.target.closest('#moreLanes')) { state.allLanes = true; render(); return; }
  const key = e.target.closest('[data-coffee]')?.dataset.coffee;
  if (!key) return;
  pickCoffee(state.coffee === key ? '' : key);
  [...$('lanes').querySelectorAll('[data-coffee]')].find(b => b.dataset.coffee === key)?.focus({ preventScroll: true });   // the lanes were drawn anew
});

// --- AI coach: one coffee's shots to Google Gemini, only on *Ask AI* (coach-context.js, POST /api/coach) --------
// kept: 'beanId|mode' -> the answer kept on the server (null while none or not read yet); asking: the slot being asked.
// list: one line per answer kept on the server (shown before a coffee is picked).
const coach = { mode: 'dial_in', status: null, kept: new Map(), list: [], asking: '', error: null };
try { const m = localStorage.getItem('gm-insights-coach-mode'); if (m === 'dial_in' || m === 'review') coach.mode = m; } catch {}
const coachSlot = () => `${state.coffee}|${coach.mode}`;
const showMode = () => $('coachModes').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === coach.mode)));
showMode();
$('coachModes').addEventListener('click', e => {
  const b = e.target.closest('[data-mode]');
  if (!b) return;
  coach.mode = b.dataset.mode;
  try { localStorage.setItem('gm-insights-coach-mode', coach.mode); } catch {}
  showMode();
  renderCoach();
});
const fmtNum = (v, unit) => (v == null ? '–' : `${Number.isInteger(v) ? v : v.toFixed(1)}${unit}`);

// "5 of 6 shots sent": rec.shot_ids is kept with the answer, rec.picked only while this page asked it
function sentCount(rec) {
  const n = rec.shot_ids?.length ?? 0;
  return `${n}${rec.picked > n ? ` of ${rec.picked}` : ''} shot${(rec.picked || n) === 1 ? '' : 's'} sent${rec.picked > n ? ' (the others could not be read)' : ''}`;
}

// The answers kept so far, the newest per coffee; a press picks the coffee and shows that answer.
function keptListHtml() {
  const seen = new Set(), here = new Set(state.rows.map(r => coffeeKey(r, state.beans)));
  return coach.list.filter(k => here.has(k.bean_id) && !seen.has(k.bean_id) && seen.add(k.bean_id)).slice(0, 5).map(k => {
    const name = state.beans.find(b => b.id === k.bean_id)?.name || '';
    return `<button type="button" class="co-kept" data-bean="${esc(k.bean_id)}" data-mode="${esc(k.mode)}"><span class="in-name" style="--c:${coffeeColor(name)}"><i></i>${esc(name)}</span>${esc(k.headline)} <small>${k.created_at ? shortDate(Date.parse(k.created_at)) : ''}</small></button>`;
  }).join('');
}
$('coachKept').addEventListener('click', e => {
  const b = e.target.closest('[data-bean]');
  if (!b) return;
  coach.mode = b.dataset.mode; showMode();
  // its shots may be older than the range, or outside the filter
  const inView = filterShots(state.rows, { days: days(), query: state.query, now: Date.now(), beans: state.beans });
  if (!inView.some(r => coffeeKey(r, state.beans) === b.dataset.bean)) { state.range = 'all'; renderRanges(); state.query = ''; $('query').value = ''; }
  pickCoffee(b.dataset.bean);
});

function coachAnswerHtml(rec, currentKey) {
  const a = rec.answer || {}, r = a.recipe || {}, ch = r.changed || 'none';
  const cell = (key, label, value) => (value == null || value === '' ? '' : `<div${ch === key ? ' class="changed"' : ''}><dt>${label}</dt><dd>${esc(value)}</dd></div>`);
  const cells = cell('grind', 'Grind', r.grind) + cell('dose', 'Dose', r.dose_g == null ? null : fmtNum(r.dose_g, ' g')) + cell('yield', 'Yield', r.yield_g == null ? null : fmtNum(r.yield_g, ' g'))
    + cell('ratio', 'Ratio', r.ratio == null ? null : `1:${r.ratio.toFixed(2)}`) + cell('temperature', 'Temperature', r.temperature_c == null ? null : fmtNum(r.temperature_c, ' °C'));
  const when = rec.created_at ? new Date(rec.created_at).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '';
  return (a.headline ? `<p class="co-headline">${esc(a.headline)}</p>` : '')
    + (cells ? `<p class="in-sub">${coach.mode === 'dial_in' ? 'Next shot' : 'Best recipe so far'}${ch !== 'none' ? `, changed: ${esc(ch)}` : ''}</p><dl class="co-recipe">${cells}</dl>` : '')
    + (a.try_next?.length ? `<ul class="co-try">${a.try_next.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : '')
    + (rec.context_key !== currentKey ? '<p class="co-stale">New shots or ratings since this was written: ask again for an up-to-date answer.</p>' : '')
    + `<details class="in-fold"><summary>What happened</summary>${[a.what_happened, a.caveat,
      r.based_on_shots?.length ? `Based on shot${r.based_on_shots.length === 1 ? '' : 's'} ${r.based_on_shots.map(i => `#${globalThis.gmShotNo?.(i) ?? i}`).join(', ')}.` : '',
      `${sentCount(rec)}, ${rec.model || 'Gemini'}${when ? `, ${when}` : ''}${a.confidence ? `, ${a.confidence} confidence` : ''}. A suggestion, not a measurement.`]
      .filter(Boolean).map(t => `<p class="in-note">${esc(t)}</p>`).join('')}</details>`;
}

async function renderCoach() {
  const bean = pickedBean();
  const ask = $('coachAsk'), answer = $('coachAnswer'), err = $('coachError'), slot = coachSlot();
  const error = coach.error?.slot === slot ? coach.error.text : '';
  err.hidden = !error; err.textContent = error;
  $('coachModes').hidden = !bean;
  $('coachKept').innerHTML = state.coffee ? '' : keptListHtml();
  if (!bean) {
    $('coachSent').textContent = state.coffee ? 'This coffee is not in your library: add it on Inventory → Beans, and the coach can compare its shots.'
      : `Pick a coffee and the AI compares its shots: what changed, what it did to the cup, and what to try next.${$('coachKept').innerHTML ? ' Answers you already have:' : ''}`;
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
    : picked.pending ? `${fallback}Working out the execution score of ${picked.pending} of these shots first…`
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
  const bean = pickedBean();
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
    coach.list = [{ bean_id: bean.id, mode, created_at: rec.created_at, headline: rec.answer?.headline || '' }, ...coach.list.filter(k => k.bean_id !== bean.id || k.mode !== mode)];
  } catch (e) {
    coach.error = { slot, text: e.message };
  } finally {
    coach.asking = '';
    $('coachMeta').textContent = '';
    renderCoach();
  }
});

// --- drawing ---------------------------------------------------------------------
const plural = (n, w) => `${w}${n === 1 ? '' : 's'}`;
const count = (n, w) => `${n} ${plural(n, w)}`;
const shortDate = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const starText = v => (v == null ? '–' : v.toFixed(1));
const whole = v => (v == null ? '–' : String(Math.round(v)));
const shotNo = r => `#${(globalThis.gmShotNo?.(r.id) ?? r.id) ?? '?'}`;
const widthOf = el => Math.max(240, Math.round(el.clientWidth || 600));
// The coffee's colour, the same everywhere on the page and whatever the filter (coffeeSlots)
const coffeeColor = name => { const slot = state.slots?.get(name); return slot ? `var(--gm-cat-${slot})` : 'var(--gm-cat-other)'; };

function renderHero(h, lane) {
  $('heroWord').textContent = lane ? lane.name : h.word;
  $('heroDetail').textContent = lane ? `${count(lane.rows.length, 'shot')}, ${shortDate(shotTime(lane.rows[0]))} to ${shortDate(shotTime(lane.rows.at(-1)))}.` : h.detail;
  $('starAvg').textContent = starText(h.starMean == null ? null : h.starMean / 20);
  $('techAvg').textContent = whole(h.techMean);
}

const LANES_SHOWN = 10;   // more coffees than this wait behind a button
function renderLanes(lanes) {
  const shown = state.allLanes || lanes.length <= LANES_SHOWN + 1 ? lanes : lanes.filter((l, i) => i < LANES_SHOWN || l.key === state.coffee);
  $('lanes').innerHTML = shown.map(l => {
    const stars = starText(l.stars), body = `<span class="in-name"><i></i><span>${esc(l.name || 'No coffee noted')}${l.roaster ? `<small>${esc(l.roaster)}</small>` : ''}</span></span><span class="in-strip"></span>`
      + `<span class="in-nums"><span title="Shots">${l.rows.length}</span><span title="Average rating">${stars}${l.stars == null ? '' : ' ★'}</span><span title="Average execution">${whole(l.tech)}</span></span>`;
    return l.key ? `<button type="button" class="in-row in-lane" data-coffee="${esc(l.key)}" aria-pressed="${l.key === state.coffee}" style="--c:${coffeeColor(l.name)}">${body}</button>`
      : `<div class="in-row in-lane" style="--c:var(--gm-cat-other)">${body}</div>`;
  }).join('') + (shown.length < lanes.length ? `<button type="button" class="btn" id="moreLanes">Show all ${lanes.length} coffees</button>` : '');
  return shown;
}

// Every shot of the range as a dot at its own time, in its coffee's colour (the picked coffee's stand out), with the 7-day average;
// the weakest are named. The lanes under it are drawn on the same axis. The average is worked out over all the shots of the
// filter (`all`), so the range's first points have their full 7 days.
function renderTrend(inRange, rows, all, lanes) {
  const box = $('trendChart'), left = 30;
  const dots = inRange.filter(r => Number.isFinite(r.tech_score));
  if (!inRange.length) { box.innerHTML = '<p class="in-empty">No shot in this range.</p>'; state.dots = []; return; }
  const W = widthOf(box), phone = W < 520, H = phone ? 210 : 236;
  const times = inRange.map(shotTime), t0 = Math.min(...times), t1 = Math.max(...times);
  const share = t => (t1 === t0 ? 0.5 : (t - t0) / (t1 - t0));
  const x = t => left + share(t) * (W - left - 8);
  const strips = $('lanes').querySelectorAll('.in-strip');
  lanes.forEach((l, i) => {
    const w = widthOf(strips[i]), sx = t => left + share(t) * (w - left - 8), at = l.rows.map(r => sx(shotTime(r)));
    strips[i].innerHTML = `<svg viewBox="0 0 ${w} 22" height="22" aria-hidden="true"><line x1="${left}" x2="${w}" y1="11" y2="11" stroke="var(--gm-line)"/>`
      + `<line x1="${at[0].toFixed(1)}" x2="${at.at(-1).toFixed(1)}" y1="11" y2="11" stroke="var(--c)" stroke-width="2"/>`
      + at.map(v => `<rect x="${(v - 1.5).toFixed(1)}" y="2" width="3" height="18" rx="1.5" fill="var(--c)"/>`).join('') + '</svg>';
  });
  if (!dots.length) { box.innerHTML = '<p class="in-empty">No shot in this range has an execution score yet.</p>'; state.dots = []; return; }
  const scores = dots.map(r => r.tech_score), [lo, hi] = scoreRange(scores), y = v => 8 + (hi - v) / (hi - lo) * (H - 34);
  let out = niceTicks(lo, hi, 4).map(v => `<line x1="${left}" x2="${W}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--gm-line)"/><text x="${left - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${Math.round(v)}</text>`).join('');
  const ticks = t1 - t0 < 864e5 ? 0 : Math.max(2, Math.min(Math.floor(W / 110), Math.floor((t1 - t0) / 864e5)));
  for (let i = 0; i <= ticks; i++) {
    const t = ticks ? t0 + (t1 - t0) * i / ticks : t0;
    out += `<text x="${(ticks ? x(t) : left).toFixed(1)}" y="${H - 2}" text-anchor="${i === 0 ? 'start' : i === ticks ? 'end' : 'middle'}">${shortDate(t)}</text>`;
  }
  const on = new Set(rows.map(r => r.file));
  state.dots = dots.map(r => ({ r, x: x(shotTime(r)), y: y(r.tech_score) }));
  for (const d of state.dots) {
    out += `<circle data-file="${esc(d.r.file)}" cx="${d.x.toFixed(1)}" cy="${d.y.toFixed(1)}" r="${phone ? 2.8 : 3.8}" fill="${coffeeColor(coffeeName(d.r, state.beans).trim())}" fill-opacity="${on.has(d.r.file) ? 0.85 : 0.12}"><title>${esc(shotText(d.r))}</title></circle>`;
  }
  // the first points of a long run average one or two shots only: the line starts with the third
  const line = movingAverage(trendPoints(all), 'tech').filter((p, i) => p.techAvg != null && on.has(all[i].file) && (i > 1 || all.length < 4));
  out += `<path d="${line.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(p.techAvg).toFixed(1)}`).join('')}" fill="none" stroke="var(--gm-text)" stroke-width="2.2" stroke-linejoin="round" pointer-events="none"/>`;
  const named = [];
  for (const d of state.dots.filter(d => on.has(d.r.file) && d.r.tech_score < 75).sort((a, b) => a.r.tech_score - b.r.tech_score)) {
    if (named.length >= (phone ? 2 : 4)) break;
    if (named.some(p => Math.abs(p.x - d.x) < 74 && Math.abs(p.y - d.y) < 26)) continue;
    named.push(d);
    const flip = d.x > W - 70;
    out += `<text x="${(d.x + (flip ? -8 : 8)).toFixed(1)}" y="${(d.y + 4).toFixed(1)}" text-anchor="${flip ? 'end' : 'start'}" style="fill:var(--gm-text)" pointer-events="none">${esc(shotNo(d.r))}</text>`;
  }
  out += '<circle id="shotRing" r="8" fill="none" stroke="var(--gm-text)" stroke-width="2" pointer-events="none" visibility="hidden"/>';
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Execution score of ${count(dots.length, 'shot')} over time, ${Math.min(...scores)} to ${Math.max(...scores)}, the newest ${scores.at(-1)}">${out}</svg>`;
}
const shotText = r => `${shotNo(r)}, ${shortDate(shotTime(r))}: ${coffeeName(r, state.beans) || 'no coffee noted'}, execution ${r.tech_score}${r.rating ? `, ${count(r.rating, 'star')}` : ', not rated'}`;
function renderShot() {
  const d = state.dots?.find(p => p.r.file === state.shot), ring = document.getElementById('shotRing');
  if (d && ring) { ring.setAttribute('cx', d.x); ring.setAttribute('cy', d.y); ring.setAttribute('visibility', 'visible'); }
  $('shotSay').innerHTML = d ? `<b>${esc(shotText(d.r))}</b> <a href="shot-viewer.html?shot=${encodeURIComponent(d.r.file)}">Open the shot</a>`
    : state.dots?.length ? 'Each dot is a shot by its execution score, the line is the 7-day average. Pick a dot to see its shot, or a coffee for its own figures.' : '';
}
// a press picks the nearest dot: they are too small for a finger
$('trendChart').addEventListener('click', e => {
  const svg = $('trendChart').querySelector('svg');
  if (!svg || !state.dots?.length) return;
  const b = svg.getBoundingClientRect(), k = svg.viewBox.baseVal.width / b.width, px = (e.clientX - b.left) * k, py = (e.clientY - b.top) * k;
  const dim = d => (state.coffee && coffeeKey(d.r, state.beans) !== state.coffee ? 1000 : 0);   // the picked coffee's dots first
  const near = state.dots.map(d => ({ d, far: Math.hypot(d.x - px, d.y - py) })).filter(n => n.far < 24).sort((m, n) => m.far + dim(m.d) - n.far - dim(n.d))[0];
  state.shot = near ? near.d.r.file : '';
  document.getElementById('shotRing')?.setAttribute('visibility', 'hidden');
  renderShot();
});

// The recipes: a row per coffee; one coffee picked, its averages with their spread and the grind shot by shot.
const unit = (v, u, digits = 1) => (v == null ? '–' : `${v.toFixed(digits)}${u}`);
const ratioText = v => (v == null ? '–' : `1:${v.toFixed(2)}`);
function renderRecipe(rows) {
  const box = $('recipe');
  $('allCoffees').hidden = !state.coffee;
  $('recipeTitle').textContent = state.coffee ? 'Recipe' : 'Your recipes';
  if (!rows.length) { box.innerHTML = '<p class="in-empty">No shot in this range.</p>'; return; }
  if (!state.coffee) {
    box.innerHTML = '<div class="rc head" aria-hidden="true"><span>Average of the shots</span><span>Time</span><span>Grind</span><span>Dose</span><span>Yield</span><span>Ratio</span></div>'
      + recipesByCoffee(rows, state.beans).map(r => `<div class="rc"><span>${esc(r.name || 'No coffee noted')}<small>${count(r.count, 'shot')}</small></span><span title="Time">${unit(r.brewTimeS, ' s', 0)}</span><span title="Grind">${esc(r.usualGrind ?? '–')}</span>`
        + `<span title="Dose">${unit(r.doseG, ' g')}</span><span title="Yield">${unit(r.yieldG, ' g')}</span><span title="Ratio">${ratioText(r.ratio)}</span></div>`).join('')
      + '<p class="in-note">Grind is the setting used most. Pick a coffee above for its range and every shot.</p>';
    return;
  }
  const r = recipe(rows), s = recipeSpread(rows), usual = usualGrind(rows), n1 = v => String(+v.toFixed(1));
  const span = (v, u) => (!v ? '' : n1(v[0]) === n1(v[1]) ? 'always' : `${n1(v[0])}–${n1(v[1])}${u}`);
  const item = (label, value, small) => `<div><dt>${label}</dt><dd>${esc(value)}<small>${esc(small || '')}</small></dd></div>`;
  box.innerHTML = `<dl class="rc-vals">${item('Time', unit(r.brewTimeS, ' s', 0), span(s.time, ' s'))}${item('Grind', usual ?? '–', usual == null ? '' : r.grind === usual ? 'always' : r.grind)}`
    + `${item('Dose', unit(r.doseG, ' g'), span(s.dose, ' g'))}${item('Yield', unit(r.yieldG, ' g'), span(s.yield, ' g'))}${item('Ratio', ratioText(r.ratio), 'on average')}</dl>${grindChart(rows, widthOf(box))}`;
}
function grindChart(rows, W) {
  const steps = grindSteps([...rows].sort((a, b) => shotTime(a) - shotTime(b)));
  if (steps.length < 2) return '';
  const H = 150, vals = steps.map(p => p.grind), lo = Math.min(...vals), hi = Math.max(...vals), pad = lo === hi ? 1 : 0;
  const x = i => 40 + i / (steps.length - 1) * (W - 54), y = g => 12 + (hi + pad - g) / (hi - lo + 2 * pad) * (H - 46);
  const color = coffeeColor(coffeeName(rows[0], state.beans).trim());
  return `<p class="in-sub">Grind, shot by shot</p><svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Grind setting of ${count(steps.length, 'shot')}, from ${vals[0]} to ${vals.at(-1)}">`
    + [...new Set([lo, +((lo + hi) / 2).toFixed(1), hi])].map(g => `<line x1="34" x2="${W}" y1="${y(g).toFixed(1)}" y2="${y(g).toFixed(1)}" stroke="var(--gm-line)"/><text x="26" y="${(y(g) + 4).toFixed(1)}" text-anchor="end">${g}</text>`).join('')
    + `<path d="${steps.map((p, i) => (i ? `H${x(i).toFixed(1)}V${y(p.grind).toFixed(1)}` : `M${x(0)},${y(p.grind).toFixed(1)}`)).join('')}" fill="none" stroke="${color}" stroke-opacity=".45" stroke-width="2"/>`
    + steps.map((p, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(p.grind).toFixed(1)}" r="${steps.length > 60 ? 3 : 4.5}" stroke="${color}" stroke-width="2" fill="${Number(p.row.rating) === 5 ? color : 'var(--gm-surface)'}"><title>${esc(`${shotNo(p.row)}, ${shortDate(shotTime(p.row))}: grind ${p.grind}, ${p.row.rating ? count(p.row.rating, 'star') : 'not rated'}`)}</title></circle>`).join('')
    + `<text x="36" y="${H - 4}">${shortDate(shotTime(steps[0].row))}</text><text x="${W}" y="${H - 4}" text-anchor="end">${shortDate(shotTime(steps.at(-1).row))}</text></svg><p class="in-note">A filled dot is a five-star shot.</p>`;
}

// The shots' coffees from the library by origin country, counted in shots; redrawn only when that changes.
async function renderMap(rows) {
  // the map sees only the shots whose coffee is in the library: say how many those are
  $('worldMap').hidden = !state.beans.length;   // no coffee in the library yet: no map of nothing
  const linked = linkedCount(rows, state.beans);
  $('mapCoverage').innerHTML = !rows.length || linked === rows.length ? ''
    : `${linked} of ${count(rows.length, 'shot')} ${linked === 1 ? 'has' : 'have'} a coffee from the <a href="beans.html">library</a>. Pick the coffee when you rate a shot in the <a href="shot-viewer.html">Viewer</a>.`;
  const counts = new Map();
  for (const row of rows) { const b = beanForShot(row, state.beans); if (b) counts.set(b, (counts.get(b) || 0) + 1); }
  const beans = [...counts.keys()];
  const key = JSON.stringify([beans.map(b => [b.id, counts.get(b)]), state.home]);
  if (key === state.mapKey) return;
  state.mapKey = key;
  try {
    const m = await import('./world-map.js');
    // a country goes to the filter; the same one again clears it
    await m.renderWorldMap($('worldMap'), { beans, countries: state.countries, inStock: () => true, home: state.home, unit: 'shot',
      weight: b => counts.get(b) || 0, onPick: name => { state.query = state.query === name ? '' : name; $('query').value = state.query; pickCoffee(''); } });
  } catch (e) { $('worldMap').querySelector('.wm-hint').textContent = `The map could not be drawn: ${e.message}`; }
}

// --- Coffee spend: what the coffee of the shots cost, or how many grams it was, week by week, stacked by coffee ---
function money(v, cur) {
  const n = Math.abs(v) >= 100 ? Math.round(v).toLocaleString('en-US') : v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return cur ? `${n} ${cur}` : n;
}
const grams = v => `${Math.round(v).toLocaleString('en-US')} g`;
// Four round steps from 0 that cover the biggest week closely (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8 × 10ⁿ).
function moneyTicks(max) {
  if (!(max > 0)) return [0, 1, 2, 3, 4];
  const raw = max / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map(m => m * mag).find(s => s * 4 >= max);
  return [0, 1, 2, 3, 4].map(k => k * step);
}
$('spendUnits').addEventListener('click', e => {
  const b = e.target.closest('[data-unit]');
  if (!b) return;
  state.unit = b.dataset.unit;
  try { localStorage.setItem('gm-insights-unit', state.unit); } catch {}
  drawSpend();
});
function renderSpend(rows) {
  const sp = weeklySpend(rows, state.beans, { now: Date.now(), days: days(), currency: state.currency });
  const cur = sp.currency;
  // the weekly average runs from the first week with a priced shot (one coffee: to its last one, it may be finished)
  const first = sp.weeks.findIndex(w => w.shots), last = state.coffee ? sp.weeks.map(w => w.shots > 0).lastIndexOf(true) : sp.weeks.length - 1;
  const pricedWeeks = sp.shots ? last - first + 1 : 0, avg = pricedWeeks ? sp.total / pricedWeeks : 0;
  state.spend = { ...sp, avg, first };
  const fig = (label, value, u) => `<div><span>${label}</span><b>${esc(value)} <small>${esc(u)}</small></b></div>`;
  const allGrams = sp.grams + sp.unpricedGrams;
  $('spendStats').innerHTML = fig(pricedWeeks ? `Spent in ${count(pricedWeeks, 'week')}` : 'Spent', sp.shots ? money(sp.total, '') : '–', cur) + fig('A week', sp.shots ? money(avg, '') : '–', cur) + fig('A shot', sp.shots ? money(sp.total / sp.shots, '') : '–', cur)
    + fig('Coffee used', allGrams >= 1000 ? (allGrams / 1000).toFixed(2) : String(Math.round(allGrams)), allGrams >= 1000 ? 'kg' : 'g');
  const all = sp.shots + sp.unpriced + sp.otherCurrency;
  $('spendNote').innerHTML = [sp.unpriced ? `<em>${sp.shots} of ${count(all, 'shot')} priced.</em> ${count(sp.unpriced, 'shot')} without a priced coffee ${sp.unpriced === 1 ? 'is' : 'are'} only in Grams: pick the coffee in the <a href="shot-viewer.html">Viewer</a> and give it a price on <a href="beans.html">Beans</a>.` : '',
    sp.otherCurrency ? `${count(sp.otherCurrency, 'shot')} priced in another currency than ${esc(cur || 'the most used one')} ${sp.otherCurrency === 1 ? 'is' : 'are'} not added.` : '',
    sp.assumedCurrency ? `${count(sp.assumedCurrency, 'shot')} of a coffee whose price has no currency ${sp.assumedCurrency === 1 ? 'is' : 'are'} counted in ${esc(cur)} (set it on Beans, or a default in Settings → BenchMate).` : ''].filter(Boolean).join(' ');
  $('spendTable').innerHTML = !sp.shots && !sp.unpriced ? '' : `<table><thead><tr><th>Week of</th><th>Shots</th>${sp.coffees.map(c => `<th>${esc(c)}</th>`).join('')}<th>Coffee (all)</th><th>Total</th></tr></thead><tbody>`
    + [...sp.weeks].reverse().map(w => `<tr><td>${esc(shortDate(w.t))}</td><td>${w.shots + w.unpricedShots}</td>${sp.coffees.map(c => `<td>${w.byCoffee[c] ? esc(money(w.byCoffee[c].cost, '')) : '–'}</td>`).join('')}<td>${w.grams + w.unpricedGrams ? grams(w.grams + w.unpricedGrams) : '–'}</td><td>${w.total ? esc(money(w.total, cur)) : '–'}</td></tr>`).join('')
    + '</tbody></table>';
  drawSpend();
}
function drawSpend() {
  const sp = state.spend, box = $('spendChart'), cost = state.unit === 'cost';
  $('spendUnits').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.unit === state.unit)));
  const total = w => (cost ? w.total : w.grams + w.unpricedGrams), used = sp.weeks.map(w => total(w) > 0).lastIndexOf(true);
  if (used < 0) {
    box.innerHTML = `<p class="in-empty">${sp.unpriced ? 'No shot in these weeks has a coffee with a price.' : 'No shots in these weeks.'}</p>`;
    $('weekSay').textContent = '';
    return;
  }
  const n = sp.weeks.length, W = widthOf(box), H = 210, ticks = moneyTicks(Math.max(...sp.weeks.map(total))), top = ticks.at(-1);
  // the axis in whole numbers unless its step is below one (a price in euros)
  const tick = v => v.toLocaleString('en-US', { maximumFractionDigits: ticks[1] >= 1 ? 0 : 2 });
  const L = 14 + 7 * Math.max(...ticks.map(v => tick(v).length)), y = v => 10 + (1 - v / top) * (H - 38), band = (W - L) / n, bw = Math.max(2, Math.min(40, band * 0.72));
  let out = ticks.map(v => `<line x1="${L}" x2="${W}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="var(--gm-line)"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${tick(v)}</text>`).join('');
  const every = Math.ceil(52 / band);
  sp.weeks.forEach((w, i) => {
    const x = L + band * i + (band - bw) / 2;
    const parts = sp.coffees.filter(c => w.byCoffee[c]).map(c => ({ fill: coffeeColor(c), v: cost ? w.byCoffee[c].cost : w.byCoffee[c].grams }));
    if (!cost && w.unpricedGrams) parts.push({ fill: 'var(--gm-cat-other)', v: w.unpricedGrams });
    let base = 0;
    for (const p of parts) {   // from the baseline up, a 2 px gap between two coffees
      const yTop = y(base + p.v), h = y(base) - yTop;
      base += p.v;
      out += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, h - 2).toFixed(1)}" rx="${Math.min(3, bw / 3).toFixed(1)}" fill="${p.fill}"/>`;
    }
    const end = i === n - 1 && band < 44;   // the last label must not run out of the chart
    if ((n - 1 - i) % every === 0) out += `<text x="${(end ? W : x + bw / 2).toFixed(1)}" y="${H - 6}" text-anchor="${end ? 'end' : 'middle'}">${shortDate(w.t)}</text>`;
    out += `<rect class="in-hit" data-week="${i}" x="${(L + band * i).toFixed(1)}" y="0" width="${band.toFixed(1)}" height="${H - 24}"><title>${esc(`Week of ${shortDate(w.t)}: ${cost ? money(w.total, sp.currency) : grams(total(w))}`)}</title></rect>`;
  });
  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${cost ? 'Coffee spend' : 'Coffee used'} per week, ${n} weeks. The numbers are in the table below.">${out}</svg>`;
  sayWeek(Math.min(used, Math.max(0, n - 2)));   // the last full week, or the last one with a shot
}
function sayWeek(i) {
  const sp = state.spend, w = sp.weeks[i], cost = state.unit === 'cost';
  $('spendChart').querySelectorAll('.in-hit').forEach(r => r.classList.toggle('on', Number(r.dataset.week) === i));
  const names = sp.coffees.filter(c => w.byCoffee[c]).map(c => `${c} ${cost ? money(w.byCoffee[c].cost, sp.currency) : grams(w.byCoffee[c].grams)} (${count(w.byCoffee[c].shots, 'shot')})`);
  if (w.unpricedShots) names.push(`${count(w.unpricedShots, 'shot')} without a price${cost ? '' : ` ${grams(w.unpricedGrams)}`}`);
  const pct = sp.avg > 0 ? Math.round(100 * (w.total - sp.avg) / sp.avg) : 0;
  // the newest week is still running: not compared with the average
  const than = cost && w.shots && i >= sp.first && i < sp.weeks.length - 1 ? (pct ? `, ${Math.abs(pct)}% ${pct > 0 ? 'over' : 'under'} your average` : ', your average') : '';
  $('weekSay').innerHTML = `<b>Week of ${esc(new Date(w.t).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }))}:</b> ${names.length ? `${esc(cost ? money(w.total, sp.currency) : grams(w.grams + w.unpricedGrams))}${than}. ${esc(names.join(', '))}.` : 'no shot.'}`;
}
$('spendChart').addEventListener('click', e => { const hit = e.target.closest('.in-hit'); if (hit) sayWeek(Number(hit.dataset.week)); });

// The coffee year: a square a day, bigger with more shots, in the colour of the coffee brewed most that day.
function renderYear(rows, everything) {
  const now = Date.now(), box = $('heat'), brewed = dayCoffees(rows, state.beans);
  // a short history starts at its first shot's week, not a year of empty cells; a picked coffee keeps the same weeks
  const weeks = yearWeeks(everything, { now }), year = coffeeYear(rows, { now, weeks });
  $('yearRange').textContent = weeks >= 53 ? 'the last 12 months' : `since ${new Date(year.cols[0][0].t).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })}`;
  const left = 34, C = Math.max(16, Math.min(34, Math.floor((widthOf(box) - left) / weeks))), W = left + weeks * C, today = dayKey(now);
  let out = ['Mon', '', 'Wed', '', 'Fri', '', 'Sun'].map((d, i) => (d ? `<text x="0" y="${22 + i * C + C / 2 + 4}">${d}</text>` : '')).join(''), lastX = -99;
  for (const m of year.months) {
    const x = left + m.col * C, end = x + 28 > W;
    if (x - lastX > 30) { out += `<text x="${end ? W : x}" y="12"${end ? ' text-anchor="end"' : ''}>${esc(m.label)}</text>`; lastX = x; }
  }
  year.cols.forEach((col, i) => col.forEach((c, d) => {
    if (c.future) return;
    const cx = left + i * C + C / 2, cy = 22 + d * C + C / 2, s = c.count ? (year.max > 1 ? 0.42 + 0.58 * Math.sqrt((c.count - 1) / (year.max - 1)) : 0.7) * (C - 4) : Math.min(4, C / 5);
    out += `<rect x="${(cx - s / 2).toFixed(1)}" y="${(cy - s / 2).toFixed(1)}" width="${s.toFixed(1)}" height="${s.toFixed(1)}" rx="${Math.min(6, s / 4).toFixed(1)}" fill="${c.count ? coffeeColor(brewed.get(c.key)?.[0]?.[0]) : 'var(--gm-line)'}"/>`;
    if (c.key === today) out += `<rect x="${cx - C / 2 + 1}" y="${cy - C / 2 + 1}" width="${C - 2}" height="${C - 2}" rx="${C / 4}" fill="none" stroke="var(--gm-text)" stroke-width="1.5"/>`;
    out += `<rect class="in-hit" data-day="${c.key}" x="${cx - C / 2}" y="${cy - C / 2}" width="${C}" height="${C}"><title>${esc(dayText(c, brewed))}</title></rect>`;
  }));
  const active = year.cols.flat().filter(c => c.count).length;
  box.innerHTML = `<svg viewBox="0 0 ${W} ${26 + 7 * C}" width="${W}" height="${26 + 7 * C}" role="img" aria-label="Shots per day, ${esc($('yearRange').textContent)}: ${count(rows.length, 'shot')} on ${count(active, 'day')}">${out}</svg>`;
  box.scrollLeft = box.scrollWidth;  // a long history on a narrow screen: the recent weeks in view, and a word that there is more
  $('heatMore').hidden = box.scrollWidth <= box.clientWidth + 1;
  state.year = { cells: new Map(year.cols.flat().map(c => [c.key, c])), brewed };
  $('daySay').textContent = 'A bigger square is more shots that day, its colour the coffee you brewed most.';
  const s = streaks(rows, { now }), fig = (v, u, label) => `<div><b>${v} <small>${u}</small></b><span>${esc(label)}</span></div>`;
  const shortDay = k => shortDate(Date.parse(`${k}T12:00:00`));
  $('stats').innerHTML = fig(s.current, plural(s.current, 'day'), 'in a row now')
    + fig(s.longest.days, plural(s.longest.days, 'day'), s.longest.days ? `longest, ${shortDay(s.longest.from)}${s.longest.days > 1 ? ` to ${shortDay(s.longest.to)}` : ''}` : 'longest')
    + fig(s.busiest?.count ?? 0, plural(s.busiest?.count ?? 0, 'shot'), s.busiest ? `busiest, ${shortDay(s.busiest.key)}` : 'busiest')
    + fig(s.perfect, plural(s.perfect, 'shot'), `with 5 stars${s.perfectShare != null ? `, ${Math.round(s.perfectShare * 100)}%` : ''}`);
}
const dayText = (c, brewed) => `${dayLabel(c.key)}: ${c.count ? `${brewed.get(c.key).map(([name, n]) => `${name || 'no coffee noted'}, ${count(n, 'shot')}`).join('; ')}${c.perfect ? `; ${c.perfect} with 5 stars` : ''}` : 'no shot'}`;
$('heat').addEventListener('click', e => {
  const key = e.target.closest('[data-day]')?.dataset.day;
  if (key) $('daySay').textContent = `${dayText(state.year.cells.get(key), state.year.brewed)}.`;
});

// The filter and the picked coffee apply everywhere; the time range to everything but the coffee year.
function render() {
  const now = Date.now(), beans = state.beans, isPicked = r => !state.coffee || coffeeKey(r, beans) === state.coffee;
  const byTime = [...state.rows].sort((a, b) => shotTime(a) - shotTime(b));
  const filtered = filterShots(byTime, { query: state.query, now, beans }), inRange = filterShots(filtered, { days: days(), now, beans });
  const lanes = coffeeLanes(inRange, beans);
  if (state.coffee && !lanes.some(l => l.key === state.coffee)) state.coffee = '';   // no shot of it here any more
  const all = filtered.filter(isPicked), rows = inRange.filter(isPicked);
  state.slots = coffeeSlots(filterShots(byTime, { now, beans }), beans);
  $('story').classList.toggle('picked', !!state.coffee);
  renderHero(headline(rows, { days: days(), now }), state.coffee ? lanes.find(l => l.key === state.coffee) : null);
  renderTrend(inRange, rows, all, renderLanes(lanes));
  renderShot();
  renderRecipe(rows);
  renderMap(rows);
  renderSpend(all);  // the range as its weeks (at least 4, so a short range has something to compare)
  renderYear(all, filtered);
  renderCoach();
}
// every chart is drawn at its shown width: again when the page's width changes
let shownWidth = 0;
new ResizeObserver(([entry]) => {
  const w = Math.round(entry.contentRect.width);
  if (w === shownWidth) return;
  const first = !shownWidth;
  shownWidth = w;
  if (!first && state.loaded) render();
}).observe($('story'));

// --- execution scores: worked out once per shot (tech-scores.js, shared with the Viewer), kept by the server ---
function scoreMissing() {
  const byFile = new Map(state.rows.map(r => [r.file, r]));
  return scoreShots(state.rows, {
    onScore: (file, score) => { const r = byFile.get(file); if (r) { r.tech_score = score; r.scored = true; } },
    onProgress: (done, total) => { $('scoreStatus').textContent = done < total ? `Working out the execution score of each shot (only once): ${done} of ${total}…` : ''; },
    onBatch: render,
  });
}

async function load() {
  try {
    const [insights, beans, meta, settings, kept] = await Promise.all([api('/api/insights'), api('/api/beans').catch(() => []),
      api('/api/beans/meta').catch(() => ({})), api('/api/settings').catch(() => ({})), api('/api/coach').catch(() => ({}))]);
    state.rows = insights.shots || [];
    state.beans = Array.isArray(beans) ? beans : beans.beans || [];
    state.countries = meta.countries || [];
    state.home = settings.home_location || null;
    state.currency = settings.currency || '';  // a coffee's price without a currency of its own (Settings -> BenchMate)
    coach.list = kept.answers || [];
    state.loaded = true;
    render();
    scoreMissing();
  } catch (e) {
    $('heroWord').textContent = 'Could not load the shots.';
    $('heroDetail').textContent = e.message;
  }
}
document.addEventListener('gm-location-saved', e => { state.home = e.detail?.location || null; render(); });
document.addEventListener('gm-currency-saved', e => { state.currency = e.detail?.currency || ''; render(); });
load();
