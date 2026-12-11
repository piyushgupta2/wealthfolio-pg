---
name: review-code
description: Review a diff or revision for correctness, regressions, compatibility, and missing verification. Use for review requests that call for findings and evidence.
---

# Review a change

- Inspect the requested revision and the nearest callers, tests, and applicable constitution. Follow the normal entry point and check behavior under missing data, failed requests, retries, or concurrent edits where relevant.
- For a behavior-preserving refactor, compare failure propagation, writes, background work, and user-edit precedence across the old and new paths. For financial changes, verify units, dates, missing-versus-zero behavior, and the publication version.
- Lead with concrete findings ordered by impact. Give each finding a file location, triggering condition, and consequence. Distinguish confirmed failures from gaps in verification.
- Keep review read-only unless the user requests fixes. If evidence is insufficient, state what was checked and what remains unverified.
