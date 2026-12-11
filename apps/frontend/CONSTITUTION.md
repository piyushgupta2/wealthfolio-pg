# Wealthfolio Frontend Constitution

## Core Principles

### I. Pure React Rendering and Explicit State Ownership

Render from props, state, and query results. Derive display data during rendering.
Use event handlers for user actions and effects to synchronize external systems.
Keep form and interaction state close to the screen that owns it. Share state
when several consumers need the same source of truth.
[React rendering purity](https://react.dev/reference/rules/components-and-hooks-must-be-pure) ·
[React effects](https://react.dev/learn/you-might-not-need-an-effect)

### II. Typed API and Query Identity

Use the typed same-origin FastAPI client in `src/api`. Keep accounting, authorization,
and publication decisions in the backend. Include the account scope, filters, date
range, and publication version in query keys whenever they change the result.
Invalidate or update the affected queries after mutations. Render loading, empty,
unavailable, and error states at the relevant screen boundary.
[TanStack Query keys](https://tanstack.com/query/latest/docs/framework/react/guides/query-keys) ·
[TanStack Query invalidation](https://tanstack.com/query/latest/docs/framework/react/guides/query-invalidation)

### III. Consistent and Private Financial Presentation

Keep exact amounts in their API representation until display. Use shared currency,
number, and calendar formatters. Preserve the distinction between zero and
unavailable, and display the effective publication date or range with the results.
Privacy mode must mask sensitive values in cards, tables, charts, tooltips, and their
accessible labels. Keep financial payloads and secrets out of logs and persistent
browser preferences.

### IV. Accessible and Responsive Interaction

Use semantic controls, programmatic labels, visible focus, and keyboard access.
Use text or another indicator alongside color, and provide text equivalents for
meaningful chart values. Reuse shared UI components and theme tokens. Use logical
layout properties and exercise affected flows at narrow widths and in right-to-left
mode where applicable. Use WCAG 2.2 AA as the accessibility target.
[WCAG 2.2](https://www.w3.org/TR/WCAG22/) ·
[WAI complex images](https://www.w3.org/WAI/tutorials/images/complex/)

### V. Focused Verification and Bundle Discipline

Keep the browser application lightweight. Reuse existing components and dependencies.
Keep route-specific code out of the initial path when lazy loading is appropriate.
Verify affected behavior through its normal route, including applicable screen states.
Add a focused regression for an important case existing coverage misses.

## Delivery and Verification

- Run the relevant frontend checks and use the seeded emulator for changes to live API
  consumption. Check the affected screens in a browser when behavior or layout changes.
- Exercise keyboard and privacy behavior when those boundaries change. Update the
  supported locale catalogs when editing localized keys and run the translation check.
- Review significant changes to startup bundle size, polling, or request volume. See
  the [local commands](../../README.md#verify-changes) for the frontend checks.

## Governance

- These rules apply to `apps/frontend` and to shared UI changes that affect the app.
  The [workspace constitution](../../.specify/memory/constitution.md) governs shared
  boundaries. Apply the [backend constitution](../backend/CONSTITUTION.md)
  when changing an API contract.
- Record affected rules and any approved exception in the plan or review. Amendments
  require owner approval and follow the workspace versioning policy.

**Version**: 1.0.0 | **Ratified**: 2026-12-12 | **Last Amended**: 2026-12-12
