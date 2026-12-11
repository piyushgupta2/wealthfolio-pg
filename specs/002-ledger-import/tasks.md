# Tasks: Wave 2 Ledger and Import

[Specification](spec.md) · [Plan](plan.md) · [Data model](data-model.md) · [Contracts](contracts/interfaces.md)

## Setup

- [X] T001 Verify the Wave 1 setup and establish the demo Firestore target using `specs/002-ledger-import/quickstart.md`.

## Foundation

- [X] T002 Define exact decimal, instrument, ledger, and bounded result models in `apps/backend/src/wealthfolio_api/ledger_models.py`. Document the [activity and asset field constraints](data-model.md).
- [X] T003 Implement reference reads, stable reservations, and atomic revision changes in `apps/backend/src/wealthfolio_api/ledger.py`, per the [workspace, account, and reservation invariants](data-model.md).

## US1 — Record and manage activities

- [X] T004 [US1] Add asset lookup and ledger listing, creation, editing and deletion in `apps/backend/src/wealthfolio_api/ledger.py` and expose routes through `apps/backend/src/wealthfolio_api/ledger_routes.py` and `apps/backend/src/wealthfolio_api/main.py`. Supply the planned scope of indexes in `apps/backend/firestore.indexes.json`.
- [X] T005 [US1] Add Activities navigation, filtering, forms and local asset entry in `apps/frontend/src/features/workspace/main.tsx`, `apps/frontend/src/features/workspace/ledger.tsx`, `apps/frontend/src/features/workspace/ledger-accounts.ts` and `apps/frontend/src/adapters/web/python-ledger.ts`.

## US2 — Preview and import a small activity CSV

- [X] T006 [US2] Parse and preview the built-in CSV format and atomically confirm eligible rows in `apps/backend/src/wealthfolio_api/ledger_csv.py`, `apps/backend/src/wealthfolio_api/ledger_routes.py` and `apps/backend/src/wealthfolio_api/main.py`.
- [X] T007 [US2] Add file selection, per-row feedback and retryable commit in `apps/frontend/src/features/workspace/ledger-import.tsx`, `apps/frontend/src/adapters/web/python-ledger.ts` and `apps/frontend/src/features/workspace/main.tsx`.

## US3 — Migrate a selected SQLite ledger

- [X] T008 [US3] Inventory a read-only snapshot and validate mappings for accounts, instruments, and activity provenance in `apps/backend/src/wealthfolio_api/legacy_sqlite.py`.
- [X] T009 [US3] Add the emulator-only Python command, bounded apply, checkpoint/resume, and exact reconciliation in `apps/backend/src/wealthfolio_api/imports.py` and `apps/backend/src/wealthfolio_api/legacy_sqlite.py`.

## Verification

- [X] T010 Run minimal emulator regressions in `apps/backend/tests/test_ledger.py` and update `specs/002-ledger-import/quickstart.md` with tested commands.
- [X] T011 Verify the standalone Python-web build, type check, scoped RTL and browser smoke using `specs/002-ledger-import/quickstart.md`.
- [ ] T012 Verify real source compatibility, live quota limits, and deployment acceptance using `specs/002-ledger-import/plan.md`. Deferred by request.

Complete setup and foundation first. Deliver and verify US1 before the US2 and US3 import paths, which share the ledger writer. Use only the demo Firestore emulator for this implementation.
