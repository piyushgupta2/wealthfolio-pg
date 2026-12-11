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

## Verify changes

```sh
pnpm check
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 python -m pytest apps/backend/tests
```

The [backend architecture](apps/backend/ARCHITECTURE.md) describes Firestore documents, quota estimates, private access, and the scheduled market and portfolio jobs. The [design reference](apps/frontend/public/screenshot.webp) is kept with the frontend.

See [LICENSE](LICENSE) and [TRADEMARKS.md](TRADEMARKS.md).
