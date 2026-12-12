# Data Model — Existing storage contracts

- **Published version** belongs to one workspace and identifies the revision used for its account, holdings, lot, and history documents. Staged results become active in a transaction that checks the job claim and current workspace revision.
- **Market observation** contains its instrument or FX key, value, observation day and time, and source. The existing grouped cache and monthly history remain readable. User overrides retain precedence.
- **Ledger inputs** retain existing activity IDs, deterministic order, and observed-position records. The rebuild continues to read them in bounded batches.
- **Job claim** belongs to one of the existing jobs and carries its token, state, expiry, and outcome. Stale claims cannot publish or overwrite a later execution.
