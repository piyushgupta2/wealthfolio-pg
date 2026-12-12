# Personalized page redesign plan

## Scope and sequence

Implement the pages in the order in [README.md](README.md), starting with
[Overview](00-overview.md). Complete and verify each story before beginning
the next. Page specifications and [shared behavior](shared.md) are the
acceptance criteria. Existing features, including archived accounts, saved
views, imports, manual overrides and publication status, remain available.

## Technical context

The React frontend uses TanStack Query, the typed same-origin API client and
shared UI components. FastAPI owns financial calculations, authorization and
Firestore access. Published snapshots and daily performance are version
pinned. The latest overview combines stored observations with published
quantities and returns a timestamp range. Current performance series contain
daily net worth and TWR, but no intraday investment-gain series. The current
provider set and stored observation cadence must be reflected accurately.

## Constitution check

- Preserve one owner, same-origin access, exact financial representations and
  version-pinned reads. Validate additive API changes through FastAPI and the
  Firestore emulator, including older published data.
- Keep accounting and effective dates in the backend. Preserve the last
  complete publication during pending or failed jobs. The rebuild stages
  monthly display FX rates within each publication. This prevents later FX
  changes from altering historical values in the selected display currency.
  No new refresh job or retry is assumed by this plan.
- The existing quote refresh records a bounded five-minute sample of the
  investment accounts' indicative gain. This prevents the 1D chart from
  inventing a path between daily closes. Samples are pinned to the active
  publication, retained for at most two UTC days per active version, and
  written under the existing job claim. At five-minute cadence this adds up
  to 288 small writes per day, plus bounded reads and daily cleanup. Values
  describe the published account quantities and remain indicative when
  edits or source updates are pending.
- Use shared formatting and privacy components. Verify keyboard access,
  narrow viewport, chart descriptions and privacy masking.
- Run the repository frontend checks and emulator-backed backend tests for
  affected boundaries. Record any browser or infrastructure limitation.

## Overview design decisions

The requested estimate and complete valuation are distinct. A value is
unavailable if its inputs are incomplete. The 1D view defaults to the period
since the last complete valuation, as requested in the design discussion.
Without sufficient time-stamped history, the chart must show unavailable
instead of inventing points. The same applies to per-source freshness when
the observation or publication schedule is unknown. Portfolio XIRR is
since-inception. Verify and correct annualization and cash-flow timing in
the existing money-weighted return calculation before labeling it XIRR.

Before extending contracts, trace version selection, quote provenance,
external flows, FX and existing estimates. A new persisted observation series
would prevent loss of intraday history between refreshes, but its retention,
write cost and compatibility need explicit design and verification. A display
currency conversion needs rates at the effective valuation dates and cannot
silently reuse a current rate for historical gain or return.

## Validation

Use a seeded isolated Firestore emulator and the application's normal routes.
Run `pnpm install --frozen-lockfile`, `pnpm check`, `pnpm build` and
`FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 python -m pytest apps/backend/tests`
when the relevant dependencies are available. Exercise desktop and mobile,
including keyboard and privacy states. API changes require focused regression
coverage for missing values, publication version and mixed currencies.
