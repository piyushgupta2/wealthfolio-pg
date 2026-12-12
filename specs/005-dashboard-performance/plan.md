# Wave 5 dashboard and performance

The dashboard reads the immutable portfolio version selected by the published
head. Its history, return, income, benchmark and allocation requests remain
pinned to that version. The status query refreshes the head when another
worker publishes. The latest-price estimate is separate, uses stored market
marks and timestamp ranges, and identifies fallback to published values.

Daily projection rows contain dated external flows in base currency, paired
transfer counterparts, carried in-transit value, and daily income and
realized gain. Cash flows are translated on their own dates. An internal
transfer adjusts returns according to account scope. When matching accounts
are selected, the transfer is excluded from external flows and a cross-day
settlement carries its outgoing mark until receipt. If an input is unavailable,
the affected return is unavailable. Published records from older releases
need one rebuild to provide dated flows and monthly income.

The selected period's net gain deducts external flows. The daily time-weighted
chain adds inflows to opening capital and adds outflows to closing value.
The bounded money-weighted calculation solves the same dated-flow convention.
Period and annualized returns require a unique positive growth root. A single
coefficient sign change establishes uniqueness directly. When more sign changes
are present, SymPy isolates the roots of the exact rational polynomial up to
degree 256 after reducing equally spaced dates. The API reports an unavailable
return when it cannot establish uniqueness within that budget.
Since-inception reporting includes the first funded day's return. Saved views
store an account set and an optional price benchmark. The benchmark measures
price movement over the same opening and closing dates as the portfolio.
An inception comparison uses the close before the first replay day. The
publication stages that close alongside the benchmark history. When an
endpoint price is missing, the benchmark return is unavailable. The result
does not reinvest dividends. [Existing time-weighted method](https://github.com/piyushgupta2/wealthfolio-pg/blob/b48127f6d1e19f5cae222faf9698cfe4ac6904ea/crates/portfolio-engine/src/measure/twr.rs)
· [Existing money-weighted method](https://github.com/piyushgupta2/wealthfolio-pg/blob/b48127f6d1e19f5cae222faf9698cfe4ac6904ea/crates/portfolio-engine/src/measure/money_weighted.rs)

The endpoint reads at most one monthly valuation document per account per
requested month and reduces the chart to 240 points, preserving gaps. The
web process caches up to four immutable allocation inputs by version and
account set. It still reads the published head and latest quote groups for
each refresh. The chart library is loaded only after a chart is needed.

## Local measurements

| Synthetic check | Result |
| --- | --- |
| Fixture | 10 accounts, 100 instruments, ten years, 1,300 ledger rows and 12,000 monthly price buckets |
| Full rebuild | 29.1 seconds wall time and 83.9 MiB peak worker RSS, with the Firestore emulator in a separate process |
| Dashboard HTTP | Snapshot 44 ms. Overview 19 ms cold and 4 ms median warm across eight requests. One-year performance 129 ms median across three requests. Ten-year performance 1,006 ms for one request with 240 chart points. |
| Reconciliation | USD 107,140 closing value, USD 100,000 in external contributions, and USD 5,950 investment income |

These are laptop and loopback measurements using sparse monthly observations.
They do not establish performance on a small production instance. Actual
Firestore index reads, live provider costs, and full-history reconciliation
remain cutover checks. [Local acceptance](quickstart.md)
