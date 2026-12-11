<!--
Sync Impact Report
- Version 1.0.0 → 1.1.0.
- Preserve the previous backend principles in apps/backend/CONSTITUTION.md.
- Add apps/frontend/CONSTITUTION.md and extend the Spec Kit gate to both apps.
- Keep the existing plan, spec, and task templates. Plans read this file at runtime.
- Follow-up TODOs: none.
-->

# Wealthfolio Workspace Constitution

## Core Principles

### I. One Owner and One Web Application

Keep the React and FastAPI apps in one repository with a same-origin API. The backend
owns authorization and Firestore access. Keep financial payloads and credentials out
of logs. Use the local emulator and isolated demo projects for development and checks.

### II. Contract Changes Cross Both Apps

The backend defines validated request and response contracts. React consumes them
through the typed API client. Update both implementations for a breaking change, and
describe the compatibility impact in the plan. Keep durable business rules in the
backend.

### III. Preserve Exact Data and Coherent Publication

Preserve exact decimals, missing values, and the distinction between timestamps and
calendar dates. Keep related reads pinned to one published version. Serve the last
complete publication while work is pending or fails. Keep user-entered overrides
ahead of provider data.

### IV. Accessible and Private User Workflows

Keep important controls keyboard accessible and usable at narrow widths. Make scope,
effective dates, and error states clear. Carry privacy behavior through charts,
tooltips, summaries, and accessible labels.

### V. Bound Cost and Verify Behavior

Start with the existing single-user deployment model. Reuse current services and
components. Justify material increases in database operations, background work, or
browser payload. Verify changes through normal entry points. Add focused regressions
for accounting, authorization, contracts, retries, and publication when existing
coverage would miss the failure.

## App Constitutions

- [Backend](../../apps/backend/CONSTITUTION.md) governs FastAPI, Firestore, accounting,
  and jobs. It retains the rules ratified for the original Python backend.
- [Frontend](../../apps/frontend/CONSTITUTION.md) governs React, browser data access,
  and shared UI changes that affect the app.
- Apply both constitutions to cross-app work. See [AGENTS.md](../../AGENTS.md) for
  repository working agreements and verification commands.

## Delivery and Verification

The Spec Kit Constitution Check must name the app rules affected by the change,
identify any cross-app contract or persistence boundary, and record how each changed
invariant will be verified. Apply shared rules throughout the plan and rerun the
check if the change expands. Record unverified behavior and any owner-approved
exception with its rationale.

## Governance

Amendments require owner approval and an impact review. Use MAJOR for incompatible
rule changes, MINOR for substantive additions, and PATCH for clarifications. Update
the amendment date for the affected constitution. The workspace constitution governs
cross-app policy and the app constitutions define domain-specific rules.

**Version**: 1.1.0 | **Ratified**: 2026-12-05 | **Last Amended**: 2026-12-12
