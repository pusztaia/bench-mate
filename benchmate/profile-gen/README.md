# GaggiMate Flavour Profile Generator

Generates GaggiMate espresso extraction profiles (pressure/flow/temperature phases over time) from bean characteristics and a desired flavour target. Folded into Tools for GaggiMate (then `gaggimate-diagnostics-v1.3.7`, now `benchmate/tools-for-gaggimate-v1.2`) as `profile-gen/`; the shared engine lives one level up as `../profile-engine.js` (also used by that app's own `generator.html`), so there is a single canonical copy. Two front ends here over that one engine:

- **`index.html`** — a standalone, buildless browser tool. It loads `../web/profile-engine.js` via a plain `<script>` tag; just open the file in a browser, no install or build step required.

See `CLAUDE.md` for a deeper architectural walkthrough of the shared engine.

## Development

Requires Node.js 20+.

```bash
npm install
npm test          # run the profile-engine.js test suite (Vitest)
npm run test:watch
npm run lint       # ESLint over the tests
npm run format     # Prettier — applies to tests/ and config files only
npm run format:check
```

`index.html` and `profile-engine.js` are intentionally not passed through Prettier or a bundler — they ship as-is to the browser, and their dense, compact style predates this tooling. Formatting is scoped to newly added files (tests, configs) to avoid unrelated diffs on the shipped code.

These are local-only scripts — there is no CI workflow in this repo.
