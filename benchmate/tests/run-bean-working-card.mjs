// The "What works" card's markup (web/bean-working-card.js): the states in words, the figures, the age bars, escaping.
import assert from 'node:assert/strict';
import { cardHtml, scoreInTurn } from '../web/bean-working-card.js';
import { analyse } from '../web/bean-working.js';

const file = i => `shot-${String(i).padStart(6, '0')}.json`;
const row = (i, o = {}) => ({ file: file(i), timestamp_iso_utc: new Date(Date.UTC(2026, 9, 1 + i, 8)).toISOString(), duration_s: 28, final_weight_g: 36,
  notes: { doseIn: '18', doseOut: '36', grindSetting: '12' }, tech_score: 90, ...o });

// nothing yet: both parts say what to do
{
  const html = cardHtml(analyse([], [], []));
  assert.match(html, /0 shots/); assert.match(html, /mark at least 3 shots as favourites in the Viewer/); assert.match(html, /Add a roast date/);
  assert.match(html, /not how it tasted/, 'what the score measures');
}
// two favourites: how many there are so far
assert.match(cardHtml(analyse([row(0), row(1)], [file(0), file(1)], [])), /2 of 3 so far/);
// the recipe table: the good range, all shots, the last shot with a word, not only a mark
{
  const rows = [17.5, 18, 18.5].map((d, i) => row(i, { notes: { doseIn: String(d), doseOut: String(d * 2), grindSetting: '12' } }));
  const html = cardHtml(analyse([...rows, row(5, { notes: { doseIn: '19.5', doseOut: '39', grindSetting: '12' } })], rows.map(r => r.file), []));
  assert.match(html, /<table class="wk-table"/); assert.match(html, /Dose in/); assert.match(html, /17\.5–18\.5 g/); assert.match(html, /19\.5 g/); assert.match(html, /outside/);
  assert.match(html, /3 favourites/);
}
// the age bars with the peak marked and the score as text too
{
  const rows = Array.from({ length: 28 }, (_, i) => row(i, { tech_score: [80, 95, 85, 70][Math.floor(i / 7)] }));
  const html = cardHtml(analyse(rows, [file(0)], ['2026-10-01']));
  assert.equal((html.match(/<li class="wk-bucket[" ]/g) || []).length, 4);
  assert.match(html, /wk-bucket peak/); assert.match(html, /Best execution at 7–13 days after roasting/);
  assert.match(html, /aria-label="Execution score 95 of 100"/); assert.match(html, /0–6 d/);
}
// flat and few: in words, no peak
assert.match(cardHtml(analyse(Array.from({ length: 28 }, (_, i) => row(i)), [], ['2026-10-01'])), /No clear change with the age of the beans yet/);
assert.match(cardHtml(analyse(Array.from({ length: 14 }, (_, i) => row(i)), [], ['2026-10-01'])), /at least 3 age windows/);
// scoring progress and an error; the grind words; escaping
assert.match(cardHtml(analyse([], [], []), { scoring: 'Scoring 12 shots…' }), /Scoring 12 shots…/);
assert.match(cardHtml(analyse([], [], []), { error: 'HTTP 500' }), /could not be read: HTTP 500/);
{
  const rows = [0, 1, 2].map(i => row(i, { notes: { doseIn: '18', grindSetting: '<b>fine</b>' } }));
  const html = cardHtml(analyse(rows, rows.map(r => r.file), []));
  assert.ok(!html.includes('<b>fine</b>') && html.includes('&lt;b&gt;fine&lt;/b&gt;'));
}
// two cards scoring at once (scoreShots takes one run at a time and drops a call made during a run): the second waits for the first, and a failure of the first does not stop it
{
  const log = [];
  const slow = name => async () => { log.push(`${name} start`); await new Promise(r => setTimeout(r, 20)); log.push(`${name} end`); };
  await Promise.all([scoreInTurn([], {}, slow('A')), scoreInTurn([], {}, slow('B'))]);
  assert.deepEqual(log, ['A start', 'A end', 'B start', 'B end']);
  const failing = async () => { throw new Error('boom'); };
  await assert.rejects(scoreInTurn([], {}, failing), /boom/);
  let ran = false;
  await scoreInTurn([], {}, async () => { ran = true; });
  assert.ok(ran, 'a failed run does not block the next one');
}
console.log('bean-working card: ok');
