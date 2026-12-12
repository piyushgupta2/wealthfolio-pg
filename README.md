# Wealthfolio Web

A single-user portfolio tracker with a React frontend and a FastAPI backend. Firestore stores workspace data and published portfolio snapshots. The API serves the built frontend and handles authenticated requests on the same origin.

| Path | Responsibility |
| --- | --- |
| [apps/frontend](apps/frontend) | Dashboard, holdings, activities, insights, planning, and settings |
| [apps/backend](apps/backend) | FastAPI, Firestore, imports, scheduled jobs, and the optional read-only MCP server |
| [packages/ui](packages/ui) | Shared React components and financial formatting |
| [specs](specs) | Feature definitions and implementation history |

## Run locally

Use Node from `.node-version`, the pnpm version in `package.json`, Python 3.12 or newer, and a Firestore emulator listening at `127.0.0.1:8080`.

```sh
pnpm install --frozen-lockfile
pnpm build

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e './apps/backend[dev]'

FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
WEALTHFOLIO_MODE=local \
WEALTHFOLIO_PROJECT=demo-wealthfolio \
WEALTHFOLIO_ORIGIN=http://127.0.0.1:8001 \
python -m uvicorn wealthfolio_api.main:create_app --factory --host 127.0.0.1 --port 8001
```

Open [http://127.0.0.1:8001](http://127.0.0.1:8001). To use Vite hot reload, set the backend's `WEALTHFOLIO_ORIGIN` to `http://127.0.0.1:5173`, run `pnpm dev`, and open [the Vite app](http://127.0.0.1:5173). Vite proxies the API to port 8001.

## Market data provider

The market refresh job defaults to Yahoo Finance for equities and ETFs on NSE, BSE,
Nasdaq, NYSE, and NYSE Arca. Set `WEALTHFOLIO_EQUITY_PROVIDER=yahoo-finance` on the
job to make the selection explicit. The default needs no API key. Keep the instrument's
currency and venue accurate so the job can validate the matching Yahoo symbol.
[MFAPI.in](https://www.mfapi.in/docs/) supplies latest and historical NAVs for
INR mutual funds identified by their numeric AMFI scheme code. It needs no API key.
Set `WEALTHFOLIO_NAV_PROVIDER=amfi` on the job to select the previous NAV provider.
Frankfurter supplies reference FX. For timestamped intraday INR/USD rates,
set `WEALTHFOLIO_FX_PROVIDER=twelve-data` and `WEALTHFOLIO_TWELVEDATA_KEY`
on the market job. The separate `WEALTHFOLIO_FX_DAILY_CREDITS` limit defaults
to 288. Set both FX and equity limits within the provider account's combined
quota. Refresh frequency depends on the job schedule.

Yahoo's chart endpoint is unofficial and can throttle requests. The job defaults to
eight equity requests per run and 400 per UTC day. Configure
`WEALTHFOLIO_EQUITY_RUN_CREDITS` and `WEALTHFOLIO_EQUITY_DAILY_CREDITS` to change
those budgets. Yahoo requests are capped at 20 per run, and a daily budget of zero
disables them. To select the existing Twelve Data provider, set
`WEALTHFOLIO_EQUITY_PROVIDER=twelve-data`, its key, and a positive daily budget.
[Market job configuration](specs/003-quotes-fx/quickstart.md#future-cloud-run-configuration)

## Verify changes

```sh
pnpm check
pnpm lint
pnpm --filter frontend i18n:check
pnpm --filter frontend api:check
pnpm build
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 python -m pytest apps/backend/tests
pnpm exec playwright install --only-shell chromium firefox webkit
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 pnpm test:browser
```

The [Platform checks workflow](.github/workflows/platform-checks.yml) runs these checks with a loopback emulator and demo projects. Install the backend's `dev,mcp` extras to include the real MCP stdio test locally. The API contract check uses the active Python environment and exports the schema without making backend requests.

The browser smoke suite requires the built frontend and the active backend Python environment. It defaults to Chromium. Run `pnpm test:browser firefox` or `pnpm test:browser webkit` to check the other engines. Each run starts FastAPI on its own loopback port from 8012 to 8014 and creates synthetic data in a dedicated emulator project.

The [backend architecture](apps/backend/ARCHITECTURE.md) describes Firestore documents, quota estimates, private access, and the scheduled market and portfolio jobs. The [design reference](apps/frontend/public/screenshot.webp) is kept with the frontend.

See [LICENSE](LICENSE) and [TRADEMARKS.md](TRADEMARKS.md).
