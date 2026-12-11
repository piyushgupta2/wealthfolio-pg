# Tasks: Wave 1 Owner Access, Accounts, and Settings

**Input**: [Specification](spec.md), [plan](plan.md), [research](research.md),
[data model](data-model.md), [HTTP contract](contracts/http.md), and [quickstart](quickstart.md).

## Phase 1: Setup

- [X] T001 Declare the Python 3.12 package, runtime and development dependencies in `apps/backend/pyproject.toml`.
- [X] T002 [P] Add the web-only Vite entry, output directory, and build command in `apps/frontend/vite.config.ts`, `apps/frontend/index.html`, and `apps/frontend/package.json`. Reuse shared styling without bundling the legacy root or addon entry.

## Phase 2: Foundation

- [X] T003 Wire the FastAPI factory, shared synchronous Firestore client lifespan, bounded timeout/retry settings, and safe error envelope in `apps/backend/src/wealthfolio_api/main.py`. Keep SDK failures out of response details and logs.
- [X] T004 [P] Implement same-origin request and error handling in `apps/frontend/src/adapters/web/python-workspace.ts`. Distinguish an expired/intercepted session from a successful save and preserve confirmed values on failure.

## Phase 3: User Story 1 — Open a private workspace (P1)

**Independent check**. The owner can open the accounts empty state and settings navigation. Anonymous, non-owner, and expired identities cannot read or change workspace data.

- [X] T005 [P] [US1] Implement verified [`OwnerIdentity.subject`](data-model.md), production rejection of local/emulator mode, and loopback-only local identity in `apps/backend/src/wealthfolio_api/auth.py`. Use the reference signed IAP verification path for IAP deployments and check the configured origin on mutations. Covers FR-001 and FR-002.
- [X] T006 [P] [US1] Build the private React shell, accounts empty state, settings link, unavailable view and sign-in retry behavior in `apps/frontend/src/features/workspace/main.tsx`. Keep unsaved input in memory during reauthentication. Covers FR-009.
- [X] T007 [US1] Apply the owner gate to HTML and every API route in `apps/backend/src/wealthfolio_api/main.py`. Wire the private SPA fallback and distinguish API/static 404s. Covers FR-001, FR-002 and FR-009.
- [X] T008 [US1] Add focused production and local boundary regression checks in `apps/backend/tests/test_owner_access.py`, asserting denied requests never reach Firestore. Covers SC-003.

## Phase 4: User Story 2 — Manage financial accounts (P2)

**Independent check**. Create two accounts, edit one, archive and restore it with the same ID, delete an empty account, and refuse deletion of a seeded dependent account.

- [X] T009 [US2] Define account request and response models in `apps/backend/src/wealthfolio_api/models.py` per [`FinancialAccount.id`, `FinancialAccount.name`, `FinancialAccount.account_type`, `FinancialAccount.currency`, `FinancialAccount.tracking_mode`, and `FinancialAccount.is_archived`](data-model.md). Expose the supported currency allowlist to the backend and keep it aligned with the UI. Covers FR-003 and FR-007.
- [X] T010 [US2] Implement bounded list, retry-safe create, edit, archive/restore and confirmed non-cascading deletion in `apps/backend/src/wealthfolio_api/store.py`. Preserve [`FinancialAccount.id`, `FinancialAccount.is_archived`, and `WorkspaceSettings.input_revision`](data-model.md) invariants and guard known dependent collections in the delete transaction. Covers FR-003 through FR-005 and FR-008.
- [X] T011 [US2] Expose the typed accounts routes from the [HTTP contract](contracts/http.md) in `apps/backend/src/wealthfolio_api/main.py`. Reject invalid cursor and confirmation values before writes and map dependency conflicts and Firestore failures. Covers FR-003 through FR-005 and FR-007, FR-008, and FR-010.
- [X] T012 [P] [US2] Implement account forms, active/archived lists, pagination, confirmation, and retry behavior in `apps/frontend/src/features/workspace/accounts.tsx`, mount the accounts view in `apps/frontend/src/features/workspace/main.tsx`, and add account requests to `apps/frontend/src/adapters/web/python-workspace.ts`. Reuse the create ID after an uncertain response. Covers SC-002 and the account part of SC-004.
- [X] T013 [US2] Add focused emulator integration checks for deletion and rejected account writes in `apps/backend/tests/test_workspace_store.py`, including a seeded dependent record and replay without a duplicate write. Covers FR-005 and FR-008.

## Phase 5: User Story 3 — Configure workspace conventions (P3)

**Independent check**. Save base currency and timezone, reload, and verify accounts retain their own currencies. Reject invalid settings without altering the saved pair.

- [X] T014 [US3] Implement settings models, singleton reads, and atomic saves in `apps/backend/src/wealthfolio_api/models.py` and `apps/backend/src/wealthfolio_api/store.py` per [`WorkspaceSettings.base_currency`, `WorkspaceSettings.timezone`, and `WorkspaceSettings.input_revision`](data-model.md). Covers FR-006 through FR-008.
- [X] T015 [US3] Expose the typed settings routes in `apps/backend/src/wealthfolio_api/main.py` and extend the focused integration checks in `apps/backend/tests/test_workspace_store.py` for valid persistence and invalid field rejection. Covers FR-006 through FR-008, FR-010 and SC-004.
- [X] T016 [P] [US3] Implement the workspace settings form in `apps/frontend/src/features/workspace/settings.tsx`, mount it in `apps/frontend/src/features/workspace/main.tsx`, and add its requests to `apps/frontend/src/adapters/web/python-workspace.ts`. Reuse the time-zone picker pattern and report invalid or failed saves with the prior values intact. Covers FR-006 through FR-008.

## Final phase: Verification

- [X] T017 Run the one browser smoke, focused Python regressions, Python-web build, frontend type check, and scoped RTL check documented in `specs/001-owner-accounts-settings/quickstart.md`. Covers SC-001 through SC-005.
- [ ] T018 Verify managed owner, anonymous, non-owner, expired-session, origin bypass, and free-tier acceptance on the selected host using `specs/001-owner-accounts-settings/quickstart.md`. This task gates live use and can remain pending after local delivery. Covers FR-001, FR-002, FR-010, SC-003 and SC-005.

## Dependencies and parallel opportunities

- T001 and T002 are independent. Complete setup before the foundation. T003 and T004 can then proceed in parallel.
- After the foundation, T005 (owner verification) and T006 (shell) can run in parallel. T007 integrates T005, and T008 checks the integrated boundary.
- After US1, T009–T011 (account backend) and T012 (account UI) can proceed in parallel using the HTTP contract. T013 follows the account backend.
- US3 uses the shared currency allowlist from T009, and its frontend adapter edits follow T012. Once the account slice lands, T014–T015 and T016 can proceed in parallel.
- T017 follows the three stories. T018 also requires a selected managed host and verified no-overage setup.

## Implementation strategy

The first internal milestone is the protected shell. Add account management and
preferences separately, verifying each with its independent check. The complete
local Wave 1 includes all three stories. Live access follows the deployment checks.
