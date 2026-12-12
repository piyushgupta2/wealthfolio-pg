# Planning

**Route** `/goals`

Check allocation targets, savings goals and spending against published data.

## Screen and behavior

- Keep Allocation, Goals and limits, and Spending tabs. Allocation shows target, current and difference in percentage points. The rebalance worksheet identifies valuation date and rounding context.
- Goals and limits identifies the linked account, currency, amount and period of any annual limit. Spending shows the selected month, spend and budget using workspace timezone. Each tab has a direct empty-state action.
- Use explicit inputs and accessible field errors. Indicate whether a change is saved and which displayed figures are still awaiting publication.

## Acceptance checks

- Differences are shown in percentage points. Invalid allocation totals are flagged before saving.
- A linked goal or spending period always shows the currency and relevant account or month. Missing values do not appear as progress.

## Data and implementation boundary

Reuse existing planning endpoints and workspace timezone semantics. This design presents a worksheet without automatically placing orders or applying changes.

[Shared design and behavior](shared.md)
