# AGENTS.md

Wealthfolio Web is a single-user React and FastAPI application with Firestore. Work from the repository root.

## Working agreements

- Resolve routine implementation decisions from nearby code. Flag material assumptions and ask when a decision changes scope, persisted data compatibility, or involves irreversible work.
- Prefer small readable changes. Preserve existing user changes and validate at API and persistence boundaries.
- Trace the actual route, service, and data flow before editing. Reuse existing APIs, jobs, and error handling.
- Preserve private access, publication versioning, and background job boundaries. Before adding a migration, persisted field, job, or retry, describe the failure it prevents.
- Keep secrets and financial data out of logs. Develop against the loopback Firestore emulator and isolated demo projects.
- Use `fix/`, `feat/`, or `chore/` branch names unless the user asks otherwise.

## Constitutions and agent tools

- Read the [workspace constitution](.specify/memory/constitution.md) and the
  [frontend](apps/frontend/CONSTITUTION.md) or [backend constitution](apps/backend/CONSTITUTION.md)
  before planning or changing that area. Use both for a shared API contract.
- Repository skills live in `.agents/skills`. The coding workflows cover debugging,
  code review, API contracts, and verification. Spec Kit and Ponytail remain available.
- Codex profiles in `.codex/agents` specialize in frontend, backend, and read-only review work.

## Frontend

- React routes are in `apps/frontend/src/App.tsx`. Workspace screens live in `apps/frontend/src/features/workspace/`. The FastAPI client is in `apps/frontend/src/api/`.
- Reuse components and formatting hooks from `packages/ui`. Use logical CSS properties for right-to-left layout.
- Run `pnpm install --frozen-lockfile`, then `pnpm check` and `pnpm build`. For visible changes exercise the affected screen on desktop and mobile, including right-to-left when relevant. Run `pnpm --filter frontend i18n:check` after translation changes.

## Backend

- The entry point is `wealthfolio_api.main:create_app`. Source, Firestore indexes, and integration tests live in `apps/backend`.
- Preserve published snapshots and the same-origin API boundary. Keep validation and state transitions in their owning modules.
- Test changes with `FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 python -m pytest apps/backend/tests`. The emulator-backed tests use separate demo projects.
- The [architecture](apps/backend/ARCHITECTURE.md) and [feature specs](specs) describe contracts and design decisions. See the [README](README.md) for local runtime commands.
