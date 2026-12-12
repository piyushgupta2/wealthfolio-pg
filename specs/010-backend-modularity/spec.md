# Feature Specification — Backend modularity

**Created** 2026-12-12  
**Status** Ready for planning  
**Input** Make the Wealthfolio backend easier to maintain by grouping code around its business responsibilities and reusing existing or open-source tooling where it reduces custom code.

## User Scenarios & Testing

The backend remains one application with separate job entry points. Each story is an independently verifiable delivery slice. Execute the slices in the order below so shared boundaries are established before the rebuild is reorganized.

### User Story 1 — Maintain valuation in one place (P1)

A maintainer can change shared valuation or published-portfolio lookup behavior in one place and verify the affected consumers. The dashboard, intraday worker, planning, and assistant use the relevant shared operations while retaining their current account scopes and outputs.

**Independent test** — Exercise the dashboard, planning, assistant, and intraday worker on equivalent published data before and after the refactor. Test the shared calculations directly with in-memory inputs.

1. **Given** a published portfolio and known prices and FX, **when** each consumer performs its existing operation, **then** it returns the same results, scope, timestamps, and version semantics as the baseline.
2. **Given** stale, unavailable, or manually overridden observations, **when** valuation runs, **then** the existing fallback and override rules apply, and unknown values remain distinct from zero.

### User Story 2 — Maintain background dispatch in one place (P2)

A maintainer can change common job dispatch and status handling in one place. Market refresh and portfolio rebuild retain their separate execution claims and workflows.

**Independent test** — Trigger both operations through existing endpoints and exercise scheduled market refresh through its existing job entry point.

1. **Given** an authorized manual request and configured job, **when** refresh or rebuild is requested, **then** the existing accepted response and status reference are returned.
2. **Given** overlapping requests for the same job or a dispatch failure, **when** the requests are handled, **then** the existing deduplication, claim expiry, and failure reporting apply.
3. **Given** a scheduled market invocation, **when** it runs without a browser request, **then** the same refresh workflow processes it with scheduled eligibility rules.

### User Story 3 — Change market data providers independently (P3)

A maintainer can locate and change one provider integration while keeping refresh policy, quote history, and persisted observations under clear ownership.

**Independent test** — Use synthetic provider responses for equities and ETFs, Indian mutual funds, and FX. Compare planned requests, cache and history writes, and job outcomes with the baseline.

1. **Given** the same clock, market schedule, and credit budget, **when** refresh evaluates the same instrument set, **then** existing provider selection, request limits, and eligibility are preserved.
2. **Given** a mix of successful provider responses and failures, **when** refresh completes, **then** successful observations are stored, last usable observations remain available, and failure counts retain their existing meaning.
3. **Given** a routine latest-price update or a change to finalized history, **when** it is written, **then** the workspace revision changes only in the cases established by existing behavior.

### User Story 4 — Maintain rebuild and publication independently (P4)

A maintainer can trace rebuild from input loading through accounting replay to version publication. Financial calculations can be verified directly and persistence behavior through the normal rebuild entry point.

**Independent test** — Run the accounting fixtures and rebuild the same seeded workspace before and after the refactor. Compare holdings, lot and disposal results, cash flows, and historical valuations.

1. **Given** identical ledger data, observations, prices, FX, and settings, **when** a rebuild completes, **then** the published accounting results match the baseline.
2. **Given** a rebuild in progress and a previously published version, **when** an input changes, a claim expires, or a staged write fails, **then** the previous complete version remains active.
3. **Given** a successful rebuild, **when** the completed version is published, **then** readers pinned to a version continue to see a coherent snapshot.

### Edge Cases

- Before the first publication, consumers retain their current empty or unavailable behavior.
- An intraday capture that races with a new publication follows the current version check and sample deduplication rules.
- Market eligibility retains current behavior at exchange-day boundaries, configured holidays, NAV publication windows, and provider quota limits.
- Existing documents with optional fields absent remain readable. Decimal amounts, calendar dates, UTC timestamps, and missing values preserve their existing meaning.
- Unauthorized requests retain existing access behavior, including requests that trigger jobs.
- Rollback of a slice can use the prior application and worker code against existing and newly written data.

## Requirements

### Functional Requirements

| ID | Requirement | Acceptance coverage |
| --- | --- | --- |
| FR-001 | Shared valuation and published-data reads MUST have a single owner for each shared operation. HTTP handlers and background jobs MUST use those operations independently of each other. | Story 1 |
| FR-002 | Pure valuation and accounting calculations MUST be directly testable with in-memory inputs and independent of web and storage infrastructure. The affected dependency boundaries MUST have an automated check that reports violations. | Stories 1 and 4 |
| FR-003 | Common dispatch, job claims, and status handling MUST be available to both job workflows without either workflow depending on the other's HTTP handlers. | Story 2 |
| FR-004 | Market refresh MUST give provider request and response handling, refresh policy, and persistence distinct ownership. Each current provider must be verifiable with synthetic inputs. | Story 3 |
| FR-005 | Rebuild MUST give input loading, accounting replay, and publication distinct ownership. Publication MUST remain conditional on the current input revision and execution claim, with the completed version made active atomically. | Story 4 |
| FR-006 | Affected API and job entry points MUST preserve request and response shapes, status codes, owner authorization, CLI commands and arguments, and deployment configuration. | All stories |
| FR-007 | Each slice MUST preserve stored paths, document shapes, and compatibility with existing records. Financial results MUST preserve exact amounts, dates, user overrides, version identifiers as references, and missing versus zero semantics. | Stories 1, 3, and 4 |
| FR-008 | Each slice MUST use existing bounded queries, provider budgets, and transaction semantics. Routine polling MUST continue to read stored data. Provider network calls MUST remain outside storage transactions, and diagnostics MUST keep credentials and financial payloads private. | Stories 2, 3, and 4 |

### Key Entities

| Entity | Role in the refactor |
| --- | --- |
| Published portfolio version | Complete, coherent accounting snapshot tied to the input revision used for the rebuild. |
| Market observation | Latest or finalized price, NAV, or FX rate with its source and observation date or time. Manual overrides retain precedence. |
| Ledger input | Existing activities, account settings, and observed positions used by rebuild. |
| Job execution claim | Expiring ownership of a refresh or rebuild execution, associated with its status and outcome. |

## Success Criteria

### Measurable Outcomes

- **SC-001** — All four affected valuation consumers pass parity checks for their existing outputs and publication scope. Shared calculations run in isolation with fixed inputs.
- **SC-002** — Both job entry paths retain their existing accepted, failure, and retry behavior. Two overlapping requests for the same job result in at most one active claim.
- **SC-003** — On the same synthetic workload, market refresh produces equivalent quote and history records, revision behavior, and status counts within the existing provider request and storage operation bounds.
- **SC-004** — Every affected accounting fixture and the seeded rebuild comparison preserve exact financial results. A changed input revision, expired claim, or failed publication leaves the prior complete snapshot active.
- **SC-005** — The delivered boundaries have zero violations in the automated dependency check. Each slice passes its compatibility checks independently and can be rolled back without migrating data.

## Assumptions and Scope

- Scope covers backend module boundaries for valuation and reporting consumers, background jobs, market data, and rebuild. Existing ledger, planning, and assistant workflows participate where they use those boundaries.
- The current single-owner deployment, API contract, storage model, and provider choices are the compatibility baseline. Frontend changes, database migration, provider replacement, and accounting-rule changes are separate initiatives.
- Use the existing runtime stack and prefer existing library capabilities. Evaluate additional open-source tooling in the plan by the custom code or maintenance work it replaces. Keep domain-specific financial policy in the application.
- The existing accounting fixtures, synthetic market fixtures, and isolated storage emulator are the parity baseline. Compare generated IDs and wall-clock timestamps by their behavior and relationships where their literal values vary between runs.

## Implementation Planning Guidance

Apply these conventions to the modules touched by each slice.

| Practice | How it applies to Wealthfolio |
| --- | --- |
| **Group files by feature** | Keep a feature's routes, schemas, workflows, and persistence code together where those responsibilities exist. Add a file when it gives a responsibility a clear home. Use explicit imports from the owning module for shared operations. [Project structure](https://github.com/zhanymkanov/fastapi-best-practices#project-structure) |
| **Keep request wiring at the HTTP boundary** | Use FastAPI dependencies for shared request-scoped wiring where it removes duplication. Resolve existing lifespan-managed components there and pass them explicitly to services. Keep Pydantic request and response schemas at the boundary, reuse the existing `ApiModel`, and preserve the current error envelope. The app factory remains responsible for lifecycle, middleware, and router registration. [Dependencies](https://github.com/zhanymkanov/fastapi-best-practices#dependencies) · [Pydantic](https://github.com/zhanymkanov/fastapi-best-practices#pydantic) |
| **Match route execution to the I/O client** | Keep handlers using the synchronous Firestore or HTTP client synchronous. Where an async handler must call a blocking client, offload that call explicitly. Keep provider refresh and rebuild execution in their existing Cloud Run jobs. [Async routes](https://github.com/zhanymkanov/fastapi-best-practices#async-routes) · [Background tasks](https://github.com/zhanymkanov/fastapi-best-practices#backgroundtasks-vs-a-real-task-queue) |
| **Give runtime settings an owner** | When a moved workflow reads environment variables, group those settings with the owning component and resolve them at app startup or job invocation. Preserve environment variable names, defaults, and whether a setting is required on the API or job entry point. [Settings by domain](https://github.com/zhanymkanov/fastapi-best-practices#decouple-pydantic-basesettings) |

For each slice, identify the owning feature, the entry points that call it, and the existing tests that verify the contract. Run affected HTTP tests through the app factory and worker tests through their existing entry points. Add focused coverage where the extracted boundary leaves a gap.
