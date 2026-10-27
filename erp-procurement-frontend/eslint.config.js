import js from '@eslint/js';
import react from 'eslint-plugin-react';
import globals from 'globals';

// pt.358 guard rail — fail the build on ANY undefined identifier (the `DhText is not
// defined` blank-screen class of bug). Only the undefined-name rules are enforced.
export default [
  { ignores: ['dist/**', 'node_modules/**'] },
  {
    files: ['src/**/*.{js,jsx}'],
    plugins: { react },
    linterOptions: { noInlineConfig: true },
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: { ...globals.browser, ...globals.es2021, __BUILD_AT__: 'readonly' },
    },
    settings: { react: { version: 'detect' } },
    rules: {
      ...Object.fromEntries(Object.keys(js.configs.recommended.rules).map(k => [k, 'off'])),
      'no-undef': 'error',
      'react/jsx-no-undef': 'error',
      'react/jsx-uses-vars': 'error',
    },
  },
];
