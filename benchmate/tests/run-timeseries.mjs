// The chart kit's lane chart (web/charts/timeseries.js): the pure helpers and the whole chart against a small fake page (no browser):
// what it draws equals what dash-lanes.js draws for the same points, a header button hides a curve and the choice is kept, a pointer puts a crosshair through every lane and the numbers of that moment in the headers,
// a pointer leaving takes it away, too few points say so instead of drawing, and a window that moved on drops a stale crosshair.
import assert from 'node:assert/strict';
import { createTimeSeries, timeAt, readHidden, keepHidden } from '../web/charts/timeseries.js';
import { LANES, laneSvg, headHtml, timeAxisSvg, laneScale, valuesAt } from '../web/dash-lanes.js';

// ---- the pure helpers
const geom = { t0: 1000, t1: 11000, W: 500, L: 50, R: 10 };
assert.equal(timeAt(50, geom), 1000, 'the left edge of the plot is the start');
assert.equal(timeAt(490, geom), 11000, 'the right edge is the end');
assert.equal(timeAt(270, geom), 6000, 'the middle is the middle');
assert.equal(timeAt(-20, geom), 1000, 'left of the plot is clamped'); assert.equal(timeAt(900, geom), 11000, 'right of it too');
const store = new Map(); const storage = { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)) };
assert.deepEqual([...readHidden(storage, 'k')], [], 'nothing kept: nothing hidden');
keepHidden(storage, 'k', new Set(['pr', 'cw'])); assert.deepEqual([...readHidden(storage, 'k')].sort(), ['cw', 'pr']);
store.set('k2', '{not json'); assert.deepEqual([...readHidden(storage, 'k2')], [], 'a broken value is nothing hidden');
store.set('k3', '[1,"a",null]'); assert.deepEqual([...readHidden(storage, 'k3')], ['a'], 'only strings count');
assert.deepEqual([...readHidden(null, 'k')], [], 'no storage at all');

// ---- a small fake page
const listeners = {};
const mk = (w, h, left = 0) => { const el = { innerHTML: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, getBoundingClientRect: () => ({ width: w, height: h, left }), closest(sel) { return sel === '.lane-plot' && this.isPlot ? this : null; } }; return el; };
const parts = Object.fromEntries(LANES.map(l => [l.id, { head: mk(0, 0), plot: Object.assign(mk(800, l.id === 'pf' ? 160 : 90, 100), { isPlot: true }) }]));
const host = {
  querySelector(sel) { const m = /^\.lane-(\w+) \.lane-(head|plot)$/.exec(sel); return m ? parts[m[1]][m[2]] : null; },
  addEventListener(type, fn) { listeners[type] = fn; }, removeEventListener(type) { delete listeners[type]; }, ownerDocument: { activeElement: null },
};
const points = Array.from({ length: 40 }, (_, i) => ({ t: 100000 + i * 500, pr: i % 9, tf: 6, fl: 1 + i / 20, tt: 93, ct: 90 + i / 10, cw: i * 0.6, wt: 36 }));
let range = '';
const chart = createTimeSeries({ host, lanes: LANES, getPoints: () => points, onRange: t => { range = t; }, storage, storageKey: 'hid' });
chart.render();

// what it draws is what dash-lanes draws
const shown = new Set(['pr', 'fl', 'ct', 'cw']), t0 = points[0].t, t1 = points.at(-1).t, W = 800, L = 46, R = 14, T = 8;
const x = t => L + (W - L - R) * (t - t0) / (t1 - t0);
LANES.forEach((lane, i) => {
  const H = parts[lane.id].plot.getBoundingClientRect().height, last = i === LANES.length - 1, B = last ? 22 : 4;
  const want = laneSvg({ lane, points, shown, scale: laneScale(lane, points, shown, H - T - B), x, W, H, L, R, T, B, cursor: null, lw: H < 80 ? 2.6 : 3 }) + (last ? timeAxisSvg({ t0, t1, x, H, focus: false }) : '');
  assert.equal(parts[lane.id].plot.innerHTML, want, `the ${lane.id} lane is drawn as dash-lanes draws it`);
  assert.equal(parts[lane.id].plot.attrs.viewBox, `0 0 ${W} ${H}`, `the ${lane.id} lane's view box is its size`);
  assert.equal(parts[lane.id].head.innerHTML, headHtml(lane, points.at(-1), shown), `the ${lane.id} header shows the newest numbers`);
});
assert.match(range, /^last 20 s · 40 samples$/, 'the range line');

// a header button hides a curve; the choice is kept; it comes back
const press = key => listeners.click({ target: { closest: sel => (sel === '[data-series]' ? { dataset: { series: key } } : null) } });
press('pr');
assert.ok(!parts.pf.plot.innerHTML.includes('stroke="var(--gm-pressure)" stroke-width="3"'), 'the pressure curve is gone');
assert.ok(parts.pf.plot.innerHTML.includes('stroke="var(--gm-flow)" stroke-width="3"'), 'the flow curve stays');
assert.deepEqual([...readHidden(storage, 'hid')], ['pr'], 'the choice is kept');
assert.deepEqual([...chart.hidden()], ['pr']);
press('pr'); assert.deepEqual([...readHidden(storage, 'hid')], [], 'pressed again: back');
assert.ok(parts.pf.plot.innerHTML.includes('stroke="var(--gm-pressure)" stroke-width="3"'));

// a pointer on a lane: a crosshair through every lane, the numbers of that moment
const onPlot = (id, clientX) => ({ target: parts[id].plot, clientX });
listeners.pointermove(onPlot('pf', 100 + L + (W - L - R) / 2));   // the middle of the plot
const mid = t0 + (t1 - t0) / 2;
for (const l of LANES) assert.ok(parts[l.id].plot.innerHTML.includes('class="cursor"'), `the crosshair is in the ${l.id} lane`);
assert.equal(chart.cursor(), mid);
const at = valuesAt(points, mid);
assert.ok(parts.pf.head.innerHTML.includes(`<b>${at.pr.toFixed(1)}</b>`), 'the header shows the pressure of that moment');
listeners.pointermove({ target: { closest: () => null }, clientX: 5 });   // a pointer outside every plot changes nothing
assert.equal(chart.cursor(), mid);
listeners.pointerleave(); assert.equal(chart.cursor(), null, 'the pointer leaving takes the crosshair away');
assert.ok(!parts.pf.plot.innerHTML.includes('class="cursor"'));
listeners.pointerdown(onPlot('temp', 100 + L)); assert.equal(chart.cursor(), t0, 'a finger down at the left edge: the start');
listeners.pointerup(); assert.equal(chart.cursor(), null);

// a crosshair whose time has left the window is dropped
chart.cursor(t0 - 5000); assert.equal(chart.cursor(), null, 'a time outside the window is dropped at the next drawing');

// too few points: nothing drawn, the range line says so
const few = [points[0]];
const small = createTimeSeries({ host, lanes: LANES, getPoints: () => few, onRange: t => { range = t; }, storage, storageKey: 'hid2' });
small.render();
assert.equal(range, 'Waiting for data…'); assert.equal(parts.pf.plot.innerHTML, ''); assert.ok(parts.pf.head.innerHTML.includes('lane-chip'), 'the headers stay (their buttons still work)');
small.destroy();

// a window (a running process: only that run) is used as given
const win = createTimeSeries({ host, lanes: LANES, getPoints: () => points, getWindow: p => ({ points: p.slice(20), focus: true }), onRange: t => { range = t; }, storage, storageKey: 'hid3' });
win.render();
assert.match(range, /^this run · 10 s$/, 'a focused window says it is this run');
assert.ok(parts.w.plot.innerHTML.includes('>start<') || parts.w.plot.innerHTML.includes('>0 s<'), 'the time axis counts from the start of the run');

chart.destroy(); win.destroy();
assert.deepEqual(Object.keys(listeners), [], 'destroy removes every listener');
console.log('timeseries: ok');

// ---- the wheel zooms the time axis around the pointer (1.6.5)
import { zoomRange, panRange } from '../web/charts/timeseries.js';
const full = { a: 0, b: 300000 };
assert.deepEqual(zoomRange(full, full, 0.5, 150000), { a: 75000, b: 225000 }, 'zoom in keeps the moment under the pointer in the middle');
assert.deepEqual(zoomRange(full, full, 0.5, 0), { a: 0, b: 150000 }, 'at the left edge it stays at the left edge');
assert.equal(zoomRange({ a: 75000, b: 225000 }, full, 2, 150000), null, 'zoomed out to the whole: not zoomed');
assert.equal(zoomRange(full, full, 1.25, 1000), null, 'cannot zoom out past the whole');
const tiny = zoomRange({ a: 0, b: 6000 }, full, 0.1, 0); assert.equal(tiny.b - tiny.a, 5000, 'not narrower than 5 s');
assert.deepEqual(panRange({ a: 100000, b: 160000 }, full, 500000), { a: 240000, b: 300000 }, 'a pan stops at the end of the data');
assert.deepEqual(panRange({ a: 100000, b: 160000 }, full, -500000), { a: 0, b: 60000 }, 'and at the start');
// in the fake page: a wheel step in, the range line says so, the crosshair stays right; a double click shows it all
const zc = createTimeSeries({ host, lanes: LANES, getPoints: () => points, onRange: t => { range = t; }, storage, storageKey: 'hid3' });
zc.render();
let prevented = 0;
const wheel = (dy, clientX) => listeners.wheel({ ...onPlot('pf', clientX), deltaY: dy, deltaMode: 0, preventDefault() { prevented++; } });
wheel(-300, 100 + L + (W - L - R) / 2);
assert.equal(prevented, 1, 'the page does not scroll under the wheel');
assert.match(range, /^zoomed · \d+ s$/, 'the range line says zoomed');
listeners.dblclick(onPlot('pf', 300)); assert.match(range, /^last 20 s/, 'a double click shows the whole window again');
listeners.wheel({ target: { closest: () => null }, clientX: 5, deltaY: -100, preventDefault() { prevented++; } }); assert.equal(prevented, 1, 'a wheel outside the lanes is left to the page');

// ---- a zoomed chart goes on following the newest sample; dragged back in time it stays where it was put
const live = points.slice(), newest = () => live.at(-1).t, more = () => { for (let i = 0; i < 40; i++) live.push({ ...live.at(-1), t: newest() + 500 }); };
const lc = createTimeSeries({ host, lanes: LANES, getPoints: () => live, onRange: t => { range = t; }, storage, storageKey: 'hid4' });
lc.render();
wheel(-300, 100 + L + (W - L - R) / 2);   // in the middle of the plot
more(); lc.render();
assert.equal(lc.cursor(newest()), newest(), 'zoomed: the new samples are in the window');
assert.match(range, /^zoomed/);
lc.cursor(null);
listeners.pointerdown({ ...onPlot('pf', 300), pointerType: 'mouse', button: 0 }); listeners.pointermove(onPlot('pf', 500)); listeners.pointerup();   // dragged back in time
more(); lc.render();
assert.equal(lc.cursor(newest()), null, 'dragged back: the window stays where it was put');
listeners.pointerdown({ ...onPlot('pf', 500), pointerType: 'mouse', button: 0 }); listeners.pointermove(onPlot('pf', -5000)); listeners.pointerup();   // dragged to the end again
more(); lc.render();
assert.equal(lc.cursor(newest()), newest(), 'back at the end: it follows again');
lc.destroy();
console.log('timeseries follow: ok');
