# Wave 4 verification record

- [x] Fold transaction lots, splits, transfers and conversions, shorts, and capital adjustments with Decimal.
- [x] Provide owner entry for observed snapshots and grouped events, with a read-only SQLite observed snapshot importer.
- [x] Stage monthly valuations and account results and atomically publish a complete version.
- [x] Verify shared cash reconciliation, option and transfer lot behavior, source changes during rebuild, snapshot replay, and bounded cleanup against synthetic inputs.
- [x] Verify the Python-web build, scoped lint, type check, and a Chromium smoke test against the emulator.
- [ ] Reconcile the full historical event mix and measure a representative rebuild before cutover. Verify cloud scheduling and IAM when deployment is requested.
