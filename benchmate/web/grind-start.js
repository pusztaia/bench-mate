// @ts-check
// Where to set the grinder for one profile, coffee, grinder, basket and puck screen (Profiles -> Your profiles): the last setting of your own shots, and the AI's
// estimate on request (POST /api/grind-start, grind_start.py). The reckoning has no DOM (tests/run-tests.mjs); mountGrind draws it. Nothing is written to the machine.
import { beanForShot, coffeeKey, coffeeLanes, shotTime } from './insights-engine.js';
import { shotDoseIn, shotGrind } from './gear-engine.js';
import { coffeeOf, equipmentBlock, profileOf } from './shot-explain.js';
import { api, esc, post } from './util.js';

const fold = s => String(s ?? '').trim().toLowerCase();
const n1 = v => String(Math.round(v * 10) / 10);
const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const day = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
const doseOf = r => shotDoseIn(r) || (r.dose_g > 0 ? r.dose_g : null);
const LONG = 2.9;   // yield over dose from which a drink is a long one (filter, allonge): its grind says nothing about an espresso
const isLong = r => { const dose = doseOf(r); return !!dose && r.final_weight_g / dose >= LONG; };
/** Whether a profile makes a long drink: by most of its shots, else by what it plans. */
export function longProfile(p) {
  if (p.shots?.length) return p.shots.filter(isLong).length * 2 > p.shots.length;
  const stops = (p.phases || []).flatMap(h => h.targets || []).filter(t => t.type === 'volumetric').map(t => t.value);
  return stops.length > 0 && Math.max(...stops) / (p.dose > 0 ? p.dose : 18) >= LONG;
}

/** What the shots say: { from: 'pair' (this coffee with this profile) | 'coffee' (with another profile of its kind) | 'none', shot (the one to go by), rows, rpm, dose,
 *  unnamed (which of the chosen basket and puck screen that shot does not name; a shot naming both goes first, then the basket's, then the screen's), brewed (the coffee has shots of the other kind), others (the last shot of every other coffee, of this kind),
 *  elsewhere (this coffee with each other profile of the kind: its last shot and how many, the newest first) }.
 *  The last setting is the best guess: over 169 shots of one kitchen the next setting was within one step of it in 92 %, of a median or mean less often. */
export function grindStart({ rows, beans, beanId, profile, basket = '', screen = '' }) {
  const long = longProfile(profile);
  const live = rows.filter(r => !r.deleted && shotGrind(r) != null && shotTime(r) != null).sort((a, b) => Number(shotTime(a)) - Number(shotTime(b)));
  const of = live.filter(r => beanForShot(r, beans)?.id === beanId), pair = of.filter(r => r.profile_name === profile.label), kind = of.filter(r => isLong(r) === long);
  const names = (r, key, name) => !!name && fold(r.notes?.[key]) === fold(name), fits = r => 2 * Number(names(r, 'basket', basket)) + Number(names(r, 'puckScreen', screen));
  const used = pair.length ? pair : kind, best = Math.max(0, ...used.map(fits)), shot = used.findLast(r => fits(r) === best) || null;
  const unnamed = shot ? [basket && !names(shot, 'basket', basket) && 'basket', screen && !names(shot, 'puckScreen', screen) && 'puck screen'].filter(Boolean) : [];
  const others = coffeeLanes(live.filter(r => isLong(r) === long && coffeeKey(r, beans)), beans).filter(l => l.key !== beanId).map(l => ({ name: l.name, shot: l.rows.at(-1) }));
  const last = new Map();
  for (const r of kind) {
    if (r.profile_name === profile.label) continue;
    const shots = (last.get(r.profile_name)?.shots || 0) + 1;
    last.delete(r.profile_name); last.set(r.profile_name, { shot: r, shots });
  }
  return { from: pair.length ? 'pair' : kind.length ? 'coffee' : 'none', long, shot, rows: used, unnamed, brewed: of.length > 0, others, elsewhere: [...last.values()].reverse(),
    rpm: Number(used.findLast(r => Number(r.notes?.grindRpm) > 0)?.notes.grindRpm) || null, dose: shot && doseOf(shot) };
}

/** What the last shot's taste asks for, in words: which way the numbers run is the grinder's own matter. */
export function tasteAdvice(shot) {
  const taste = fold(shot.notes?.balanceTaste);
  if (taste === 'sour') return 'It tasted sour: go one small step finer.';
  if (taste === 'bitter') return 'It tasted bitter: go one small step coarser.';
  if (shot.rating >= 4) return 'It was a good shot: start there.';
  return shot.rating >= 1 ? `You gave it ${count(shot.rating, 'star')}: see on Shots what to change.` : 'Start there.';
}

/** What the AI gets: the coffee's facts, the profile, the gear with its notes, where this coffee ended with other profiles (`profiles`: the page's list, for
 *  their phases) and where the other coffees ended. No date, rating, price or address, and not this coffee's shots with this profile. */
export function grindContext({ bean, beans, profile, gear, grinder = '', basket, screen, others, elsewhere = [], profiles = [] }) {
  const ended = shot => { const dose = doseOf(shot); return { grind_setting: shotGrind(shot), rpm: Number(shot.notes?.grindRpm) || null, dose_g: dose, ratio: dose && shot.final_weight_g > 0 ? Math.round(shot.final_weight_g / dose * 10) / 10 : null }; };
  const equipment = /** @type {any} */ ({ ...equipmentBlock(gear, { grinder, basket, puckScreen: screen }) });
  delete equipment.scale;
  if (!screen) delete equipment.puck_screen;   // none chosen: not the one in use on Gear
  return { coffee: coffeeOf(bean, null), profile: profileOf(profile), equipment,
    this_coffee: elsewhere.slice(0, 5).map(({ shot, shots }) => ({ profile: profileOf(profiles.find(x => x.label === shot.profile_name && x.phases?.length)) || { name: shot.profile_name || null }, shots, ...ended(shot),
      basket: shot.notes?.basket || null, puck_screen: shot.notes?.puckScreen || null })),
    other_coffees: others.slice(0, 12).map(({ name, shot }) => {
      const b = beanForShot(shot, beans);
      return { name, process: b?.process || b?.base_process || null, roast: b?.roast || null, roast_level_0_5: b?.roast_level ?? null, profile: shot.profile_name || null, ...ended(shot) };
    }) };
}

// --- the section ---------------------------------------------------------------------------------
const lane = (rows, on) => {
  const uses = new Map();
  for (const r of rows) uses.set(shotGrind(r), (uses.get(shotGrind(r)) || 0) + 1);
  const list = [...uses].sort((a, b) => a[0] - b[0]);
  if (list.length < 2) return '';
  const lo = list[0][0], span = list[list.length - 1][0] - lo;
  let last = -99;
  return `<div class="lane" role="img" aria-label="Settings used: ${list.map(([v, n]) => `${n1(v)}, ${count(n, 'shot')}`).join('; ')}">${list.map(([v, n]) => {
    const x = (v - lo) / span * 100, size = Math.min(22, 8 + 3 * Math.sqrt(n)), named = v === on || (x - last > 9 && Math.abs(x - (on - lo) / span * 100) > 9), cls = v === on ? ' class="on"' : '';
    if (named) last = x;
    return `<i${cls} style="left:${x}%;width:${size}px;height:${size}px"></i>${named ? `<span${cls} style="left:${x}%">${n1(v)}</span>` : ''}`;
  }).join('')}</div>`;
};
const figures = (grind, rpm, dose, tag = '') => `<div class="num"><span><small>Grind${tag}</small><b>${n1(grind)}</b></span>${rpm ? `<span class="o"><small>Speed</small><b>${rpm} <small>rpm</small></b></span>` : ''}`
  + `${dose ? `<span class="o"><small>Coffee in</small><b>${n1(dose)} <small>g</small></b></span>` : ''}</div>`;
const select = (id, label, options, value) => `<label class="field"><span>${label}</span><select id="${id}">${options.map(([v, t]) => `<option value="${esc(v)}"${v === value ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>`;

/** @type {any} */
const s = { data: null, beanId: null, grinder: null, basket: null, screen: null, asking: '', error: '' };   // the choice stays while you go from profile to profile
const answerKey = p => [s.beanId, p.label, s.grinder, s.basket, s.screen].join('\n');
const answerFor = p => s.data.answers.find(a => a.bean_id === s.beanId && a.profile === p.label && a.grinder === s.grinder && a.basket === s.basket && a.screen === s.screen);

const names = kind => [...new Set((s.data.gear?.items || []).filter(i => i.kind === kind && i.name).map(i => i.name))];
const inUse = kind => (s.data.gear?.items || []).find(i => i.kind === kind && i.id === s.data.gear.active?.[kind])?.name || '';
/** The shots that count for the chosen grinder: a shot does not name its grinder, so all of them belong to the one in use on Gear and none to another. */
const ownRows = rows => (!inUse('grinder') || s.grinder === inUse('grinder') ? rows : []);

/** Reads what the section needs once: the coffees, the gear, the AI's kept estimates and whether an AI is set up. */
export async function loadGrind() {
  const [beans, gear, kept, status] = await Promise.all([api('/api/beans'), api('/api/equipment').catch(() => null), api('/api/grind-start').catch(() => null), api('/api/explain/status').catch(() => null)]);
  s.data = { beans: beans.filter(b => b.id && b.name), gear, answers: kept?.answers || [], ai: !!status?.enabled };
}

function resultHtml(p, rows) {
  const { beans, gear } = s.data, own = ownRows(rows) === rows, g = grindStart({ rows: ownRows(rows), beans, beanId: s.beanId, profile: p, basket: s.basket, screen: s.screen });
  const b = (gear?.items || []).find(i => i.kind === 'basket' && i.name === s.basket), lo = b?.dose_min_g, hi = b?.dose_max_g;
  const fit = dose => (dose && ((lo > 0 && dose < lo) || (hi > 0 && dose > hi)) ? `<p class="pr-dim">${n1(dose)} g is outside this basket's ${lo > 0 && hi > 0 ? `${n1(lo)} to ${n1(hi)}` : lo > 0 ? `smallest dose of ${n1(lo)}` : `largest dose of ${n1(hi)}`} g.</p>` : '');
  // the AI's part: its kept estimate, else the button. Own shots stay above it; those with this very profile are not sent.
  const error = s.error ? `<p class="pr-dim err">${esc(s.error)}</p>` : '', asking = s.asking === answerKey(p), a = answerFor(p)?.answer;
  const ask = (label, cls) => `<div class="actions"><button type="button" class="btn${cls} ai-btn" data-act="grind"${s.asking ? ' aria-disabled="true"' : ''}>${asking ? 'Asking AI…' : label}</button></div>`;
  const ends = g.others.map(o => Number(shotGrind(o.shot))), tools = [s.grinder && 'grinder', s.basket && 'basket', s.screen && 'puck screen'].filter(Boolean);
  const blind = !s.grinder && !ends.length;   // nothing tells the AI the grinder's scale
  let ai = '';
  if (a) {
    ai = figures(a.grind_setting, a.rpm, a.dose_g, '<span class="gm-tag" data-kind="ai">AI estimate</span>') + `<p class="pr-say">${esc(a.why)}</p>${a.caveat ? `<p class="pr-dim">${esc(a.caveat)}</p>` : ''}`
      + `<p class="pr-dim">From ${esc(answerFor(p).model)}, ${day(answerFor(p).created_at)}.${own && !g.shot ? ' After your first shot your own setting stands above it.' : ''}</p>${fit(a.dose_g)}${s.data.ai ? ask('Ask again', '') : ''}${error}`;
  } else if (s.data.ai && !blind) {
    const sends = ["this coffee's facts", 'the profile', tools.length && `your ${new Intl.ListFormat('en-GB').format(tools)} with their notes`, g.elsewhere.length && 'the last setting of this coffee with your other profiles',
      ends.length && 'the last setting of each of your other coffees'].filter(Boolean);
    ai = `${ask('Ask AI for a setting', g.shot ? '' : ' primary')}<p class="pr-dim">Sends ${new Intl.ListFormat('en').format(sends)}. No dates, ratings or address${g.from === 'pair' ? ', and not your shots with this profile' : ''}.</p>${error}`;
  }
  if (g.shot) {
    const grind = shotGrind(g.shot), pair = g.from === 'pair', on = `on ${day(shotTime(g.shot))}`;
    return figures(grind, g.rpm, g.dose)
      + `<p class="pr-say">${pair ? `Your last setting for this coffee with this profile, ${on}. ${tasteAdvice(g.shot)}`
        : `You have not brewed this coffee with this profile yet. This is its last setting with ${esc(g.shot.profile_name || 'another profile')}, ${on}. Expect to move about a step.`}</p>${lane(g.rows, grind)}`
      + `<p class="pr-dim">From ${count(g.rows.length, 'shot')} of ${pair ? 'the two together' : `this coffee with other ${g.long ? 'long-drink' : 'espresso'} profiles`}.${g.unnamed.length ? ` None of them names this ${g.unnamed.join(' or ')}${s.basket && g.unnamed[0] === 'puck screen' ? ' together with the basket' : ''}.` : ''}</p>${fit(g.dose)}`
      + (ai && `<div class="ai">${ai}</div>`);
  }
  if (a) return ai;
  const range = ends.length > 1 ? ` Your other coffees ended between ${n1(Math.min(...ends))} and ${n1(Math.max(...ends))}, which is only a range.` : ends.length ? ` Your other coffee ended at ${n1(ends[0])}.` : '';
  return (own ? `<p class="pr-say"><b>No shot of this coffee${g.brewed ? ` with ${g.long ? 'a long-drink' : 'an espresso'} profile` : ''} yet.</b>${range}</p>`
    : `<p class="pr-say"><b>No setting of your own for ${esc(s.grinder)}.</b> A shot does not say which grinder it used, so your shots count for ${esc(inUse('grinder'))}, the one in use on <a href="gear.html">Gear</a>.</p>`)
    + (blind ? '<p class="pr-dim">Add your grinder on <a href="gear.html">Inventory → Gear</a>, so that the AI knows its scale.</p>' : ai || '<p class="pr-dim">An AI set up in Settings → AI could give a first setting.</p>');
}

/** Draws the section into `host` for profile `p`; `rows` are those of GET /api/insights. */
export function mountGrind(host, p, rows) {
  if (!s.data) return;
  const { beans } = s.data, grinders = names('grinder'), baskets = names('basket'), screens = names('screen');
  if (!beans.length) { host.innerHTML = '<h3>Where to set the grinder</h3><p class="pr-dim">Add your coffee on <a href="beans.html">Inventory → Beans</a> first.</p>'; return; }
  if (!beans.some(b => b.id === s.beanId)) {   // the coffee brewed last, else the one with an open bag
    const last = rows.filter(r => !r.deleted && beanForShot(r, beans)).sort((a, b) => Number(shotTime(b)) - Number(shotTime(a)))[0];
    s.beanId = (beanForShot(last, beans) || beans.find(b => (b.bags || []).some(g => g.status === 'open')) || beans[0]).id;
  }
  if (!grinders.includes(s.grinder)) s.grinder = inUse('grinder') || grinders[0] || '';
  if (!baskets.includes(s.basket)) s.basket = inUse('basket') || baskets[0] || '';
  if (s.screen !== '' && !screens.includes(s.screen)) s.screen = inUse('screen');
  const twin = b => beans.some(o => o !== b && fold(o.name) === fold(b.name)) && b.roaster ? `${b.name}, ${b.roaster}` : b.name;
  host.innerHTML = `<h3>Where to set the grinder</h3><div class="picks">${select('grindCoffee', 'Coffee', beans.map(b => [b.id, twin(b)]), s.beanId)}${grinders.length ? select('grindGrinder', 'Grinder', grinders.map(n => [n, n]), s.grinder) : ''}${baskets.length ? select('grindBasket', 'Basket', baskets.map(b => [b, b]), s.basket) : ''}${screens.length ? select('grindScreen', 'Puck screen', [...screens.map(n => [n, n]), ['', 'None']], s.screen) : ''}</div><div class="res" aria-live="polite">${resultHtml(p, rows)}</div>`;
  const draw = () => { host.querySelector('.res').innerHTML = resultHtml(p, rows); };
  host.onchange = e => { s[{ grindCoffee: 'beanId', grindGrinder: 'grinder', grindBasket: 'basket', grindScreen: 'screen' }[e.target.id]] = e.target.value; s.error = ''; draw(); };
}

/** The button: asks the AI for profile `p` and keeps the answer; `redraw` is called when it starts and when it ends. */
export async function askGrind(p, rows, redraw, profiles) {
  if (s.asking) return;
  const { beans, gear } = s.data, bean = beans.find(b => b.id === s.beanId), { grinder, basket, screen } = s, key = answerKey(p);
  const { others, elsewhere } = grindStart({ rows: ownRows(rows), beans, beanId: bean.id, profile: p, basket, screen });
  Object.assign(s, { asking: key, error: '' }); redraw();
  let error = '';
  try {
    const rec = await post('/api/grind-start', { bean_id: bean.id, profile: p.label, grinder, basket, screen, context: grindContext({ bean, beans, profile: p, gear, grinder, basket, screen, others, elsewhere, profiles }) });
    s.data.answers = [rec, ...s.data.answers.filter(a => !(a.bean_id === rec.bean_id && a.profile === rec.profile && a.grinder === rec.grinder && a.basket === rec.basket && a.screen === rec.screen))];
  } catch (e) { error = `The AI did not answer: ${e.message}`; }
  s.asking = '';
  if (key === answerKey(p)) s.error = error;
  redraw();
}
