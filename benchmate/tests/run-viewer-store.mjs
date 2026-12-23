// The Shot Viewer's store (web/viewer/store.js): a shot opens at once from this server's own copy (?fresh=0), and the GaggiMate's current note is asked for
// afterwards; the page redraws only when that note differs. Opening used to wait for the machine (seconds when it is slow or off).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createStore } from '../web/viewer/store.js';

const base = JSON.parse(readFileSync(new URL('./fixtures/shot-000257.json', import.meta.url), 'utf8'));
const withNotes = notes => ({ ...structuredClone(base), notes });
const tick = () => new Promise(r => setTimeout(r, 5));

const calls = [];
let fresh;   // what the full (fresh) request answers: a promise the test settles
globalThis.fetch = async path => {
  calls.push(path);
  const body = path.includes('fresh=0') ? withNotes({ rating: 2 }) : await fresh;
  return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => body };
};

async function setup() {
  const store = createStore();
  store.state.rows = [{ key: 'shot-000257.json', file: 'shot-000257.json' }, { key: 'shot-000258.json', file: 'shot-000258.json' }];
  const seen = [];
  store.subscribe(what => { if (what === 'shot') seen.push(store.state.shot ? store.state.shot.raw.notes.rating : null); });
  return { store, seen };
}
const defer = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; };

// the shot is there before the machine has answered; a different note then replaces it
{
  calls.length = 0; const f = defer(); fresh = f.promise;
  const { store, seen } = await setup();
  await store.select('shot-000257.json');
  assert.deepEqual(seen, [2], 'shown from the local copy while the fresh read is still out');
  assert.match(calls[0], /\/api\/shots\/shot-000257\.json\?fresh=0$/);
  f.resolve(withNotes({ rating: 4 })); await tick();
  assert.deepEqual(seen, [2, 4], 'the machine had a newer note: the page is drawn again');
  assert.equal(store.state.shot.raw.notes.rating, 4);
  assert.equal(calls.length, 2); assert.doesNotMatch(calls[1], /fresh=0/);
}
// the same note: no second redraw
{
  const f = defer(); fresh = f.promise;
  const { store, seen } = await setup();
  await store.select('shot-000257.json');
  f.resolve(withNotes({ rating: 2 })); await tick();
  assert.deepEqual(seen, [2]);
}
// the machine cannot be read: the shot stays, no error shows
{
  const f = defer(); fresh = f.promise;
  const { store, seen } = await setup();
  await store.select('shot-000257.json');
  f.reject(new Error('machine off')); await tick();
  assert.deepEqual(seen, [2]); assert.equal(store.state.error, ''); assert.ok(store.state.shot);
}
// another shot picked meanwhile: the late answer of the first one is ignored
{
  const f = defer(); fresh = f.promise;
  const { store, seen } = await setup();
  await store.select('shot-000257.json');
  const g = defer(); fresh = g.promise;
  await store.select('shot-000258.json');
  f.resolve(withNotes({ rating: 5 })); await tick();
  assert.equal(store.state.selected, 'shot-000258.json'); assert.deepEqual(seen, [2, 2], 'the first shot\'s late note does not replace the second');
  g.resolve(withNotes({ rating: 2 })); await tick();
}
console.log('viewer store: ok');
