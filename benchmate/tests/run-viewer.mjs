// The Shot Viewer's pure modules (web/viewer/*.js): per-phase figures, replay clock, file reading, chart drawing.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { normalizeShot } from '../web/shot-parser.js';
import { createReplay } from '../web/viewer/replay.js';
import { isShotLog, shotKey, readShotFiles, loadStatus } from '../web/viewer/files.js';
import { drawChart, tempChart, readoutAt, zoomDomain, phaseDomain, fullDomain, SERIES, DEFAULT_HIDDEN } from '../web/viewer/chart.js';
import { filterRows, rowFromShotFile, groupCounts } from '../web/viewer/library.js';
import { neighbour, KEYS, wireShotKeys } from '../web/viewer/shortcuts.js';
import { phaseTable, VIEWS, AGGREGATIONS } from '../web/viewer/phases.js';
import { stopReason, pictogram, SERIES_ICON } from '../web/viewer/icons.js';
import { readoutCardHtml } from '../web/readout-card.js';

const raw = JSON.parse(readFileSync(new URL('./fixtures/shot-000257.json', import.meta.url), 'utf8'));
const oracle = JSON.parse(readFileSync(new URL('./fixtures/viewer-oracle.json', import.meta.url), 'utf8'));
const shot = normalizeShot(raw);

// ---- phases: the tables a person sees (header, then rows as '#', 'Phase' + badge + tag, then one text per cell)
const flat = t => [t.columns.map(c => c.label), ...[...t.rows, ...(t.total ? [t.total] : [])].map(r => [String(r.number ?? ''), r.name + (r.badge ? 'via ' + r.badge : '') + (r.tag ?? ''), ...r.cells.map(c => c.text + (c.note ?? ''))])];
const VIEW_LABEL = { standard: 'Standard', system: 'System Info' };
const AGG_LABEL = { startEnd: 'Start/End', average: 'Avg', minMax: 'Min/Max' };
assert.deepEqual(VIEWS.map(v => v.key), ['standard', 'system']);
assert.deepEqual(AGGREGATIONS.map(a => a.key), ['startEnd', 'average', 'minMax']);
for (const view of Object.keys(VIEW_LABEL)) for (const aggregation of Object.keys(AGG_LABEL)) {
  const want = oracle.tables[`${VIEW_LABEL[view]}|${AGG_LABEL[aggregation]}`];
  const got = flat(phaseTable(shot, { view, aggregation }));
  assert.equal(got.length, want.length, `${view}/${aggregation}: row count`);
  assert.deepEqual(got[0], want[0], `${view}/${aggregation}: header`);
  for (let r = 1; r < want.length; r++) {
    // the old viewer showed 0.0 g in every Weight cell of a phase (not the scale's gain): that cell is the one intended difference
    const cmp = (row) => view === 'standard' && r < want.length - 1 ? row.filter((_, i) => i !== 4) : row;
    assert.deepEqual(cmp(got[r]), cmp(want[r]), `${view}/${aggregation}: row ${r}`);
  }
}
{
  const t = phaseTable(shot, { view: 'standard', aggregation: 'startEnd' });
  assert.equal(t.hint, oracle.hint);
  // Weight is the scale's gain in the phase, the 'Calc' note the machine's estimate
  const weights = t.rows.map(r => Number.parseFloat(r.cells[2].text));
  assert.ok(Math.abs(weights.reduce((a, b) => a + b, 0) - 42.9) < 0.6, JSON.stringify(weights));
  assert.match(t.rows[0].cells[2].note, /^Calc: 7\.6 g$/);
  assert.equal(t.rows[5].tag, 'Brew by Weight');
}
// a shot with fewer than two samples has no phase rows; a NaN reading shows a dash; no transitions: one row
assert.deepEqual(phaseTable(normalizeShot({ ...raw, samples: raw.samples.slice(0, 1) }), { view: 'standard', aggregation: 'average' }).rows, []);
const holey = normalizeShot({ ...raw, samples: raw.samples.map((s, i) => i < 16 ? { ...s, puck_flow_ml_s: 'x' } : s) });
assert.equal(phaseTable(holey, { view: 'standard', aggregation: 'average' }).rows[0].cells[5].text, '–');
const flatShot = phaseTable(normalizeShot({ ...raw, phase_transitions: [] }), { view: 'standard', aggregation: 'average' });
assert.equal(flatShot.rows.length, 1);
// a system flag that changes inside a phase is noted with its sample number
const sys = phaseTable(shot, { view: 'system', aggregation: 'average' });
assert.match(sys.rows[5].cells[2].note, /^Sample 6 \(152\) → false$/);

// ---- replay: a clock the caller drives with timestamps (no timers inside)
{
  const r = createReplay({ duration: 40, speed: 1 });
  assert.equal(r.state.playing, false);
  r.play(1000);
  assert.equal(r.tick(3000), 2);                        // 2 s of wall time = 2 s of shot
  r.setSpeed(2, 3000);
  assert.equal(r.tick(4000), 4);                        // speed change keeps the position, then runs twice as fast
  assert.equal(r.seek(99), 40);                         // clamps to the end
  assert.equal(r.seek(-5), 0);
  r.seek(39);
  r.play(10000);
  assert.equal(r.tick(12000), 40);                      // stops at the end
  assert.equal(r.state.playing, false);
  r.play(20000);                                        // playing again from the end restarts
  assert.equal(r.state.t, 0);
  r.stop();
  assert.equal(r.state.playing, false);
  assert.equal(createReplay({ duration: 0 }).seek(5), 0);   // an empty shot has nothing to play
}

// ---- files: which files are shot logs, and the status line
const asFile = (name, text) => ({ name, text: async () => text });
assert.ok(isShotLog(raw));
assert.ok(!isShotLog({}) && !isShotLog([1, 2]) && !isShotLog(null) && !isShotLog({ label: 'P', phases: [] }) && !isShotLog({ samples: [] }));
{
  const other = JSON.parse(JSON.stringify(raw)); other.shot.id = 900;
  const res = await readShotFiles([asFile('a.json', 'not json {'), asFile('p.json', '{"label":"P","phases":[]}'), asFile('s.json', JSON.stringify(other)), asFile('dup.json', JSON.stringify(other))]);
  assert.equal(res.shots.length, 1);
  assert.equal(res.skipped.length, 3);
  assert.deepEqual(res.skipped.map(s => s.reason), ['unreadable', 'not a shot log', 'duplicate']);
  const again = await readShotFiles([asFile('s.json', JSON.stringify(other))], { known: new Set([shotKey(other)]) });
  assert.equal(again.shots.length, 0);
}
assert.equal(loadStatus({ loaded: 1, skipped: 0, total: 2 }), '1 shot loaded. Total: 2.');
assert.equal(loadStatus({ loaded: 0, skipped: 1, total: 1 }), '0 shots loaded, 1 file skipped (not a shot log). Total: 1.');
assert.equal(loadStatus({ loaded: 3, skipped: 2, total: 5 }), '3 shots loaded, 2 files skipped (not a shot log). Total: 5.');

// ---- charts
{
  const c = drawChart(shot, { width: 900, height: 340 });
  assert.ok(c.svg.startsWith('<svg') && c.bands.length === 6);
  for (const key of ['pressure', 'pressure_target', 'flow', 'flow_target', 'weight']) assert.ok(c.svg.includes(`data-series="${key}"`), key);
  assert.ok(!c.svg.includes('data-series="puck_flow"') && !c.svg.includes('data-series="temperature"'));   // behind 'More', and on the other chart
  assert.ok(drawChart(shot, { hidden: [...DEFAULT_HIDDEN, 'weight'] }).svg.includes('data-series="weight"') === false);
  assert.ok(drawChart(shot, { hidden: [] }).svg.includes('data-series="water"'));
  assert.equal(c.badges.length, 6);
  assert.deepEqual([c.badges[0].text, c.badges[4].text, c.badges[5].text], ['→ Time limit', '→ Weight stop', '→ Weight stop']);
  assert.ok(c.svg.includes('1. Tea Wetting') || c.svg.includes('1. Tea'));
  assert.ok(!/#[0-9a-fA-F]{3,6}/.test(c.svg), 'colours are tokens, not literals');
  assert.ok(tempChart(shot, {}).svg.includes('data-series="temperature"') && tempChart(shot, {}).svg.includes('data-series="temperature_target"'));
  // a window crops the paths, a cursor draws a line, hidden phase names leave no names
  const zoomed = drawChart(shot, { domain: [10, 20] });
  assert.ok(zoomed.svg.length < c.svg.length && zoomed.bands.length < 6);
  assert.ok(drawChart(shot, { cursorT: 12 }).svg.includes('class="cursor"') && !c.svg.includes('class="cursor"'));
  assert.ok(!drawChart(shot, { phaseNames: false }).svg.includes('phase-name'));
  // pointer maths round-trips
  assert.ok(Math.abs(c.scales.tOf(c.scales.x(17.3)) - 17.3) < 1e-9);
  // empty / one-sample shot: a message, no throw
  assert.ok(drawChart(normalizeShot({ ...raw, samples: raw.samples.slice(0, 1) }), {}).svg.includes('No data to draw'));
}
{
  const full = fullDomain(shot);
  assert.deepEqual(phaseDomain(shot, 1), [4, 10]);
  assert.deepEqual(phaseDomain(shot, 5), [36.75, full[1]]);
  const z = zoomDomain(full, full, 2, 20);
  assert.ok(Math.abs((z[1] - z[0]) - (full[1] - full[0]) / 2) < 1e-9 && z[0] >= full[0] && z[1] <= full[1]);
  assert.ok(20 >= z[0] && 20 <= z[1]);
  assert.deepEqual(zoomDomain(z, full, 0.01, 20), full);                          // zooming out far returns the whole shot
  const edge = zoomDomain(full, full, 4, 0);
  assert.ok(Math.abs(edge[0] - full[0]) < 1e-9);                                   // an anchor at the start keeps the start
  const r = readoutAt(shot, 17.3);
  assert.equal(r.phase, 'Gentle Ramp');
  assert.ok(r.rows.find(x => x.key === 'pressure').value > 0 && r.rows.length === SERIES.length);
  assert.equal(readoutAt({ samples: [] }, 1), null);
}

// ---- the library: search, filters, sort (pure)
{
  const rows = [
    { key: 'a', id: 257, profile_name: 'Kirinyaga', coffee: 'Ethiopia Guji', rating: 0, timestamp_iso_utc: '2026-10-08T04:35:58Z', duration_s: 40, tech_score: 80 },
    { key: 'b', id: 258, profile_name: 'Tea Flush', coffee: '', rating: 4, timestamp_iso_utc: '2026-10-09T05:10:00Z', duration_s: 30, tech_score: 95 },
    { key: 'c', id: 259, profile_name: 'Kirinyaga', coffee: 'Kenya AA', rating: 5, timestamp_iso_utc: '2026-10-10T06:20:00Z', duration_s: 35, tech_score: null },
  ];
  assert.deepEqual(filterRows(rows, {}).map(r => r.key), ['c', 'b', 'a']);                                   // newest first by default
  assert.deepEqual(filterRows(rows, { query: '#258' }).map(r => r.key), ['b']);
  assert.deepEqual(filterRows(rows, { query: 'guji' }).map(r => r.key), ['a']);                               // by coffee
  assert.deepEqual(filterRows(rows, { query: 'tea' }).map(r => r.key), ['b']);                                // by profile
  assert.deepEqual(filterRows(rows, { profile: 'Kirinyaga' }).map(r => r.key), ['c', 'a']);
  assert.deepEqual(filterRows(rows, { coffee: '(none)' }).map(r => r.key), ['b']);
  assert.deepEqual(filterRows(rows, { unrated: true }).map(r => r.key), ['a']);
  assert.deepEqual(filterRows(rows, { sort: 'score' }).map(r => r.key), ['b', 'a', 'c']);                     // no score last
  assert.deepEqual(filterRows(rows, { sort: 'duration' }).map(r => r.key), ['a', 'c', 'b']);
  assert.deepEqual(filterRows(rows, { sort: 'rating' }).map(r => r.key), ['c', 'b', 'a']);
  assert.deepEqual(filterRows(rows, { query: 'zzz' }), []);
  const g = groupCounts(rows);
  assert.deepEqual(g.profiles, [['Kirinyaga', 2], ['Tea Flush', 1]]);
  assert.deepEqual(g.coffees, [['Ethiopia Guji', 1], ['Kenya AA', 1], ['(none)', 1]]);
  assert.equal(g.unrated, 1);
  // a test shot (row.test, the owner's mark): never unrated, the Tests filter shows only them
  const withTest = [...rows, { key: 'd', id: 260, profile_name: 'Kirinyaga', coffee: '', rating: 0, test: true, timestamp_iso_utc: '2026-10-11T06:20:00Z', duration_s: 28 }];
  assert.deepEqual(filterRows(withTest, { unrated: true }).map(r => r.key), ['a'], 'a test shot is not unrated');
  assert.deepEqual(filterRows(withTest, { tests: true }).map(r => r.key), ['d']);
  const gt = groupCounts(withTest);
  assert.equal(gt.unrated, 1);
  assert.equal(gt.tests, 1);
  // a shot file from the computer becomes a library row
  const row = rowFromShotFile({ name: 'shot-000257.json', json: raw, key: 'k' });
  assert.deepEqual([row.key, row.id, row.profile_name, row.local, row.final_weight_g], ['local:k', 257, 'Kirinyaga PB B68', true, 42.9]);
}

// ---- shortcuts: the next and previous shot in the list as shown
assert.equal(neighbour(['a', 'b', 'c'], 'b', 1), 'c');
assert.equal(neighbour(['a', 'b', 'c'], 'b', -1), 'a');
assert.equal(neighbour(['a', 'b', 'c'], 'c', 1), null);                      // no wrap-around
assert.equal(neighbour(['a', 'b'], 'zzz', 1), 'a');                            // nothing open: the first
assert.equal(neighbour(['a', 'b'], 'zzz', -1), null);                          // as the bar: ‹ is disabled for a shot the filter hides
assert.equal(neighbour([], 'a', 1), null);
assert.deepEqual(KEYS, [['← →', 'previous / next shot'], ['k j', 'previous / next shot'], ['Esc', 'close a dialog'], ['Esc', 'back to the list'], ['?', 'show or hide this']]);
// the shot view's keys, shared by the Viewer and Analysis: ← / k previous, → / j next, Esc back; ↑ ↓ left to the browser; nothing while typing, in a dialog, full screen or outside the shot view
{
  let handler = null, open = false, active = true, full = null;
  const calls = [];
  const doc = { addEventListener: (t, f) => { assert.equal(t, 'keydown'); handler = f; }, querySelector: q => (q === 'dialog[open]' && open ? {} : null), get fullscreenElement() { return full; } };
  wireShotKeys({ active: () => active, prev: () => (calls.push('prev'), true), next: () => (calls.push('next'), false), back: () => calls.push('back') }, doc);
  const press = (key, o = {}) => { const e = { key, target: o.target ?? { tagName: 'BODY' }, ctrlKey: !!o.ctrl, metaKey: false, altKey: false, defaultPrevented: !!o.used, prevented: false, preventDefault() { this.prevented = true; } }; handler(e); return e; };
  assert.ok(press('ArrowLeft').prevented); assert.ok(press('k').prevented);
  assert.ok(!press('ArrowRight').prevented, 'no next shot: the key is not taken'); press('j');
  press('Escape');
  assert.deepEqual(calls.splice(0), ['prev', 'prev', 'next', 'next', 'back']);
  for (const k of ['ArrowUp', 'ArrowDown', ' ', 'Enter', 'x']) assert.ok(!press(k).prevented, k);
  press('ArrowLeft', { target: { tagName: 'INPUT' } }); press('j', { target: { tagName: 'DIV', isContentEditable: true } }); press('k', { ctrl: true }); press('Escape', { used: true });
  open = true; press('Escape'); open = false;
  full = {}; press('ArrowLeft'); full = null;
  active = false; press('ArrowRight'); press('Escape');
  assert.deepEqual(calls, [], 'typing, a modifier, a used key, a dialog, full screen or the list view: nothing');
}

console.log('Viewer modules test passed.');

// ---- pictograms: why the shot stopped, and one for every chart curve and switch (the words stay in aria-label / title)
assert.match(stopReason('target_volumetric'), /aria-label="Stopped by: weight stop"/);
assert.match(stopReason('duration'), /title="Stopped by: time limit"/);
assert.match(stopReason('something_new'), /Stopped by: something new/);   // an unknown reason still gets a picture and its words
assert.equal(stopReason('none'), '');
assert.equal(stopReason(''), '');
assert.equal(stopReason(undefined), '');
for (const s of SERIES) assert.ok(SERIES_ICON[s.key], `a pictogram for ${s.key}`);
assert.ok(SERIES_ICON['@names'] && SERIES_ICON['@stops']);
assert.ok(!/#[0-9a-f]{3,6}|rgb/i.test(pictogram('scale')), 'pictograms use the text colour only');
assert.match(pictogram('clock'), /ui\.svg#clock/);
assert.match(pictogram('stop'), /ui\.svg#stop-circle/, 'the stopped-by-hand drawing, not the Stop button\'s');
assert.match(pictogram('nothing'), /ui\.svg#stop-circle/);
assert.match(pictogram('scale', 15), /gm-icon-s/); assert.match(pictogram('scale', 24), /gm-icon-l/);
console.log('pictograms ok');

// ---- the card beside the pointer: the phase under it, why that phase ends, the figures grouped with their pictograms
const at = readoutAt(shot, 32, { hidden: [] });
assert.equal(at.phase, 'Black Tea Extraction');
assert.equal(at.phaseNumber, 5);                                          // 1-based, as in the phase table
assert.equal(at.stop.reason, 'weight stop');
assert.equal(at.stop.key, 'target_volumetric');
assert.ok(at.stop.weight_g > 30 && at.stop.weight_g < 45, `the weight at the end of the phase: ${at.stop.weight_g}`);
assert.equal(readoutAt(shot, 2, { hidden: [] }).stop.reason, 'time limit');   // the first phase ends by the next transition's reason
assert.equal(readoutAt(shot, 2, { hidden: [] }).phaseNumber, 1);
assert.ok(SERIES.every(s => ['pressure', 'flow', 'weight', 'water', 'temp'].includes(s.group)), 'every curve belongs to a card group');
const html = readoutCardHtml({ title: '32.60 s', subtitle: 'Phase 5: Black Tea Extraction', notice: { icon: 'scale', label: 'Weight stop', detail: 'at 39.6 g' },
  groups: [[{ icon: 'gauge', color: 'var(--gm-pressure)', label: 'Pressure', value: 2.8, unit: 'bar' }, { icon: 'target', color: 'var(--gm-pressure)', label: 'Target pressure', value: null, unit: 'bar' }], [{ icon: 'faucet', label: 'Pump flow', value: 0, unit: 'ml/s' }], []] });
assert.match(html, /32\.60 s/);
assert.match(html, /Weight stop/);
assert.equal((html.match(/gm-ro-group/g) ?? []).length, 2);                // the empty group is left out
assert.equal((html.match(/gm-ro-row/g) ?? []).length, 2);                  // a row without a value is left out, a 0 is kept
assert.ok(html.includes('<svg') && !/#[0-9a-f]{3,6}/i.test(html));
assert.ok(!readoutCardHtml({ title: '<b>x</b>' }).includes('<b>x</b>'), 'text is escaped');
console.log('readout card ok');
