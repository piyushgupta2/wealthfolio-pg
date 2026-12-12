# Verification — Frontend modularity

Run `pnpm install --frozen-lockfile`, `pnpm check`, `pnpm lint`, and `pnpm build` from the repository root. Use the seeded emulator to exercise Dashboard, Insights, Holdings, Activities, Import, and Planning. Check desktop and mobile, plus right-to-left and keyboard navigation on Holdings. Profile Ledger using the spec's same-page-count scenario. Run the offline contract and import checks from the frontend scripts.

## Contract and reachability

Run the following from the repository root. Use the backend environment's Python by setting `WEALTHFOLIO_PYTHON` when it differs from `python3`. Type generation reads the FastAPI route locally without starting the service or contacting Firestore.

```sh
pnpm --filter frontend api:generate
pnpm --filter frontend api:check
pnpm --filter frontend audit:reachability
```

Knip, a direct reference search, and the production build supported removing the retired activity table and its 12 supporting files. The audit reports three additional candidates outside that cleanup. Public UI package entry points were preserved. The generated contract was reproduced and the drift check rejected a temporary modification.

## Ledger profile

Used headless Chromium on the local desktop with a production-style build and a loopback Firestore emulator. Start on a synthetic account with more than 250 activities, including records with the same date. Use a fresh browser context per run. Load the initial page plus four additional pages, wait for all 250 activity buttons, scroll in 20 steps across the list, then open a midpoint activity. The fetch column measures median time to response headers for the five activity requests. The detail column measures from the browser click to the animation frame after the detail panel appears.

| Viewport | Run | Activity requests | Rendered rows | Median fetch (ms) | Max frame gap (ms) | Detail open (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| 1440 × 844 | 1 | 5 | 250 | 15 | 18 | 15 |
| 1440 × 844 | 2 | 5 | 250 | 15 | 18 | 14 |
| 1440 × 844 | 3 | 5 | 250 | 14 | 17 | 14 |
| 390 × 844, mobile emulation | 1 | 5 | 250 | 15 | 18 | 14 |
| 390 × 844, mobile emulation | 2 | 5 | 250 | 14 | 17 | 15 |
| 390 × 844, mobile emulation | 3 | 5 | 250 | 14 | 18 | 16 |

Defer virtualization. The measured workload showed no sustained rendering stalls on the local host. Mobile emulation verifies the narrow layout and dialog behavior, and these timings do not represent low-end physical phones or remote API latency.

## Execution results

- The frontend type check, 57 tests, lint, production build, and OpenAPI drift check passed. Lint reports warnings in existing components, and Vite still warns about chunks over 500 kB.
- Chromium verified Holdings sorting, search, account navigation, compact mobile cards, right-to-left mode, keyboard sorting, and privacy masking. The right-to-left check used a separate E2E build with the existing direction override.
- Chromium verified Dashboard currency changes, the previous version while a rebuild was queued, and both reporting routes reading the new published version.
- Chromium verified saving allocation, a goal, and a decimal spending budget, and confirmed that retrying an uncertain activity create sent the same payload and operation ID.
- Chromium also verified real stale-version 404 recovery on both reporting routes, all five Holdings sort columns in both directions with zero and missing values, and focus retention across repeated RTL keyboard sorts.
- Holdings also passed loading, empty, error, and unpublished states. An Insights saved view sent its account scope and benchmark, and a period change sent a new date range.
- Ledger validation displayed a synthetic server field error on Amount, then accepted the edit. CSV preview and commit accepted one synthetic row.

## Quality review

- Security plan and task reviews found no change to the owner authorization, same-origin transport, or persisted financial data. The branch review compared a temporary local snapshot of the frontend diff with its baseline, including uncommitted implementation files. It found no confirmed new security issue in that scope.
- Architecture Guard identified unstable Holdings cell and header renderers. The correction was reviewed and the keyboard scenario passed in Chromium. The feature import guard and query identity tests also passed.
- SpecAssay passed the repository's configured one-ID pilot. That configuration covers the traceability pilot, outside this frontend feature.
- Verify matched the implemented slices to the requirements and existing contracts. All six success criteria were validated with synthetic data in the [QA report](qa/qa-20261212.md).
