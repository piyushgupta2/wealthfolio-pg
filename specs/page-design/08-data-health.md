# Data health

**Route** `/health`

Identify stale or missing valuation inputs and go straight to the relevant repair.

## Screen and behavior

- Summarize current FX, stocks and NAV effective times; flag source-level exceptions with text, severity and next step. Treat normal exchange closure and normal NAV lag as expected.
- List issue details and links to the relevant repair surface. Show when publication-dependent checks are pending and identify the latest complete valuation.
- Healthy state identifies checks performed, their data date, and the last successful check where those inputs exist. Unavailable data receives a distinct state.

## Acceptance checks

- A scheduled market closure is neutral. A source that misses its expected publication window is visibly overdue and offers a valid repair link.
- A pending rebuild cannot produce a misleading all-clear from an empty issue list.

## Data and implementation boundary

The current health route exposes issues and pending publication checks. Source summaries and deadline logic require confirmed observation timestamps, exchange calendars and fund/provider cadence.

[Shared design and behavior](shared.md)
