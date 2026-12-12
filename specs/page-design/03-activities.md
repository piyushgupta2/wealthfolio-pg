# Activities

**Route** `/activities`

Find, review and manage entries without clipping the ledger or its actions.

## Screen and behavior

- Use a date-grouped compact list, with account scope and an accessible filter panel for date, type and account status. Preserve Add activity and link to import with the selected account where appropriate.
- On wide screens open a transaction detail panel alongside the list. At narrow widths use a dialog or drawer. Place quantity, native price, fees, taxes and Edit/Delete controls inside details. Maintain selected row and return focus when closing.
- Show ledger writes immediately when confirmed and separately communicate that derived valuations may be pending. Preserve read-only archived entries and current validation.

## Acceptance checks

- At 390 px and 1440 px the primary action and selected row details remain reachable with no page-wide horizontal clipping.
- An archived activity cannot be edited. Failed edits leave the row unchanged and display a recoverable error.

## Data and implementation boundary

Reuse existing ledger APIs and account-scoped filters. The mock illustrates symbol search. Verify bounded server-side search support before implementing it across paginated entries.

[Shared design and behavior](shared.md)
