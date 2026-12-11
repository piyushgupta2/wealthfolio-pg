# Implementation Plan: Wave 1 Owner Access, Accounts, and Settings

**Branch**: `feat/python-backend` | **Date**: 2026-12-05 | **Spec**: [Wave 1 specification](spec.md)

## Summary

Deliver a private, same-origin React web shell for accounts and workspace settings. FastAPI verifies the managed owner identity before serving the shell or accessing Firestore. Wave 1 can be developed and exercised against the local emulator. Public deployment requires verification of the selected managed identity and free-tier setup.

## Technical Context

| Area | Design |
| --- | --- |
| Runtime | Python 3.12, FastAPI, Pydantic v2, one Uvicorn worker, synchronous Firestore server SDK and Google Auth for IAP verification if selected |
| Frontend | Existing React, Vite, React Router, query/form patterns, and shared UI components. Add a separate, small Python-web build entry and typed web adapter. |
| Storage | Firestore Standard via server credentials in production. Emulator with demo project and loopback-only listener in development. |
| Scale | One owner and workspace, 10 expected accounts, bounded account pages, no periodic requests or jobs in this wave |
| Verification | One browser smoke scenario and focused access and delete-guard regressions. Measure resource usage on the selected host before claiming the 1 GB target. |

## Constitution Check

| Principle | Before research | After design |
| --- | --- | --- |
| I. One owner, lightweight | Use one web service and workspace. | A dedicated build entry reuses UI without loading profiles, providers, native integrations, or addons. |
| II. Typed HTTP | Define a narrow accounts/settings contract. | Explicit response models, errors, and callers are documented in the [contract](contracts/http.md). |
| III. Bounded I/O | Use one shared client with finite operation budgets. | Lifespan owns the synchronous client, handlers use synchronous routes, queries and retries are bounded, and no jobs or polling are needed. |
| IV. Consistent data | Preserve stable IDs and atomically advance the revision for relevant writes. | [Firestore model](data-model.md) specifies transaction and deletion behavior. Calculations start in later waves. |
| V. Owner access | Gate private pages and data together. | Fail closed in production, isolate emulator mode, and check trusted origin on mutations. Managed access is a deployment acceptance check. |

## Architecture impact

The Python-web entry replaces the legacy profile-dependent path for this build. It serves only accounts and settings and uses a dedicated adapter under `src/adapters/web/`. The existing [app shell](../../apps/frontend/src/App.tsx), [account commands](https://github.com/piyushgupta2/wealthfolio-pg/blob/b48127f6d1e19f5cae222faf9698cfe4ac6904ea/apps/frontend/src/adapters/shared/accounts.ts), and [web command map](../../apps/frontend/src/adapters/web/core.ts) establish reusable UI behavior and naming. The Wave 1 adapter owns the narrower HTTP contract. Existing Rust and native build targets are outside this wave's delivery. The Python-web build runs without them.

FastAPI owns owner authorization, same-origin delivery, validation, and error mapping. Firestore repository functions own data and transactions. Direct navigation to an unsupported page shows an unavailable view with an accounts link. Unknown API routes and missing assets return HTTP 404. No job entry point is introduced.

## Project Structure

| Location | Responsibility |
| --- | --- |
| `apps/backend/pyproject.toml` | Python dependencies and development tooling |
| `apps/backend/src/wealthfolio_api/main.py` | App factory, client lifespan, routes, and SPA/static delivery |
| `apps/backend/src/wealthfolio_api/auth.py` | Managed owner verification and local-only access |
| `apps/backend/src/wealthfolio_api/models.py` | Typed HTTP models and validation |
| `apps/backend/src/wealthfolio_api/store.py` | Firestore reads and transactions |
| `apps/backend/tests/` | Focused Wave 1 regressions |
| `apps/frontend/vite.config.ts`, `apps/frontend/index.html` | Web-only entry and output in `dist` |
| `apps/frontend/src/features/workspace/` | Two-screen React shell and forms |
| `apps/frontend/src/adapters/web/python-workspace.ts` | Relative API calls for the new entry |

## Design and verification

- Phase 0 records technical decisions and deployment dependencies in [research.md](research.md).
- Phase 1 defines the [data model](data-model.md), [HTTP contract](contracts/http.md), and [validation runbook](quickstart.md).
- Phase 2 sequences delivery in [tasks.md](tasks.md). The first milestone is local-only. Live acceptance includes managed owner, non-owner and expired-session checks, plus free-tier verification for the chosen host and database.
