import js from '@eslint/js';
import globals from 'globals';

export default [
  {
    // skill/ is a standalone barista-audit toolkit (Node CLI script + docs), not
    // application code — out of scope for this repo's lint configuration.
    ignores: ['node_modules/**', 'coverage/**', 'skill/**'],
  },
  js.configs.recommended,
  // profile-engine.js now lives one level up (../web/profile-engine.js, shared with
  // the diagnostics app's generator.html) and is out of this directory's lint scope.
  {
    files: ['tests/**/*.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      globals: {
        ...globals.node,
      },
    },
  },
];
