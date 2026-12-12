# Holdings

**Route** `/holdings` and `?account=…`

Scan positions, market values, gain/loss and the accounts holding each instrument.

## Screen and behavior

- Keep scope, search and sorting at the top. Use Position, Price/NAV, Value, Unrealized gain and Accounts as the main columns. Keep units and detailed data discoverable per row. Preserve the compact mobile list pattern.
- Show instrument currency and pricing date. Label held-as-of and valuation publication dates where they differ. Expose carried or missing prices with text. Show converted price only where both currency and conversion context can remain clear.
- Account drill-down stays linked to the chosen account. Preserve privacy and hide sensitive row values, tooltips and accessible labels when active.

## Acceptance checks

- A USD stock displays its native price with a USD label while portfolio values follow the dashboard currency where supported.
- Active scope and query state stay clear after a drill-down. Missing quotes never render as a zero price.

## Data and implementation boundary

Use the published holdings version for rows and quantities. An alternative display currency needs a consistent rate and timestamp for both converted values and sort context.

[Shared design and behavior](shared.md)
