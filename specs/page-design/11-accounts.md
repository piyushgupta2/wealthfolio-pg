# Accounts

**Route** `/settings/accounts` and `/accounts`

Maintain the accounts that feed portfolio reporting and reach an account’s details.

## Screen and behavior

- List active and archived accounts with name, type, native currency, state and a details affordance. Show Add account above the list.
- Use existing account editing and tracking-mode rules. Make archive and restore explicit and show the implications for active portfolio scope.
- Distinguish an empty state from a failed request. Keep selected status after a successful edit.

## Acceptance checks

- Account selection opens the correct detail route and currency. Archived entries appear under Archived and still open.
- Failed updates preserve the prior state and offer a retry. Existing account history remains available through archival.

## Data and implementation boundary

Reuse account APIs and existing compatibility rules for account type, tracking mode, native currency and archived state.

[Shared design and behavior](shared.md)
