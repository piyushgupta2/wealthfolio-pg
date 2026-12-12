# Verification — Backend modularity

Set up the Python development environment and loopback Firestore emulator using the [repository README](../../README.md). Run the full backend suite against isolated demo projects.

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 python -m pytest apps/backend/tests
```

Review dashboard, planning, assistant, and intraday tests for valuation parity. Review market tests for bounded provider calls and quote, FX, and NAV behavior. Review portfolio tests for exact accounting, retry, revision conflict, and publication behavior. Check both existing job commands with `--help` in the same environment.

## Execution results

- The pre-refactor backend suite passed 31 tests on the emulator. The refactored suite passed 34 tests, including three dependency-boundary tests.
- The offline OpenAPI comparison matched all 62 operations after resolving schema references and fixing the Python hash seed. Both job commands produced identical help output before and after the refactor.
- Provider calls were synthetic. Live provider access, deployed Cloud Run execution, and the optional MCP stdio subtest were outside this verification run. The MCP SDK was absent from the test environment.
