import { parser } from "typescript-eslint";

const publicModules = {
  portfolio: ["portfolio-page", "insights", "publication", "queries", "portfolio-status"],
  holdings: ["holdings"],
  ledger: ["ledger", "ledger-import", "accounts", "portfolio-events"],
  planning: ["planning"],
};

function boundaryPatterns(owner) {
  return Object.entries(publicModules).filter(([feature]) => feature !== owner).map(([feature, modules]) => ({
    regex: `^(?:@/features/|(?:\\.\\./)+(?:(?:src/)?features/)?)${feature}(?:/(?!(?:${modules.join("|")})$)|$)`,
    message: `Import from a public ${feature} module.`,
  }));
}

function restrict(owner) {
  return ["error", { patterns: boundaryPatterns(owner) }];
}

export default [
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/api/generated/**"],
    languageOptions: { parser },
    rules: { "no-restricted-imports": restrict() },
  },
  ...Object.keys(publicModules).map((feature) => ({
    files: [`src/features/${feature}/**/*.{ts,tsx}`],
    rules: { "no-restricted-imports": restrict(feature) },
  })),
];
