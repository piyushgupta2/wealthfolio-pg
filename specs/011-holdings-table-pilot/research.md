# Research — Frontend modularity

- **Queries.** Use the installed TanStack Query queryOptions. Canonicalize account sets where the backend treats them as unordered. Keep currency, benchmark, period, and XIRR inclusion in relevant keys.
- **Holdings.** Pass the feature's existing ordered positions to the shared table. Reuse its rendering while retaining URL sort controls, row headers, captions, and mobile cards.
- **Forms.** Use the existing React Hook Form only where it removes validation or draft state. Retain activity operation IDs across retries, and keep financial inputs as strings.
- **Tooling.** Use Knip to audit configured entries. Generate Dashboard overview types with openapi-typescript from a narrowed offline schema. The generated type pilot keeps the existing transport.
