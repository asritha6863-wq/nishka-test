// Lightweight Jest setup for pure-logic unit tests (no React Native runtime).
// We deliberately mock RN-dependent modules (e.g. ./salesShared) inside the
// tests so the suite runs in a plain Node environment without jest-expo.
module.exports = {
  testEnvironment: 'node',
  transform: {
    '^.+\\.[jt]sx?$': ['babel-jest', { presets: ['babel-preset-expo'] }],
  },
  // Stub the RN-dependent shared module with a pure-JS mock so logic tests run
  // in Node without React Native / SVG / asset imports.
  moduleNameMapper: {
    '(^|/)salesShared(\\.tsx?)?$': '<rootDir>/components/sales/__mocks__/salesShared.ts',
  },
  testMatch: ['**/__tests__/**/*.test.{ts,tsx,js,jsx}'],
};
