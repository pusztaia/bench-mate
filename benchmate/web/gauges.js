// @ts-check
// Live readouts of the Dashboard and the backflush run (Diagnose), drawn like an instrument: the reading as a big
// figure, a straight scale under it (filled to the reading, the target as a mark across it). The face (track, ticks,
// labels) is built once per readout; each reading only moves the fill, animated from the last shown value so changes
// are visible. An <svg class="gauge-svg"> holds one (the face sets its own viewBox; its top-left corner is left free
// for the page's label); the page styles .gauge-value, .gauge-unit, .gauge-target and .gauge-tick-label.

import { esc } from './util.js';
const FACE = { w: 300, h: 130, valueY: 80, trackY: 94, trackH: 6, tickY: 106 };
// The compact face of a phone: the figure over the bar, no scale ticks (the target mark still stands on the bar)
const FACE_COMPACT = { w: 300, h: 62, valueY: 38, trackY: 50, trackH: 6, tickY: 0 };
export const faceFor = compact => compact ? FACE_COMPACT : FACE;
// A phone held upright (the page's own breakpoint)
const isCompact = () => !!globalThis.matchMedia?.('(max-width: 700px)').matches;
const reduceMotion = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches;  // globalThis: importable in Node (tests)

// The scale's geometry, without the DOM: where a value sits on the track (clamped to the scale), the ticks (every
// `minor`, longer every `major`, the end ones inside the face) and the major ticks' labels.
export function gaugeScale({ min, max, major, minor }) {
  const { w } = FACE;
  const xOf = v => Math.max(0, Math.min(1, (v - min) / (max - min))) * w;
  const steps = Math.round((max - min) / minor);
  /** @type {any[]} */ const ticks = [];
  for (let i = 0; i <= steps; i++) {
    const v = min + i * minor;
    const isMajor = Math.abs((v - min) / major - Math.round((v - min) / major)) < 1e-6;
    ticks.push({ v, x: Math.min(w - 0.75, Math.max(0.75, xOf(v))), major: isMajor,
      anchor: i === 0 ? 'start' : (i === steps ? 'end' : 'middle'), label: isMajor ? String(Number(v.toFixed(1))) : null });
  }
  // `optional`: the labels a narrow face may drop, every other one counted from the end (both ends always stay)
  const labelled = ticks.filter(t => t.label != null);
  labelled.forEach((t, k) => { t.optional = k > 0 && (labelled.length - 1 - k) % 2 === 1; });
  return { xOf, ticks };
}

// The target's mark: none at the bottom of the scale (e.g. 0 bar when idle), else its x, kept inside the face.
export function targetMarkX(scale, { min, target }) {
  const t = Number(target);
  if (target == null || !Number.isFinite(t) || !(t > min)) return null;
  return Math.min(FACE.w - 1.5, Math.max(1.5, scale.xOf(t)));
}

// The round face (the Dashboard's four readouts, `opts.round`): a 270° ring open at the bottom, the reading in its middle,
// the target as a mark across the ring. The ring is one path of pathLength 100, so the fill is only a dash length.
let ringUid = 0;
const RING = { w: 160, h: 150, cx: 80, cy: 80, r: 56, a0: 135, a1: 405 };
const ringFrac = (o, v) => Math.max(0, Math.min(1, (v - o.min) / (o.max - o.min)));
const ringPoint = (frac, r) => {
  const a = (RING.a0 + (RING.a1 - RING.a0) * frac) * Math.PI / 180;
  return [RING.cx + r * Math.cos(a), RING.cy + r * Math.sin(a)];
};
// The target's mark on the ring: none at the bottom of the scale, like targetMarkX
export function ringTargetFrac(o) {
  const t = Number(o.target);
  return o.target == null || !Number.isFinite(t) || !(t > o.min) ? null : ringFrac(o, t);
}
// The mercury look of a ring's fill (a tinted liquid metal in a tube): a dark underlay, a darker body, the colour, a lighter stripe along the outer rim and a thin
// white gleam. Each layer is a ring path of its own radius with the same dash length; `inset` pulls its two ends in so the rim layers stay inside the round caps.
const MERCURY = [[0, 0, 9, 'color-mix(in srgb,COLOR,black 50%)', .55], [0, 0, 7.4, 'color-mix(in srgb,COLOR,black 18%)', 1], [-.8, 1, 5, 'COLOR', 1],
  [2, 1.4, 2.4, 'color-mix(in srgb,COLOR,white 60%)', 1], [2.6, 3, 1, 'white', .8]];
const ringArc = r => {
  const [x0, y0] = ringPoint(0, r), [x1, y1] = ringPoint(1, r);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 1 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
};
const mercury = color => MERCURY.map((/** @type {any} */ [dr, inset, width, stroke, opacity]) =>
  `<path class="g-lay" d="${ringArc(RING.r + dr)}" data-inset="${inset}" pathLength="100" fill="none" stroke="${stroke.replaceAll('COLOR', color)}" stroke-width="${width}" stroke-linecap="round" stroke-dasharray="0 100" stroke-dashoffset="${-inset}" opacity="${opacity}"/>`).join('\n      ');
function buildRingFace(svg, opts) {
  const { cx, cy, r, a0, a1, w, h } = RING;
  const [x0, y0] = ringPoint(0, r), [x1, y1] = ringPoint(1, r);
  const steps = Math.round((opts.max - opts.min) / opts.minor);
  let ticks = '';
  for (let i = 0; i <= steps; i++) {
    const v = opts.min + i * opts.minor, major = Math.abs((v - opts.min) / opts.major - Math.round((v - opts.min) / opts.major)) < 1e-6;
    const [ax, ay] = ringPoint(i / steps, r + 6), [bx, by] = ringPoint(i / steps, r + (major ? 11 : 9));
    ticks += `<line x1="${ax.toFixed(1)}" y1="${ay.toFixed(1)}" x2="${bx.toFixed(1)}" y2="${by.toFixed(1)}" stroke-width="${major ? 1.5 : 1}"/>`;
  }
  const arc = `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 1 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
  const id = `ring${++ringUid}`;  // a gradient and a filter per ring: ids must not repeat on the page
  svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
  svg.classList.add('round');
  // 3D look: the ring runs in a groove (a dark channel with a light lower edge), the fill glows, the middle is a slightly domed disc.
  // Colours are theme tokens only; --ring-edge (the light lower edge) is set per theme in dashboard.css.
  svg.innerHTML = `
    <defs>
      <radialGradient id="${id}f" cx=".5" cy=".3" r=".8"><stop offset="0" stop-color="color-mix(in srgb,var(--gm-surface),var(--gm-text) 6%)"/><stop offset="1" stop-color="var(--gm-sunken)"/></radialGradient>
      <filter id="${id}g" filterUnits="userSpaceOnUse" x="0" y="0" width="${w}" height="${h}"><feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    </defs>
    <circle cx="${cx}" cy="${cy}" r="46" fill="url(#${id}f)"/>
    <path d="${arc}" fill="none" stroke="var(--ring-edge)" stroke-width="13" stroke-linecap="round" transform="translate(0 1.2)"/>
    <path d="${arc}" fill="none" stroke="color-mix(in srgb,var(--gm-sunken),black 35%)" stroke-width="12" stroke-linecap="round"/>
    <path d="${arc}" fill="none" stroke="var(--gm-sunken)" stroke-width="9" stroke-linecap="round" transform="translate(0 1.2)" opacity=".9"/>
    <path class="g-arc2" d="${arc}" pathLength="100" fill="none" stroke="${opts.color}" stroke-width="8" stroke-linecap="round" stroke-dasharray="0 100" opacity=".4" visibility="hidden"/>
    <g class="g-fills" visibility="hidden">
      <path class="g-arc" d="${arc}" pathLength="100" fill="none" stroke="${opts.color}" stroke-width="8" stroke-linecap="round" stroke-dasharray="0 100" filter="url(#${id}g)" opacity=".9"/>
      ${mercury(opts.color)}
    </g>
    <g stroke="var(--gm-line-strong)">${ticks}</g>
    <line class="g-target" stroke="var(--gm-text)" stroke-width="3" stroke-linecap="round" visibility="hidden"/>
    <text x="${cx}" y="${cy + 6}" text-anchor="middle" class="gauge-reading"><tspan class="gauge-value">–</tspan></text>
    <text x="${cx}" y="${cy + 24}" text-anchor="middle" class="gauge-unit">${esc(opts.unit.trim())}</text>
    <text x="${cx}" y="${h - 4}" text-anchor="middle" class="gauge-target"></text>`;
  svg._gauge = {
    ring: opts, unit: opts.unit, max: opts.max, compact: false, face: RING,
    fill: svg.querySelector('.g-arc'), fills: svg.querySelector('.g-fills'), layers: [...svg.querySelectorAll('.g-lay')], fill2: svg.querySelector('.g-arc2'), target: svg.querySelector('.g-target'),
    valueText: svg.querySelector('.gauge-value'), targetText: svg.querySelector('.gauge-target'),
    shown: null, frame: 0,
  };
}

function buildGaugeFace(svg, opts, compact) {
  const { unit, color } = opts;
  const face = faceFor(compact);
  const { w, h, valueY, trackY, trackH, tickY } = face;
  const { xOf, ticks: marks } = gaugeScale(opts);
  let ticks = '', labels = '';
  for (const m of compact ? [] : marks) {
    ticks += `<line x1="${m.x.toFixed(2)}" y1="${tickY}" x2="${m.x.toFixed(2)}" y2="${tickY + (m.major ? 8 : 4)}" stroke-width="${m.major ? 1.5 : 1}"/>`;
    if (m.label != null) labels += `<text x="${m.x.toFixed(1)}" y="${tickY + 22}" text-anchor="${m.anchor}" class="gauge-tick-label${m.optional ? ' optional' : ''}">${m.label}</text>`;
  }
  svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
  svg.innerHTML = `
    <text x="${w}" y="14" text-anchor="end" class="gauge-target">No target</text>
    <text x="0" y="${valueY}" class="gauge-reading"><tspan class="gauge-value">–</tspan><tspan class="gauge-unit" dx="8">${esc(unit.trim())}</tspan></text>
    <rect x="0" y="${trackY}" width="${w}" height="${trackH}" rx="${trackH / 2}" fill="var(--gm-sunken)"/>
    <rect class="g-arc" x="0" y="${trackY}" height="${trackH}" rx="${trackH / 2}" fill="${color}" visibility="hidden"/>
    <g stroke="var(--gm-line-strong)">${ticks}</g>${labels}
    <line class="g-target" y1="${trackY - 7}" y2="${trackY + trackH + 7}" stroke="var(--gm-text)" stroke-width="2.5" stroke-linecap="round" visibility="hidden"/>`;
  svg._gauge = {
    xOf, unit, max: opts.max, compact, face,
    fill: svg.querySelector('.g-arc'), target: svg.querySelector('.g-target'),
    valueText: svg.querySelector('.gauge-value'), targetText: svg.querySelector('.gauge-target'),
    shown: null, frame: 0,
  };
}

function drawGaugeValue(g, v) {
  if (g.ring) {
    const pct = Math.max(0.3, ringFrac(g.ring, v) * 100);  // a dot at the start while empty
    g.fill.setAttribute('stroke-dasharray', `${pct.toFixed(2)} 100`);
    for (const l of g.layers) {
      const inset = Number(l.dataset.inset), len = pct - 2 * inset;
      l.setAttribute('visibility', len > 0.4 ? 'visible' : 'hidden');
      l.setAttribute('stroke-dasharray', `${Math.max(0.01, len).toFixed(2)} 100`);
    }
    return;
  }
  // a reading at the bottom of the scale is still a dot at the start
  g.fill.setAttribute('width', Math.max(g.face.trackH, g.xOf(v)).toFixed(2));
}

// Temperature scale: up to 105 °C for coffee; up to 160 °C in Steam mode, and while the boiler is still above 105 °C
// (or aiming there) after steaming.
const TEMP_SCALE = { max: 105, major: 15, minor: 5 };
const STEAM_SCALE = { min: 0, max: 160, major: 20, minor: 5 };
export function tempScale(s) {
  const hot = Number(s?.m) === 2 || Number(s?.ct) > TEMP_SCALE.max || Number(s?.tt) > TEMP_SCALE.max;
  return hot ? STEAM_SCALE : { min: 0, ...TEMP_SCALE };
}

export function renderGauge(svg, opts) {
  const compact = isCompact();
  const round = !!opts.round;
  const rebuild = !svg._gauge || svg._gauge.max !== opts.max || (!round && svg._gauge.compact !== compact);  // a new scale or screen: a new face
  if (svg._gauge && rebuild) cancelAnimationFrame(svg._gauge.frame);
  if (rebuild) round ? buildRingFace(svg, opts) : buildGaugeFace(svg, opts, compact);
  const g = svg._gauge;
  const value = Number(opts.value), target = Number(opts.target);
  const hasValue = opts.value != null && Number.isFinite(value);
  const hasTarget = opts.target != null && Number.isFinite(target);

  // `inner` (round face): the part of the reading drawn in full colour, the rest of it lighter (water: the cup's weight, then what the puck holds)
  const inner = Number(opts.inner), hasInner = opts.inner != null && Number.isFinite(inner);
  const drawn = hasInner ? inner : value;
  g.valueText.textContent = hasValue ? value.toFixed(opts.digits ?? 1) : '–';
  if (g.ring) {
    g.ring.min = opts.min; g.ring.target = opts.target;  // the face is kept while the scale's max stays; its min and the target follow
    g.targetText.textContent = hasTarget && target > opts.min ? `Target ${target.toFixed(1)}${g.unit}` : '';
    const frac = ringTargetFrac(opts);
    if (frac != null) {
      const [ax, ay] = ringPoint(frac, RING.r - 9), [bx, by] = ringPoint(frac, RING.r + 9);
      for (const [k, v] of [['x1', ax], ['y1', ay], ['x2', bx], ['y2', by]]) g.target.setAttribute(k, /** @type {any} */ (v).toFixed(2));
    }
    g.target.setAttribute('visibility', frac != null ? 'visible' : 'hidden');
    g.fill2.setAttribute('stroke-dasharray', `${hasInner && hasValue ? Math.max(0.3, ringFrac(g.ring, value) * 100).toFixed(2) : 0} 100`);
    g.fill2.setAttribute('visibility', hasInner && hasValue ? 'visible' : 'hidden');
  } else {
    g.targetText.textContent = hasTarget ? `Target ${target.toFixed(1)}${g.unit}` : 'No target';
    const markX = targetMarkX(g, opts);
    if (markX != null) { g.target.setAttribute('x1', markX.toFixed(2)); g.target.setAttribute('x2', markX.toFixed(2)); }
    g.target.setAttribute('visibility', markX != null ? 'visible' : 'hidden');
  }

  cancelAnimationFrame(g.frame);
  if (!hasValue) {
    g.shown = null;
    (g.fills || g.fill).setAttribute('visibility', 'hidden');
    return;
  }
  (g.fills || g.fill).setAttribute('visibility', 'visible');
  const from = g.shown ?? drawn;
  g.shown = drawn;
  if (reduceMotion || from === drawn) { drawGaugeValue(g, drawn); return; }
  const started = performance.now(), duration = 450;
  const step = now => {
    const t = Math.min(1, (now - started) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    drawGaugeValue(g, from + (drawn - from) * eased);
    if (t < 1) g.frame = requestAnimationFrame(step);
  };
  g.frame = requestAnimationFrame(step);
}
