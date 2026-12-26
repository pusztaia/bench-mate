// @ts-check
// The Profiles page's drawing and reckoning, without DOM: which shots belong to which profile, a plan as a curve and in words, and what the shots say about it.
// Classic script after profile-engine.js (profile-page.js needs it at once); tests/run-tests.mjs loads it the same way.
'use strict';
(() => {
  const engine = () => globalThis.GaggiMateProfileEngine;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const n1 = v => String(Math.round(v * 10) / 10), n2 = v => String(Math.round(v * 100) / 100);
  const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  const mean = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
  const median = a => a.length ? [...a].sort((x, y) => x - y)[a.length >> 1] : null;
  const day = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  const seconds = ph => Math.max(0, +ph.duration || 0);
  const total = phases => phases.reduce((a, p) => a + seconds(p), 0);
  const power = ph => typeof ph.pump === 'number' && ph.pump > 0;   // the pump's power in %: no pressure or flow to draw
  const yieldOf = phases => { const v = phases.flatMap(p => p.targets || []).filter(t => t.type === 'volumetric' && t.value > 0).map(t => t.value); return v.length ? Math.max(...v) : null; };

  // Each shot belongs to one profile: the machine's by its id; a saved one by its name and the very same phases as the version the shot was pulled with; the rest
  // to profiles the machine no longer has (with their last kept version, or their name alone). `lib` is GET /api/profiles/library, `rows` those of /api/insights.
  function matchShots(lib, rows) {
    const live = (rows || []).filter(r => !r.deleted).sort((a, b) => (a.timestamp_iso_utc < b.timestamp_iso_utc ? -1 : 1));
    const used = new Set(), keys = lib.keys || {};
    const take = test => { const s = live.filter(r => !used.has(r) && test(r)); s.forEach(r => used.add(r)); return s; };
    const all = lib.profiles || [];
    const out = all.filter(p => p.where === 'machine').map(p => ({ ...p, shots: take(r => r.profile_id === p.id) }));
    for (const p of all.filter(p => p.where === 'saved')) out.push({ ...p, shots: take(r => r.profile_name === p.label && !!p.key && keys[r.profile_file] === p.key) });
    const gone = new Map();
    for (const r of live) if (!used.has(r) && (r.profile_id || r.profile_name) && !String(r.profile_name || '').includes('[Calibration]')) {
      const id = String(r.profile_id || r.profile_name);
      gone.set(id, [...(gone.get(id) || []), r]);
    }
    for (const [id, shots] of gone) {
      const kept = all.find(p => p.where === 'gone' && p.id === id);
      out.push({ where: 'gone', phases: [], versions: 0, ...kept, id, label: shots.at(-1).profile_name || kept?.label || id, shots });
    }
    return out.map(p => ({ ...p, uid: `${p.where}:${p.id}` }));
  }
  const inOrder = list => [...list].sort((a, b) => (b.selected ? 1 : 0) - (a.selected ? 1 : 0) || (a.utility ? 1 : 0) - (b.utility ? 1 : 0) || b.shots.length - a.shots.length
    || String(b.modified_utc || '').localeCompare(String(a.modified_utc || '')) || String(a.label).localeCompare(String(b.label)));
  function sums(p) {
    const s = p.shots, nums = pick => s.map(pick).filter(v => typeof v === 'number' && Number.isFinite(v));
    return { n: s.length, stars: mean(nums(r => r.rating).filter(v => v > 0)), tech: mean(nums(r => r.tech_score)), time: median(nums(r => r.duration_s).filter(v => v > 0)),
      cup: median(nums(r => r.final_weight_g).filter(v => v > 0)), peak: median(s.filter(r => r.curve?.p?.length).map(r => Math.max(...r.curve.p))), coffees: [...new Set(s.map(r => r.coffee).filter(Boolean))] };
  }
  // The sentence over the figures: how many, with what, when, and how the shots differ from the plan.
  function shotsSay(p) {
    const q = sums(p), T = total(p.phases), aim = Math.max(0, ...p.phases.filter(h => h.pump?.target === 'pressure').map(h => +h.pump.pressure || 0));
    const first = day(p.shots[0].timestamp_iso_utc), last = day(p.shots.at(-1).timestamp_iso_utc);
    const out = [`${count(q.n, 'shot')}${q.coffees.length ? ` with ${q.coffees.slice(0, 3).join(', ')}${q.coffees.length > 3 ? ` and ${q.coffees.length - 3} more` : ''}` : ''}, ${first}${last === first ? '' : ` to ${last}`}.`];
    if (q.time) out.push(p.phases.length && q.time < T - 3 ? `Usually done in ${Math.round(q.time)} s, ${Math.round(T - q.time)} s before the plan runs out, because a phase ends early when its target is reached.` : `Usually ${Math.round(q.time)} s long.`);
    if (aim && q.peak != null && q.peak < aim - .8) out.push(`The plan holds ${n2(aim)} bar, your shots usually peak at ${n1(q.peak)}.`);
    return out.join(' ');
  }

  // --- a plan's lines: solid is what the pump holds in a phase, dotted is only a limit there (0 = no limit, not drawn) ---
  function lines(phases, x, y) {
    const pts = engine().buildCurveFromJsonPhases(phases);
    let t = 0, out = '';
    for (const ph of phases) {
      const a = t, b = t += seconds(ph);
      if (power(ph)) continue;
      const target = ph.pump?.target;
      let seg = pts.filter(q => q.t >= a - .001 && q.t <= b + .001);
      while (seg.length > 1 && seg[1].t <= a + .001) seg = seg.slice(1);   // the vertical step belongs to the phase before
      if (!seg.length) continue;
      for (const [k, cls, on, limit] of [['fl', 'pr-f', target === 'flow', ph.pump?.flow], ['p', 'pr-p', target !== 'flow', ph.pump?.pressure]]) {
        if (!on && !(limit > 0)) continue;
        out += `<path class="${cls}${on ? '' : ' pr-lim'}" d="${seg.map((q, i) => `${i ? 'L' : 'M'}${x(q.t).toFixed(1)} ${y(q[k]).toFixed(1)}`).join('')}L${x(b).toFixed(1)} ${y(seg.at(-1)[k]).toFixed(1)}"/>`;
      }
    }
    return out;
  }
  function miniSvg(phases, W = 84, H = 40) {
    const T = total(phases || []);
    if (!T || phases.every(power)) return `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true"><path class="pr-grid" stroke-dasharray="3 4" d="M2 ${H / 2}H${W - 2}"/></svg>`;
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${lines(phases, t => 2 + t / T * (W - 4), v => H - 3 - Math.min(10, v) / 10 * (H - 6))}</svg>`;
  }
  function planSvg(width, phases, rows = []) {
    const shots = rows.filter(r => r.curve?.p?.length > 1 && r.duration_s > 0);
    const W = Math.max(280, width), H = W < 500 ? 230 : 290, L = 30, R = 6, B = H - (phases.length ? 46 : 24), T = Math.max(total(phases), ...shots.map(s => s.duration_s), 10);
    const high = Math.max(10, ...phases.flatMap(p => [+p.pump?.pressure || 0, +p.pump?.flow || 0]), ...shots.flatMap(s => s.curve.p));
    const x = t => L + t / T * (W - L - R), y = v => 10 + (1 - v / high) * (B - 10);
    let t = 0, bands = '', names = '';
    phases.forEach((ph, i) => {
      const a = t, b = t += seconds(ph), w = x(b) - x(a), name = String(ph.name ?? '');
      if (i % 2 === 0) bands += `<rect class="pr-band" x="${x(a).toFixed(1)}" y="10" width="${w.toFixed(1)}" height="${B - 10}"/>`;
      const said = name.length * 6.6 < w - 4 ? name : w > 13 ? String(i + 1) : '';
      if (said) names += `<text x="${((x(a) + x(b)) / 2).toFixed(1)}" y="${B + 17}" text-anchor="middle">${esc(said)}</text>`;
    });
    const step = T > 90 ? 30 : T > 45 ? 15 : 10, ticks = [];
    for (let q = 0; q <= T; q += step) ticks.push(q);
    const real = shots.map((s, i) => `<path class="pr-real${i === shots.length - 1 ? ' last' : ''}" d="${s.curve.p.map((v, k) => `${k ? 'L' : 'M'}${x(k / (s.curve.p.length - 1) * s.duration_s).toFixed(1)} ${y(v).toFixed(1)}`).join('')}"/>`).join('');
    return `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="The plan's pressure and flow${shots.length ? `, with the pressure of ${count(shots.length, 'shot')}` : ''}">${bands}`
      + [0, 3, 6, 9].map(v => `<path class="pr-grid" d="M${L} ${y(v).toFixed(1)}H${W - R}"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${v}</text>`).join('')
      + real + lines(phases, x, y) + names + ticks.map(q => `<text x="${x(q).toFixed(1)}" y="${H - 6}" text-anchor="${q ? x(q) > W - 24 ? 'end' : 'middle' : 'start'}">${q} s</text>`).join('') + '</svg>';
  }
  function keysHtml(phases, shots = 0) {
    const limited = phases.some(p => p.pump?.target && (p.pump.target === 'flow' ? p.pump.pressure : p.pump.flow) > 0);
    return `<div class="pr-keys"><span><i></i>Pressure, bar</span><span><i class="f"></i>Flow, ml/s</span>${limited ? '<span><i class="d"></i>Only a limit</span>' : ''}`
      + `${shots ? `<span><i class="r"></i>Your ${shots === 1 ? 'shot' : `last ${shots} shots`}, the newest strongest</span>` : ''}</div>`;
  }

  // --- the phases in words ---
  function pumpSay(ph) {
    const p = ph.pump;
    if (typeof p === 'number') return p > 0 ? `Pump at ${p}%` : 'Pump off';
    if (!p) return '';
    const [held, unit, limit, limitUnit] = p.target === 'flow' ? [p.flow, 'ml/s', p.pressure, 'bar'] : [p.pressure, 'bar', p.flow, 'ml/s'];
    return `${held > 0 ? `Holds ${n2(held)} ${unit}` : 'Pump off'}${held > 0 && limit > 0 ? `, up to ${n2(limit)} ${limitUnit}` : ''}`;
  }
  const STOP = { volumetric: v => `${n1(v)} g in the cup`, pumped: v => `${n1(v)} ml pumped`, ratio: v => `a ratio of 1:${n2(v)}` };
  function endsSay(ph) {
    const s = (ph.targets || []).map(t => STOP[t.type]?.(t.value) ?? `${t.type} ${t.operator === 'lte' ? 'under' : 'over'} ${n2(t.value)} ${t.type === 'pressure' ? 'bar' : 'ml/s'}`);
    return s.length ? `Ends early at ${s.join(', or ')}` : '';
  }
  const stepsHtml = (phases, base) => `<ol class="pr-steps">${phases.map((ph, i) => `<li><b>${i + 1}. ${esc(ph.name)}</b><span>${pumpSay(ph)}${ph.temperature > 0 && Math.abs(ph.temperature - base) >= .1 ? `, ${n1(ph.temperature)} °C` : ''}</span><span class="e">${esc(endsSay(ph))}</span><span class="s">${n1(seconds(ph))} s</span></li>`).join('')}</ol>`;
  /** [label, value, unit] rows; the value is already text. @param {any[]} rows */
  const factsHtml = rows => `<dl class="pr-facts">${rows.filter(Boolean).map(([l, v, u]) => `<div><dt>${l}</dt><dd>${esc(v)}${u ? ` <small>${u}</small>` : ''}</dd></div>`).join('')}</dl>`;

  globalThis.GaggiMateProfileLibrary = { esc, n1, n2, count, day, total, power, yieldOf, matchShots, inOrder, sums, shotsSay, miniSvg, planSvg, keysHtml, pumpSay, endsSay, stepsHtml, factsHtml };
})();
