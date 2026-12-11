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
Enable the job only after verifying the provider entitlement, exchange calendar,
and no-overage controls. Use the credential store for `WEALTHFOLIO_TWELVEDATA_KEY`
and configure explicit `WEALTHFOLIO_EQUITY_DAILY_CREDITS`,
`WEALTHFOLIO_EQUITY_RUN_CREDITS`, and `WEALTHFOLIO_MARKET_HOLIDAYS` values.
[Cloud Scheduler and Cloud Run Jobs](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)
