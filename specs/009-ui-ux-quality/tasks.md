# Tasks for copied frontend UI and UX quality

## Setup

- [x] T001 Confirm the seeded Firestore emulator and copied web entry described in `README.md`.
- [x] T002 Record the shared API boundary and verification plan in `specs/009-ui-ux-quality/plan.md`.

## US1 · Holdings safety and position details (UX-07)

- [x] T003 [US1] Add optimistic observation preconditions and explicit clearing in `apps/backend/src/wealthfolio_api/portfolio_routes.py`.
- [x] T004 [US1] Load the selected observation before editing and handle new, stale and failed states in `apps/frontend/src/features/workspace/holdings.tsx` and its portfolio API client.
- [x] T005 [US1] Check blank overwrite protection, a stale save and local browser behavior against the seeded emulator. Extend the existing observed-holdings test in `apps/backend/tests/test_portfolio.py`.
- [x] T006 [US1] Render ticker labels, acquisition and disposal dates, saved cost basis and a prominent position list in `apps/frontend/src/features/workspace/holdings.tsx` and the portfolio routes.

## US2 · Privacy (UX-01)

- [x] T007 [US2] Apply persistent balance privacy to monetary text and chart data in `apps/frontend/src/pages/dashboard/portfolio-page.tsx` and the copied Python screens and ledger.

## US3 · Portfolio semantics and Insights (UX-02 and UX-06)

- [x] T008 [US3] Align investment and net-worth scopes, chart period and publication date in `apps/frontend/src/pages/dashboard/portfolio-page.tsx` and the published portfolio API.
- [x] T009 [US3] Give Insights its own title and effective history dates in `apps/frontend/src/features/workspace/dashboard.tsx`.

## US4 · Account context (UX-03)

- [x] T010 [US4] Make account drill-down and account-targeted actions route-safe in `apps/frontend/src/App.tsx`, `apps/frontend/src/features/workspace/ledger.tsx`, and its import and holdings screens.

## US5 · Goals and validation (UX-08)

- [x] T011 [US5] Route tabs through URLs and display actionable form validation in `apps/frontend/src/features/workspace/planning.tsx`.

## US6 · Responsive and keyboard access (UX-04)

- [x] T012 [US6] Add compact navigation, keyboard bypass and responsive activity rows in `apps/frontend/src/App.tsx` and `apps/frontend/src/features/workspace/ledger.tsx`.
- [x] T013 [US6] Resolve bundled logo requests and initials fallback in `apps/frontend/vite.config.ts` and the copied ticker avatar.

## US7 · Recovery and data health (UX-05)

- [x] T014 [US7] Present rebuild lifecycle states and precise data-health repairs in `apps/frontend/src/features/workspace/portfolio-snapshot.ts` and `apps/backend/src/wealthfolio_api/health_routes.py`.

## Verification

- [x] T015 Run the two frontend builds, type checks, focused emulator checks and browser acceptance against `specs/009-ui-ux-quality/spec.md`.

## Dependencies

Verify T003–T005 before landing other UX changes. T006 can follow independently from goal and navigation changes once snapshot safety is verified. Insights and dashboard scope share the same versioned data. Responsive checks follow the navigation changes. Acceptance remains local on the emulator.


## Verification record

The seeded Chromium checks passed for existing snapshot load, blank overwrite prevention, stale save recovery, scoped dashboard and effective Insights periods, account links, ticker labels, policy reads, Goals validation, job recovery, and keyboard navigation at narrow RTL viewports. Both frontend builds and type checks passed. The Firestore emulator backend suite passed 16 tests. The repository-wide type-aware Oxlint configuration reported unresolved types for the copied frontend aliases despite passing TypeScript compilation. The screenshot-based visual parity differences are tracked separately in the feature spec.
