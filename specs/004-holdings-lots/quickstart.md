# Wave 4 local acceptance

Use the [Wave 1 local server and emulator setup](../001-owner-accounts-settings/quickstart.md).
Set base currency and timezone before building a portfolio. Create a transaction
account, record a cash contribution and a buy followed by a partial sale, and
supply a daily market observation for the chosen valuation date. Open Holdings,
choose the account, and queue a rebuild.

Run the worker separately. For a fixed historical smoke test, pass an explicit
as-of date matching the ledger and quotes.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.portfolio_job \
  --project demo-wealthfolio --as-of 2024-05-07
```

Inspect the published valuation, open basis and disposal gain. For an observed
account, set its tracking mode to Holdings and save an observed snapshot.
Transaction accounts can use the event form for paired transfers and
conversions, splits, option expiries and capital adjustments. Buy and sell
entries also accept explicit opening or closing intent. Record an event before
rebuilding and verify that the browser indicates pending inputs while continuing
to show the published version.

After Wave 2's account and asset import, run the same worker with
`--observed-snapshot /path/to/synthetic.sqlite --workspace-id synthetic --dry-run`
to verify observed legacy inputs. Apply in 25-snapshot pages by dropping
`--dry-run` and passing a returned `nextAfter` ID as `--after`. To clean up old
staging documents, run with `--prune`. A cleanup pass keeps the last two
publications and deletes at most 200 documents older than one day.

The Cloud Run rebuild dispatcher uses `WEALTHFOLIO_CLOUD_RUN_REBUILD_JOB` with
the same resource-name format as [the quote worker](../003-quotes-fx/quickstart.md).
For local runs the same deliberate worker invocation handles queued requests.
No production resources are required for local verification.
