# Wave 2 local acceptance

Follow the [Wave 1 setup](../001-owner-accounts-settings/quickstart.md) to start
the built Python web app and Firestore emulator. Use an empty demo project.
Set a workspace timezone in Settings and create an active account.

## Browser smoke

1. In **Activities**, add a local instrument and record a buy and a deposit.
   Edit the deposit, filter by date/type, reload, and confirm exact values.
   Check an archived account is read-only and that an account with activities
   cannot be deleted from Accounts.
2. In **Import**, download the built-in CSV example. Use its header and choose
   rows with supported activity types and pre-existing local instruments.
   Preview a bad row and verify the import is blocked. Upload a corrected
   file, commit, then preview and confirm the same file again. Check the
   receipt shows the repeated occurrences as already handled.
3. Repeat navigation and a mutation with `?dir=rtl`.

The built-in sample also illustrates activity types that Wave 2 only preserves
from SQLite. Those rows must be removed before confirming a CSV import.
Files over 50 rows or 64 KiB use the CLI.

## Synthetic SQLite and focused tests

Use the Wave 1 virtual environment from its quickstart. The focused tests create
their own synthetic SQLite files and demo project namespaces. They cover exact
ledger values, account-delete concurrency, CSV rollback and replay, a second
ledger page, and bounded migration resume and reconciliation.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
/tmp/wealthfolio-wave1-venv/bin/python -m pytest apps/backend/tests -q
pnpm build
pnpm type-check
```

Run the CLI against an existing synthetic snapshot with the expected SQLite schema.
The snapshot must be a standalone, readable SQLite copy. Select a consistent
source workspace identifier and use the same value on subsequent commands.

```sh
export FIRESTORE_EMULATOR_HOST=127.0.0.1:8080
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.imports sqlite inventory \
  --source /path/to/synthetic.sqlite --workspace-id synthetic
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.imports sqlite apply \
  --source /path/to/synthetic.sqlite --workspace-id synthetic \
  --checkpoint /tmp/wealthfolio-wave2-migration.json --write-limit 8
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.imports sqlite apply \
  --source /path/to/synthetic.sqlite --workspace-id synthetic \
  --checkpoint /tmp/wealthfolio-wave2-migration.json
/tmp/wealthfolio-wave1-venv/bin/python -m wealthfolio_api.imports sqlite reconcile \
  --source /path/to/synthetic.sqlite --workspace-id synthetic
```

For large built-in CSV files, use `csv apply --source FILE --account ACCOUNT_UUID`.
Add `--dry-run` for validation only or `--checkpoint FILE` for a bounded apply.
Use `--project demo-...` if your emulator workspace differs from `demo-wealthfolio`.
Keep checkpoints beside local working files and out of source control. Validation
and import are emulator-only. Production indexing, real source compatibility,
and spending controls remain deployment checks.
