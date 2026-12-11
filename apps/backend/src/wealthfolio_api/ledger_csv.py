import csv
import hashlib
from datetime import datetime
from io import StringIO

from pydantic import ValidationError

from .ledger import LedgerEntry, LedgerError, UTC, activity_record, digest, stable_id, to_activity
from .ledger_models import ActivityInput, CSV_BYTES, CSV_ROWS, ImportPreview, ImportRow, MONEY_FIELDS

REQUIRED = {"date", "type", "currency"}
OPTIONAL = {
    "symbol", "instrumenttype", "quantity", "unit_price", "amount", "fee", "tax",
    "comment", "fxrate", "subtype", "settlementdate", "sourcerecordid", "sourcesystem",
}


def csv_rows(stream):
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader, [])
        names = [value.strip().lower().lstrip("\ufeff") for value in header]
        if not REQUIRED <= set(names) or len(set(names)) != len(names) or set(names) - REQUIRED - OPTIONAL:
            raise LedgerError(422, "Use the built-in activity CSV headers, including date, type, and currency.")
        previous = reader.line_num
        for values in reader:
            line = previous + 1
            previous = reader.line_num
            if not values:
                continue
            if len(values) != len(names):
                yield line, None
                continue
            yield line, dict(zip(names, (value.strip() for value in values), strict=True))
    except csv.Error:
        raise LedgerError(422, "The CSV is malformed or contains an oversized field.") from None


def parse_row(store, row, account, zone, file_digest, line, when, instruments):
    if row is None:
        raise LedgerError(422, "The row does not match the CSV header.")
    symbol = row.get("symbol", "").upper()
    kind = row.get("instrumenttype", "").upper()
    currency = row["currency"].upper()
    asset = None
    if symbol:
        key = (symbol, kind, currency)
        if key not in instruments:
            instruments[key] = store.find_assets(symbol, kind, currency, limit=2)
        matches = instruments[key]
        if len(matches) != 1:
            raise LedgerError(422, "Add or disambiguate this instrument in Activities before importing.")
        asset = matches[0]
    fields = {field: row.get(field) or None for field in MONEY_FIELDS}
    fields["fx_rate"] = row.get("fxrate") or None
    data = ActivityInput(
        account_id=account, activity_date=row["date"], settlement_date=row.get("settlementdate") or None,
        activity_type=row["type"].upper(), asset_id=asset.id if asset else None, currency=currency,
        subtype=row.get("subtype") or None, notes=row.get("comment") or None, **fields,
    )
    external = row.get("sourcerecordid") or None
    source = row.get("sourcesystem") or None
    if external and (not source or len(external) > 128 or len(source) > 64):
        raise LedgerError(422, "A source record ID requires a source system and bounded identifiers.")
    identity = digest(["source", str(account), source, external] if external
                      else ["csv", str(account), file_digest, line])
    record = activity_record(data, zone, when) | {
        "source_type": row["type"], "source_record_id": external,
        "source_system": source if external else None,
    }
    entry = LedgerEntry(
        stable_id("csv", identity), identity, digest(data.model_dump(mode="json")), record
    )
    return entry, asset.symbol if asset else None


def row_error(exc):
    if isinstance(exc, LedgerError):
        return str(exc)
    first = exc.errors()[0]
    field = first["loc"][-1] if first["loc"] else None
    return f"{field}: {first['msg']}" if field else first["msg"]


def prepare_csv(store, account, content):
    if len(content.encode("utf-8")) > CSV_BYTES:
        raise LedgerError(413, "Use the local CLI for CSVs larger than 64 KiB.")
    store.account(str(account), writable=True)
    zone = store.zone()
    file_digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    when = datetime.now(UTC)
    rows, entries, instruments = [], [], {}
    for line, values in csv_rows(StringIO(content, newline="")):
        if len(rows) >= CSV_ROWS:
            raise LedgerError(413, "Use the local CLI for CSVs with more than 50 rows.")
        try:
            entry, symbol = parse_row(store, values, account, zone, file_digest, line, when, instruments)
        except (ValidationError, LedgerError) as exc:
            rows.append(ImportRow(row=line, error=row_error(exc)))
        else:
            rows.append(ImportRow(row=line, activity=to_activity(entry.id, entry.fields, True, symbol)))
            entries.append(entry)
    if not rows:
        raise LedgerError(422, "The CSV has no activity rows.")
    preview = ImportPreview(
        digest=digest([str(account), file_digest, zone, [row.fingerprint for row in entries]]), rows=rows
    )
    return preview, entries, zone
