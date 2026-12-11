# Wave 1 validation quickstart

Run Wave 1 locally with the Firestore emulator and synthetic records.

## Run locally

Use Python 3.12, the repo-pinned Node and pnpm versions, and the Google Cloud CLI
with its Firestore emulator prerequisites. From the repository root, build the
React entry and install the API into an isolated environment.

```sh
pnpm install --frozen-lockfile
pnpm build:types
pnpm build
python3.12 -m venv /tmp/wealthfolio-wave1-venv
/tmp/wealthfolio-wave1-venv/bin/python -m pip install -e './apps/backend[dev]'
```

In another terminal start the emulator.

```sh
gcloud emulators firestore start --project=demo-wealthfolio --host-port=127.0.0.1:8080
```

Start the API and prebuilt frontend from the repo root.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
WEALTHFOLIO_PROJECT=demo-wealthfolio \
WEALTHFOLIO_MODE=local \
WEALTHFOLIO_ORIGIN=http://127.0.0.1:8000 \
/tmp/wealthfolio-wave1-venv/bin/python -m uvicorn wealthfolio_api.main:create_app \
  --factory --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers --no-access-log
```

## Browser smoke

1. Open `http://127.0.0.1:8000/`. Verify the accounts empty state and that
   Accounts and Settings are the only workflows in navigation. Visit an
   unavailable feature URL and return to Accounts using its link.
2. Add an INR account and one in a different currency. Edit the second account,
   archive it, switch to the archived list, then restore it and reload. Verify
   the other account is unchanged and the edited account retains its ID.
3. Set INR and Asia/Kolkata in Settings, reload, and check both persist and that
   each account retained its own currency. Check an invalid edit produces a field
   error and preserves the previous values. Time the first account and initial
   settings flow against the three-minute target.
4. Confirm deletion of an empty account. Check that the seeded dependent-record
   case is rejected by the focused regression below.
5. Check normal navigation and one mutation with `?dir=rtl`. Verify a missing
   asset and an unknown API path return 404 responses.

## Focused checks and live acceptance

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
/tmp/wealthfolio-wave1-venv/bin/python -m pytest apps/backend/tests
pnpm type-check
```

The focused checks exercise missing, non-owner, and expired identities without
Firestore access, production rejection of local mode, foreign-origin writes,
invalid values, and scoped deletion with dependent records. Run the smoke with
10 representative accounts to check persisted state and read volume.

On the selected managed host, repeat the smoke with the owner's real managed
sign-in, then verify private pages and data with anonymous, non-owner, and expired
sessions. Check the origin cannot be reached outside the protected path. For the
free-tier check, compare measured Firestore operations and hosting usage against
the [architecture budget](../../apps/backend/ARCHITECTURE.md#quota-model).
Confirm service limits and the approved no-overage configuration before enabling
live access. The local emulator does not validate deployment billing or managed sign-in.
