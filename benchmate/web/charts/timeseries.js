// @ts-check
// The chart kit's lane chart (1.5): several lanes under one time axis, each with its own scale and its own header (the live number of every curve, a button that hides it), a crosshair that follows
// a pointer or a finger, and a redraw whenever the box changes size. It binds to lanes that are already in the page (`<section class="lane lane-ID"><div class="lane-head"></div><svg class="lane-plot">`):
// it creates no markup and it writes nothing but the lanes' own contents. The drawing of one lane, its scale and its header are the pure functions of dash-lanes.js (strings in, strings out,
// tests/run-dash-lanes.mjs); this file is the part that used to sit inside index.html: state, events, sizes. The Dashboard moves onto it in a later step; the Viewer after it.
//
//   const chart = createTimeSeries({ host, lanes: LANES, getPoints: () => state.history, getWindow: focusWindow, onRange: text => ... });
//   chart.render();                       // after the points change, or when the box changes size (the kit already watches it)
//   chart.destroy();
//
// points are { t (ms), ...one number per series key }; a lane's series = { key, target, label, unit, color }; nothing here knows what the keys mean.
import { laneSvg, headHtml, timeAxisSvg, laneScale, valuesAt } from '../dash-lanes.js';

const SIDES = { L: 46, R: 14, T: 8 };

/** The time under a pointer: x within a plot (px from its left edge) -> the time of the window, clamped to the plot's width. Pure. */
export function timeAt(px, geom) {
  return geom.t0 + Math.min(1, Math.max(0, (px - geom.L) / (geom.W - geom.L - geom.R))) * (geom.t1 - geom.t0);
}

/** The zoomed time range after a wheel step (1.6.5). `range` {a,b} is what is shown, `full` {a,b} all there is, `factor` < 1 zooms in, the moment `anchor` stays under the pointer;
 * the span stays between `minSpan` and the whole; the whole (or more) is null: not zoomed. Pure. */
export function zoomRange(range, full, factor, anchor, minSpan = 5000) {
  const whole = full.b - full.a, span = Math.max(Math.min(minSpan, whole), (range.b - range.a) * factor);
  if (span >= whole - 1) return null;
  const f = (anchor - range.a) / (range.b - range.a), a = Math.min(Math.max(anchor - f * span, full.a), full.b - span);
  return { a, b: a + span };
}

/** The range moved by `dt` ms, kept inside `full`. Pure. */
export function panRange(range, full, dt) {
  const span = range.b - range.a, a = Math.min(Math.max(range.a + dt, full.a), full.b - span);
  return { a, b: a + span };
}

/** The hidden curves of this browser: a Set of keys, read from `storage` (localStorage) under `key`; a broken or missing value is an empty set. */
export function readHidden(storage, key) {
  try { const v = JSON.parse(storage?.getItem(key) || '[]'); return new Set(Array.isArray(v) ? v.filter(k => typeof k === 'string') : []); } catch { return new Set(); }
}
export function keepHidden(storage, key, set) {
  try { storage?.setItem(key, JSON.stringify([...set])); } catch { /* a private window: not kept */ }
}

/** New numbers go into the buttons that are there: a button replaced between the press and the release loses the tap, and readings arrive all the time.
 * @param {any} head @param {string} html */
function setHead(head, html) {
  const next = head.children?.length ? head.ownerDocument.createElement('div') : null;
  if (next) next.innerHTML = html;
  if (!next || next.children.length !== head.children.length) { head.innerHTML = html; return; }
  [...next.children].forEach((now, i) => {
    const old = head.children[i], b = now.querySelector('b');
    if (!b) { old.innerHTML = now.innerHTML; return; }   // the target's note
    old.setAttribute('aria-pressed', now.getAttribute('aria-pressed'));
    old.querySelector('b').textContent = b.textContent;
  });
}

/** @param {any} opts */
export function createTimeSeries({ host, lanes, getPoints, getWindow = pts => ({ points: pts, focus: false }), storageKey = 'gm-history-hidden', onRange = () => {},
  storage = (typeof localStorage !== 'undefined' ? localStorage : null), sides = SIDES } = {}) {
  const { L, R, T } = sides;
  const keys = lanes.flatMap(l => l.series.map(s => s.key));
  const hidden = readHidden(storage, storageKey);
  const parts = lanes.map(l => ({ lane: l, head: host.querySelector(`.lane-${l.id} .lane-head`), plot: host.querySelector(`.lane-${l.id} .lane-plot`) }));
  let cursor = null, geom = null, queued = false, view = null, full = null, drag = null, wasFocus = false;   // view: the zoomed range {a, b} in ms, or null
  const shownSet = () => new Set(keys.filter(k => !hidden.has(k)));

  function render() {
    let points = getPoints();
    if (!points || points.length < 2) {
      for (const p of parts) { p.plot.innerHTML = ''; setHead(p.head, headHtml(p.lane, {}, shownSet())); }
      onRange('Waiting for data…');
      return;
    }
    const win = getWindow(points), focus = !!win.focus;
    points = win.points;
    const shown = shownSet();
    const live = view && full && view.b >= full.b - 1;   // the zoomed range ends at the newest sample: it goes on doing so
    full = { a: points[0].t, b: points[points.length - 1].t };
    if (focus !== wasFocus) { view = null; wasFocus = focus; }   // a shot starting or ending shows its own window again
    if (view) {
      view = view.b - view.a >= full.b - full.a - 1 ? null : panRange(view, full, live ? full.b - view.b : 0);   // a live view follows new data; old data trims away: the view moves with it
      const inView = view ? points.filter(p => p.t >= view.a && p.t <= view.b) : points;
      if (inView.length < 2) view = null; else points = inView;
    }
    const t0 = view ? view.a : points[0].t, t1 = view ? view.b : points[points.length - 1].t;
    const W = Math.max(200, Math.round(parts[0].plot.getBoundingClientRect().width) || 1000);   // the plots are as wide as each other
    const x = t => (t1 === t0 ? L : L + (W - L - R) * (t - t0) / (t1 - t0));
    geom = { t0, t1, W, L, R };
    if (cursor != null && (cursor < t0 || cursor > t1)) cursor = null;   // the window moved on
    const values = cursor != null ? valuesAt(points, cursor) : points[points.length - 1];
    const active = host.ownerDocument?.activeElement;
    const keep = active?.closest?.('.lane-head') ? active.dataset.series : null;   // a redraw keeps the focus on its button
    for (const p of parts) setHead(p.head, headHtml(p.lane, values, shown));   // first the headers: they set the height each plot is left with
    parts.forEach((p, i) => {
      const H = Math.max(20, Math.round(p.plot.getBoundingClientRect().height) || 100), last = i === parts.length - 1, B = last ? 22 : 4;
      const scale = laneScale(p.lane, points, shown, H - T - B);
      p.plot.setAttribute('viewBox', `0 0 ${W} ${H}`);
      p.plot.innerHTML = laneSvg({ lane: p.lane, points, shown, scale, x, W, H, L, R, T, B, cursor, lw: H < 80 ? 2.6 : 3 }) + (last ? timeAxisSvg({ t0, t1, x, H, focus }) : '');
    });
    if (keep) host.querySelector(`.lane-head [data-series="${keep}"]`)?.focus();
    const spanS = (t1 - t0) / 1000;
    if (view) { onRange(`zoomed · ${spanS < 60 ? spanS.toFixed(0) + ' s' : (spanS / 60).toFixed(1) + ' min'}`); return; }
    onRange(focus ? `this run · ${spanS.toFixed(0)} s` : `last ${spanS < 60 ? spanS.toFixed(0) + ' s' : (spanS / 60).toFixed(1) + ' min'} · ${points.length} samples`);
  }

  const cursorFrom = e => {
    const plot = e.target?.closest?.('.lane-plot');
    if (!geom || !plot) return null;
    return timeAt(e.clientX - plot.getBoundingClientRect().left, geom);
  };
  const on = (type, fn) => { host.addEventListener(type, fn); return () => host.removeEventListener?.(type, fn); };
  const offs = [
    on('click', e => {
      const b = e.target?.closest?.('[data-series]');
      if (!b) return;
      const key = b.dataset.series;
      if (hidden.has(key)) hidden.delete(key); else hidden.add(key);
      keepHidden(storage, storageKey, hidden);
      render();
    }),
    // a pointer or a finger on a lane: the crosshair follows it (a vertical scroll with a finger still scrolls the page)
    // (a mouse drag on a zoomed chart moves the range; a double click shows it all again)
    on('pointermove', e => {
      if (drag && geom) {
        const w = (e.target?.closest?.('.lane-plot')?.getBoundingClientRect().width || geom.W) - geom.L - geom.R;
        view = panRange(drag, full, -(e.clientX - drag.x) / w * (drag.b - drag.a));
      }
      const t = cursorFrom(e);
      if (drag || (t != null && t !== cursor)) { if (t != null) cursor = t; render(); }
    }),
    on('pointerdown', e => {
      const t = cursorFrom(e);
      if (view && t != null && e.pointerType === 'mouse' && e.button === 0) drag = { x: e.clientX, a: view.a, b: view.b };
      if (t != null) { cursor = t; render(); }
    }),
    on('wheel', e => {
      const t = cursorFrom(e);
      if (t == null || !full) return;
      e.preventDefault?.();
      const dy = e.deltaMode === 1 ? e.deltaY * 33 : e.deltaY;
      const range = view || { a: geom.t0, b: geom.t1 };   // at the newest sample the zoom holds that end, not the pointer: else the chart would stand still
      view = zoomRange(range, full, Math.exp(Math.max(-300, Math.min(300, dy)) * 0.002), range.b >= full.b - 1 ? full.b : t);
      render();
    }),
    on('dblclick', e => { if (view && cursorFrom(e) != null) { view = null; render(); } }),
    ...['pointerleave', 'pointerup', 'pointercancel'].map(ev => on(ev, () => { drag = null; if (cursor != null) { cursor = null; render(); } })),
  ];
  // the box changes size without a window resize (a view switch, a tablet turned, a card that grows): the lanes are drawn again at the new size
  let observer = null;
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => { if (queued) return; queued = true; requestAnimationFrame(() => { queued = false; render(); }); });
    observer.observe(host);
  }
  return {
    render,
    /** The time of the crosshair (ms) or null; a time sets it (a test, or another view that wants to point at a moment). */
    cursor: t => { if (t !== undefined) { cursor = t; render(); } return cursor; },
    hidden: () => new Set(hidden),
    destroy() { offs.forEach(off => off()); observer?.disconnect(); },
  };
}
