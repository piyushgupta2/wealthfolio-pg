# Verify Wave 5 locally

Use the [emulator and Python web setup](../001-owner-accounts-settings/quickstart.md).
Open Dashboard at the root. Create a USD account with a contribution of
100 and buy one unit for 100. Add completed-day market prices of 100 and 110
for the instrument, then use the [rebuild command](../004-holdings-lots/quickstart.md)
with the second date as the as-of date. Confirm a published close of 110 and
a time-weighted return of 10%. Check the net-worth and income charts and both
allocation groupings.

Save a view containing that account and the same instrument as a price
benchmark. Leave the dashboard open, change the second close to 120, and run
the background rebuild separately. Verify that the open dashboard picks up
the publication and the saved view shows a 20% return and 20% benchmark
price return. The idle publication poll can take up to a minute.

Run the emulator checks, Python-web build, and type check.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
/tmp/wealthfolio-wave1-venv/bin/python -m pytest apps/backend/tests -q
pnpm build
pnpm type-check
```
