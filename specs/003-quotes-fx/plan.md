# Wave 3 quotes and exchange rates

## Architecture impact

The Python web server answers quote and history requests from Firestore only.
The owner can explicitly queue a refresh. A scheduled or manual invocation of
the same Python background command claims that work, contacts configured
providers, and stores responses. Existing ledger edits still commit separately.
Provider responses update quote groups independently of the accounting revision.
A changed completed daily close, exchange rate, or manual override advances the
revision for the future rebuild.

| Concern | Implemented boundary |
| --- | --- |
| Provider coverage | Twelve Data for configured NSE, BSE and US equity/ETF venues, AMFI for numeric INR scheme codes, Frankfurter for reference FX. |
| Cache | Four owner-scoped hash groups, separate latest provider observations and manual values, monthly daily-close and FX buckets. |
| Job safety | Queued and running claims coalesce. Lease token and expiry gate writes. The equity API credit ceiling is reserved before requests, and failed symbols leave their previous observations available. |
| History | Explicit Python backfill, one instrument or pair per run with up to 366 completed dates. The legacy SQLite reader imports manual observations in 50-row pages and refuses to overwrite differing owner values. |
| Frontend | Read-only polling of stored values and status, an explicit refresh action, daily history and editable date-specific overrides. |

The initial target discovery reads up to 201 account and 201 asset documents to
detect an oversized universe, plus the workspace, the job claim, and four cache
groups. With 10 accounts, 100 instruments and 94 scheduled starts this is roughly
11,000 discovery reads before transactions, status reads and browser traffic.
Provider credits are independent of Firestore quotas. Twelve Data batches reduce
HTTP calls and still consume a credit per symbol. Set the per-run and daily
limits from the chosen provider entitlement before using live accounts. The
daily cap defaults to zero. Weekend rules and the configured venue holidays
control scheduled fetches. Configure coverage, early closes, and publication
latency for the actual exchanges before relying on the schedule.
[Cloud Run scheduling](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)
· [Twelve Data batching](https://support.twelvedata.com/en/articles/5203360-batch-api-requests)
· [Frankfurter rates](https://frankfurter.dev/)
· [AMFI NAV](https://www.amfiindia.com/net-asset-value/nav-download)

The browser history endpoint accepts up to 366 days. Where provider price history
supports multiple adjustments, the equity adapter requests unadjusted daily
closes so the accounting engine can apply recorded splits exactly once.

Production deployment, live provider entitlements, venue holiday configuration
and real-data migration remain open. Local mode will use only supplied fixtures.
