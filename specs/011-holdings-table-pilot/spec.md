# Feature Specification — Frontend modularity and library reuse

**Created** 2026-12-12  
**Status** Ready for planning  
**Input** Organize Wealthfolio's frontend by feature, reuse installed libraries for recurring UI work, and retire verified unused code. Deliver Dashboard and Insights as the first feature slice, retain the Holdings table pilot, and measure Ledger before deciding whether to virtualize it.

## User Scenarios & Testing

Start with a reachability inventory for the affected areas, then deliver the Dashboard and Insights pilot. Holdings, Ledger and Planning, and the API contract pilot each have separate acceptance checks. Apply confirmed cleanup in focused changes.

### User Story 1 — Review and sort holdings (P2)

As the portfolio owner, I can search, sort, and review my published positions using the same Holdings screen on desktop and mobile. A maintainer can update the positions view through a shared table component and a single definition of its columns and sorting rules.

**Independent test** — Use a seeded published portfolio with multiple accounts, currencies, equal sort values, zero values, and missing prices. Compare desktop and mobile results and interactions against the existing screen.

1. **Given** a published portfolio, **when** I search or sort positions in either direction, **then** I see the same matching positions in the same order as before. The active sort and direction are announced or labelled as appropriate for the layout.
2. **Given** a Holdings URL with an existing account, search, or sort selection, **when** I open it, reload it, or navigate back to it, **then** the same selection and ordering are restored by the existing URL behavior.
3. **Given** positions with current, carried, or unavailable prices, **when** I review the table or mobile cards, **then** each position shows the same currency, valuation date or price status, and value as before. Zero remains distinct from unavailable.
4. **Given** privacy mode is active, **when** I inspect the desktop table or mobile cards, **then** masked quantities, prices, values, and returns are also masked in accessible labels and descriptions.
5. **Given** I use a keyboard, **when** I search, sort, or follow a holding's account link, **then** controls have visible focus, accessible names, and the expected destination.

### User Story 2 — Measure long Ledger lists (P4)

As a maintainer, I can decide whether Ledger virtualization is worth adopting from a reproducible profile of its existing activity list.

**Independent test** — Use a seeded account with enough activity to load several cursor pages, including repeated dates and varied row content. Repeat the same load-and-scroll sequence on desktop and mobile.

1. **Given** the initial page and at least four additional pages have loaded, **when** I profile scrolling and opening activity details on each viewport, **then** I can compare request counts, rendered row counts, and interaction or rendering timings across repeated runs.
2. **Given** the measurements, **when** I review the evidence, **then** I can identify whether delays come from network fetches or rendering and record a decision for a separate virtualization change if warranted.

### User Story 3 — Navigate portfolio reports across rebuilds (P1)

As the owner, I can move between Dashboard and Insights, change a report's supported scope or currency, and continue seeing coherent results as a new portfolio version is published. A maintainer can find each portfolio request and its cache rules under one feature.

**Independent test** — Open both existing routes with seeded data. Switch account or saved view, currency, benchmark, and period wherever supported. Trigger a rebuild and observe requests and results on both routes.

1. Equivalent reads share a request definition. Reads with distinct versions, scopes, currencies, date ranges, benchmarks, or other result-changing inputs remain distinct.
2. While a rebuild is queued or running, the previous complete data stays visible under the existing pending behavior. After publication, both routes pick up the current version. A stale-version response follows the existing recovery behavior.
3. Existing routes, lazy-loading behavior, privacy masking, formatting, polling, and empty or error states pass their parity checks. Balance Sheet and other existing consumers use shared portfolio queries when their requests are equivalent.

### User Story 4 — Maintain Ledger and Planning by workflow (P3)

As a maintainer, I can work on Ledger browsing, activity editing, and import, or on Planning allocation, goals, and spending, without navigating an unrelated screen's state and form logic.

**Independent test** — Browse and filter activities, edit an activity, retry an uncertain create, import a synthetic CSV, and change one setting in each Planning workflow.

1. Ledger retains cursor pagination, date grouping, selection, edit and import behavior, accessible focus, and its current refresh and invalidation behavior.
2. An uncertain activity create retains the original operation ID on retry. Decimal inputs retain their exact string representation and server field errors remain associated with the correct inputs.
3. Planning allocation, goals, and spending retain their current validation, saved values, and error and success reporting.

### User Story 5 — Maintain frontend contracts and imports (P5)

As a maintainer, I can update the Dashboard overview contract without maintaining a parallel response definition and can identify obsolete frontend files before moving them.

**Independent test** — Regenerate the pilot contract from the same backend schema twice and compare the generated types. Run reachability and import checks against active frontend entries and packaged UI exports.

1. The overview contract's generated types preserve amount strings, nullability, and aliases. Existing same-origin requests, session expiry, and error handling behave as before.
2. The supported check detects a stale generated contract and the import check rejects an example of a feature reaching into another feature's private code.
3. Cleanup removes only candidates with verified coverage of active imports, lazy routes, and relevant package entry points. The legacy activity table is a candidate until that verification passes.

### Edge Cases

- Holdings retains its existing loading, error, no-publication, no-positions, and no-search-match states.
- Missing values, equal sort values, mixed currencies, short positions, and carried prices follow existing display and ordering rules.
- Narrow and right-to-left layouts preserve the reading order and access to search, sorting, and account links.
- Adjacent Ledger pages can share an activity date. Profiling covers date groups that span pages and the existing detail focus behavior on mobile.

## Requirements

### Functional Requirements

| ID | Requirement | Acceptance coverage |
| --- | --- | --- |
| FR-001 | The desktop Holdings positions view MUST reuse the shared read-only table's presentation and sort-control behavior where compatible. The Holdings feature MUST own column definitions, financial comparisons, and position-specific rendering. | Story 1 |
| FR-002 | Holdings MUST preserve its current search, sort keys, default order, tie and missing-value ordering, account selection, and URL behavior. Desktop and mobile MUST use the same results for the same selection. | Story 1 |
| FR-003 | Holdings MUST preserve its publication scope, monetary displays, distinction between zero and unavailable, and the price-date and currency context visible to the owner. | Story 1 |
| FR-004 | The affected view MUST preserve privacy masking, keyboard access, named controls and links, and existing loading, error, and empty states. Verify desktop, mobile, and right-to-left layouts. | Story 1 and edge cases |
| FR-005 | Ledger profiling MUST use fixed synthetic data, document the device or browser profile and page count, and report request counts, rendered rows, and measured timings for the same interactions. Keep the existing pagination and selection behavior during profiling. | Story 2 |
| FR-006 | The Ledger profiling result MUST record whether rendering is a demonstrated bottleneck and the evidence for proceeding with, or deferring, a separate virtualization change. | Story 2 |
| FR-007 | Group the affected portfolio, Ledger, and Planning screens, query definitions, forms, and tests under their owning frontend feature. Keep route composition in the app shell. Keep generic UI, formatting, privacy, and HTTP transport at their existing shared boundaries or move them only to a clear shared owner. | Stories 3 and 4 |
| FR-008 | Shared portfolio query definitions MUST carry all result-changing inputs and own the publishing-related cache rules. Preserve equivalent request reuse, distinct cache identity for different inputs, existing polling cadence, and stale-version recovery. | Story 3 |
| FR-009 | Ledger and Planning MUST have separate workflow components and local form state. Reuse installed form tools where they replace duplicated logic and preserve server validation, field errors, exact amounts, and retry identity. | Story 4 |
| FR-010 | Inventory unused frontend code before refactoring it. Verify candidates against production entry points, lazy imports and published UI entry points before deleting them. Establish an automated import rule for the migrated feature boundaries. | Story 5 |
| FR-011 | Pilot generated request and response types for Dashboard overview using the existing backend contract. Provide an offline regeneration command and a drift check without changing the backend runtime or browser transport and error behavior. | Story 5 |

### Key Entities

- **Published position** — An instrument in the selected scope, with quantity, price, valuation currency, price date, and account links.
- **Holdings view selection** — The existing account, search, sort column, and sort direction used to display the positions.
- **Ledger profile** — A repeatable load-and-scroll scenario, its measured results, and the recommendation supported by those results.

- **Portfolio query identity** — The version and request inputs that determine whether two views may share a cached result.
- **Generated overview contract** — Frontend request and response types derived from the existing Dashboard overview contract.

## Success Criteria

### Measurable Outcomes

- **SC-001** — For the same seeded positions, desktop and mobile show the same matching rows and order as the baseline for every supported sort column and direction. Existing shared links restore the same view.
- **SC-002** — Every affected Holdings check passes on desktop and mobile, including keyboard operation, privacy masking, unavailable values, and empty and error states. Right-to-left checks preserve reading order and access to controls.
- **SC-003** — The Ledger decision cites at least three runs on each viewport at the same loaded page count. The record includes request counts, rendered row counts, timings, and whether rendering is a bottleneck.

- **SC-004** — Both dashboard routes pass the seeded scope, currency, rebuild, and stale-version scenarios. Request checks show no cache reuse across different inputs and no increased polling frequency.
- **SC-005** — Every listed Ledger and Planning workflow passes its parity check, including a retry of an uncertain activity create and a server field validation error.
- **SC-006** — Regenerating the overview contract twice produces identical output. The checks detect intentional contract drift and an invalid cross-feature import. Every removed file or dependency has reachability evidence, and the frontend check and production build pass.

## Assumptions

- Scope is frontend-only. Preserve existing route URLs, backend request and response formats, publication and financial rules, and shared UI public exports. This is a modularity refactor, with visual parity on affected screens. Validate desktop and mobile, and right-to-left where applicable.
- Use the existing React, React Router, Vite, and shared UI stack. Use TanStack Query `queryOptions` for portfolio queries, the existing TanStack Table-backed DataTable for the Holdings pilot, and installed React Hook Form and Zod where they replace recurring form code. Reuse existing shared table, formatting, chart, and accessible UI components.
- Use Knip for the reachability inventory, existing lint tooling for import rules, and `openapi-typescript` for the offline overview contract pilot. Expand generated contracts incrementally once the pilot passes. Preserve the existing production setting for API documentation.
- Ledger virtualization remains a follow-up decision. If the profile justifies it, evaluate the installed TanStack Virtual first and consider React Virtuoso if it removes substantial date grouping or measurement code. Use existing JavaScript and project utilities for routine transforms. Evaluate a targeted Lodash utility only if it would replace concrete, repeated logic.
- Use seeded synthetic data for parity and profiling. Keep published versions, account scope, and exact amounts as authoritative inputs.
