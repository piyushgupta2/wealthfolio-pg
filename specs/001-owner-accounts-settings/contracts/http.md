# Wave 1 HTTP contract

The protected same-origin shell and all `/api/v1` routes require the verified owner.
Private responses use `Cache-Control: no-store`. Mutations accept only the configured
origin and JSON where a body is required. Production never enables local identity.
The managed gateway can redirect browser navigation to sign-in before FastAPI is
reached. API callers must handle an intercepted or expired session as an access failure.

| Method and path | Input | Successful result |
| --- | --- | --- |
| `GET /api/v1/accounts` | `archived=false\|true`, optional `cursor` scoped to that state | `200` with `{ items: Account[], nextCursor: string \| null }`. Up to 50 accounts. |
| `POST /api/v1/accounts` | `{ id, name, accountType, currency, trackingMode }` | `201` with the stored account. A matching replay returns `200` with that account. |
| `PUT /api/v1/accounts/{id}` | `{ name, accountType, currency, trackingMode }` | `200` with the edited account. |
| `PUT /api/v1/accounts/{id}/archive` | `{ isArchived: boolean }` | `200` with the resulting account. |
| `DELETE /api/v1/accounts/{id}?confirmed=true` | Explicit owner confirmation | `204` after deletion or when the account is already absent. |
| `GET /api/v1/settings` | None | `200` with `{ baseCurrency: string \| null, timezone: string \| null }`. |
| `PUT /api/v1/settings` | `{ baseCurrency: string, timezone: string }` | `200` with the persisted settings. |

An `Account` response contains `id`, `name`, `accountType`, `currency`,
`trackingMode`, and `isArchived`. Inputs follow the [data model](../data-model.md).
The create action retains its UUID and submitted values while the write outcome is
unknown. The frontend refreshes affected query data after a successful mutation and
keeps the last confirmed values current when a save fails.

API errors use `{ code, message, fieldErrors? }` with optional field keys matching
the request contract. Do not expose Firestore internals or include submitted values
in error details.

| Status | Meaning |
| --- | --- |
| `401` | Missing, invalid, or expired identity. Prompt the owner to sign in again and retain unsaved input in memory while the page remains open. |
| `403` | Authenticated identity is not the owner, or a mutation origin is missing or not allowed. |
| `404` | Unknown API path, or a requested account does not exist for edit or archive. |
| `409` | Account has financial dependents or the create ID already exists with different metadata. |
| `422` | Invalid input, cursor, or delete confirmation. |
| `503` | Firestore is unavailable, an operation deadline is exceeded, or the service reports quota exhaustion. Preserve confirmed UI values and show a retry or deferred state. |

Browser routes `/` and `/accounts` open accounts and `/settings` opens preferences.
An unsupported browser route shows the unavailable view. Missing assets and unknown
API paths never receive HTML from the SPA fallback.
