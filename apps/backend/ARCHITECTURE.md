# Wealthfolio Python backend architecture

Status: proposed design. The source baseline is `b48127f6d`. This document defines the target and the order for validating it.

## Scope and goals

- Build a private, browser-only app for one owner with one workspace and multiple financial accounts. Named views over groups of accounts are still a selectable feature.
- Keep React and replace the application backend with Python. FastAPI and Pydantic v2 are the API stack. Compiled third-party dependencies are acceptable. Accounting, providers, jobs, and migration tooling are application-owned Python code.
- Use Firestore Standard for financial data, calculated views, and market-price caching. Size the first release for a host comparable to a 1 GB shared-CPU VM.
- Exclude native apps, profiles and profile locks, Wealthfolio Connect broker sync (E1), device sync (E2), addons (E5), user-facing data exports (E6), and in-app backup and restore (E7). CSV activity import and a one-time migration from a selected SQLite workspace are separate workflows and remain in scope.
- Start with a proposed first release of accounts, ledger and CSV import, prices and FX, holdings and lots, net worth, and core returns. Confirm the exact cut before Wave 1. Later waves list the remaining feature candidates.

## Runtime architecture

```mermaid
flowchart LR
    Browser[React browser app] -->|Authenticated HTTPS| Web[FastAPI and prebuilt React files]
    Web -->|Read and write| DB[(Firestore Standard)]
    Timer[Cloud Scheduler] --> Refresh[Cloud Run quote refresh job]
    Web -->|Queue on-demand refresh| Refresh
    Web -->|Request heavy work| Job[Python batch command]
    Refresh --> Providers[Market-data providers]
    Refresh -->|Latest prices and finalized closes| DB
    Job -->|Read inputs and publish results| DB
```

| Component | Responsibility |
| --- | --- |
| React and Vite | Present the portfolio and call relative `/api/v1` endpoints through the existing web adapter pattern. Build the frontend outside the target server. |
| FastAPI and one Uvicorn worker | Validate requests, authorize the owner, serve the built frontend when co-hosted, and expose ledger and read-model APIs. Keep heavy portfolio computation off the HTTP request path. |
| Python domain services | Validate ledger changes, calculate positions, lots, valuations, and returns, and decide how provider data affects the portfolio. Use `Decimal` with explicit precision and rounding. |
| Firestore repositories | Own document paths, query indexes, transaction boundaries, cursor handling, and mapping between documents and domain objects. |
| Python job commands | Run bounded quote refreshes, historical backfills, rebuilds, or migration using the same domain services and repositories as FastAPI. |

Use same-origin HTTPS for React and `/api/v1`. Serve Vite's hashed assets as static files and return `index.html` for React routes such as `/holdings`. Unknown API paths and missing static assets return their own 404 responses. The single-owner React app calls the relative API prefix, and FastAPI serves the completed build. [App shell](../frontend/src/App.tsx) · [API client](../frontend/src/api/workspace.ts) · [Vite configuration](../frontend/vite.config.ts) · [SPA fallback](src/wealthfolio_api/main.py)

Use a single owner identity. The proposed default is managed authentication at the deployment boundary and a local-only identity in development. The server verifies or trusts the owner identity only through the protected entry point. FastAPI and batch jobs use server credentials and Application Default Credentials for Firestore. The browser uses the web session and calls FastAPI. Restrict database access to the server identities, since the server SDK uses IAM. Keep provider credentials outside portfolio documents, with Secret Manager as a GCP deployment option. [Firestore server SDK permissions](https://firebase.google.com/docs/firestore/security/iam) · [Cloud Run service identity](https://docs.cloud.google.com/run/docs/securing/service-identity)

### Backend code ownership

- [Market data](src/wealthfolio_api/market_data) owns provider adapters, refresh policy, and quote storage. The market job command sets up Firestore and supplies intraday reporting to the refresh workflow.
- [Portfolio](src/wealthfolio_api/portfolio) owns rebuild inputs, pure valuation and accounting, and snapshot staging and publication. Published reads are shared by reporting, planning, and the assistant.
- [Reporting](src/wealthfolio_api/reporting) owns dashboard responses and intraday samples. The routes and workers call shared backend operations directly.
- [Job claims](src/wealthfolio_api/jobs.py) and [job dispatch](src/wealthfolio_api/job_dispatch.py) implement the execution contract shared by refresh and rebuild.

## Firestore schema

Use `portfolios/main` as the fixed workspace root. IDs are opaque or deterministically derived from stable source identifiers. Store amounts, quantities, quotes, and rates as canonical decimal strings. Use UTC timestamps for instants and an explicit `YYYY-MM-DD` key for valuation and trading days. Retain source and override fields where they affect accounting, even when their original integration is outside scope.

| Path | Shape and access pattern |
| --- | --- |
| `portfolios/main` | Workspace settings, base currency, timezone, one `input_revision` for changes that affect calculations, `published_version`, and `published_input_revision`. The revision mismatch indicates pending work. |
| `portfolios/main/accounts/{accountId}` | One document per account. Include name, currency, tracking mode, archive state, and cost-basis policy. Account metadata comes from this document, so renames require one update. |
| `portfolios/main/activities/{activityId}` | One editable document per activity. Include `account_id`, `asset_id`, `occurred_at`, `created_at`, effective type, review status, economics, source IDs, and transfer group. Keep notes and raw metadata in unindexed fields. |
| `portfolios/main/activityKeys/{keyHash}` | Deterministic uniqueness reservations for imported activities or retried writes. Create a reservation with its activity in the same transaction. |
| `portfolios/main/assets/{assetId}` | Canonical instrument mapping, exchange, currency, asset classification, user-maintained metadata, and optional `yahoo_quote` and `yahoo_logo_refresh_at` fields. |
| `portfolios/main/priceOverrides/{overrideId}` | One manually entered price or FX rate per instrument or currency pair and date. Provider refreshes use a separate collection. |
| `portfolios/main/observedSnapshots/{snapshotId}` | User-entered holdings and cash for an account on a date. Embed bounded position lists and split oversized snapshots into parts. Treat these as calculation inputs. |
| `portfolios/main/projections/{versionId}` | Metadata for one complete calculation version, including source revision and timestamps. All payloads for the version live in its own subcollections. |
| `…/projections/{versionId}/valuationMonths/{accountMonthId}` | One bucket per account-month. Include daily values, cash, flows, basis, and statuses in an unindexed payload. A deterministic account/month key supports date-range reads by document ID. |
| `…/projections/{versionId}/holdings/{pageId}` | Calculated holdings and cash, partitioned by account with bounded pages when needed. |
| `…/projections/{versionId}/lots/{pageId}` | Calculated lots and disposals partitioned by account and asset, with bounded pages when needed. Load on demand for an asset. |
| `portfolios/main/balanceSheet/{itemId}` | Standalone asset or loan with one currency, optional asset link, and up to 180 unindexed dated values. Manual changes advance the portfolio revision. |
| `…/projections/{versionId}/balanceMonths/{month}` | Daily standalone net value in base currency, in one unindexed bucket per month. Used for whole-portfolio net worth. |
| `…/projections/{versionId}/displayFxMonths/{month}` | Daily base-to-INR and base-to-USD display rates captured during the rebuild, in one unindexed bucket per month. Missing rates stay unavailable. These version-owned rates prevent later FX corrections from changing previously published converted history. |
| `…/projections/{versionId}/intradayDays/{utcDate}` | Up to 288 five-minute investment-gain samples from the existing quote-refresh job, tied to published account quantities and kept for the current and previous UTC day. The unindexed payload records sample time, input provenance and nullable currency amounts. Older daily buckets are removed during refresh and obsolete versions are pruned normally. |
| `portfolios/main/planning/settings` | One document for allocation weights, an account-linked savings goal and a monthly spending budget. Planning changes do not invalidate portfolio publications. |
| `portfolios/main/jobs/{jobId}` | Job type, status, timestamps, and a compact failure or progress summary. Use `rebuild` and `quoteRefresh` for the respective current status and expiring execution claim. |
| `marketSeries/{seriesId}/months/{month}` | Provider, instrument or FX pair, and price variant identify a series. Store daily prices in unindexed monthly buckets. Historical replay loads bounded date ranges. |
| `marketCache/{groupId}` | Latest quote data grouped into documents of roughly 25–50 instruments. Group by provider and data-access scope. Each quote carries its provider observation time. Store fetch freshness separately from the market timestamp and scope private or credential-dependent entries to the owner. |

Use a starting payload target of about **256 KiB** for history and large pages, with room below Firestore's **1 MiB** document limit. Exempt embedded payloads from indexing when accessed by document ID. Start composite indexes from actual activity filters, such as account or effective type with date order. Use cursor pagination with date, creation time, and ID as a stable ordering. Match the current archive filter through account metadata or an explicit eligible-account query. Treat exact substring search across notes and asset names as a separate, optional access pattern. [SQLite migration reader](src/wealthfolio_api/legacy_sqlite.py) · [Activity queries](src/wealthfolio_api/ledger.py) · [Firestore limits](https://firebase.google.com/docs/firestore/quotas) · [Index guidance](https://firebase.google.com/docs/firestore/best-practices) · [Cursor pagination](https://firebase.google.com/docs/firestore/query-data/query-cursors)

### Publishing a calculation

1. In the same transaction as a calculation-affecting edit, increment `input_revision`. Commit linked transfer legs and any applicable idempotency reservations together. Finalized or corrected historical prices and FX also advance the revision. Routine latest-price refreshes update the cache independently.
2. A rebuild claims the work once, captures `input_revision`, and computes all accounts in bounded windows. It stages a self-contained version of the monthly valuation buckets, holdings, and lots. Repeated triggers for the same pending revision can share the active run.
3. In a short transaction, verify that the execution still owns the claim and that `input_revision` matches the captured revision. Publish the new version and its input revision together. On failure or a concurrent edit, continue serving the previous complete version and leave the new inputs pending.
4. Keep the published version, its previous complete version, and any active build. After a grace period, delete obsolete or failed versions in bounded batches, including their subcollection documents. Each version owns its payloads, so cleanup can operate by version ID.

Use an expiring claim with an execution token so a timed-out worker cannot publish after a replacement claims the work. Provider requests and calculation run outside Firestore transactions. Start with full versions and add incremental recalculation or bucket reuse only if measured reads, writes, memory, or freshness exceed the agreed limits. This boundary addresses the mixed-publication case demonstrated in the existing storage test. [Portfolio publication](src/wealthfolio_api/portfolio/projections.py) · [Projection tests](tests/test_portfolio.py) · [Firestore transactions](https://firebase.google.com/docs/firestore/transaction-data-contention)

## Frontend data access

The existing dashboard loads holdings, current valuation, valuation history, and performance. Schedule these requests by how often their inputs change. Endpoint labels below describe the contract. Exact routes can reuse the existing `/api/v1` mapping where compatible. [Dashboard](../frontend/src/pages/dashboard/portfolio-page.tsx)

| Request | Data and Firestore access | React behavior |
| --- | --- | --- |
| Dashboard snapshot | Published version, current holdings, account summaries, and calculation status | Load on open. Refresh after publication or an action that changes account settings. |
| Latest prices | Read two to four stored quote-group documents for 100 symbols plus one workspace document. Return observation timestamps, `published_version`, and `pending`. | Poll every five minutes in trading hours and hourly outside, while the dashboard is visible. Use the latest available quotes with published quantities for indicative current value. A changed version refreshes active derived views. |
| History and performance | The monthly buckets and supporting inputs for the requested publication version, date range, and account scope | Cache by range, scope, and publication version. Pass the dashboard's version to related reads. Request a 10-year chart explicitly and downsample the displayed series in Python where appropriate. |
| Ledger and asset detail | Cursor-paginated ledger rows and relevant metadata. Load lots and asset history on demand. | Fetch on navigation, filter changes, or edits. Advance pages with a cursor. |
| Refresh prices | `POST /api/v1/market-data/sync` asks FastAPI to start the quote refresh job. The API returns `202 Accepted` and a status reference when dispatch is accepted or an equivalent refresh is already active. | An explicit **Refresh prices** action requests the job. Keep showing the stored quotes while it runs. |
| Job status | One status document per request | Poll for active user-requested work. Pull stored quotes again after a quote refresh. Refresh the affected derived views after a rebuild. |

Keep user-entered transaction data available immediately after commit. While a recalculation runs, expose the last complete derived data with a pending indicator and its publication time. Related dashboard responses use the same pinned version. If a requested version has been pruned, reload the dashboard snapshot and retry with the current version. Latest quotes and accounting results have separate timestamps. Historical returns use the published data. Page loads and price polls only read stored data. The explicit owner action is the browser path for requesting a refresh. Browser-to-API transfer and Firestore-to-Python transfer have separate billing paths.

The Yahoo Finance market refresh also saves validated quote identity and logo fields
(`logoUrl` and `companyLogoUrl`) on the existing Firestore instrument documents.
Each run looks up at most four due symbols, rechecks successful lookups after 30 days,
and retries missing results after one day while retaining any previously saved logo.
The activity query reuses its existing instrument reads, and Holdings batch-reads one
field per distinct equity or ETF. This adds four document reads per load for the
four-symbol demo, and up to four writes for a run with four due instruments and no aliases.
These writes are independent of accounting and do not trigger a portfolio rebuild.

The frontend uses the URL in the Holdings or Activity response as the image source.
The browser fetches it from Yahoo without sending a referrer or credentials and uses
the same local SVG when a logo is missing, fails to load, or privacy mode is on.

## Assistant and external agent access

The Assistant page reads version-pinned aggregate values through FastAPI. It generates a summary locally by default. Gemini is optional and requires server configuration and a separate approval after the owner reviews the exact aggregate values.

A separately installed MCP stdio process exposes read-only portfolio or data-health summaries. The launcher sets explicit scopes, and emulator mode is the default. A future live launcher requires a dedicated read-only Firestore identity and explicit live mode. [Wave 8 setup](../../specs/008-assistant-mcp/quickstart.md)

## Background work and market cadence

| Work | Trigger and execution model |
| --- | --- |
| Latest quote refresh | Cloud Scheduler invokes a Cloud Run Job, which FastAPI can also invoke on demand. The job checks each relevant exchange every five minutes during trading and hourly outside. It deduplicates instruments across accounts, applies provider-specific schedules such as NAV publication, and writes changed quote groups. |
| Historical prices and FX | Fetch missing ranges in bounded windows. Save daily closes in monthly series buckets. An explicit refresh or backfill may bypass the freshness window. Preserve manual overrides and report provider failures independently. |
| Portfolio rebuild | Coalesce edits and price-history changes into one pending revision. Run at most one heavy job at a time while the API serves the published version. Choose the maximum time from edit to publication in Wave 4 and use it to pick scheduled catch-up or a prompt background trigger. |
| Large imports and migration | Stream source rows in bounded chunks and preserve checkpoint or idempotency information so a retry resumes safely. A small interactive CSV import can use the API when it fits the request budget. The staging mechanism for large web uploads is open. |
| Cleanup | Prune whole obsolete calculation versions in batches against the daily delete budget. Latest quote documents are updated in place, and Python checks their freshness. |

A regular quote check updates the latest market view. Historical writes cover daily closes and explicit corrections. Use one expiring quote-refresh claim to coalesce scheduled and on-demand runs. An explicit request can bypass cache freshness when provider limits allow. If dispatch or execution fails, report the failure and keep the stored quotes available. Size provider calls separately from Firestore operations. A provider that requires one request per instrument could receive 9,400 calls in a 94-cycle day with 100 instruments. [Market refresh job](src/wealthfolio_api/market_job.py) · [Market cache](src/wealthfolio_api/market_data/store.py) · [Cloud Run job retries](https://docs.cloud.google.com/run/docs/jobs-retries)

Yahoo Finance is the default equity and ETF provider on supported venues. The job
uses the public chart endpoint without an API key, validates exchange and currency,
and converts split-adjusted history to prices compatible with the ledger's dated
share quantities. The existing quote cache, publication flow, and manual overrides
still govern how values reach the browser. [Market provider settings](../../README.md#market-data-provider)

The Indian mutual fund provider defaults to MFAPI.in. The job downloads one bounded
bulk response when more than eight unique schemes are due. Smaller refreshes use
per-scheme requests. Backfills download size-limited scheme history and retain only
values within the requested dates. The job maps results to stored AMFI scheme codes.
AMFI remains an explicit provider option. [MFAPI documentation](https://www.mfapi.in/docs/)

### Deployment options

The same Python distribution runs the HTTP server or a batch command. If containerized, use one image and select the startup command per deployment. Starting configuration for a heavy job is **one task, 1 vCPU, 1 GiB**, subject to the first memory measurement.

| Host | Web app | Quote refresh | Heavy work |
| --- | --- | --- | --- |
| Small Compute Engine VM | One Uvicorn worker under `systemd`, behind an authenticated HTTPS entry point | Cloud Scheduler and FastAPI invoke the same Cloud Run quote job | Separate short-lived process if it fits the host, or a Cloud Run Job |
| Cloud Run | One request-billed service, minimum instances zero, React files and API together. IAP can restrict access to the owner. | Cloud Scheduler and FastAPI invoke the same Cloud Run quote job | Cloud Run Job runs a separate Python batch command, then exits |

Cloud Scheduler calls the Cloud Run Jobs API directly with an authorized service account. FastAPI calls that API with its server identity. Grant each caller permission to invoke the quote job and give the job's runtime identity access to Firestore and the provider credentials it uses. [Schedule a Cloud Run Job](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule) · [Execute a Cloud Run Job](https://docs.cloud.google.com/run/docs/execute/jobs) · [IAP](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run)

Co-locate Firestore with the app and jobs where feasible. The always-free `e2-micro` VM applies in eligible US regions. Cloud Run and Firestore can be co-located in Mumbai if the India deployment is preferred. The web host remains open. [Compute Engine free tier](https://docs.cloud.google.com/free/docs/free-cloud-features#compute) · [Cloud Run locations](https://docs.cloud.google.com/run/docs/locations) · [Firestore locations](https://firebase.google.com/docs/firestore/locations)

## Quota model

This is a planning scenario for **10 accounts**, **100 distinct refreshed symbols**, **10 years of daily history**, **22 trading days and eight non-trading days per modeled month**. The quote budget uses up to **94 cycles** on a trading day and **24** on other days, for **2,260 cycles/month**. The 94-cycle budget allows for open, close, and hourly boundaries around an NSE cash-equity session of 09:15–15:30 IST. Firestore's free daily quota resets around midnight Pacific time. Recheck actual usage after a representative import and day of use. [NSE market timings](https://betanseapi.nseindia.com/static/market-data/market-timings) · [Firestore free quotas](https://firebase.google.com/docs/firestore/pricing#free-quota)

### Normal trading day

| Activity | Modeled reads |
| --- | ---: |
| 10 dashboard opens × 16 documents | 160 |
| 96 visible price polls × five documents, including workspace version and pending state | 480 |
| Five one-year chart loads × 10 accounts × 12 monthly buckets | 600 |
| 10 activity pages × up to 103 documents, including instrument lookup and one lookahead | 1,030 |
| Two jobs tracked for 10 minutes each at 2.5-second intervals | 480 |
| Eight hours of idle market status polling at one-minute intervals | 480 |
| **Frontend-driven subtotal** | **3,230** |
| Up to 101 quote starts × 117 discovery reads for accounts, assets, the workspace, job state, and cache groups | **11,817** |
| **Modeled total before job writes, additional transaction reads, and retries** | **15,047 of 50,000 reads/day** |

The 96 browser polls model eight visible hours at the fastest interval. The discovery budget includes starts that skip provider work. A bounded scan of accounts and instruments supplies the refresh inputs until those reads warrant a persisted universe. The total excludes claim retries, on-demand job execution reads, index-entry billing, auxiliary metadata beyond the stated allowances, and heavy jobs. A 10-year chart across ten accounts can read **1,200** account-month buckets and up to **120** standalone balance buckets before metadata and FX. Response downsampling reduces browser bandwidth. A persisted long-range summary would reduce Firestore reads if usage later warrants it.

With two to four quote documents, rewriting every group in each of 94 due refresh cycles costs **188–376 quote writes/day**, plus status and portfolio writes. For comparison, one document per symbol updated 94 times a day would use **9,400 writes at 100 symbols**, **18,800 at 200**, and **23,500 at 250**. Ordinary quote refreshes replace documents in place. The **20,000 deletes/day** allowance is relevant to snapshot cleanup rather than refresh frequency. [Firestore operation billing](https://firebase.google.com/docs/firestore/pricing)

### Scheduled compute

For an NSE-only starting schedule, use three Cloud Scheduler definitions in `Asia/Kolkata`. A weekday schedule runs every five minutes in hours 09–15. Another runs hourly in the remaining weekday hours, and the third runs hourly on weekends. The job checks the exchange calendar and skips extra provider checks at session boundaries and on holidays. This uses the three free Scheduler definitions per billing account if they are available. [Cron schedules and time zones](https://docs.cloud.google.com/scheduler/docs/configuring/cron-job-schedules) · [Scheduler pricing](https://cloud.google.com/scheduler/pricing)

That schedule launches **101 executions per weekday** and **24 per weekend day**, or **2,414 scheduled executions** in the modeled month of 22 weekdays and eight weekend days. With one task at **1 vCPU and 1 GiB** and the one-minute minimum, scheduled runs use at least **144,840 vCPU-seconds and 144,840 GiB-seconds/month**. A two-minute average would use **289,680 vCPU-seconds**, above the **240,000 vCPU-second** reference free allowance for Jobs. These figures exclude manual launches, retries, and longer jobs and use Iowa reference pricing. Measure actual job duration, startup overhead, and regional billing before choosing the final schedule and resource limits. [Cloud Run Jobs pricing](https://cloud.google.com/run/pricing#jobs)

### Storage, imports, rebuilds, and bandwidth

| Limit | Modeled use and scope |
| --- | --- |
| **1 GiB stored** | `100 × 120` price months and `10 × 120` valuation months. At 2–8 KiB and 4–12 KiB per respective document, history totals **28–108 MiB**. Adding 100,000 activities at 2 KiB each brings the modeled subtotal to **223–303 MiB** for one complete version, before indexes, lots, and snapshots. An additional version adds about **5–14 MiB** of valuation buckets plus its holdings and lots. The history estimate assumes one provider series per instrument. |
| **20,000 writes/day** | A complete history load at 100 symbols takes **13,200** price and valuation writes. At 200 symbols it takes **25,200**. An illustrative 100,000-activity import with one uniqueness reservation per activity adds **200,000 writes**, so the 100-symbol scenario would take at least **11 daily quota windows** before accounting for other writes. |
| **50,000 reads/day** | A full replay of 100,000 activity documents alone takes **100,000 reads**. Price and FX reads, reconciliation, and retries add to that. The replay also writes roughly **1,200** new valuation buckets plus holdings and lots. A full replay may require a multi-day workflow, an incremental approach, or an approved overage. |
| **20,000 deletes/day** | Deleting one obsolete complete version removes about **1,200** valuation buckets plus its holdings, lots, and version metadata. Rate-limit cleanup, especially if failed runs have left staged results. |
| **10 GiB/month Firestore outbound** | A comparison case with one quote document per symbol at 1–4 KiB yields **0.22–0.86 GiB/month** of quote response payload at 100 symbols and 2,260 cycles. Actual grouped document sizes, chart and job data, protocol overhead, and regional billing need measurement. |
| **API-to-browser outbound** | At 10–25 KiB per grouped price response and 96 polls each day for 30 days, API quote payload is **28–70 MiB/month** before compression. HTML, assets, charts, and API responses are part of hosting bandwidth accounting. |

Treat these figures as capacity estimates. Count activities, lots, and distinct historical series in the chosen SQLite workspace before importing. If the free allowance is a hard ceiling, reserve room for regular use and make any oversized import or replay resumable across quota windows, or choose an incremental calculation before running it. Measure indexed bytes, reads, writes, and egress on a migrated sample. [Storage sizing](https://firebase.google.com/docs/firestore/storage-size) · [Billing example](https://firebase.google.com/docs/firestore/billing-example)

## Replication waves

| Wave | One usable slice | Verification added with that slice |
| --- | --- | --- |
| 1. Accounts and settings | Owner login, account management, base currency, and timezone in a web shell that shows only available features | Create and update an account, then verify anonymous access is denied. |
| 2. Ledger and import | Activity entry, query and management, CSV import, and the selected SQLite reader | Retry a small import and reconcile activity IDs and counts. |
| 3. Quotes and FX | Chosen providers, scheduled and on-demand quote jobs, latest-price cache, historical backfill, and manual overrides | Verify a scheduled write, an on-demand request followed by a stored read, and preservation of a manual price. |
| 4. Holdings and lots | Transactions, observed holdings, transfers, corporate actions, options and shorts | Reuse the accounting scenarios as rules land. Interrupt a rebuild and verify the published version stays readable. |
| 5. Dashboard and performance | Dashboard, income, returns, net-worth history, and selected allocation and saved-view screens | Reconcile a representative portfolio, verify the open dashboard picks up a scheduled publication, and measure full-rebuild memory and dashboard latency on the small target. |
| 6. Liabilities and health | Alternative assets, loans, and actionable data checks | Reconcile a linked property and loan and confirm a seeded issue clears after repair. |
| 7. Planning and spending | Allocation and rebalancing, goals and limits, and spending as separate increments | Check a representative workflow in each retained increment. |
| 8. AI and MCP | In-app assistant and scoped external agent access if retained | Exercise one workflow per enabled surface, including access scopes for MCP. |

The earliest practical web cutover is after Wave 5 if that meets daily needs. Migrate only the explicitly chosen SQLite workspace. Preserve stable IDs, decimal values, manual prices, and historical adjustments. Previously synced records remain eligible as historical facts. Reconcile counts and accounting results, rebuild derived data, and keep the source database available until verification succeeds. Add smoke checks per wave and only the regressions needed for accounting, retry safety, and publication. [Shared accounting fixtures](tests/fixtures/ledger_scenarios.json)

## Decisions before each wave

The entries below are open decisions. Settle the Wave 1 items first. Validate later assumptions as each slice approaches.

| Before wave | Decisions still open | Proposed starting point |
| --- | --- | --- |
| **1. Accounts and settings** | Confirm the first-release feature cut. Choose how the server accepts the owner's identity and how development runs locally. Decide whether the free tier is a hard spending limit or an operating target. | Use managed owner authentication at the deployment boundary and a local-only development identity. Keep the production host choice open. |
| **2. Ledger and import** | Choose the SQLite workspace. Count activities, lots, and historical series. Confirm required CSV formats and templates, keyword search, and whether large imports need a browser workflow. | Start with structured ledger filters, small CSV imports, and a resumable Python command for migration or large files. Set import batch and quota budgets from the actual counts. |
| **3. Quotes and FX** | Select equity, NAV, and FX sources. Confirm batching, rate limits, quote delay, exchange calendars, and whether intraday history is needed. Verify the scheduler and API invocation permissions, job runtime, and eligible free-tier capacity before enabling the schedule. | Choose one primary equity provider and add AMFI if needed. Use Cloud Scheduler and Cloud Run Jobs at the requested cadence, with daily historical closes and a read-only latest quote endpoint. |
| **4. Holdings and lots** | Confirm which position types and corporate actions are needed for the migrated ledger. Set the acceptable edit-to-publication delay and rebuild limits for memory, reads, and writes. Choose rebuild invocation and the grace period for obsolete versions. | Start with one complete version per run and coalesce edits. Use the measured limits and freshness target to decide when a prompt trigger or incremental rebuild is required. |
| **5. Dashboard and performance** | Confirm required metrics, benchmarks, chart ranges, allocations, and saved views. Choose the production host and Firestore region before provisioning production. Set the reconciliation criteria and rollback point for cutover. | Ship core returns and net worth first. Compare VM and Cloud Run using peak memory, rebuild duration, request latency, and Firestore operations on a representative profile. |
| **6. Liabilities and health** | Confirm which alternative assets, loan workflows, health checks, and repairs are needed. | Port cases present in the user's records and checks with actions the user can take. |
| **7. Planning and spending** | Choose which of allocation and rebalancing, contribution limits and goals, retirement analysis, and spending reports or budgets to keep. | Build each selected slice independently. |
| **8. AI and MCP** | Decide whether to retain either feature. If retained, choose the model provider, data allowed to leave the app, and agent read or write permissions. | Add only the selected surface and permissions. |
# Published balance statement

Each rebuild freezes asset and liability subtotals with its publication. The
breakdown uses that build's account holdings, cash, in-transit transfers, manual
valuations and FX rates, preventing later edits from being mixed into an older
net-worth statement. Missing valuation or FX inputs leave the breakdown
unavailable. Older publications without this optional field remain readable.
