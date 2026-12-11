# Copied frontend UI and UX quality review

Review date 11 December 2026. Scope is the Python-connected copy on port 8001. The initial audit findings precede the fixes. The visual reference comparison describes the updated preview.

## Evidence

- Chromium opened the populated dashboard and 11 primary and settings destinations against the Firestore emulator. The inspected route sweep produced no API errors or uncaught page errors.
- The audit exercised the balance toggle, account drill-down, populated activity table, keyboard entry, and a simulated expired rebuild. Responsive measurements were taken at 1440 × 900 and 320 × 640. The narrow-screen checks were in LTR. RTL, assistive technology, and other browser engines still need acceptance checks.
- The specs below apply to the copied frontend. Desktop and mobile layout work should reuse the existing Wealthfolio shell, navigation, and UI components.

## UX-01 · Privacy mode covers portfolio amounts · P1

**Reproduced.** Hide Balance masks the headline figure. Account and holding row amounts were unchanged after toggling it. The headline gain has the same issue in code. [Dashboard rendering](../../apps/frontend/src/pages/dashboard/portfolio-page.tsx#L93)

**Requirement.** Use one workspace-wide privacy preference for monetary amounts and position values shown on screen. Preserve it across route changes and reloads. Keep concealment presentation-only. It must never change stored values or portfolio calculations.

**Acceptance criteria**

- Enable privacy on Dashboard and open Insights, Holdings, and Activities. Headline balances, row amounts, gains and chart tooltips mask values. Revealing the figures restores the same values.
- Hidden monetary values are absent from accessible labels, tooltip text, and chart data tables. Navigation and nonfinancial labels remain available.
- The toggle has an accessible name that describes the next action. It is usable by keyboard and on touch screens.

## UX-02 · Portfolio scope, period and freshness are explicit · P1

**Reproduced.** Investments includes active cash and credit-card accounts. The headline uses indicative values, the chart and gain use published data, and the headings give neither date nor period. Insights opens with a Dashboard heading. [Dashboard query and rendering](../../apps/frontend/src/pages/dashboard/portfolio-page.tsx#L23) · [Insights route](../../apps/frontend/src/App.tsx#L149)

**Requirement.** Define Investments as investment accounts, including cash held in those accounts. Define Net worth as active financial accounts plus standalone assets less liabilities. Make the scope visible and use one publication version per view. Call out indicative updates separately from the published close. Make Insights the destination for detailed returns, income and saved views.

**Acceptance criteria**

- A fixture with securities, checking, credit-card debt and a property/loan pair reconciles both views to backend totals. The investment view excludes checking, card and standalone records. The net-worth view includes them with the correct signs.
- Show the published as-of date and the selected chart period. Add at least 1M, 1Y and All. Changing the period updates the chart and its associated gain or return together.
- Missing valuation points render as gaps and unavailable totals have a reason. A missing or pruned version recovers to the latest complete version without silently substituting zero.
- Insights has its own page title and visible heading. Users can distinguish its purpose from the Dashboard without comparing the two pages.

## UX-03 · Account drill-down preserves context · P1

**Reproduced.** The Dashboard links to an account-specific URL, then shows a generic Activities heading. The account picker can switch to a different account while the URL stays on the first account. Reload returns to the first account. [Account route](../../apps/frontend/src/App.tsx#L56) · [Ledger account selector](../../apps/frontend/src/features/workspace/ledger.tsx#L449)

**Requirement.** Make the route authoritative for an account detail page. Label the account and expose its currency and archived state. Keep workspace-wide activity browsing accessible separately. Use an account-specific target when linking to import or holdings.

**Acceptance criteria**

- Open account A from Dashboard. The title identifies A, and create, edit and import start with A as the visible target.
- Switching to account B either navigates to B's URL or is available only in the workspace-wide Activities view. Reload and Back restore the account implied by the URL. Invalid and archived links never silently switch to another account.
- A record cannot be saved against a different account after switching scope or closing an editor. Verify with two distinct demo accounts and compare the stored account IDs.

## UX-04 · Mobile and keyboard paths can reach core actions · P2

**Measured.** At 320 × 640, the mobile link grid consumes 173 px and the chart starts at y=455 px. The populated activity table scrolls across 1,240 px in a 244 px container. The copied shell exposes neither a main landmark nor a skip link. The browser requested bundled logos for GOOGL, MSFT and NVDA from paths returning 404. [Copied shell](../../apps/frontend/src/App.tsx#L125) · [Copy build configuration](../../apps/frontend/vite.config.ts#L9)

**Requirement.** Give mobile users a compact primary navigation and a labelled overflow menu for secondary destinations. Use a mobile activity-row presentation with date, type, instrument, amount and actions visible or discoverable in an expandable row. Retain the desktop table.

**Acceptance criteria**

- At 320, 390 and 768 CSS pixels, including RTL, the page fits horizontally and navigation consumes no more than 96 px at default text size. On the 320 × 640 populated dashboard the headline and a meaningful portion of the chart fit in the first viewport.
- At 320 px, the latest activity and its edit action can be reached without horizontal scrolling. Date and account filters remain keyboard accessible and their focus is visible.
- The first Tab stop is a visible-on-focus skip link that moves focus to a single named main region. Active navigation is announced. Controls meet the WCAG 2.2 minimum target-size criterion or its spacing exception.
- Known bundled logos load from the chosen frontend build. Unknown symbols show initials without a broken image or repeated failing requests. [WCAG Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow) · [WCAG Bypass Blocks](https://www.w3.org/WAI/WCAG22/Understanding/bypass-blocks.html) · [WCAG Target Size](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html)

## UX-05 · Calculation failures and checks lead to recovery · P2

**Reproduced by simulation.** An expired rebuild leaves the retry button enabled but shows no timeout or recovery message. Code review also found that Data Health can display “No issues found” while the backend has skipped publication-dependent checks. Most repair links open a generic destination without the affected record selected. [Dashboard job status](../../apps/frontend/src/pages/dashboard/portfolio-page.tsx#L104) · [Health checks and repair paths](../../apps/backend/src/wealthfolio_api/health_routes.py#L27)

**Requirement.** Display queued, running, completed, failed, and expired rebuilds in a stable status area. Keep the previous complete portfolio visible during recovery. Data Health must distinguish completed checks, pending checks, and confirmed issues.

**Acceptance criteria**

- Simulate expired and failed rebuilds. The previous complete figures remain, a status explains what happened, and one retry requeues work. Completion announces that new data is available and refreshes the affected views.
- With unpublished changes, Data Health describes which checks are pending. It reports a clean result only once all applicable checks pass.
- A missing price or holdings observation opens the affected record or highlights the actionable field. Repair a seeded issue, publish, then confirm the warning clears.

## UX-06 · Insights shows the period it can actually analyze · P2

**Reproduced on `/insights`.** The page is headed “Dashboard.” Choosing 5 years requested history from 11 December 2021, while the returned series covered 3 April to 11 December 2026. The picker still says “5 years,” and the chart and return figures do not show the effective period. The backend supplies the clamped start and end dates. [Insights period and chart](../../apps/frontend/src/features/workspace/dashboard.tsx#L157) · [Backend range calculation](../../apps/backend/src/wealthfolio_api/dashboard_routes.py#L144)

**Acceptance criteria**

- The heading and document title identify Insights. Keep the requested period accessible and show the actual start and end next to the chart and returns. Explain when the available history is shorter than the requested period.
- For the seeded portfolio, selecting 5 years displays the available period beginning 3 April 2026. Changing scope or period updates the chart, figures, and effective dates together. If history is unavailable, explain why and retain the selected period.

## UX-07 · Holdings protects snapshots and identifies positions · P1

**Reproduced on `/holdings`.** Open lots and Disposals display instrument UUIDs where a ticker would identify the position. The account's positions are below the portfolio-event form. After a simulated successful cost-basis update, the selector returns to “Choose a method” and never shows the saved method. [Position rows](../../apps/frontend/src/features/workspace/holdings.tsx#L19) · [Cost-basis selector](../../apps/frontend/src/features/workspace/holdings.tsx#L336)

**Data-loss risk reproduced with a simulated write.** Pressing Save on an existing date sent empty positions and balances before the browser fetched the observation. The API treats the request as a full replacement. The browser intercepted the write, so the audit preserved workspace data. [Observation editor](../../apps/frontend/src/features/workspace/holdings.tsx#L89) · [Observation write](../../apps/backend/src/wealthfolio_api/portfolio_routes.py#L102)

**Acceptance criteria**

- Selecting an observed account and date distinguishes loading, existing, new, and lookup-failed states. Save stays disabled until the app knows which state applies. Opening an existing date and pressing Save without loading or editing cannot erase positions or balances.
- Saving edits uses the version of the selected snapshot the user reviewed. A stale edit prompts reload instead of replacing a newer snapshot. Intentionally clearing an existing snapshot requires an explicit action.
- Positions, Open lots, and Disposals consistently identify GOOGL, TSLA, MSFT, and NVDA by ticker. Disposals distinguish acquired and sold dates. Keep read-only positions visible above optional portfolio-event controls.
- The current cost-basis method appears on open and reload. After an update, show the saved method and whether a rebuild is required for it to affect published values.

## UX-08 · Goals opens the goal workflow and explains invalid inputs · P2

**Reproduced on `/goals`.** Direct navigation opens Allocation targets. Selecting Goals and limits leaves the URL unchanged, and reload returns to Allocation. The allocation form rejects a 99% total with “Check the submitted values” and gives no indication that the total is one percentage point short. [Planning section state](../../apps/frontend/src/features/workspace/planning.tsx#L23) · [Allocation form](../../apps/frontend/src/features/workspace/planning.tsx#L94) · [Target validation](../../apps/backend/src/wealthfolio_api/planning_routes.py#L30)

**Acceptance criteria**

- Opening `/goals` shows Goals and limits. Allocation, Goals and limits, and Spending have addressable URLs or query parameters. Reload and Back restore the selected section.
- Allocation shows the current total and explains what is needed to reach 100%. A 99% total stays editable with the reason beside the fields. Valid weights totaling exactly 100% save. Clearing all weights remains a supported action.
- Goal-form validation identifies the affected field for an invalid amount or missing account and preserves other inputs. Failed or invalid requests leave saved data unchanged.

## Delivery sequence

Start with privacy, portfolio semantics, and holdings snapshot safety. Then address account context, holdings labels and policy visibility, the Insights period, and Goals navigation and validation. Follow with mobile and keyboard navigation and recovery states. Verify one focused scenario per spec using seeded, empty, or simulated stale workspaces as appropriate. Keep provider refresh, persistence architecture and deployment outside this work unless an acceptance criterion requires a narrow API contract change.

## Visual reference comparison

Reference is the in-app UI shown in the [checked-in screenshot montage](../../apps/frontend/public/screenshot.webp). The comparison uses the updated copied frontend with the same local demo dataset across its screens. Use the screenshot for visual hierarchy and component placement. The device frames, marketing copy, and reference portfolio values belong to the montage.

| Area | Reference | Current deviation | Suggested follow-up |
| --- | --- | --- | --- |
| Dashboard | Balance, gain and selected period form one compact block. The chart leads into grouped account cards and a saving-goal panel. | Status text and controls sit above the chart. Gain is far from the headline value on wide screens. Accounts are a flat list and the second panel is Top holdings. | Put period, gain and balance together. Place the chart immediately below. Use grouped account rows and show the saved goal beside them when a goal exists. |
| Holdings | Portfolio-wide, searchable positions table with logos, share count, price, market value and gain/loss. The mobile reference uses compact cards. | The account-first list was replaced with searchable, sortable portfolio-wide positions and compact mobile cards. The current price and unrealized gain are calculated from the published snapshot. | Keep account-specific lots, cost-basis policy, and snapshot editing as drill-downs. Daily market moves and total realized-plus-unrealized gain/loss remain outside this view. |
| Exposure | Allocation cards, cash balances, a composition heatmap, and sector bars are visible at a glance. | Insights has an allocation list by instrument or asset class. It has no dedicated exposure view, portfolio heatmap, or currency, account, country or sector cards. | Start with existing cash, account and asset-class data in compact cards. Add other visuals only after the API exposes the required classifications and valuations. |
| Performance | Date-range controls and comparison chips sit beside a multi-series chart. Return, volatility and drawdown are summarized above the chart. | Insights uses a dropdown and a single return series. A saved benchmark contributes a period figure. The UI has no overlay or risk-statistic cards. | Reuse the original performance layout. Add a benchmark line and risk statistics only once both series and metrics can be computed consistently for the same period. |
| Income | Period totals and a monthly bar chart sit beside a source breakdown. | Income is a switch inside Insights and currently uses a single area chart and shared statistics. It lacks monthly versus cumulative series and dividend-source ranking. | Make Income a distinct view inside Insights. Start with monthly bars and a period total from published data. Add cumulative values and source ranking when the data is available. |
| Mobile shell and goals | A compact bottom dock leaves the top of the phone free for content. Saving Goals appears as compact progress bars on Dashboard. | The updated mobile web app uses a compact top bar with a More menu. Goals has its own route and form, but progress is not surfaced on Dashboard. | Prefer a responsive bottom dock if matching the reference on phones. Reuse the progress presentation for the existing single goal. The montage does not show a standalone Goals editor, so its form layout needs separate design criteria. |

The Dashboard layout groups balance, investment gain, and the effective date range above the chart. Below the chart it shows expandable account types and progress for the existing linked savings goal. The accounts section summarizes all active accounts while the chart retains its selected scope.

Insights now has separate Performance and Income views with a shared period selector. The effective start and end from the published response describe the chart and its metrics. Income shows monthly bars and a cumulative line for months with continuous published data.

The Insights Allocation view shows the published date, account and asset-class breakdowns, and a market-value holdings treemap. Its tables retain signed and unavailable values, and privacy mode masks amounts, shares, and charts.

For visual acceptance, compare populated Dashboard, Holdings, Performance and Income at desktop and phone widths in light and dark mode. Use the same synthetic data and date range across captures. Check that responsive reflow, keyboard navigation, privacy masking and the published-versus-indicative distinction remain intact.
