# Personalized page redesign tasks

Execute these stories in order. Each story is complete only after its page
specification, shared behavior and verification requirements are satisfied.
The checkbox represents the entire story, not just a layout change.

## Story 1 — Overview

- [x] T001 [US1] Trace the existing versioned overview, latest observations,
  exchange rates, gain and XIRR calculations in
  `apps/backend/src/wealthfolio_api/dashboard_routes.py` and
  `apps/frontend/src/pages/dashboard/portfolio-page.tsx`; record supported
  data and remaining gaps in `specs/page-design/research.md`.
- [x] T002 [US1] Define and implement version-consistent estimate, source
  freshness, currency conversion and investment-gain contracts in the owning
  backend modules and `apps/frontend/src/api/dashboard.ts`, preserving
  explicit unavailable values and old publication compatibility.
  Whole-scope estimate and published totals, source-date coverage, daily
  cumulative gain, optional dated-flow XIRR, version-pinned INR/USD conversion,
  market-session and NAV freshness, and bounded intraday samples are implemented.
  Live FX requires provider credentials and job scheduling. The emulator tests
  use synthetic data. Freshness uses the configured exchange-holiday list.
- [x] T003 [US1] Implement the personalized overview, range and currency
  selectors, source states, accessible chart and privacy behavior in
  `apps/frontend/src/pages/dashboard/portfolio-page.tsx` and existing
  shared components.
- [x] T004 [US1] Verify the Overview acceptance checks in
  `specs/page-design/00-overview.md` using focused regression tests, the
  emulator and desktop/mobile browser checks.
  The full backend suite passed against an isolated emulator and the frontend
  check and build passed. The seeded demo was inspected at desktop and mobile
  sizes, including dark RTL, keyboard entry, currency switching and privacy.
  The FX provider was tested with synthetic responses; live credentials and
  deployment scheduling remain environment-specific verification.

## Subsequent stories

- [x] T005 [US2] Implement and verify Insights in `apps/frontend/src/features/workspace/dashboard.tsx` against `specs/page-design/01-insights.md`.
  - Preserve saved views and publication-pinned scope while adding since-inception XIRR and explicit metric descriptions.
  - Present cumulative investment gain as the primary performance chart and explain carried-price or missing-history states.
  - Verify scope changes, masked values and charts, and desktop/mobile layouts against the emulator.
  - Frontend checks and build passed; the isolated demo was checked at desktop and 390 px, including creating and selecting a saved view and hiding metrics and chart. The demo has one account, so a multi-account scope comparison remains a useful additional regression scenario.
- [x] T006 [US3] Implement and verify Holdings in `apps/frontend/src/features/workspace/holdings.tsx` against `specs/page-design/02-holdings.md`.
  - Trace published holding values, scope, filtering, sorting, asset details and their existing API boundaries.
  - Implement the specified hierarchy, valuation context, source dates, privacy and empty/error states using available published data.
  - Verify search, filters, sorting, detail navigation, privacy and responsive layouts with the isolated demo and relevant checks.
  - Emulator regressions cover account scope, unavailable prices, older publications and carried price dates. A synthetic USD position was checked with INR value, privacy, search and account drill-down at mobile and desktop sizes; RTL overflow was checked. Frontend checks/build and all 30 backend tests passed.
- [x] T007 [US4] Implement and verify Activities in `apps/frontend/src/features/workspace/ledger.tsx` against `specs/page-design/03-activities.md`.
  - Trace activity pagination, query state, mutations, review status and publication boundaries.
  - Implement the specified hierarchy and contextual statuses while preserving existing editing, filtering, privacy and safety behaviors.
  - Verify filters, detail and mutation states, masked data, keyboard access and responsive layouts using isolated demo data.
  - Grouped list, desktop detail panel, mobile dialog, privacy masking, and write/rebuild messaging are implemented. The isolated demo confirmed desktop/mobile layout, focus return, archived read-only details and a rejected edit retaining its original row. Frontend checks and build passed.
- [x] T008 [US5] Implement and verify Import in `apps/frontend/src/features/workspace/ledger-import.tsx` against `specs/page-design/04-import.md`.
  - Trace account selection, CSV preview, validation, confirmation and retry/idempotency boundaries.
  - Implement the specified steps, contextual review and outcome states while retaining the preview digest contract and privacy.
  - Verify valid and invalid files, account changes, commit outcomes and desktop/mobile interaction using isolated demo data.
  - The bundled example previewed and committed in the demo; an invalid row blocked confirmation, and changing accounts cleared the preview. Emulator tests confirm the example and duplicate retry. Frontend checks and build passed; mobile and desktop layouts were exercised.
- [x] T009 [US6] Implement and verify Balance sheet in `apps/frontend/src/features/workspace/balance-sheet.tsx` against `specs/page-design/05-balance-sheet.md`.
  - Trace standalone asset and loan records, linked-account exclusions, dates, notes and valuation publication boundaries.
  - Implement the requested asset/liability hierarchy and dated valuation context using existing APIs and privacy behavior.
  - Verify edits, linked-account exclusions, unavailable states, privacy and responsive layouts with isolated demo data.
  - Rebuilds freeze a version-pinned asset/liability breakdown and leave it unavailable if required valuations or FX are missing. Emulator tests verify reconciliation, pinned values after edits, missing FX, linked loans, and field validation. The demo was checked at desktop/mobile, including pending changes and privacy; frontend checks and build passed.
- [x] T010 [US7] Implement and verify Planning in `apps/frontend/src/features/workspace/planning.tsx` against `specs/page-design/06-planning.md`.
  - Trace goals, allocations, scope, projections and saved scenario data through their existing API and publication boundaries.
  - Implement the specified planning hierarchy, assumptions and result states without presenting projections as guaranteed outcomes.
  - Verify editing, unavailable inputs, privacy and desktop/mobile behavior in the isolated demo.
  - Frontend checks and build passed; emulator regressions cover planning reports and missing FX. The demo verified invalid target totals, percentage-point differences, goal account/currency/annual limits, timezone, privacy and 390 px/desktop layouts.
- [x] T011 [US8] Implement and verify Assistant in `apps/frontend/src/features/workspace/assistant.tsx` against `specs/page-design/07-assistant.md`.
  - Trace local preview, publication identity and external explanation consent through the existing API.
  - Implement the specified local-first layout, explicit consent and privacy handling.
  - Verify topic/version changes, privacy and external-send behavior on desktop and mobile.
  - The preview follows publication identity, keeps question and facts together, and requires explicit sharing. Emulator tests verify consent, topic/fingerprint rejection and synthetic provider invocation. The mobile demo verified topic switching and privacy; frontend checks and build passed. No live Gemini credential was used.
- [x] T012 [US9] Implement and verify Data health in `apps/frontend/src/features/workspace/balance-sheet.tsx` against `specs/page-design/08-data-health.md`.
  - Trace source freshness and health-report publication state, including repair links and market/NAV cadence.
  - Present source status, observation dates, issue severity and pending checks without changing refresh behavior.
  - Verify expected closure, overdue/missing sources, pending rebuild and responsive privacy states against demo data and existing tests.
  - Existing emulator tests cover source deadlines, closures and pending health checks. The demo showed unknown/missing sources with repair links and suppressed the all-clear after a pending edit; mobile and desktop layouts were exercised. Freshness depends on configured holiday calendars and available provider timestamps.
- [x] T013 [US10] Implement and verify General settings in `apps/frontend/src/features/workspace/settings.tsx` against `specs/page-design/09-settings.md`.
  - Trace workspace, appearance and regional preference ownership and existing navigation.
  - Implement settings grouping, one timezone control and clear save/error states using the existing boundaries.
  - Verify persistence, validation and responsive behavior in the isolated demo.
  - Removed the duplicate timezone control, explained reporting versus display currency and rebuild effects, and added an INR format preview. The demo verified field-level timezone rejection and persistence of Indian formatting after reload; frontend checks and build passed.
- [x] T014 [US11] Implement and verify Account detail in `apps/frontend/src/App.tsx` against `specs/page-design/10-account-detail.md`.
  - Trace route account resolution, archived visibility, publication values and fixed-account ledger actions.
  - Add identity, navigation and versioned valuation context without falling back to a different account.
  - Verify account-scoped filters, archived read-only behavior and responsive states in the isolated demo.
  - The fixed-account ledger shows identity, publication currency/date and a return link. The demo confirmed scoped links, privacy and archived read-only state; frontend checks and build passed.
- [x] T015 [US12] Implement and verify Accounts in `apps/frontend/src/pages/settings/accounts/accounts-page.tsx` against `specs/page-design/11-accounts.md`.
  - Trace account list, status filtering, edit/archive mutations and detail navigation.
  - Implement the specified hierarchy, empty/error states and archive context while preserving existing API rules.
  - Verify active/archived navigation and failed updates using the isolated demo.
  - The list identifies account type, native currency and status, links to details, explains archival, and exposes retry on failed actions. The demo verified active detail links and archived account viewing; frontend checks/build passed. Mutation failures retain server-backed state and can be retried.
- [x] T016 [US13] Implement and verify Appearance in `apps/frontend/src/pages/settings/appearance/appearance-page.tsx` against `specs/page-design/12-appearance.md`.
  - Trace existing theme modes, previews, persistence and keyboard controls.
  - Implement any missing selected-state or cross-surface preview behavior using existing tokens.
  - Verify dark, light and system selection, keyboard focus and persistence on desktop/mobile.
  - Existing theme previews and mode controls are retained; the screen now states their immediate device-local persistence. The demo exercised mode selection and dark-mode reload; existing frontend tests cover theme previews and token generation. Frontend checks/build passed.
- [x] T017 [US14] Implement and verify Market data in `apps/frontend/src/features/workspace/markets.tsx` against `specs/page-design/13-market-data.md`.
  - Trace market refresh status, observation history and override precedence through existing APIs and jobs.
  - Implement the specified refresh, history and override hierarchy with clear data provenance and rebuild context.
  - Verify refresh states, overrides, failure recovery and desktop/mobile behavior against isolated demo data.
  - History and override controls are separate, provenance is explicit, and refresh failures include a retry instruction. Emulator tests cover job and override precedence; the demo verified save, history and removal of a synthetic override and 390 px layout. Frontend checks/build passed; no live provider refresh was made.

Before each subsequent story, expand its task into an ordered implementation
and verification breakdown based on its actual routes and data boundary.
