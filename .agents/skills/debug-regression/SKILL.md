---
name: debug-regression
description: Diagnose and fix observable application regressions by tracing the affected behavior, isolating the failing boundary, and verifying the correction with a focused reproduction.
---

# Debug a regression

- Record the expected result, observed result, and relevant input or UI state. Prefer a reproduction through the React route or FastAPI entry point that the user actually uses.
- Trace where the first incorrect value or state appears. For portfolio screens, compare the publication version, account scope, date range, currency, and missing-value status before changing calculations or rendering.
- Identify whether the cause is data, contract, cache identity, state transitions, or presentation. Repair the layer that owns the invariant and preserve behavior for other callers.
- Repeat the reproduction after the fix. Add a focused regression when existing coverage would miss a repeat. Report the symptom as unverified if the failing path could not be reproduced or exercised.
