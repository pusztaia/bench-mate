// @ts-check
// Live readouts: the ring and the bar of the Dashboard's machine panel, and the backflush run's (Diagnose), drawn like an instrument: the reading as a big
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

// The ring and the bar of the Dashboard's machine panel (dashboard.css): plain elements, the numbers are page text beside the drawing, so they keep their size on every screen.
// The ring is a 270° arc open at the bottom (pathLength 100: the fill is only a dash length), the target a mark across it.
const RING = { c: 60, r: 52, a0: 135, sweep: 270 };
const ringFrac = (o, v) => Math.max(0, Math.min(1, (v - o.min) / (o.max - o.min)));
// The target's mark on the ring: none at the bottom of the scale, like targetMarkX
export function ringTargetFrac(o) {
  const t = Number(o.target);
  return o.target == null || !Number.isFinite(t) || !(t > o.min) ? null : ringFrac(o, t);
}
const given = v => v != null && Number.isFinite(Number(v));
/** host: an element with .ring (the drawing), .gauge-value (the number) and optionally .gauge-target. */
export function renderRing(host, { value, target, min, max, unit, color }) {
  const ring = host.querySelector('.ring');
  if (!ring.firstChild) {
    const at = a => [RING.c + RING.r * Math.cos(a * Math.PI / 180), RING.c + RING.r * Math.sin(a * Math.PI / 180)].map(n => n.toFixed(2)).join(' ');
    const d = `M${at(RING.a0)}A${RING.r} ${RING.r} 0 1 1 ${at(RING.a0 + RING.sweep)}`;
    ring.innerHTML = `<svg viewBox="0 0 120 120" aria-hidden="true"><path class="r-bg" d="${d}"/><path class="r-fg" d="${d}" pathLength="100" stroke="${color}" stroke-dasharray="0 200"/><path class="r-target" d="M${RING.c + RING.r - 7} ${RING.c}h14" visibility="hidden"/></svg>`;
  }
  const scale = { min, max, target }, frac = ringTargetFrac(scale), fill = ring.querySelector('.r-fg'), mark = ring.querySelector('.r-target');
  fill.setAttribute('stroke-dasharray', given(value) ? `${Math.max(0.1, ringFrac(scale, Number(value)) * 100).toFixed(1)} 200` : '0 200');
  fill.setAttribute('visibility', given(value) ? 'visible' : 'hidden');
  mark.setAttribute('visibility', frac != null ? 'visible' : 'hidden');
  if (frac != null) mark.setAttribute('transform', `rotate(${(RING.a0 + RING.sweep * frac).toFixed(1)} ${RING.c} ${RING.c})`);
  host.querySelector('.gauge-value').textContent = given(value) ? Number(value).toFixed(1) : '–';
  const text = host.querySelector('.gauge-target');
  if (text) text.textContent = frac != null ? `Target ${Number(target).toFixed(1)} ${unit}` : '';
}
/** host: a .meter with .gauge-value and .meter-bar. `inner`: the part of the reading in full colour, the rest lighter (water: the cup's weight, then what the puck holds). */
export function renderBar(host, { value, inner = undefined, max, digits = 1 }) {
  const pct = v => `${(ringFrac({ min: 0, max }, Number(v)) * 100).toFixed(1)}%`;
  host.classList.toggle('blank', !given(value));
  host.querySelector('.gauge-value').textContent = given(value) ? Number(value).toFixed(digits) : '–';
  const bar = host.querySelector('.meter-bar');
  bar.style.setProperty('--v', given(value) ? pct(given(inner) ? inner : value) : '0%');
  bar.style.setProperty('--all', given(value) ? pct(value) : '0%');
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
  const rebuild = !svg._gauge || svg._gauge.max !== opts.max || svg._gauge.compact !== compact;  // a new scale or screen: a new face
  if (svg._gauge && rebuild) cancelAnimationFrame(svg._gauge.frame);
  if (rebuild) buildGaugeFace(svg, opts, compact);
  const g = svg._gauge;
  const value = Number(opts.value), target = Number(opts.target);
  const hasValue = opts.value != null && Number.isFinite(value);
  const hasTarget = opts.target != null && Number.isFinite(target);

  g.valueText.textContent = hasValue ? value.toFixed(opts.digits ?? 1) : '–';
  g.targetText.textContent = hasTarget ? `Target ${target.toFixed(1)}${g.unit}` : 'No target';
  const markX = targetMarkX(g, opts);
  if (markX != null) { g.target.setAttribute('x1', markX.toFixed(2)); g.target.setAttribute('x2', markX.toFixed(2)); }
  g.target.setAttribute('visibility', markX != null ? 'visible' : 'hidden');

  cancelAnimationFrame(g.frame);
  if (!hasValue) {
    g.shown = null;
    g.fill.setAttribute('visibility', 'hidden');
    return;
  }
  g.fill.setAttribute('visibility', 'visible');
  const from = g.shown ?? value;
  g.shown = value;
  if (reduceMotion || from === value) { drawGaugeValue(g, value); return; }
  const started = performance.now(), duration = 450;
  const step = now => {
    const t = Math.min(1, (now - started) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    drawGaugeValue(g, from + (value - from) * eased);
    if (t < 1) g.frame = requestAnimationFrame(step);
  };
  g.frame = requestAnimationFrame(step);
}
