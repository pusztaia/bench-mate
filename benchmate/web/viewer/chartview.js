// @ts-check
// The chart card in the browser: legend toggles, the two synced charts, zoom, phase chips, the readout under the pointer and the replay.
// The drawing and the maths are in chart.js and replay.js (tested); this file only connects them to the page.
import { pictogram, SERIES_ICON, stopPictogram } from './icons.js';
import { readoutCardHtml, placeCard, hideCard } from '../readout-card.js';
import { drawChart, tempChart, readoutAt, zoomDomain, phaseDomain, fullDomain, SERIES, DEFAULT_HIDDEN, CARD_LABEL, CARD_GROUPS } from './chart.js';
import { createReplay } from './replay.js';
import { esc } from '../util.js';


/** els: { card, legend, main, temp, readout, play, stop, full, zoomIn, zoomOut, zoomReset, prev, next, phaseChip, compact? }
 *  compact: the Viewer's phone layout, where the curves and the phases sit behind two buttons (see the end of this function) */
export function createChartView(els) {
  const view = { shot: null, hidden: new Set(DEFAULT_HIDDEN), phaseNames: true, stops: true, domain: null, phase: -1, cursor: NaN, replay: null, frame: 0, hover: NaN };

  // ---- legend: one chip per curve, plus Phase names and Stops, and the "More" ones behind a button
  // a chip is a pictogram in the curve's colour (the words are its label and tooltip); a dashed bar marks a target curve, a solid one a measured curve
  const chip = (key, label, color, pressed, dashed) => `<button type="button" class="legend-toggle" data-key="${key}" aria-pressed="${pressed}" aria-label="${esc(label)}" title="${esc(label)}"${color ? ` style="--c:${color}"` : ''}>${pictogram(SERIES_ICON[key], 20)}${color ? `<i${dashed ? ' class="dash"' : ''}></i>` : ''}</button>`;
  function drawLegend() {
    const on = k => !view.hidden.has(k);
    els.legend.innerHTML = chip('@names', 'Phase names', '', view.phaseNames) + chip('@stops', 'Stops', '', view.stops)
      + SERIES.map(s => chip(s.key, s.label, s.color, on(s.key), s.dashed)).join('');   // every curve in one row; the extra ones start switched off
    drawCompact();
  }
  function toggle(key) {
    if (key === '@names') view.phaseNames = !view.phaseNames;
    else if (key === '@stops') view.stops = !view.stops;
    else view.hidden.has(key) ? view.hidden.delete(key) : view.hidden.add(key);
    drawLegend();
    redraw();
  }
  els.legend.addEventListener('click', e => { const b = e.target.closest('[data-key]'); if (b) toggle(b.dataset.key); });

  // ---- drawing
  function size() {
    const w = Math.max(320, Math.round(els.main.clientWidth || els.card.clientWidth || 900));
    const landscapePhone = innerHeight < 520;
    return { width: w, height: Math.round(Math.min(landscapePhone ? 260 : 460, Math.max(300, w * 0.5))) };   // two lanes (chart.js) need the height
  }
  function redraw() {
    const shot = view.shot;
    if (!shot) { els.main.innerHTML = '<div class="vw-empty">Pick a shot from the list.</div>'; els.temp.innerHTML = ''; return; }
    const { width, height } = size();
    const opts = { width, height, domain: view.domain ?? undefined, hidden: [...view.hidden], cursorT: Number.isFinite(view.hover) ? view.hover : view.cursor, phaseNames: view.phaseNames, stops: view.stops };
    view.chart = drawChart(shot, opts);   // its scales serve the pointer and the replay readout until the next redraw: they do not depend on the cursor
    els.main.innerHTML = view.chart.svg;
    const tOpts = { ...opts, height: Math.round(height * 0.4) };
    const showTemp = SERIES.filter(s => s.chart === 'temp').some(s => !view.hidden.has(s.key));
    els.temp.hidden = !showTemp;
    els.temp.innerHTML = showTemp ? tempChart(shot, tOpts).svg : '';
    drawPhaseChip();
  }
  function drawPhaseChip() {
    const marks = (view.shot?.phase_transitions ?? []);
    els.phaseChip.textContent = view.phase < 0 || !marks[view.phase] ? 'Phase: all' : `Phase: ${view.phase + 1}. ${marks[view.phase].phase_name || ''}`;
    els.prev.disabled = !marks.length; els.next.disabled = !marks.length;
    drawCompactPhase(marks);
  }

  // ---- zoom and phases
  const full = () => fullDomain(view.shot);
  function setDomain(domain, phase = -1) { view.domain = domain; view.phase = phase; redraw(); }
  function zoom(factor) {
    if (!view.shot) return;
    const d = view.domain ?? full();
    const anchor = Number.isFinite(view.hover) ? view.hover : (d[0] + d[1]) / 2;
    const next = zoomDomain(d, full(), factor, anchor);
    const wholeShot = Math.abs(next[0] - full()[0]) < 1e-9 && Math.abs(next[1] - full()[1]) < 1e-9;
    setDomain(wholeShot ? null : next);
  }
  function stepPhase(dir) {
    const marks = view.shot?.phase_transitions ?? [];
    if (!marks.length) return;
    const count = marks.length + 1;                       // 'all' plus each phase
    const at = ((view.phase + 1 + dir) % count + count) % count - 1;
    setDomain(at < 0 ? null : phaseDomain(view.shot, at), at);
  }
  els.zoomIn.addEventListener('click', () => zoom(1.6));
  els.zoomOut.addEventListener('click', () => zoom(1 / 1.6));
  els.zoomReset.addEventListener('click', () => setDomain(null));
  els.prev.addEventListener('click', () => stepPhase(-1));
  els.next.addEventListener('click', () => stepPhase(1));
  els.full.addEventListener('click', () => { document.fullscreenElement ? document.exitFullscreen() : els.card.requestFullscreen?.(); });
  document.addEventListener('fullscreenchange', () => requestAnimationFrame(redraw));

  // ---- the readout: a card beside the pointer (or the replay cursor): time, phase, why the phase ends, the figures with their pictograms
  function showReadout(t, at) {
    const r = view.shot ? readoutAt(view.shot, t, { hidden: [...view.hidden] }) : null;
    if (!r) { hideCard(els.readout); return; }
    const byGroup = CARD_GROUPS.map(g => r.rows.filter(x => SERIES.find(s => s.key === x.key).group === g).map(x => {
      const def = SERIES.find(s => s.key === x.key);
      return { icon: SERIES_ICON[x.key], color: def.color, label: CARD_LABEL[x.key], value: x.value, unit: x.unit };
    }));
    const stop = r.stop;
    els.readout.innerHTML = readoutCardHtml({
      title: `${r.t.toFixed(2)} s`, subtitle: r.phase ? `${r.phaseNumber ? `Phase ${r.phaseNumber}: ` : ''}${r.phase}` : '',
      notice: stop ? { icon: stopPictogram(stop.key), label: stop.reason[0].toUpperCase() + stop.reason.slice(1), detail: stop.weight_g !== null ? `at ${stop.weight_g} g` : '' } : null,
      groups: byGroup,
    });
    let x = at?.clientX, y = at?.clientY;
    if (x === undefined) {   // the replay cursor: beside its place on the chart
      const svg = els.main.querySelector('svg');
      if (!svg) return;
      const rect = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
      const c = view.chart ?? {};
      x = rect.left + (c.scales ? c.scales.x(t) : 0) / vb.width * rect.width;
      y = rect.top + rect.height / 2;
    }
    placeCard(els.readout, x, y);
  }
  function pointerTime(e) {
    const svg = els.main.querySelector('svg');
    if (!svg || !view.shot) return NaN;
    const rect = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
    const px = (e.clientX - rect.left) / rect.width * vb.width;
    const c = view.chart ?? {};
    return c.scales ? Math.min(c.domain[1], Math.max(c.domain[0], c.scales.tOf(px))) : NaN;
  }
  let moveFrame = 0, lastMove = null;
  const move = e => {
    if (view.replay?.state.playing) return;
    view.hover = pointerTime(e);
    if (!Number.isFinite(view.hover)) return;
    lastMove = e;
    if (!moveFrame) moveFrame = requestAnimationFrame(() => { moveFrame = 0; showReadout(view.hover, lastMove); redraw(); });   // one redraw per frame: a pencil moves at 120 Hz
  };
  const leave = () => {
    if (moveFrame) { cancelAnimationFrame(moveFrame); moveFrame = 0; }
    view.hover = NaN;
    if (!view.replay?.state.playing) { hideCard(els.readout); redraw(); }
  };
  for (const area of [els.main, els.temp]) { area.addEventListener('pointermove', move); area.addEventListener('pointerleave', leave); area.addEventListener('pointerdown', move); }

  // ---- replay: a cursor runs through the shot and the readout follows it
  function frame(now) {
    const r = view.replay;
    if (!r) return;
    view.cursor = r.tick(now);
    showReadout(view.cursor);
    redraw();
    if (r.state.playing) view.frame = requestAnimationFrame(frame);
    else { els.play.setAttribute('aria-pressed', 'false'); }
  }
  function play() {
    if (!view.shot) return;
    const [a, b] = full();
    view.replay = view.replay ?? createReplay({ duration: b - a, speed: 1 });
    cancelAnimationFrame(view.frame);
    view.replay.play(performance.now());
    els.play.setAttribute('aria-pressed', 'true');
    view.frame = requestAnimationFrame(frame);
  }
  function stop() {
    cancelAnimationFrame(view.frame);
    view.replay = null; view.cursor = NaN;
    els.play.setAttribute('aria-pressed', 'false');
    hideCard(els.readout);
    redraw();
  }
  els.play.addEventListener('click', () => view.replay?.state.playing ? (view.replay.stop(), cancelAnimationFrame(view.frame), els.play.setAttribute('aria-pressed', 'false')) : play());
  els.stop.addEventListener('click', stop);

  let resizeTimer = 0;
  addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(redraw, 120); });

  // ---- phone (els.compact): the curves and the phases sit behind two buttons, each opens a list; a row of tiny icons above the chart shows which curves are on.
  // The wide layout keeps the legend and the phase bar above (the style sheet shows one or the other by the screen's size); both drive the same state.
  const curveRows = () => [
    { key: '@names', label: 'Phase names', color: '', on: view.phaseNames },
    { key: '@stops', label: 'Stops', color: '', on: view.stops },
    ...SERIES.map(s => ({ key: s.key, label: s.label, color: s.color, on: !view.hidden.has(s.key), dashed: s.dashed })),
  ];
  let cbar = null, openName = '', phaseSig = '';
  const cq = sel => cbar.querySelector(sel);
  function openPop(name) {
    openName = name;
    cbar.querySelectorAll('.vw-pop').forEach(p => { p.hidden = p.dataset.for !== name; });
    cbar.querySelectorAll('.vw-cbtn').forEach(b => b.setAttribute('aria-expanded', String(b.dataset.pop === name)));
  }
  function drawCompact() {
    if (!cbar) return;
    const rows = curveRows();
    const list = cq('.vw-pop[data-for="curves"]');
    if (!list.children.length) {   // built once: a toggle keeps the keyboard focus on its row
      list.innerHTML = rows.map(r => `<button type="button" class="vw-prow" role="switch" data-key="${r.key}"${r.color ? ` style="--c:${r.color}"` : ''}><span class="vw-pico">${pictogram(SERIES_ICON[r.key], 20)}</span><span class="vw-pname">${esc(r.label)}</span><span class="vw-sw" aria-hidden="true"></span></button>`).join('');
    }
    rows.forEach((r, i) => list.children[i].setAttribute('aria-checked', String(r.on)));
    cq('.vw-cbtn[data-pop="curves"] small').textContent = `${rows.filter(r => r.on).length}/${rows.length}`;
    cq('.vw-strip').innerHTML = rows.filter(r => r.color && r.on).map((/** @type {any} */ r) => `<span class="vw-mini" style="--c:${r.color}" title="${esc(r.label)}">${pictogram(SERIES_ICON[r.key], 15)}<i${r.dashed ? ' class="dash"' : ''}></i></span>`).join('');
  }
  function drawCompactPhase(marks) {
    if (!cbar) return;
    const sig = marks.map(m => m.phase_name || '').join('|');
    if (sig !== phaseSig) {
      phaseSig = sig;
      cq('.vw-pop[data-for="phase"]').innerHTML = `<button type="button" class="vw-prow" data-phase="-1"><span class="vw-pname">All phases</span></button>`
        + marks.map((m, i) => `<button type="button" class="vw-prow" data-phase="${i}"><span class="vw-pname">${i + 1}. ${esc(m.phase_name || '')}</span></button>`).join('');
    }
    cbar.querySelectorAll('.vw-pop[data-for="phase"] [data-phase]').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.phase) === view.phase)));
    const btn = cq('.vw-cbtn[data-pop="phase"]');
    btn.disabled = !marks.length;
    btn.querySelector('small').textContent = view.phase < 0 || !marks[view.phase] ? 'all' : `${view.phase + 1}. ${marks[view.phase].phase_name || ''}`;
  }
  if (els.compact) {
    cbar = document.createElement('div');
    cbar.className = 'vw-cbar';
    cbar.innerHTML = '<div class="vw-cbtns"><button type="button" class="vw-cbtn" data-pop="curves" aria-haspopup="true" aria-expanded="false"><b>Curves</b><small></small></button>'
      + '<button type="button" class="vw-cbtn" data-pop="phase" aria-haspopup="true" aria-expanded="false"><b>Phase</b><small>all</small></button></div>'
      + '<div class="vw-pop" data-for="curves" role="group" aria-label="Curves" hidden></div><div class="vw-pop" data-for="phase" role="group" aria-label="Phase" hidden></div>'
      + '<div class="vw-strip" role="img" aria-label="Curves shown"></div>';
    els.legend.before(cbar);
    els.card.classList.add('has-cbar');
    cbar.addEventListener('click', e => {
      const key = e.target.closest('[data-key]');
      if (key) return toggle(key.dataset.key);                 // the list stays open: several curves can be switched in a row
      const ph = e.target.closest('[data-phase]');
      if (ph) { const at = Number(ph.dataset.phase); setDomain(at < 0 ? null : phaseDomain(view.shot, at), at); return openPop(''); }
      const btn = e.target.closest('.vw-cbtn');
      if (btn) openPop(openName === btn.dataset.pop ? '' : btn.dataset.pop);
    });
    document.addEventListener('pointerdown', e => { if (openName && !cbar.contains(e.target)) openPop(''); });
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape' || !openName) return;
      const btn = cq(`.vw-cbtn[data-pop="${openName}"]`); openPop(''); btn.focus(); e.preventDefault();   // used: the Viewer's Esc does not also go back to the list
    });
  }
  drawLegend();

  return {
    /** Show another shot (a normalised one): the zoom, phase and replay start over. */
    show(shot) {
      cancelAnimationFrame(view.frame);
      Object.assign(view, { shot, domain: null, phase: -1, cursor: NaN, hover: NaN, replay: null });
      els.play.setAttribute('aria-pressed', 'false');
      hideCard(els.readout);
      if (cbar) openPop('');
      redraw();
    },
    redraw, play, stop, zoom, stepPhase, resetZoom: () => setDomain(null), toggleSeries: toggle,
    state: view,
  };
}
