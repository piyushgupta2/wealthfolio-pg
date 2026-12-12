# Account detail

**Route** `/accounts/:id`

Review one account, its activity history and appropriate account-scoped actions.

## Screen and behavior

- Show account identity, status and currency plus a link to its holdings where available. When a value is shown, label its publication date and whether it is native or converted.
- Reuse the Activities ledger and detail panel for the fixed account. Keep date and type filters. Add activity is available only where the current account permits it.
- Show clear loading, unavailable, archived and empty states, plus a way to navigate back to Accounts.

## Acceptance checks

- Every transaction and action is scoped to the route account even after changing filters.
- Archived accounts remain viewable without edit actions. An unavailable account does not fall back to another account.

## Data and implementation boundary

Current entry point scopes the ledger. A value summary can be added only when a matching published account result is available.

[Shared design and behavior](shared.md)
