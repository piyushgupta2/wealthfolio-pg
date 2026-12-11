# Implementation Plan: Wave 2 Ledger and Import

**Branch**: `feat/python-backend` | **Date**: 2026-12-11 | **Spec**: [Wave 2 specification](spec.md)

## Summary

Add a ledger, a small browser CSV import, and a read-only migration path from one SQLite snapshot. Continue with the Wave 1 FastAPI, Pydantic, React and synchronous Firestore stack. Use the emulator through local acceptance. Ledger commits are visible immediately. Position calculations, quote requests, and dashboard publication enter in later waves.

## Architecture impact

- **Frontend**. Add Activities and Import to the Python web shell and extend its typed same-origin adapter. The legacy [adapter and forms](https://github.com/piyushgupta2/wealthfolio-pg/blob/b48127f6d1e19f5cae222faf9698cfe4ac6904ea/apps/frontend/src/adapters/shared/activities.ts) establish field names and behavior. Reuse UI primitives and the existing [CSV example](../../apps/frontend/src/assets/sample-import.csv) where they fit.
- **API and persistence**. Add a small ledger module and share write validation with the CLI. Persist authoritative ledger facts and import identities in Firestore. Every activity writer reads referenced accounts in the transaction so the [Wave 1 account deletion guard](../../apps/backend/src/wealthfolio_api/store.py#L103) coordinates with new writes. Mutations that change accounting facts advance `input_revision` at commit.
- **Execution and providers**. Manual writes and bounded browser confirmation are synchronous. Migration and large CSVs run as explicit Python commands. Asset resolution is local and explicit. There are no quote calls, queues, scheduled jobs, or portfolio rebuilds in this wave.

## Technical context

| Area | Proposed starting point |
| --- | --- |
| API | Typed routes for per-account list, individual activity mutations, minimal local asset selection, and CSV preview/commit. |
| Query | 50 rows per page. Require one account and allow optional date/type filters. Sort by activity date, creation time and ID; bind the cursor to the filters. Keep archived account history available through explicit selection. |
| Browser import | UTF-8 sample-compatible CSV, one account, up to 50 rows and 64 KiB of CSV text. Bounded preview and commit revalidation. |
| Migration | Read-only SQLite preflight and local Python CLI. Start with 50 activity rows per transaction, deterministic identity, and an atomic local checkpoint written only after a commit. |
| Hosting | One Uvicorn worker and the same Firestore client. Preserve the existing owner gate and small default body cap; give only the two CSV routes an explicit 128 KiB JSON envelope cap. |
| Verification | One browser smoke plus focused emulator regressions for identity, exact values, migration resume, and the write/delete invariant. |

## Delivery sequence

| Order | Slice | Completion evidence |
| --- | --- | --- |
| 1 | Ledger and minimal asset identity | Manual security trade and cash activity flow from browser to Firestore. Filters, archived reads, deletion guard, and exact decimal persistence work. |
| 2 | Small browser CSV | Preview identifies errors without writing. Valid confirmation is atomic. Replay creates no duplicate and retains intentionally identical rows. |
| 3 | Local import and migration CLI | Local files stream in bounded batches. SQLite dry run validates schema, source links, and estimated operations. Synthetic interrupted migration resumes and reconciles. |
| 4 | Local acceptance and owner handoff | Run the [validation guide](quickstart.md). Record source decisions, actual inventory, and quota headroom before authorizing any live import. |

## Quota envelope

- A full browser import writes up to **101** documents and changes per commit: 50 activities, 50 reservations, and one revision write. Existing instruments and accounts are read. No asset or account creation is part of the import transaction.
- A 50-row ledger page reads up to **51 activity documents** plus one account check, up to 50 instrument lookups, and one timezone read for date filters. Index-entry billing and retries are counted separately. Review actual indexes before estimating daily reads. [Firestore pricing](https://cloud.google.com/firestore/pricing)
- For migration, budget **12,000 document writes per quota window** as a provisional ceiling, including metadata writes. At 50 new ledger rows per batch, 100,000 rows use **202,000 writes** for activities, reservations and revisions. That is **at least 17 windows** at that ceiling, before accounts and assets, other app work, reconciliation, or operational headroom. Existing owner workload and the actual source inventory set the final budget. The emulator verifies behavior. A live quota guard is a separate prerequisite. [Firestore quotas](https://docs.cloud.google.com/firestore/quotas)

## Decisions still open

| Decision | Recommendation | Needed before |
| --- | --- | --- |
| Which SQLite workspace and source format to migrate | Choose one consistent snapshot. Confirm whether it is encrypted and use the existing approved local tooling to obtain a readable snapshot when necessary. | Testing compatibility with real data |
| Which broker exports to support | Start with the built-in activity sample for the supported types. Add a broker format once a representative header and anonymized rows are available. | Adding broker-specific mapping |
| Larger browser imports and keyword search | Use CLI for bigger files, and start with account, date and type filters. | Expanding browser scope |
| Quota and migration window | Inventory actual counts and validate per-window budgets and verified no-overage controls before any live import. | Live execution |

## Constitution check

| Principle | Design check |
| --- | --- |
| I. Small, single-owner | Reuse the existing app and client. Python CLI and browser share ledger validation. |
| II. Typed boundaries | [Contracts](contracts/interfaces.md) specify typed responses, errors, and callers. Persistence owns transactions. |
| III. Bounded, retry-safe | Route-specific body cap, capped batches and queries, stable identities, and deterministic resume. |
| IV. Exact, consistent | [Data model](data-model.md) preserves financial facts and couples mutations to the revision; existing published data is untouched. |
| V. Private | Wave 1 gate covers new routes. CLI requires an explicit source and target. Logs contain counts and error classes. |

The [research decisions](research.md) describe the code evidence and migration edge cases.
