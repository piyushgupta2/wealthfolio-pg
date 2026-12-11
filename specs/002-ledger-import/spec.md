# Feature Specification: Wave 2 Ledger and Import

**Branch**: `feat/python-backend` | **Created**: 2026-12-11 | **Status**: Draft

## User scenarios

### US1. Record and manage activities

As the owner, I can add, edit, and confirm deletion of supported standalone activities for an account. I can browse the ledger by account, date range, and effective type, and display archived account history by explicitly selecting that account.

**Independent check**. Create a buy and a cash deposit, edit the deposit, filter to one type, and confirm deletion. Reload and verify the exact saved values and stable activity IDs. Verify the account cannot be deleted while it has activities. A migrated linked or unsupported row remains visible and explained as read-only.

### US2. Preview and import a small activity CSV

As the owner, I can select a target account, preview supported activity rows, fix errors before saving, and see which rows committed or were already recorded. I can safely retry the same import if its response was lost.

**Independent check**. Import a small file with an invalid row, correct it and import, then retry and reconcile IDs and counts. Two intentional identical rows in one file are preserved. An asset with ambiguous or missing identity requires owner action.

### US3. Migrate one existing SQLite ledger

As the owner, I can inventory one selected SQLite snapshot, review a dry run, load the supported ledger facts in bounded batches, and compare all attempted records with the source. A stopped migration can resume without duplicates or overwriting later edits.

**Independent check**. Use a synthetic SQLite snapshot containing multiple accounts, exact decimals and nulls, imported rows, and a linked transfer. Interrupt after one commit, resume, and reconcile counts, IDs, economics, and links. Verify the source file was never modified.

## Requirements

- **FR-001** Restrict the ledger, asset selection and import to the single configured owner. Local verification uses the Firestore emulator and synthetic data.
- **FR-002** Provide cursor-paginated, per-account ledger views and structured date/type filters. Default selection is an active account. Archived accounts are read-only in the browser.
- **FR-003** Support standalone buy, sell, dividend, interest, deposit, withdrawal, fee, tax, and credit entry. Reject invalid type-specific fields before saving. Preserve stable IDs, exact decimal strings, and missing versus zero. Existing advanced, linked, or otherwise unsupported rows remain readable. Defer creating and editing those rows.
- **FR-004** Keep account references valid, prevent deletion of an account with ledger rows, and keep the workspace calculation input revision consistent with committed changes.
- **FR-005** Preview and confirm bounded uploads of the existing sample-compatible CSV format for supported activity types. Identify blocking errors by row and prevent partial commits in the browser.
- **FR-006** Replaying the same create or import must preserve IDs and avoid duplicates. Conflicting source records must be surfaced for review. Retain the identities of intentionally deleted imported rows.
- **FR-007** Provide a Python CLI with a read-only SQLite inventory, resumable bounded migration, and reconciliation. Detect incompatible sources, report failed rows without coercion, and avoid silently overwriting data.
- **FR-008** Preserve source IDs and provenance, account archive state, asset identity, effective and original activity types, linked groups, status and review flags, dates, and exact economics. Retain the snapshot for later waves’ price, snapshot, and accounting migration.
- **FR-009** Bound payloads, queries, and writes. Oversized browser imports are deferred to the CLI. Live migration requires measured counts, a verified spending guard, and explicit authorization.

## Success criteria

1. A 10-account synthetic workspace displays filtered, paginated ledger data without loading full history.
2. A 50-row valid CSV is retryable without extra rows or revision changes. An invalid, stale, or over-limit submission commits zero records.
3. An interrupted migration resumes from its verified checkpoint. Reconciliation reports exact facts and counts by account, currency, and status, with unresolved differences visible.
4. Local verification includes one end-to-end smoke and focused checks for referential integrity, exact decimals, and replay safety.

## Assumptions

The draft starts with per-account browsing, one documented CSV format, and local command-line ingestion for larger files. It depends on [Wave 1](../001-owner-accounts-settings/plan.md) and the [backend architecture](../../apps/backend/ARCHITECTURE.md). The owner’s source file and CSV examples determine any additional format or schema support.
