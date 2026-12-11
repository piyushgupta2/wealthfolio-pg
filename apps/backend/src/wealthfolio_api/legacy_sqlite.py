import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from decimal import Decimal, localcontext
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from .ledger import LedgerEntry, LedgerError, UTC, digest, document_id, stable_id
from .ledger_models import ActivityInput, MONEY_FIELDS, exact_value
from .models import Account

REQUIRED = {
    "accounts": {"id", "name", "account_type", "currency", "tracking_mode", "is_archived"},
    "assets": {"id", "kind", "display_code", "quote_ccy"},
    "activities": {
        "id", "account_id", "asset_id", "activity_type", "status", "activity_date",
        "currency", "created_at", "updated_at", *MONEY_FIELDS,
    },
}
PHASES = tuple(REQUIRED)
TIMES = {"occurred_at", "created_at", "updated_at"}


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def no_sidecar(path):
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise LedgerError(422, "Supply a consistent standalone SQLite snapshot without an active journal.")


@contextmanager
def open_snapshot(path: Path):
    path = path.resolve(strict=True)
    no_sidecar(path)
    with path.open("rb") as stream:
        if stream.read(16) != b"SQLite format 3\x00":
            raise LedgerError(422, "The snapshot is encrypted or is not a supported SQLite file.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
        for table, required in REQUIRED.items():
            cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            if not required <= cols:
                raise LedgerError(422, f"The snapshot has an unsupported {table} schema.")
        yield conn


def read_rows(conn, table, after=None):
    if table not in REQUIRED:
        raise ValueError("Unknown SQLite migration table.")
    sql = f"SELECT * FROM {table} ORDER BY id"
    if after is None:
        return conn.execute(sql)
    return conn.execute(f"SELECT * FROM {table} WHERE id > ? ORDER BY id", (after,))


def mapped_id(table, lineage, id):
    if not isinstance(id, str) or not id or len(id.encode()) > 1024:
        raise ValueError("Invalid legacy ID.")
    if table == "accounts":
        try:
            canonical = str(UUID(id))
        except ValueError:
            canonical = None
        return id if canonical == id else stable_id("legacy-account", lineage, id)
    if document_id(id) and len(id) <= 64:
        return id
    return stable_id("legacy-" + table, lineage, id)


def old_datetime(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def old_instant(value):
    result = old_datetime(value)
    return result.astimezone(UTC) if result.tzinfo else result.replace(tzinfo=UTC)


def source_payload(row, *, asset=False):
    payload = dict(row)
    if asset:
        payload.pop("provider_config", None)
    encoded = json.dumps(payload, ensure_ascii=False)
    if len(encoded.encode()) > 128 * 1024:
        raise ValueError("A legacy record exceeds the supported metadata size.")
    return payload


def to_record(table, row, lineage):
    id = mapped_id(table, lineage, row["id"])
    if table == "accounts":
        fields = Account(
            id=id, name=row["name"], currency=row["currency"], account_type=row["account_type"],
            tracking_mode=row["tracking_mode"], is_archived=bool(row["is_archived"]),
        ).model_dump(exclude={"id"})
        # Do not migrate connection configuration, account numbers, or credentials.
        provenance = {"id": row["id"], "name": row["name"], "account_type": row["account_type"]}
        return id, fields | {"legacy": {"workspace": lineage, "record": provenance}}
    if table == "assets":
        raw = source_payload(row, asset=True)
        symbol = raw.get("instrument_symbol") or raw["display_code"] or raw["id"]
        if not isinstance(symbol, str) or not isinstance(raw["quote_ccy"], str):
            raise ValueError("Missing asset identity.")
        return id, {
            "symbol": symbol.upper(), "kind": raw.get("instrument_type") or raw["kind"],
            "currency": raw["quote_ccy"], "venue": raw.get("instrument_exchange_mic"),
            "legacy": {"workspace": lineage, "record": raw},
        }
    raw = source_payload(row)
    occurred = old_instant(raw["activity_date"])
    override = raw.get("activity_type_override")
    effective = override.strip() if override and override.strip() else raw["activity_type"]
    fields = {
        "account_id": mapped_id("accounts", lineage, raw["account_id"]),
        "asset_id": mapped_id("assets", lineage, raw["asset_id"]) if raw["asset_id"] else None,
        "activity_date": old_datetime(raw["activity_date"]).date().isoformat(),
        "settlement_date": old_datetime(raw["settlement_date"]).date().isoformat() if raw.get("settlement_date") else None,
        "occurred_at": occurred,
        "created_at": old_instant(raw["created_at"]), "updated_at": old_instant(raw["updated_at"]),
        "version": 1, "activity_type": raw["activity_type"], "effective_type": effective,
        "status": raw["status"], "needs_review": bool(raw.get("needs_review")),
        "is_user_modified": bool(raw.get("is_user_modified")),
        "legacy": {"workspace": lineage, "record": raw},
    }
    for field in ("activity_type_override", "source_type", "subtype", "currency", "notes",
                  "source_system", "source_record_id", "source_group_id", "idempotency_key", "import_run_id"):
        fields[field] = raw.get(field)
    fields.update({field: exact_value(raw[field]) if raw[field] is not None else None for field in MONEY_FIELDS})
    try:
        ActivityInput.model_validate({
            key: (effective if key == "activity_type" else fields.get(key))
            for key in ActivityInput.model_fields
        })
    except ValidationError:
        fields["editable"] = False
    else:
        fields["editable"] = (
            raw["status"] == "POSTED" and not raw.get("source_group_id") and not fields["needs_review"]
            and not fields["subtype"] and not fields["activity_type_override"]
        )
    fields["notes"] = (fields.get("notes") or "")[:400] or None
    return id, fields


def legacy_entry(id, fields):
    raw = fields["legacy"]
    if fields["source_system"] and fields["source_record_id"]:
        key = digest(["source", fields["account_id"], fields["source_system"], fields["source_record_id"]])
    else:
        key = digest(["legacy", raw["workspace"], raw["record"]["id"]])
    return LedgerEntry(id, key, digest(raw), fields)


def inventory(conn, lineage):
    counts, failures = {}, []
    error_count = 0
    for table in PHASES:
        counts[table] = 0
        for ordinal, row in enumerate(read_rows(conn, table), 1):
            counts[table] += 1
            try:
                to_record(table, row, lineage)
            except (ValueError, TypeError, OverflowError):
                error_count += 1
                if len(failures) < 30:
                    failures.append({"table": table, "row": ordinal, "error": "invalid_record"})
    dangling = conn.execute("""
        SELECT count(*) FROM activities t
        LEFT JOIN accounts a ON a.id = t.account_id
        LEFT JOIN assets s ON s.id = t.asset_id
        WHERE a.id IS NULL OR (t.asset_id IS NOT NULL AND s.id IS NULL)
    """).fetchone()[0]
    duplicates = conn.execute("""
        SELECT COUNT(*) FROM (SELECT id FROM accounts GROUP BY id HAVING COUNT(*) > 1
        UNION ALL SELECT id FROM assets GROUP BY id HAVING COUNT(*) > 1
        UNION ALL SELECT id FROM activities GROUP BY id HAVING COUNT(*) > 1)
    """).fetchone()[0]
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(activities)")}
    if {"source_system", "source_record_id"} <= cols:
        duplicates += conn.execute("""
            SELECT COUNT(*) FROM (SELECT 1 FROM activities
            WHERE source_system != '' AND source_record_id != ''
            GROUP BY account_id, source_system, source_record_id HAVING COUNT(*) > 1)
        """).fetchone()[0]
    deferred = {}
    for table in ("quotes", "holdings_snapshots", "account_snapshots", "snapshots", "lots"):
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            deferred[table] = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            if table == "quotes" and "source" in {r["name"] for r in conn.execute("PRAGMA table_info(quotes)")}:
                deferred["manual_quotes"] = conn.execute(
                    "SELECT count(*) FROM quotes WHERE upper(source) = 'MANUAL'"
                ).fetchone()[0]
    activity_batches = (counts["activities"] + 49) // 50
    metadata_batches = sum((counts[t] + 49) // 50 for t in PHASES[:2])
    return {
        "records": counts, "deferred": deferred, "invalid": error_count,
        "dangling": dangling, "duplicate_identities": duplicates, "samples": failures,
        "estimated_writes": counts["accounts"] + counts["assets"] + 2 * counts["activities"]
        + activity_batches + metadata_batches,
    }


def comparable(target, expected):
    if target is None:
        return False
    return all(target.get(key) == expected[key] for key in expected if key not in {"updated_at", "version"})


def add_aggregates(aggregates, record):
    bucket = aggregate_bucket(aggregates, record)
    bucket["count"] += 1
    with localcontext() as context:
        context.prec = 100
        for field in MONEY_FIELDS:
            value = record.get(field)
            if value is not None:
                bucket[field] = bucket.get(field, Decimal(0)) + Decimal(value)


def aggregate_bucket(aggregates, record):
    key = tuple(record[field] for field in ("account_id", "currency", "status"))
    return aggregates.setdefault(key, {"count": 0})
