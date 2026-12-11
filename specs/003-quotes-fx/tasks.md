# Wave 3 tasks

- [X] T001 Add bounded provider adapters and configured equity credit admission in `apps/backend/src/wealthfolio_api/market_provider.py` and `apps/backend/src/wealthfolio_api/market_job.py`.
- [X] T002 Add Firestore cache groups, monthly history, durable job claims and override precedence in `apps/backend/src/wealthfolio_api/market.py` and `apps/backend/src/wealthfolio_api/jobs.py`.
- [X] T003 Add protected stored-read, queue, status and override routes in `apps/backend/src/wealthfolio_api/market_routes.py`.
- [X] T004 Add the market page in `apps/frontend/src/features/workspace/markets.tsx` and connect its typed API calls.
- [X] T005 Add local SQLite manual observation migration in `apps/backend/src/wealthfolio_api/market_migration.py`.
- [X] T006 Verify scheduled and owner-triggered fixture refreshes, override retention, and RTL browser interactions per `specs/003-quotes-fx/quickstart.md`.
- [ ] T007 Confirm live provider support and entitlements, provision and test the actual Cloud Run job, schedule, indexes and IAM. [Live prerequisites](quickstart.md#future-cloud-run-configuration)
