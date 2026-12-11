import base64
import binascii
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID, NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from google.api_core.exceptions import AlreadyExists
from google.cloud.firestore_v1.base_query import FieldFilter

from .asset_logos import saved_logo_url
from .holdings import final_cash
from .ledger_models import Activity, ActivityInput, ImportReceipt, Instrument, InstrumentInput, LedgerPage
from .store import PAGE_SIZE, READ_OPTIONS, WorkspaceStore, in_transaction

UTC = timezone.utc
INSTRUMENT_FIELDS = ("symbol", "kind", "currency", "venue")
PAGE_FIELDS = sorted((set(Activity.model_fields) - {"id", "asset_symbol", "asset_logo_url"})
                     | {"effective_type", "created_at"})


class LedgerError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def digest(value) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def stable_id(namespace: str, *parts: str) -> str:
    return str(uuid5(NAMESPACE_URL, "wealthfolio:" + namespace + ":" + digest(parts)))


def document_id(value: str) -> bool:
    return bool(value and len(value.encode()) <= 256 and "/" not in value
                and value not in {".", ".."} and not (value.startswith("__") and value.endswith("__")))


def day_start(day: date, zone: str) -> datetime:
    try:
        return datetime.combine(day, time.min, ZoneInfo(zone)).astimezone(UTC)
    except (OverflowError, ValueError):
        raise LedgerError(422, "The activity date is outside the supported range.") from None


@dataclass(frozen=True)
class LedgerEntry:
    id: str
    key: str
    fingerprint: str
    fields: dict


def activity_record(data: ActivityInput, zone: str, now: datetime) -> dict:
    fields = data.model_dump(mode="json", include=set(ActivityInput.model_fields))
    return fields | {
        "occurred_at": day_start(data.activity_date, zone),
        "effective_type": data.activity_type,
        "created_at": now,
        "updated_at": now,
        "version": 1,
        "editable": True,
        "status": "POSTED",
        "needs_review": False,
    }


def to_activity(id: str, fields: dict, writable: bool, instrument: dict | None = None) -> Activity:
    instrument = instrument or {}
    public = {key: fields[key] for key in Activity.model_fields if key in fields}
    return Activity(**(public | {
        "id": id,
        "activity_type": fields["effective_type"],
        "asset_symbol": instrument.get("symbol"),
        "asset_logo_url": saved_logo_url(instrument),
        "notes": (fields.get("notes") or "")[:400] or None,
        "editable": fields["editable"] and writable,
    }))


class LedgerStore(WorkspaceStore):
    def __init__(self, client):
        super().__init__(client)
        self.activities = self.workspace.collection("activities")
        self.keys = self.workspace.collection("activityKeys")
        self.assets = self.workspace.collection("assets")

    def _lookup(self, ref, transaction=None):
        snapshot = ref.get(transaction=transaction, **READ_OPTIONS)
        return snapshot.to_dict() if snapshot.exists else None

    def _many(self, refs, transaction=None, field_paths=None):
        refs = list(set(refs))
        if not refs:
            return {}
        return {
            snap.reference: snap.to_dict()
            for snap in self.client.get_all(
                refs, field_paths=field_paths, transaction=transaction, **READ_OPTIONS
            )
        }

    def account(self, id: str, transaction=None, writable=False):
        account = self._lookup(self.accounts.document(id), transaction)
        if account is None:
            raise LedgerError(404, "The account no longer exists.")
        if writable and account["is_archived"]:
            raise LedgerError(409, "Restore this account before changing its activities.")
        return account

    def zone(self, transaction=None, required=True) -> str:
        settings = self._lookup(self.workspace, transaction) or {}
        zone = settings.get("timezone")
        if required and not zone:
            raise LedgerError(422, "Set a workspace timezone before recording activities.")
        return zone or "UTC"

    def add_asset(self, data: InstrumentInput) -> Instrument:
        fields = data.model_dump()
        id = stable_id("asset", data.symbol, data.kind, data.venue or "", data.currency)
        ref = self.assets.document(id)

        def apply(tx):
            current = self._lookup(ref, tx)
            if current is None:
                tx.create(ref, fields)
                if data.contract_multiplier:
                    self._advance_revision(tx)
            elif data.contract_multiplier and current.get("contract_multiplier") != data.contract_multiplier:
                raise LedgerError(409, "The instrument already exists with a different contract multiplier.")
            actual = current or fields
            return Instrument(id=id, **{key: actual.get(key) for key in Instrument.model_fields if key != "id"})

        return in_transaction(self.client, apply)

    def find_assets(self, symbol="", kind=None, currency=None, limit=50) -> list[Instrument]:
        query = (self.assets.where(filter=FieldFilter("symbol", "==", symbol))
                 if symbol else self.assets.order_by("symbol"))
        if kind:
            query = query.where(filter=FieldFilter("kind", "==", kind))
        if currency:
            query = query.where(filter=FieldFilter("currency", "==", currency))
        return [Instrument(id=s.id, **{
            k: s.get(k) for k in INSTRUMENT_FIELDS
        }) for s in query.select(INSTRUMENT_FIELDS).limit(limit).get(**READ_OPTIONS)]

    def _asset_refs(self, ids):
        refs = {}
        for id in ids:
            if id and not document_id(id):
                raise LedgerError(422, "Choose a valid local instrument.")
            if id:
                refs[id] = self.assets.document(id)
        return refs

    def page(self, account_id: UUID, start, end, activity_type, cursor) -> LedgerPage:
        account_id = str(account_id)
        account = self.account(account_id)
        zone = self.zone(required=False) if start or end else "UTC"
        if start and end and start > end:
            raise LedgerError(422, "The start date must precede the end date.")
        scope = digest([account_id, start, end, activity_type, zone])
        query = self.activities.where(filter=FieldFilter("account_id", "==", account_id))
        if activity_type:
            query = query.where(filter=FieldFilter("effective_type", "==", activity_type))
        if start:
            query = query.where(filter=FieldFilter("occurred_at", ">=", day_start(start, zone)))
        if end:
            if end == date.max:
                raise LedgerError(422, "Choose an earlier end date.")
            query = query.where(filter=FieldFilter("occurred_at", "<", day_start(end + timedelta(days=1), zone)))
        for column in ("occurred_at", "created_at", "__name__"):
            query = query.order_by(column, direction="DESCENDING")
        if cursor:
            try:
                token, occurred, created, id = json.loads(base64.urlsafe_b64decode(cursor))
                if token != scope or not document_id(id):
                    raise ValueError
                query = query.start_after({
                    "occurred_at": datetime.fromisoformat(occurred),
                    "created_at": datetime.fromisoformat(created),
                    "__name__": self.activities.document(id),
                })
            except (ValueError, TypeError, binascii.Error, UnicodeError):
                raise LedgerError(422, "The cursor is invalid for these ledger filters.") from None
        rows = query.select(PAGE_FIELDS).limit(PAGE_SIZE + 1).get(**READ_OPTIONS)
        shown = rows[:PAGE_SIZE]
        assets = self._asset_refs(s.to_dict().get("asset_id") for s in shown)
        instruments = self._many(assets.values(), field_paths=["symbol", "yahoo_quote"])
        items = []
        for row in shown:
            fields = row.to_dict()
            instrument = instruments.get(assets.get(fields.get("asset_id"))) or {}
            items.append(to_activity(row.id, fields, not account["is_archived"], instrument))
        token = None
        if len(rows) > PAGE_SIZE:
            last = shown[-1]
            token = base64.urlsafe_b64encode(json.dumps([
                scope, last.get("occurred_at").isoformat(), last.get("created_at").isoformat(), last.id,
            ], separators=(",", ":")).encode()).decode()
        return LedgerPage(items=items, next_cursor=token)

    def write_entries(self, entries: list[LedgerEntry], *, zone=None, archived=False, requires_transactions=False) -> ImportReceipt:
        if len(entries) > 50:
            raise LedgerError(413, "A ledger transaction can contain at most 50 activities.")
        if not entries:
            return ImportReceipt(committed=0, skipped=0, ids=[])
        accounts = {entry.fields["account_id"] for entry in entries}
        assets = self._asset_refs(entry.fields.get("asset_id") for entry in entries)
        refs = {entry.key: self.keys.document(entry.key) for entry in entries}

        def apply(tx):
            for id in accounts:
                account = self.account(id, tx, writable=not archived)
                if requires_transactions and account.get("tracking_mode") == "HOLDINGS":
                    raise LedgerError(422, "An event requires transaction-tracked accounts.")
            if zone is not None and self.zone(tx) != zone:
                raise LedgerError(409, "The workspace timezone changed. Recreate the preview or entry.")
            instruments = self._many(assets.values(), tx)
            if any(not instruments.get(ref) for ref in assets.values()):
                raise LedgerError(422, "Choose an existing local instrument.")
            reservations = self._many(refs.values(), tx)
            pending = {}
            ids = []
            for entry in entries:
                prior = reservations.get(refs[entry.key]) or pending.get(entry.key)
                if prior is not None and (
                    prior["fingerprint"] != entry.fingerprint
                    or (archived and prior["activity_id"] != entry.id)
                ):
                    raise LedgerError(409, "An import identity already exists with different values.")
                if prior is None:
                    pending[entry.key] = {"activity_id": entry.id, "fingerprint": entry.fingerprint}
                ids.append(prior["activity_id"] if prior else entry.id)
            if pending:
                written = set()
                for entry in entries:
                    if entry.key in pending and entry.key not in written:
                        fields = dict(entry.fields)
                        if not archived:
                            asset = instruments.get(assets.get(fields.get("asset_id"))) or {}
                            final_cash(fields, asset)
                        tx.create(self.activities.document(entry.id), fields)
                        tx.create(refs[entry.key], pending[entry.key])
                        written.add(entry.key)
                self._advance_revision(tx)
            return ImportReceipt(committed=len(pending), skipped=len(entries) - len(pending), ids=ids)

        try:
            return in_transaction(self.client, apply)
        except AlreadyExists:
            raise LedgerError(409, "An activity with this ID already exists.") from None

    def save_manual(self, data):
        zone = self.zone()
        id = str(data.operation_id)
        entry = LedgerEntry(id, digest(["manual", id]),
                            digest(data.model_dump(mode="json", exclude={"operation_id"})),
                            activity_record(data, zone, datetime.now(UTC)))
        return self.write_entries([entry], zone=zone)

    def change(self, id: str, data=None):
        if not document_id(id):
            raise LedgerError(422, "Invalid activity ID.")
        ref = self.activities.document(id)

        def apply(tx):
            current = self._lookup(ref, tx)
            if current is None:
                if data is None:
                    return
                raise LedgerError(404, "The activity no longer exists.")
            if not current["editable"]:
                raise LedgerError(409, "This historical or linked activity is read-only.")
            account = current["account_id"]
            self.account(account, tx, writable=True)
            if data is None:
                tx.delete(ref)
                self._advance_revision(tx)
                return
            if account != str(data.account_id) or current["version"] != data.version:
                raise LedgerError(409, "The activity changed. Reload it before saving.")
            asset = self._asset_refs([data.asset_id]).get(data.asset_id)
            instrument = self._lookup(asset, tx) if asset else None
            if asset and not instrument:
                raise LedgerError(422, "Choose an existing local instrument.")
            zone = self.zone(tx)
            fields = activity_record(data, zone, datetime.now(UTC))
            if current.get("cash_derived") and fields["amount"] == current.get("amount"):
                fields["amount"] = None
            if not current.get("legacy"):
                final_cash(fields, instrument or {})
                fields.setdefault("cash_derived", False)
                fields.setdefault("cash_direction", None)
            # Editing other fields must preserve an existing intraday instant and source facts.
            if fields["activity_date"] == current["activity_date"]:
                fields["occurred_at"] = current["occurred_at"]
            if current.get("legacy"):
                fields.pop("activity_type")
                if fields["effective_type"] != current["effective_type"]:
                    fields["activity_type_override"] = fields["effective_type"]
            changes = {key: value for key, value in fields.items()
                       if key not in {"created_at", "updated_at", "version", "editable", "status", "needs_review"}
                       and value != current.get(key)}
            if changes:
                changes.update(version=current["version"] + 1, updated_at=datetime.now(UTC), is_user_modified=True)
                tx.update(ref, changes)
                if changes.keys() - {"notes", "version", "updated_at", "is_user_modified"}:
                    self._advance_revision(tx)
            return to_activity(id, current | changes, True, instrument)

        return in_transaction(self.client, apply)
