# Balance sheet

**Route** `/balance-sheet`

Understand which assets and liabilities make up published net worth and record manual items.

## Screen and behavior

- Show assets and liabilities with adherent sign conventions and subtotals. Put published net worth first with the effective publication date. Include cash, investments and debts using the same version when shown together.
- Expose Add asset or loan with name, category, currency, effective date and amount. Show existing item values and their valuation dates. Show pending publication after add or edit.
- Offer a link to Overview for the separate current estimate. For an empty manual balance sheet, explain how the first manual item will enter net worth.

## Acceptance checks

- On a common version, assets less liabilities equal the shown net worth. New manual entries appear with a clear pending status until included in a published calculation.
- Invalid date, currency, or amount displays field-level validation. The current published total stays visible during a failed rebuild.

## Data and implementation boundary

Current balance-sheet screen owns manual items. Composing a single balance statement may require joining published account summaries and manual values by version; avoid double counting.

[Shared design and behavior](shared.md)
