import { createBaseConfig } from "./eslint.base.config.js";

export default [
  // Global ignores for root workspace
  {
    ignores: [
      "dist/**",
      "node_modules/**",
      "apps/frontend/**",
      "*.config.js",
      "*.config.ts",
      "*.config.d.ts",
      "coverage/**",
      "**/*.d.ts",
      "**/recharts/**",
      "**/react-qr-code/**",
      // Let package workspaces handle their own linting
      "packages/**",
      // Test and build artifacts
      "playwright-report/**",
      "test-results/**",
    ],
  },

  // Use base config for any root-level JS/TS files
  ...createBaseConfig({
    includeReact: false,
    includeTanstackQuery: false,
  }),
];
