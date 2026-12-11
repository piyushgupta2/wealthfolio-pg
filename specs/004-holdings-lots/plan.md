# Wave 4 architecture and reconciliation

The ledger writer materializes final cash for newly recorded trades. The
fold preserves existing final cash, reports missing historical amounts
and deals in decimal strings at persistence boundaries. The owner's
transaction stream folds in business-date order with stable timestamps and
same-day transfer ordering. Snapshot-tracked accounts take their positions,
cash and contributions from the latest applicable observation. Rebuilds use
historical prices and FX, with date-specific manual observations taking
precedence. Missing inputs produce an unavailable value with a diagnostic.

An explicit backend worker streams daily events and publishes account
summaries, open holdings and lots, disposals and monthly valuations. It
stages an entirely new version, then verifies the job claim and workspace
revision in the publication transaction. The browser pins its related queries
to the selected completed version. Cleanup preserves the current and previous
published versions and respects a one-day grace period for stale outputs.

The initial rebuild ceiling is 50 accounts, 200 instruments, 5,000 activities
per business day, 25,000 open lots per account, and about ten years of daily
valuations. A 10-account, ten-year rebuild stages around 1,200 monthly
valuation documents before summary and lot pages. Quote lookups are lazy
per asset or FX pair and cached within a month. A rebuild still reads the
ledger history and is run outside the web process. Measure the real source's
reads, writes, peak memory and wall time before enabling recurring execution.

Coverage includes atomic creation of supported paired transfers and conversions,
legacy observed snapshots, splits, capital adjustments, option expiry, short
opening and closing, and FIFO/LIFO/HIFO/moving-average relief. The shared
cash fixtures reconcile cash, contributions and gain. The spending fixture's
income metric belongs to the later spending slice. The interruption check
verifies that an input mutation during staging cannot replace the prior
publication. Wider parity for special historical event combinations remains to
be reconciled against representative data. [Local quickstart](quickstart.md)
