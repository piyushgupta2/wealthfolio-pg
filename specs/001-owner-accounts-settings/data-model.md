# Wave 1 Firestore data model

Paths and document field names follow the [backend architecture](../../apps/backend/ARCHITECTURE.md). The [API](contracts/http.md) uses camelCase for its React callers.

| Entity.field | Storage and invariant |
| --- | --- |
| `OwnerIdentity.subject` | One stable, non-empty subject configured at the server and compared against the verified managed assertion. No owner document or profile selection. |
| `WorkspaceSettings.base_currency` | `portfolios/main`. Supported three-letter currency from the Wave 1 allowlist, initially absent. The allowlist derives from existing frontend account/currency choices in `packages/ui/src/lib/currencies.ts`, excluding quote-only units. |
| `WorkspaceSettings.timezone` | `portfolios/main`. IANA time zone accepted by Python `zoneinfo`, initially absent. Both settings are required on save. |
| `WorkspaceSettings.input_revision` | Non-negative integer on the workspace document, interpreted as zero when absent. Increment atomically on account creation, deletion, archive or restore, type/currency/tracking change, or settings change. A name-only edit or no-op does not increment. Publication fields are introduced with projections. |
| `FinancialAccount.id` | UUID document ID under `portfolios/main/accounts/{accountId}`. Generated once per create attempt by the browser and reused on retry. Immutable after creation. |
| `FinancialAccount.name` | Trimmed, 2–50 characters, matching the existing form limits. |
| `FinancialAccount.account_type` | One of `SECURITIES`, `CASH`, `CREDIT_CARD`, or `CRYPTOCURRENCY`. |
| `FinancialAccount.currency` | Same supported currency set as base currency. Settings changes do not rewrite accounts. |
| `FinancialAccount.tracking_mode` | `TRANSACTIONS`, `HOLDINGS`, or `NOT_SET`. `CREDIT_CARD` does not accept `HOLDINGS`. |
| `FinancialAccount.is_archived` | Boolean. Defaults to false. An archive or restore changes state on the existing document. |

Read account pages by archive state and document ID, 50 results per page maximum, plus one lookahead to produce the next cursor. Reads do not create the workspace document. Account mutations and settings saves use transactions when comparing persisted state and writing the revision. Repeated create with the same ID and matching metadata returns the stored account without another write. An ID collision with different metadata returns conflict. Repeating archive/restore with the same target state is a no-op.

For confirmed deletion, read the account and query `activities` and `observedSnapshots` under the same workspace by `account_id`, limiting each lookup to one result. Refuse if either matches. Delete only the account when both are empty and update the workspace revision atomically. A repeated delete of an absent account succeeds without advancing the revision. Later waves must update the guard for new dependent record types and transactionally check the account when introducing writers.
