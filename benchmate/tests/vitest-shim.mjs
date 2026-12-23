// A stand-in for the part of Vitest that profile-gen/tests/profile-engine.test.js uses (describe, it, expect with
// toBe, toEqual, toMatchObject, toBeCloseTo, toBeGreaterThan(OrEqual), toBeLessThan(OrEqual), toBeTruthy,
// toHaveLength, and .not), so tests/run-profile-engine.mjs runs that suite with Node alone. Matcher semantics follow
// Vitest's: toEqual ignores undefined properties, toBeCloseTo(x, digits = 2) means |a - x| < 10^-digits / 2.
import { isDeepStrictEqual, inspect } from 'node:util';

const tests = [];
const path = [];

export function describe(name, fn) {
  path.push(name);
  try { fn(); } finally { path.pop(); }
}

export function it(name, fn) {
  tests.push({ name: [...path, name].join(' › '), fn });
}
export const test = it;

const strip = v => Array.isArray(v) ? v.map(strip)
  : v && typeof v === 'object' && Object.getPrototypeOf(v) === Object.prototype
    ? Object.fromEntries(Object.entries(v).filter(([, x]) => x !== undefined).map(([k, x]) => [k, strip(x)])) : v;

function matches(actual, expected) {  // toMatchObject: every expected property, recursively
  if (expected && typeof expected === 'object' && !Array.isArray(expected)) {
    return actual != null && typeof actual === 'object' && Object.entries(expected).every(([k, v]) => matches(actual[k], v));
  }
  if (Array.isArray(expected)) {
    return Array.isArray(actual) && actual.length === expected.length && expected.every((v, i) => matches(actual[i], v));
  }
  return Object.is(actual, expected) || isDeepStrictEqual(actual, expected);
}

const MATCHERS = {
  toBe: (a, e) => [Object.is(a, e), `to be ${inspect(e)}`],
  toEqual: (a, e) => [isDeepStrictEqual(strip(a), strip(e)), `to equal ${inspect(e, { depth: 4 })}`],
  toMatchObject: (a, e) => [matches(a, e), `to match ${inspect(e, { depth: 4 })}`],
  toBeCloseTo: (a, e, digits = 2) => [Math.abs(a - e) < 10 ** -digits / 2, `to be close to ${e} (${digits} digits)`],
  toBeGreaterThan: (a, e) => [a > e, `to be > ${e}`],
  toBeGreaterThanOrEqual: (a, e) => [a >= e, `to be >= ${e}`],
  toBeLessThan: (a, e) => [a < e, `to be < ${e}`],
  toBeLessThanOrEqual: (a, e) => [a <= e, `to be <= ${e}`],
  toBeTruthy: a => [Boolean(a), 'to be truthy'],
  toHaveLength: (a, n) => [a != null && a.length === n, `to have length ${n} (has ${a?.length})`],
};

export function expect(actual) {
  const build = negate => Object.fromEntries(Object.entries(MATCHERS).map(([name, m]) => [name, (...args) => {
    const [ok, what] = m(actual, ...args);
    if (ok === negate) throw new Error(`expected ${inspect(actual, { depth: 4 })} ${negate ? 'not ' : ''}${what}`);
  }]));
  return Object.assign(build(false), { not: build(true) });
}

// Runs every collected test; prints the failures and a count. Resolves true when all passed.
export async function run(label) {
  let failed = 0;
  for (const t of tests) {
    try { await t.fn(); } catch (e) { failed++; console.error(`FAIL ${t.name}\n  ${e.message}`); }
  }
  if (!tests.length) { console.error(`${label}: no tests found`); return false; }
  console.log(failed ? `${label}: ${failed} of ${tests.length} failed.` : `${label}: all ${tests.length} tests passed.`);
  return failed === 0;
}
