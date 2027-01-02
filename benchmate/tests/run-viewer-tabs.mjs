// The Viewer's tabs (web/viewer/tabs.js) and the PID tab's text (web/viewer/pid.js pidPanelHtml): keys, selection, remembering, escaping.
import assert from 'node:assert/strict';
import { nextTab, createTabs } from '../web/viewer/tabs.js';
import { pidPanelHtml, pidPopHtml } from '../web/viewer/pid.js';

const ids = ['phases', 'diagnosis', 'pid'];
assert.equal(nextTab(ids, 'phases', 'ArrowRight'), 'diagnosis'); assert.equal(nextTab(ids, 'pid', 'ArrowRight'), 'phases', 'wraps');
assert.equal(nextTab(ids, 'phases', 'ArrowLeft'), 'pid', 'wraps back'); assert.equal(nextTab(ids, 'diagnosis', 'ArrowLeft'), 'phases');
assert.equal(nextTab(ids, 'diagnosis', 'Home'), 'phases'); assert.equal(nextTab(ids, 'phases', 'End'), 'pid');
assert.equal(nextTab(ids, 'phases', 'Enter'), 'phases'); assert.equal(nextTab(ids, 'nope', 'ArrowRight'), 'nope'); assert.equal(nextTab([], 'x', 'Home'), 'x');

// a small fake DOM
const store = new Map();
globalThis.localStorage = { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)) };
const makeTab = id => { const a = {}; return { dataset: { tab: id }, setAttribute: (k, v) => { a[k] = v; }, getAttribute: k => a[k], tabIndex: 0, focused: false, focus() { this.focused = true; }, closest() { return this; } }; };
const tabs = ids.map(makeTab), panels = Object.fromEntries(ids.map(i => [i, { hidden: true }]));
const handlers = {};
const list = { querySelectorAll: () => tabs, addEventListener: (ev, fn) => { handlers[ev] = fn; } };
const seen = [];
const t = createTabs({ list, panels, storageKey: 'k', onSelect: id => seen.push(id) });
assert.equal(t.current(), 'phases'); assert.deepEqual(Object.values(panels).map(p => p.hidden), [false, true, true], 'one panel at a time');
assert.deepEqual(tabs.map(x => x.getAttribute('aria-selected')), ['true', 'false', 'false']); assert.deepEqual(tabs.map(x => x.tabIndex), [0, -1, -1], 'roving tabindex');
t.select('diagnosis'); assert.deepEqual(Object.values(panels).map(p => p.hidden), [true, false, true]); assert.equal(store.get('k'), 'diagnosis', 'the choice is remembered');
t.select('nope'); assert.equal(t.current(), 'diagnosis', 'an unknown id is ignored');
let prevented = false;
handlers.keydown({ key: 'ArrowRight', preventDefault: () => { prevented = true; } });
assert.equal(t.current(), 'pid'); assert.ok(prevented && tabs[2].focused, 'the arrow moves and focuses the tab');
prevented = false; handlers.keydown({ key: 'a', preventDefault: () => { prevented = true; } }); assert.ok(!prevented && t.current() === 'pid', 'other keys are left alone');
handlers.click({ target: tabs[0] }); assert.equal(t.current(), 'phases');
// a remembered tab is the first one shown next time
const again = createTabs({ list, panels, storageKey: 'k' }); assert.equal(again.current(), 'phases'.length ? store.get('k') : '');
assert.deepEqual(seen.slice(0, 2), ['phases', 'diagnosis']);

// the PID tab
const full = pidPanelHtml({ values: { kp: 1.234, ki: 0.5, kd: 2, kf: 0 }, seen_since_utc: '2026-10-01T00:00:00Z', heatup: { target_c: 93, start_c: 25, overshoot_c: 1.2, peak_c: 94.2, settle_s: 30, total_s: 120 } });
assert.ok(full.includes('<dt>Kp</dt><dd>1.234</dd>') && full.includes('<dt>Overshoot</dt>') && full.includes('<dt>Heat-up total</dt><dd>120 s</dd>') && !full.includes('Kff'));
assert.ok(pidPanelHtml(null).includes('No PID value was kept for this shot'));
// the firmware of the shot stands under the PID, also when no PID was kept; the controller's only when it is another one
const fw = { display: 'v2', controller: 'v1' };
assert.ok(full.includes('<dt>Firmware</dt><dd>not known</dd>'));
for (const html of [pidPanelHtml({ values: { kp: 1, ki: 1, kd: 1 } }, { firmware: fw }), pidPanelHtml(null, { firmware: fw }), pidPopHtml(null, fw), pidPopHtml({ values: { kp: 1, ki: 1, kd: 1 } }, fw)])
  assert.ok(html.includes('<dt>Firmware</dt><dd>v2</dd>') && html.includes('<dt>Controller firmware</dt><dd>v1</dd>'), html);
assert.ok(!pidPopHtml(null, { display: 'v2', controller: 'v2' }).includes('Controller'));
assert.ok(!pidPopHtml(null, { display: '<b>x', controller: null }).includes('<b>x'), 'text is never HTML');
assert.ok(pidPanelHtml({ values: { kp: 1, ki: 1, kd: 1 } }, { local: true }).includes('read from a file has no PID record'), 'a shot from a file has none');
assert.ok(!pidPanelHtml({ values: { kp: 1, ki: 1, kd: 1 }, assumed: true, seen_since_utc: '<b>' }).includes('<b>'), 'text is never HTML');
console.log('viewer-tabs: ok');
