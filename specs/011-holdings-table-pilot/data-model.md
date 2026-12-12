# Data Model — Existing frontend state

- Portfolio queries identify the publication and all parameters affecting the result. Version or scope changes produce a different cache entry.
- Holdings view state comes from its existing account, search, sort, and order URL values. Exact amounts and missing values retain their current meaning.
- Ledger create retries carry the original operation ID and request facts. Planning form values retain their decimal string representation.
