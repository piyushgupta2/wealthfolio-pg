# Implementation Plan — Frontend modularity and library reuse

**Spec** [Frontend modularity](spec.md)  
**Date** 2026-12-12

## Design and constitution check

Keep Vite, React Router, the same-origin transport, and the current backend. Group routes and workflows by feature and export the small set of query and hook entry points that peers need. Use existing shared components and form tools. Keep publication IDs and request inputs in query keys, financial strings intact through form submission, and masking and keyboard semantics in the rendered view. Verify through the app shell and seeded test data.

## Slices

1. Inventory reachability, then collocate Dashboard, Insights, and related components and query definitions. Preserve route splitting and distinct request inputs.
2. Render desktop Holdings through the shared read-only table with external ordering. Retain the mobile card presentation.
3. Separate Ledger browsing, editing, and import, and Planning allocation, goals, and spending. Capture existing input and retry semantics.
4. Profile multiple Ledger pages on both viewports before proposing virtualization.
5. Generate Dashboard overview types offline, check drift, enforce feature imports, and remove confirmed dead frontend code.

See [research](research.md), [model](data-model.md), [contract](contracts/interfaces.md), and [verification](quickstart.md).
