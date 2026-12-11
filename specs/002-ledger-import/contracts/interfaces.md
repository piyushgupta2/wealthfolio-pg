# Wave 2 proposed interfaces

All browser calls share Wave 1's owner gate, origin protection for writes, safe error envelope and private response headers. Rows use camelCase and decimal strings. Responses expose only fields required by the ledger or preview.

| Method and route | Contract |
| --- | --- |
| `GET /api/v1/activities` | Required `accountId`, optional date range, effective type, and scoped cursor. Returns up to 50 items and the next cursor. |
| `POST /api/v1/activities` | Client operation ID, active account, activity date, supported type and typed facts. Returns 201, or 200 for a matching replay. |
| `PUT /api/v1/activities/{id}` | Updates an eligible standalone row. Use a persisted expected version to reject stale edits. Initial scope keeps the account fixed. |
| `DELETE /api/v1/activities/{id}?confirmed=true` | Removes an eligible standalone row only after express confirmation. Success returns 204, including a replay of the confirmed delete. |
| `GET /api/v1/assets`, `POST /api/v1/assets` | Bounded local lookup and explicit manual instrument entry. Stable identity is selected by the owner before security activity entry. |
| `POST /api/v1/activities/import/preview` | Explicit account and UTF-8 CSV. Returns a bounded preview, row errors and digest for confirmation. No Firestore writes. |
| `POST /api/v1/activities/import` | Same account and content plus preview digest. Revalidates mutable references and idempotency transactionally. Returns committed and skipped counts and row identities. Blocking validation or source conflicts leave the batch unchanged. |

Use 401/403 for owner or origin failures, 404 for absent resources, 409 for stale edits, unsupported mutations or import conflicts, 413 for size/row limits, 422 for field/row errors and 503 for storage/quota failure. Repeat confirmation after an uncertain response with identical inputs. A changed file or interpretation requires a fresh preview.

## Local commands

Proposed entry point: `python -m wealthfolio_api.imports`. Provide `sqlite inventory`, `sqlite apply`, `sqlite reconcile`, and `csv apply`, with explicit source and target. Support a preview/dry-run for both sources, an explicit per-run write ceiling, and resumable checkpoints. Inventory and reconciliation report counts, conflict categories and exact per-account/currency/status aggregates for comparable fields. Keep user data in the local report and out of operational logs. The default target is the local demo emulator. Live use is separately authorized.
