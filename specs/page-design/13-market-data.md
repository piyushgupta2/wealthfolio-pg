# Market data

**Route** `/settings/market-data` and `/markets`

Inspect stored price or FX observations, refresh them, and manage overrides when necessary.

## Screen and behavior

- Show current refresh status and an explicit Refresh market data action. Let the user choose an instrument price or FX pair and see the latest stored value, effective date and source.
- Use a bounded history view with date, value, source and override status. Keep manual override date and value in a distinct region with a clear save and remove operation.
- Explain the distinction between refreshing observations and rebuilding the portfolio. Continue showing stored values during refresh or failure.

## Acceptance checks

- An accepted refresh displays progress and final counts without hiding existing data. A provider failure surfaces an actionable error.
- A saved manual override is distinguished from provider data. Removing it recomputes the visible effective source according to existing precedence.

## Data and implementation boundary

Reuse the existing market refresh job and series read/override APIs. Do not imply live coverage or request additional provider traffic on every screen load.

[Shared design and behavior](shared.md)
