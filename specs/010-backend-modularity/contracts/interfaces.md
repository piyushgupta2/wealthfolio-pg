# Interfaces — Backend modularity

- HTTP callers keep the existing /api/v1 routes, request and response shapes, status codes, and owner authorization. Dashboard, planning, assistant, and portfolio reads retain their existing version and scope semantics.
- The market refresh and rebuild endpoints keep returning 202 and their respective status URLs for accepted requests.
- Existing deployments continue to invoke `python -m wealthfolio_api.market_job` and `python -m wealthfolio_api.portfolio_job` with the same arguments and environment variables.
- Firestore collections, document fields, and index configuration remain compatible with previous code.
