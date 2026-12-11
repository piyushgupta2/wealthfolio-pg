# Implementation plan

Target the React frontend in `apps/frontend`. Reuse its existing components, React Query, FastAPI, and Firestore emulator. Use the existing seeded emulator and focused browser checks. No deployment.

## Architecture impact

Start with observed holdings. The current editor saves a full replacement before loading the selected date. Load the current snapshot and pass its Firestore update time as an optimistic precondition. Validate the precondition inside the existing write transaction. A first save can create an absent snapshot. Updates and deletes must match the reviewed version. Explicitly confirm clearing a snapshot. The SQLite migration still uses its existing write and duplicate checks. The change adds no collection or job. Verify compatibility with older records that lack an app-level version field, presence checks, stale updates and deletes, and revision behavior.

Then address portfolio scope and freshness, recorded holding labels and policy, privacy, account navigation, responsive and keyboard affordances, recoverable publication and health checks, and the planning workflow. Derive each screen from the existing backend contracts where possible. Use narrow, additive API changes where the UI needs facts such as account type or check completeness.

## Portfolio-wide Holdings

Use the same version-pinned account and holding pages as dashboard allocation. Exclude archived accounts and standalone assets. Return one row per canonical instrument with the accounts that hold it, signed quantity, published quote and base-currency market value. Unrealized gain uses published FX to translate local price gain or loss when price, FX and comparable basis are available. Historical FX gain remains outside this display. Keep unknown results empty. The table searches and sorts the bounded result locally. Account-scoped URLs continue to lead to positions, lots, disposals and snapshot editing.

### Architecture impact

This adds one read-only endpoint and no database collection, writes, or quote-provider calls. A cold read shares the existing allocation cache and its bound of 50 account summaries and two holdings pages per account. Verify reconciliation against published account positions and exercise search and sorting on desktop and mobile against the seeded emulator.

## Dashboard layout

Put the portfolio balance, investment gain, and date controls before the history chart. Show expandable account types and savings goal progress below. The chart keeps its Investments and Net worth scopes. The accounts section always lists the active published accounts.

### Architecture impact

The dashboard uses the existing planning settings read and the same published account balance as the Goals page to show funded progress. The dashboard needs no annual contribution report, persistence change, job, or additional market data provider request. Verify the selected period, account groups, and goal progress against the seeded emulator.

## Insights Performance and Income

Show separate Performance and Income views with a shared period selector. Place the effective range from the API beside the summary metrics and chart. Use the published return series and monthly income bars with cumulative income from the same months. Net worth keeps the indicative values and allocation.

### Architecture impact

All views use the same version-pinned performance request for a selected account scope and period. Saved views, quote refresh, and publication follow their existing paths. Income uses the monthly totals already in the response and leaves cumulative values unavailable after an unknown month. Verify period clamping, keeping the chart and figures in sync, and mobile and privacy behavior against the seeded emulator.

## Insights Allocation

Show account and asset-class breakdowns above a holdings treemap. Show signed and unavailable values in the breakdowns. Chart shares use known positive values, and the treemap uses published market value to size instrument tiles. Mask the graphics, amounts, and shares in privacy mode.

### Architecture impact

The view uses account summaries from the existing portfolio snapshot and the account IDs, asset classes, and instruments from the version-pinned overview. There are no new API calls, market fetches, or writes. The allocation view has a publication date and requires no chart-period query. Verify the aggregate values, saved-view scope, and privacy behavior against seeded Firestore.
