# Overview

**Route** `/` and `/dashboard`

Check current wealth, what moved, and which data needs attention.

## Screen and behavior

- Use a two-column dark layout. Show estimated net worth above the last complete valuation, its timestamp, and the signed difference. On the right show the chart. Account groups follow the two columns.
- Show FX, stock, and fund NAV timestamps without requiring a click. Mark expected market closure and normal publication lag as routine. Flag overdue observations with text and a Data health link.
- Start on Investment gain and 1D. Offer Net worth and these ranges in order: 1D, 1W, 1M, 3M, 6M, YTD, 1Y, 2Y, All. Display the requested gain period separately from movement since the last complete valuation. Keep portfolio XIRR secondary with its measurement period visible.
- Apply the INR/USD view selector to all monetary figures and chart axes on the screen. Format INR with Indian digit grouping. Render explicit unavailable or partial states when estimates, conversion, XIRR, or history cannot be computed.

## Acceptance checks

- Fresh FX plus closed stocks plus an on-time prior NAV yields three visible timestamps and no overdue warning. A missed expected NAV window yields an amber text warning.
- The default 1D Investment gain view excludes external flows. The same transactions can change total wealth without counting as investment gain.
- Currency switching updates estimates, published values, account totals and axis labels together. A missing conversion rate yields unavailable instead of zero.

## Data and implementation boundary

Reuse the versioned portfolio snapshot and stored observations. Confirm the availability and provenance of intraday FX and investment-gain samples before plotting 1D. The repository describes daily historical prices and FX and latest stored observations. Define the 1D boundary, confirm gain semantics, and agree an XIRR period before implementation.

[Shared design and behavior](shared.md)
