# Implementation Plan — Backend modularity

**Spec** [Backend modularity](spec.md)  
**Date** 2026-12-12

## Technical context and constitution check

Use the existing Python, FastAPI, Pydantic v2, Firestore SDK, pytest, and Cloud Run Job interfaces. Keep one app factory and the existing deployment commands. The HTTP contract remains compatible with the frontend, and owner middleware, transaction claims, exact decimals, and version-pinned publication retain their current behavior. Verify the shared workspace and backend constitution requirements through app-factory tests, pure calculation tests, and the loopback emulator. Use synthetic fixtures and isolated demo projects.

## Sequence

1. Give published reads and valuation separate owners under the portfolio package. Keep response models at the HTTP boundary and update dashboard, intraday, planning, and assistant consumers.
2. Move job dispatch and job status contracts to the shared job boundary. Preserve accepted and failed dispatch behavior, confirmation and expiry semantics, and the job environment variables.
3. Group market providers, transport, calendar rules, refresh workflow, and market persistence under market data. Keep the current command as the adapter that sets up the runtime and calls the workflow.
4. Separate portfolio rebuild inputs, calculation, and projection persistence. Keep ledger and history iteration bounded and preserve the write ordering, retry conditions, and publication transaction.

Use [research](research.md) for design choices, [data model](data-model.md) and [contracts](contracts/interfaces.md) for compatibility, and the [quickstart](quickstart.md) to verify each slice.
