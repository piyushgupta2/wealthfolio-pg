# Verify Wave 3 locally

Run [the Python web app and emulator](../001-owner-accounts-settings/quickstart.md).
Create an equity asset in Activities, then get its ID from `GET /api/v1/assets`.
Create a local JSON fixture using that ID in `price:<id>`. For example:

```json
{
  "latest": [
    {"key": "price:<id>", "day": "2024-05-06", "observed_at": "2024-05-06T20:00:00Z", "value": "185.50"}
  ],
  "historical": [
    {"key": "price:<id>", "day": "2024-05-06", "observed_at": "2024-05-06T20:00:00Z", "value": "185.50"}
  ]
}
```

Run the same local command for a scheduled simulation and after using **Refresh
market data** in the browser. The application shows queued until a worker runs.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.market_job refresh \
  --project demo-wealthfolio --fixture /path/to/market-fixture.json
```

For a compatible synthetic Wave 2 snapshot, the following command validates
manual quote inputs. Drop `--dry-run` to import into the demo project. Use the
same workspace ID used to migrate the ledger, and pass a returned `nextAfter`
value as `--after` to continue the import.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.market_job sqlite-overrides \
  --source /path/to/synthetic.sqlite --workspace-id synthetic --dry-run
```

## Future Cloud Run configuration

Use a single-task Cloud Run Job that runs
`python -m wealthfolio_api.market_job refresh --project PROJECT`. Its identity
needs Firestore access. Set `WEALTHFOLIO_CLOUD_RUN_QUOTE_JOB` in the app to
`projects/PROJECT/locations/REGION/jobs/JOB`. Grant the app and Cloud Scheduler
identities permission to run that job. Schedule the job's Cloud Run v2 `:run`
endpoint. For an NSE-only deployment start with the three scheduler definitions
in the [architecture](../../apps/backend/ARCHITECTURE.md#scheduled-compute).
Yahoo Finance is the default equity and ETF source. Set
`WEALTHFOLIO_EQUITY_PROVIDER=yahoo-finance` on the job to pin the choice. It uses
the public chart endpoint and needs no API key. Confirm coverage, exchange calendars
and expected data delay before scheduling. The existing `WEALTHFOLIO_EQUITY_DAILY_CREDITS`
and `WEALTHFOLIO_EQUITY_RUN_CREDITS` settings bound requests. To use Twelve Data
instead, select `twelve-data`, store the key as `WEALTHFOLIO_TWELVEDATA_KEY`, and
configure a positive daily entitlement. `WEALTHFOLIO_MARKET_HOLIDAYS` controls venue
holidays. Emulator CLI runs continue to use synthetic fixtures.
MFAPI.in is the default NAV source for numeric INR mutual fund scheme codes.
Set `WEALTHFOLIO_NAV_PROVIDER=amfi` to use AMFI instead.
The optional `WEALTHFOLIO_FX_PROVIDER=twelve-data` uses
`WEALTHFOLIO_TWELVEDATA_KEY` for timestamped INR/USD display rates while
Frankfurter retains daily reference history. `WEALTHFOLIO_FX_DAILY_CREDITS`
defaults to 288 per UTC day and reserves a credit before each request. FX and
equity limits share the same provider account quota. Configure both within that
quota. Set the FX provider and key on the API as well as the job to enable
five-minute dashboard polling on weekdays, and schedule the quote job at the
desired cadence. Unavailable rates retain their last stored value.
[Twelve Data FX endpoint](https://twelvedata.com/docs/currencies/exchange-rate)
[MFAPI documentation](https://www.mfapi.in/docs/) ·
[Cloud Scheduler and Cloud Run Jobs](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)

On 12 December 2026, read-only probes from the local application adapters
parsed Yahoo NSE data for RELIANCE and Frankfurter INR/USD for 11 December,
and MFAPI data for the documented scheme 125497 for 10 December. Provider
entitlements, scheduler execution, and IAM remain live checks.
