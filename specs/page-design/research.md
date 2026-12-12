# Overview data research

## Existing inputs

- `GET /portfolio/snapshot` selects a published version and exposes account
  summaries, the effective date, publication time and pending status.
- `GET /dashboard/overview` reads that version and the latest stored market
  points. Its indicative value covers selected account holdings and cash. It
  separately exposes published standalone balance-sheet value. If latest
  quotes or FX are missing, it can fall back to published values and add notes.
  The two timestamp fields are the minimum and maximum among used live inputs,
  rather than a per-source freshness breakdown.
- `GET /dashboard/performance` reads daily published projections. It computes
  gain after external flows and a dated-flow money-weighted return. Its series
  has daily net worth and time-weighted return, without cumulative gain points.
  Its money-weighted result applies to the requested dates. Since-inception
  XIRR requires a separate request starting at the snapshot's first date and
  verification of annualization and cash-flow timing. In particular, the
  single-term shortcut returns the total holding-period return without
  annualizing it, so the existing result cannot always be labeled XIRR.
- Market history stores daily observations in monthly buckets. The latest
  endpoint returns observation time and source for each stored point. This
  data does not establish an intraday history of values or flows.
- The configured Frankfurter adapter provides daily reference FX and creates
  a midnight timestamp from the published date. It does not provide a
  real-time FX observation. A displayed timestamp must retain that provenance.
  [Frankfurter rates](https://frankfurter.dev/)
- Twelve Data documents a timestamped real-time exchange-rate endpoint with a
  per-symbol credit cost. An optional provider integration reserves a separate
  FX credit before each request, preserves Frankfurter reference history and
  falls back to stored observations if the intraday provider is unavailable.
  The API key and job cadence must be configured for live data. The emulator
  checks use synthetic responses.
  [Twelve Data exchange-rate documentation](https://twelvedata.com/docs/currencies/exchange-rate)
- The overview now returns whole-scope estimated and published net worth,
  movement, and per-category source-date coverage. Dated-flow XIRR is
  calculated only when explicitly requested; schedules with multiple sign
  changes return unavailable rather than selecting an arbitrary root.

## Display-currency boundary

The published account and performance rows are denominated in the workspace
base currency. Converting a historical gain with today's FX rate would alter
the meaning of external flows and hide currency returns. A complete switch
requires the FX rate effective on every published valuation and flow date,
including the opening and ending values. Those rates must be tied to the same
publication as the derived rows so corrections cannot silently change a
previously published result.

Each new publication stages one unindexed display-rate document per month,
containing both INR and USD rates derived from the rebuild's historical
observations. A ten-year rebuild therefore adds at most 121 monthly documents,
plus bounded reads for the required FX series. Daily valuations and flows use
their own published rate when a display currency is requested. Old
publications without those documents return unavailable converted history.
The estimated value uses the latest stored rate, falling back to the
published rate with a visible note. Obsolete-version cleanup includes the new
collection. Emulator tests cover conversion, missing legacy rates and cleanup.
The existing market refresh now includes INR and USD in its requested FX
currencies even if no asset uses them. This prevents a display-only pair from
remaining absent. It adds at most two rates to the existing provider batch,
or one provider request per due refresh when no other FX pair was needed.
Historical gaps still need a backfill before the next rebuild.

## Implications

The 1D chart samples the existing quote-refresh job's estimate for published
investment-account quantities. It excludes later unprocessed ledger changes,
and identifies pending publication separately. Samples use the last complete
valuation as their baseline, preserve missing currency values and expire after
the current and previous UTC day. FX observation timestamps are shown for the
timestamped provider, while reference rates retain their published dates.
Stock and eligible INR NAV status follows the existing venue schedule and
configured holiday list. Unrecognized instruments remain unknown. Missing
holiday configuration can make a holiday appear overdue, so deployment must
provide the relevant exchange holidays.
# Holdings publication provenance

The existing holdings projection retained the closing native unit price but not
its observation date. Rebuilds now retain `price_day` alongside that price so
the screen can identify carried prices without reading a newer market quote.
Old publications remain readable and report the date as unavailable. The
holdings endpoint accepts an optional account ID and applies it before
aggregation; absent that parameter it retains its existing all-active-account
behavior. Values and price-sort keys remain in the publication's base currency;
the Overview display-currency switch does not change this screen.

