// @ts-check
// Coffee world map of the Beans page and Shots -> Insights: the origin countries on a world map (world-110m.json:
// Natural Earth 110m via world-atlas, see map-data.LICENSE.txt), a glowing marker per country sized by its
// beans (or shots), your own country in its own colour (Settings -> Your location), a chip per country.
// Scroll or pinch to zoom, drag to pan, double-click to reset. Plain SVG, no library; all bean text is escaped.

import { flagSvg } from './flags.js';
import { esc } from './util.js';

const W = 1000;
const LAT_TOP = 84, LAT_BOTTOM = -58;  // Antarctica and the far north are left out
const K = W / 360;
const H = (LAT_TOP - LAT_BOTTOM) * K;
const SVGNS = 'http://www.w3.org/2000/svg';

// Coffee countries (bean_import.COFFEE_COUNTRIES codes): ISO numeric id on the map, and where the marker
// goes, a growing region rather than the middle of the country (Hawaii for the United States, whose
// mainland is therefore not tinted: NO_TINT).
const COFFEE = {
  BO: ['068', -67.6, -15.8], BR: ['076', -45.5, -20.0], BI: ['108', 29.9, -3.3], CM: ['120', 10.4, 5.5],
  CN: ['156', 100.5, 23.0], CO: ['170', -75.6, 4.8], CR: ['188', -84.0, 9.7], CU: ['192', -76.0, 20.1],
  CD: ['180', 29.0, -1.8], DO: ['214', -70.5, 18.9], EC: ['218', -79.2, -4.0], SV: ['222', -89.4, 13.9],
  ET: ['231', 38.3, 6.4], GT: ['320', -91.5, 15.3], HT: ['332', -72.6, 18.4], HN: ['340', -88.0, 14.6],
  IN: ['356', 75.8, 13.3], ID: ['360', 98.7, 2.9], JM: ['388', -76.6, 18.1], KE: ['404', 37.0, -0.4],
  LA: ['418', 106.3, 15.1], MW: ['454', 34.0, -11.4], MX: ['484', -92.9, 16.0], MM: ['104', 96.4, 21.1],
  NP: ['524', 84.0, 28.2], NI: ['558', -86.0, 13.1], PA: ['591', -82.4, 8.8], PG: ['598', 145.4, -6.1],
  PE: ['604', -78.5, -6.2], PH: ['608', 120.6, 16.4], RW: ['646', 29.6, -2.0], TW: ['158', 120.8, 23.5],
  TZ: ['834', 37.3, -3.3], TH: ['764', 99.8, 19.9], TL: ['626', 125.4, -8.8], UG: ['800', 34.4, 1.2],
  US: ['840', -155.9, 19.5], VE: ['862', -69.6, 9.6], VN: ['704', 108.0, 12.7], YE: ['887', 43.7, 15.3],
  ZM: ['894', 31.2, -10.2], ZW: ['716', 32.6, -20.2],
};

const NO_TINT = new Set(['US']);
export const project = (lon, lat) => [(lon + 180) * K, (LAT_TOP - lat) * K];

let topology = null;
function loadTopology() {
  topology ??= fetch('world-110m.json').then(r => { if (!r.ok) throw new Error(`map data: HTTP ${r.status}`); return r.json(); });
  return topology;
}

// TopoJSON -> one projected point list per arc (quantized, delta-encoded arcs).
export function decodeArcs(topo) {
  const [sx, sy] = topo.transform.scale, [tx, ty] = topo.transform.translate;
  return topo.arcs.map(arc => {
    let x = 0, y = 0;
    return arc.map(([dx, dy]) => { x += dx; y += dy; return project(x * sx + tx, y * sy + ty); });
  });
}

function ringPoints(ring, arcs) {
  const pts = [];
  for (const i of ring) {
    const a = i < 0 ? arcs[~i].slice().reverse() : arcs[i];
    pts.push(...(pts.length ? a.slice(1) : a));
  }
  return pts;
}

// A ring as SVG path data. A ring crossing the antimeridian (Chukotka, Fiji) jumps across the map: it is
// unwrapped into one shape running past the edge and drawn a second time shifted by the map's width, so
// both edges show their part instead of a band across the map.
export function ringPath(pts) {
  const out = [];
  let shift = 0, crossed = 0;
  pts.forEach(([x, y], i) => {
    if (i > 0) {
      const jump = x + shift - out[i - 1][0];
      if (jump > W / 2) { shift -= W; crossed = -1; } else if (jump < -W / 2) { shift += W; crossed = 1; }
    }
    out.push([x + shift, y]);
  });
  const d = list => list.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('') + 'Z';
  if (!crossed) return d(out);
  const off = out.some(([x]) => x > W) ? -W : W;
  return d(out) + d(out.map(([x, y]) => [x + off, y]));
}

function polygons(geom) {
  return geom.type === 'Polygon' ? [geom.arcs] : geom.type === 'MultiPolygon' ? geom.arcs : [];
}

// Settings -> Your location: {country, city, lat, lon}, already checked and resolved by the server (places.json).
export function resolveHome(home) {
  if (!home || !Number.isFinite(+home.lat) || !Number.isFinite(+home.lon)) return null;
  const lat = Math.max(LAT_BOTTOM, Math.min(LAT_TOP, +home.lat));
  return { label: [home.city, home.country].filter(Boolean).join(', '), point: project(+home.lon, lat) };
}

// Beans per origin country: {name, code, id, marker, beans, count, inStock}; blends count in every country.
// `count` sums weight(bean) over the country's beans: 1 each (the Beans page) or the bean's shots (Insights).
/** @param {any} beans @param {any} countries @param {any} inStock @param {any} [weight] */
export function originsOf(beans, countries, inStock, weight = () => 1) {
  const byName = new Map();
  for (const b of beans) {
    for (const o of b.origins || []) {
      const name = String(o.country || '').trim();
      if (!name) continue;
      const key = name.toLowerCase();
      if (!byName.has(key)) {
        const code = countries.find(c => c.name.toLowerCase() === key)?.code;
        const place = code && COFFEE[code];
        byName.set(key, { name, code, id: place?.[0] || null, marker: place ? project(place[1], place[2]) : null, beans: [], count: 0, inStock: 0 });
      }
      const row = byName.get(key);
      if (!row.beans.includes(b)) {
        row.beans.push(b);
        row.count += weight(b);
        if (inStock(b)) row.inStock++;
      }
    }
  }
  return [...byName.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}

function el(name, attrs = {}) {
  const e = document.createElementNS(SVGNS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}

// Even-odd test of a point against a feature's projected rings.
function inRings(rings, [x, y]) {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}

// The map feature of your country: the one your location's point falls in, else the one of that name.
export function homeFeature(features, arcs, home) {
  if (!home) return null;
  const at = resolveHome(home);
  if (at) {
    const hit = features.find(f => inRings(polygons(f).flat().map(ring => ringPoints(ring, arcs)), /** @type {any} */ (at.point)));
    if (hit) return hit;
  }
  const name = String(home.country || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  return name ? features.find(f => String(f.properties?.name || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase() === name) || null : null;
}

/**
 * Draw the map into `host` (the .world-map section's body).
 * opts: beans, countries (META.countries), inStock(bean), home (Settings: {country, city, lat, lon} or null), onPick(countryName);
 * unit 'bean' (default) or 'shot' with weight(bean) = its shots: what the markers, tints and chips count.
 * @param {any} host @param {any} opts
 */
export async function renderWorldMap(host, { beans, countries, inStock, home, onPick, unit = 'bean', weight }) {
  const topo = await loadTopology();
  const arcs = decodeArcs(topo);
  const features = topo.objects.countries.geometries.filter(g => g.id !== '010');  // no Antarctica
  const origins = originsOf(beans, countries, inStock, weight);
  const units = n => `${n} ${unit}${n === 1 ? '' : 's'}`;
  const onMap = origins.filter(o => o.marker);
  const byId = new Map(onMap.filter(o => !NO_TINT.has(o.code)).map(o => [o.id, o]));
  const homeAt = homeFeature(features, arcs, home);
  const homeName = home?.country || homeAt?.properties?.name || '';
  const most = Math.max(1, ...onMap.map(o => o.count));

  host.querySelector('.wm-count').textContent = origins.length
    ? `${origins.length} ${origins.length === 1 ? 'country' : 'countries'} · ${unit === 'bean' ? units(beans.length) : units(beans.reduce((n, b) => n + weight(b), 0))}` : '';
  const stage = host.querySelector('.wm-stage');
  const svg = el('svg', { viewBox: `0 0 ${W} ${H.toFixed(1)}`, role: 'img', 'aria-label': `Coffee world map: ${origins.map(o => `${o.name} ${o.count}`).join(', ') || 'no origins yet'}` });
  svg.classList.add('wm-svg');
  svg.innerHTML = '<defs><filter id="wmGlow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="3.2"/></filter></defs>';
  const land = el('g', { class: 'wm-land' });
  for (const f of features) {
    const d = polygons(f).map(poly => poly.map(ring => ringPath(ringPoints(ring, arcs))).join('')).join('');
    const origin = byId.get(f.id);
    const path = el('path', { d, class: `wm-country${origin ? ' wm-origin' : ''}${f === homeAt ? ' wm-home-country' : ''}` });
    if (f === homeAt) { const title = el('title'); title.textContent = `Your country: ${homeName}`; path.append(title); }
    if (origin) {
      path.style.setProperty('--wm-share', String(0.25 + 0.5 * origin.count / most));
      path.dataset.country = origin.name;
    }
    land.append(path);
  }
  svg.append(land);
  const marks = el('g', { class: 'wm-marks' });
  for (const o of onMap) {
    const [x, y] = o.marker;
    const g = el('g', { class: o.inStock ? 'wm-mark' : 'wm-mark wm-dim', tabindex: '0', role: 'button', 'aria-label': `${o.name}: ${units(o.count)}` });
    g.dataset.country = o.name;
    g.dataset.r = String(3.5 + 2.6 * Math.sqrt(unit === 'bean' ? o.count : o.count * 6 / most));
    g.append(el('circle', { cx: x, cy: y, class: 'wm-halo', filter: 'url(#wmGlow)' }), el('circle', { cx: x, cy: y, class: 'wm-dot' }));
    marks.append(g);
  }
  svg.append(marks);
  stage.replaceChildren(svg);

  // chips: every origin, also the ones the map cannot place (a name typed by hand)
  host.querySelector('.wm-chips').innerHTML = origins.map(o =>
    `<button type="button" class="wm-chip${o.inStock ? '' : ' wm-dim'}" data-country="${esc(o.name)}" title="${o.marker ? '' : 'Not on the map'}">${esc(o.name)} <b>${o.count}</b></button>`).join('');
  const hint = host.querySelector('.wm-hint');
  hint.innerHTML = !origins.length ? (unit === 'bean' ? 'Add an origin country to a bean and it shows up here.'
    : 'No shot here has a coffee from the library with an origin country.')
    : homeAt ? `<i class="wm-home-swatch"></i>${esc(homeName)}, your country`
        : `Set <a href="#" data-loc>your location</a> in Settings to mark your country`;
  hint.querySelector('[data-loc]')?.addEventListener('click', e => { e.preventDefault(); window.gmOpenSettings?.('location'); });

  wireInteraction(host, svg, origins, onPick, unit);
}

function wireInteraction(host, svg, origins, onPick, unit = 'bean') {
  const tip = host.querySelector('.wm-tip');
  const stage = host.querySelector('.wm-stage');
  const find = name => origins.find(o => o.name === name);
  let vb = { x: 0, y: 0, w: W, h: H };
  const apply = () => {
    svg.setAttribute('viewBox', `${vb.x.toFixed(2)} ${vb.y.toFixed(2)} ${vb.w.toFixed(2)} ${vb.h.toFixed(2)}`);
    const s = Math.pow(vb.w / W, 0.75);  // markers shrink more slowly than the map grows
    svg.querySelectorAll('[data-r]').forEach(g => {
      const r = +g.dataset.r * s;
      g.querySelector('.wm-dot').setAttribute('r', r.toFixed(2));
      g.querySelector('.wm-halo')?.setAttribute('r', (r * 1.9).toFixed(2));
    });
  };
  const clamp = () => {
    vb.w = Math.min(W, Math.max(W / 14, vb.w));
    vb.h = vb.w * H / W;
    vb.x = Math.min(W - vb.w, Math.max(0, vb.x));
    vb.y = Math.min(H - vb.h, Math.max(0, vb.y));
  };
  const toMap = (cx, cy) => {
    const r = svg.getBoundingClientRect();
    return [vb.x + (cx - r.left) / r.width * vb.w, vb.y + (cy - r.top) / r.height * vb.h];
  };
  const zoomAt = (cx, cy, factor) => {
    const [mx, my] = toMap(cx, cy);
    const w = vb.w / factor;
    vb = { x: mx - (mx - vb.x) * w / vb.w, y: my - (my - vb.y) * w / vb.w, w, h: w * H / W };
    clamp(); apply();
  };
  apply();
  svg.addEventListener('wheel', e => { e.preventDefault(); zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0015)); }, { passive: false });
  const reset = () => { vb = { x: 0, y: 0, w: W, h: H }; apply(); };
  svg.addEventListener('dblclick', reset);

  // Mouse: drag to pan. Touch, like a web map: one finger always scrolls the page (the map never takes it),
  // two fingers zoom and move the map. A press without movement is a click / tap.
  // Two-finger touches are kept from the page here (Safari may not apply touch-action on the SVG).
  const twoFingers = e => { if (e.touches.length > 1) e.preventDefault(); };
  stage.addEventListener('touchstart', twoFingers, { passive: false });
  stage.addEventListener('touchmove', twoFingers, { passive: false });
  const pointers = new Map();
  let moved = false, pinch = null, lastTap = null;
  const mid = () => { const [a, b] = [...pointers.values()]; return { d: Math.hypot(a[0] - b[0], a[1] - b[1]), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 }; };
  svg.addEventListener('pointerdown', e => {
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    moved = false;
    if (pointers.size === 2) pinch = mid();
  });
  svg.addEventListener('pointermove', e => {
    const last = pointers.get(e.pointerId);
    if (!last) return showTip(e);
    if (pointers.size === 2 && pinch) {
      pointers.set(e.pointerId, [e.clientX, e.clientY]);
      const m = mid();
      if (m.d > 0 && pinch.d > 0) zoomAt(m.x, m.y, m.d / pinch.d);
      const r = svg.getBoundingClientRect();  // the two fingers' midpoint moves the map
      vb.x -= (m.x - pinch.x) / r.width * vb.w;
      vb.y -= (m.y - pinch.y) / r.height * vb.h;
      clamp(); apply();
      pinch = m; moved = true; tip.hidden = true;
      return;
    }
    const dx = e.clientX - last[0], dy = e.clientY - last[1];
    if (!moved && Math.hypot(dx, dy) < 4) return;
    if (e.pointerType === 'touch') { moved = true; tip.hidden = true; return; }  // one finger: the page scrolls
    if (!moved) svg.setPointerCapture(e.pointerId);
    moved = true;
    const r = svg.getBoundingClientRect();
    vb.x -= dx / r.width * vb.w;
    vb.y -= dy / r.height * vb.h;
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    clamp(); apply();
    tip.hidden = true;
  });
  const up = e => {
    const wasDrag = moved;
    pointers.delete(e.pointerId);
    if (pointers.size < 2) pinch = null;
    if (e.type === 'pointerup' && !wasDrag) {
      // a double tap resets the zoom (touch screens may send no dblclick)
      const tap = { t: e.timeStamp, x: e.clientX, y: e.clientY };
      const double = e.pointerType === 'touch' && lastTap && tap.t - lastTap.t < 350 && Math.hypot(tap.x - lastTap.x, tap.y - lastTap.y) < 30;
      lastTap = double ? null : tap;
      if (double) { reset(); return; }
      const name = e.target.closest?.('[data-country]')?.dataset.country;
      if (name) onPick?.(name); else showTip(e);
    }
  };
  svg.addEventListener('pointerup', up);
  svg.addEventListener('pointercancel', up);
  svg.addEventListener('pointerleave', e => { if (!pointers.size) tip.hidden = true; up(e); });

  function showTip(e) {
    const name = e.target.closest?.('[data-country]')?.dataset.country;
    const o = name && find(name);
    if (!o) { tip.hidden = true; return; }
    const names = o.beans.slice(0, 6).map(b => `<li>${esc(b.name || 'Unnamed')}${b.roaster ? ` <span>· ${esc(b.roaster)}</span>` : ''}</li>`).join('');
    const head = unit === 'bean' ? `${o.beans.length} ${o.beans.length === 1 ? 'bean' : 'beans'}, ${o.inStock} in stock`
      : `${o.count} ${o.count === 1 ? 'shot' : 'shots'}`;
    tip.innerHTML = `<b>${flagSvg(o.code)}${esc(o.name)}</b> · ${head}<ul>${names}</ul>${o.beans.length > 6 ? `<span>and ${o.beans.length - 6} more</span>` : ''}`;
    tip.hidden = false;
    const r = stage.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    tip.style.left = `${Math.min(x + 14, r.width - tip.offsetWidth - 8)}px`;
    tip.style.top = `${y + 14 + tip.offsetHeight > r.height ? y - tip.offsetHeight - 10 : y + 14}px`;
  }
  // keyboard: a focused marker picks with Enter
  svg.querySelectorAll('.wm-mark').forEach(g => g.addEventListener('keydown', e => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick?.(g.dataset.country); }
  }));
  host.querySelectorAll('.wm-chip').forEach(b => b.addEventListener('click', () => onPick?.(b.dataset.country)));
}
