# Wave 2 Firestore data model

All paths live under the existing `portfolios/main` workspace. Use Wave 1 serializers for account fields and preserve audit/provenance separately from public responses.

| Path | Fields and access |
| --- | --- |
| `accounts/{accountId}` | Preserve name, currency, type, tracking and archive state. Retain canonical legacy UUIDs. If the snapshot contains noncanonical IDs, document an explicit one-to-one deterministic mapping and retain the original ID. Report collisions and Wave 1 validation incompatibilities before writing. |
| `assets/{assetId}` | Minimal local identity with symbol, instrument kind, venue if applicable, and currency. Preserve source asset identifiers and accounting-relevant instrument and quote metadata on migration, including contract multipliers where present. Link activities by asset ID. |
| `activities/{activityId}` | Required account ID and optional asset ID. Record `occurred_at`, optional settlement date, creation/update times, raw and effective type, override, source type, subtype, status, review/user-edit flags, currency and exact nullable decimal strings for quantity, price, amount, fee, tax and FX rate. Keep bounded notes and raw metadata unindexed. Preserve legacy IDs, import-run provenance and source system/record/group. Use a deterministic mapped ID only where an original cannot be a document ID. |
| `activityKeys/{keyHash}` | Hash of source identity, activity ID and original normalized payload fingerprint. This reservation survives an activity deletion so retries cannot recreate intentionally removed facts. Restrict deletes to supported, unlinked rows. |
| Workspace root | Increment `input_revision` in the same transaction as a real calculation-affecting mutation or import batch. A replay that writes nothing leaves it unchanged. |
| Local migration checkpoint | Snapshot digest, target project/database/workspace, phase, and last committed source primary key. Write with atomic replacement after a confirmed commit. A missing checkpoint is recoverable by bounded replay. |

Use UTC for instants. Manual and CSV date-only values use the configured workspace timezone and reject submission until it is configured. SQLite timestamps use source-version semantics and preserve the original value in provenance where normalization is needed. Reject invalid or ambiguous legacy data in preflight. Parse monetary values through `Decimal` and serialize canonical fixed-point strings. Preserve null separately from zero.

Create reservations from manual operation IDs, stable CSV source IDs, identical-file digest plus row ordinal, or stable legacy workspace identity plus activity ID. Use a different payload fingerprint from the identity key. If identity matches and the original fingerprint matches, consider the operation handled even if the owner later edited or deleted the activity. If the fingerprint differs, surface a conflict. Migrated and CSV data can only be automatically matched across import paths where their verified source identities agree.

List activities with account equality, optional effective-type equality, date bounds, then descending `occurred_at`, `created_at`, document ID. Scope the cursor to the account and filter values. Check the two query shapes before adding indexes. Derive archive eligibility from the account document and verify parent existence inside each write transaction.
