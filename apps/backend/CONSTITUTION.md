# Wealthfolio Backend Constitution

## Core Principles

### I. One Owner, One Lightweight Application

Keep the React web app and the FastAPI backend on one HTTPS origin. Start with one Uvicorn
worker, one workspace, and Firestore Standard. Application logic and job commands must be
Python. Compiled third-party dependencies are permitted. Reuse the existing frontend
contracts and Python standard library where they fit. A new service, persistent worker,
cache, or abstraction must address a concrete requirement or measured constraint.

### II. Typed HTTP Boundaries and Thin Routes

Declare Pydantic v2 request and response models and explicit success and error status
codes. An endpoint must expose only the fields allowed by its response contract. Keep
HTTP parsing, dependency injection, authorization, and error mapping at the route
boundary. Put accounting and workflow rules in Python functions or services callable
from both routes and jobs. Keep Firestore document access in the persistence layer.
For a breaking change, identify the React callers and update them in the same wave.
[FastAPI response models](https://fastapi.tiangolo.com/tutorial/response-model/)

### III. Bounded Requests and Retry-Safe Jobs

Initialize shared clients in FastAPI's lifespan and close clients that require cleanup.
Use `async def` with awaitable I/O. Use synchronous routes or explicit thread offloading
for blocking SDK calls. Apply finite timeouts and bound request sizes and result sets.

Quote reads return the latest stored prices and their observation timestamps. Scheduled
and owner-requested market refreshes use the same Cloud Run Job. An accepted on-demand
request returns `202` and a way to check job status. Large imports and rebuilds run as
separate Python jobs. A job must tolerate retries and overlapping triggers without
duplicating ledger entries or publishing incomplete results.
[FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/) ·
[FastAPI concurrency](https://fastapi.tiangolo.com/async/) ·
[Cloud Run job retries](https://docs.cloud.google.com/run/docs/jobs-retries)

### IV. Exact Accounting and Consistent Publication

Use `Decimal` with explicit precision and rounding for financial calculations. Preserve
exact decimal strings at API and Firestore boundaries, along with the distinction between
an unknown value and zero. Store UTC timestamps for instants and apply the configured
timezone or exchange calendar when deriving dates.

Commit calculation-affecting edits and the workspace input revision together. Keep
provider calls outside Firestore transactions. Stage a complete calculation before
atomically publishing it after checking the input revision and execution claim. Bind
related API reads to the same published version. Preserve the last complete results
while work is pending or a job fails. User-entered prices and adjustments retain their
precedence over provider data.
[Firestore transaction semantics](https://firebase.google.com/docs/firestore/transaction-data-contention)

### V. Owner Access and Private Data

Owner authorization must cover portfolio reads, writes, and manual job requests. Trust
upstream identity only through the configured protected entry point. A development-only
identity must be unavailable in production. The browser calls FastAPI, and the API and
jobs use least-privilege server identities for Firestore and job invocation. Keep secrets
out of source, responses, and logs. Log operational status, timings, and counts without
recording financial payloads or credentials.
[Firestore IAM](https://firebase.google.com/docs/firestore/security/iam)

## Runtime and Data Constraints

- The baseline target is a single-user deployment sized for a 1 GB shared-CPU host.
  Use bounded batches and cursors for ledger and history work. A change that materially
  increases memory, Firestore operations, or scheduled compute must include a usage estimate.
- Use monthly history buckets and bounded latest-quote groups. Keep routine polling on
  stored latest values. Introduce more projections, indexes, or retention only when a
  selected screen, migration, or measured usage requires them. Review index fan-out
  and document growth for new writes. Prefer cursor pagination to offsets and keep
  frequently updated payloads bounded.
  [Firestore best practices](https://firebase.google.com/docs/firestore/best-practices)
- Use the [backend architecture](ARCHITECTURE.md) for the
  Firestore paths, frontend access patterns, job schedule, and planning assumptions.
  Hosting details may vary. The same domain rules apply in either deployment.

## Delivery and Verification

- Deliver one usable feature slice per wave. Each plan must record architecture impact,
  affected frontend and job entry points, and the decisions needed for that wave.
- Keep route adapters thin and validate public error and response shapes with tests
  through the app factory. Use the Firestore emulator and a dedicated demo project
  for persistence checks.
  [FastAPI routing](https://fastapi.tiangolo.com/tutorial/bigger-applications/) ·
  [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)
- Add a smoke check for the slice and focused regressions when changing accounting,
  authorization, API compatibility, idempotency, or publication behavior. Reuse the
  [shared accounting fixtures](tests/fixtures/ledger_scenarios.json) as the relevant
  rules are ported. Grow coverage with the delivered features.
- Use representative migrated data to reconcile financial outputs. Before claiming the
  target fits its budget, measure rebuild memory and duration, dashboard response time,
  and Firestore operations. Report any required checks that remain unverified.

## Governance

- This constitution governs `apps/backend` and its web integration. Apply the
  repository's [working agreements](../../AGENTS.md) to the rest of the repository and
  alongside these backend rules. Apply the [frontend constitution](../frontend/CONSTITUTION.md)
  when changing a browser-facing contract.
- Spec Kit plans and reviews must check the rules affected by a change. Document any
  proposed exception, its reason, and its verification before proceeding.
- Amendments require owner approval and a record of their impact on existing plans.
  Use MAJOR for incompatible rule changes, MINOR for substantive additions, and PATCH
  for clarifications. Update the amendment date whenever the constitution changes.

**Version**: 1.1.0 | **Ratified**: 2026-12-05 | **Last Amended**: 2026-12-12
