# Wave 6 implementation plan

Add standalone assets, lender-reported loan balances, optional asset links and dates for value updates. Support property, vehicle, collectibles, precious metals and other assets. Add repair links for missing tracking mode, stale values, missing holdings observations and missing quotes or FX. A value older than 90 calendar days is flagged for review.

## Architecture impact

Owner input writes one bounded `balanceSheet/{id}` document with a canonical currency and up to 180 dated values. Creation and valuation changes advance the workspace input revision atomically. The existing rebuild worker carries forward entered values and converts them at each historical date, then publishes one aggregate `balanceMonths/{YYYY-MM}` bucket per month. The standalone amount enters whole-portfolio net worth. Account scopes, allocation and investment returns continue to describe investment assets and cash. A required missing exchange rate leaves net worth unavailable for the affected day. Balances use the last entered point, and the health page flags aged points.

Check the synthetic linked property and loan, historical FX, previous publication integrity and warning clearance. The change adds no workers or provider calls. Manual values and loan balances require a rebuild to publish. Scheduled amortization, debt cash-flow integration and migration of existing alternative asset records require real use cases and data review. The initial SQLite port did not migrate standalone assets or loan metadata.
