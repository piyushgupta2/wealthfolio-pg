# Tasks — Backend modularity

## Setup and baseline

- [x] T001 Capture the emulator-backed baseline in `apps/backend/tests/` and record compatibility decisions in `specs/010-backend-modularity/plan.md`.

## Shared valuation

- [x] T002 [US1] Extract pure valuation and published reads into `apps/backend/src/wealthfolio_api/portfolio/` and wire dashboard, intraday, planning, and assistant consumers.
- [x] T003 [US1] Verify the shared valuation boundary and consumer parity in `apps/backend/tests/test_dashboard.py` and the related emulator tests.

## Job dispatch

- [x] T004 [US2] Move shared dispatch and HTTP response schemas into `apps/backend/src/wealthfolio_api/job_dispatch.py` and `apps/backend/src/wealthfolio_api/job_schemas.py` and verify both route integrations.

## Market data

- [x] T005 [US3] Group provider adapters, refresh, and persistence in `apps/backend/src/wealthfolio_api/market_data/` and preserve the market CLI.
- [x] T006 [US3] Update synthetic patch targets and verify the market flow in `apps/backend/tests/test_market.py`.

## Rebuild

- [x] T007 [US4] Separate rebuild input loading, calculation, and projection staging in `apps/backend/src/wealthfolio_api/portfolio/` and preserve the portfolio CLI.
- [x] T008 [US4] Verify accounting results and publication behavior in `apps/backend/tests/test_portfolio.py`.

## Final verification

- [x] T009 Run the emulator-backed suite, boundary checks, and CLI smoke checks in `specs/010-backend-modularity/quickstart.md`.
