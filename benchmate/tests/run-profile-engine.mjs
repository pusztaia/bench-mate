// Runs profile-gen/tests/profile-engine.test.js (written for Vitest) with Node alone, no npm install: the 'vitest'
// import resolves to tests/vitest-shim.mjs, and profile-engine.js (a classic UMD script, globalThis.GaggiMateProfileEngine)
// gets the default export the suite imports. With profile-gen's dev dependencies installed, `npx vitest run` there
// runs the same file.
import { registerHooks } from 'node:module';

const SHIM = new URL('./vitest-shim.mjs', import.meta.url).href;
registerHooks({
  resolve(specifier, context, next) {
    return specifier === 'vitest' ? { url: SHIM, shortCircuit: true } : next(specifier, context);
  },
  load(url, context, next) {
    const result = next(url, context);
    if (!url.endsWith('/profile-engine.js')) return result;
    return { ...result, format: 'module', source: `${result.source}\nexport default globalThis.GaggiMateProfileEngine;\n` };
  },
});

const { run } = await import(SHIM);
await import(new URL('../profile-gen/tests/profile-engine.test.js', import.meta.url).href);
process.exitCode = (await run('Profile engine (profile-gen/tests/profile-engine.test.js)')) ? 0 : 1;
