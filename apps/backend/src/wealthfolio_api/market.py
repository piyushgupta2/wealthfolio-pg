"""Stored market facts and date-specific owner overrides."""

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from google.cloud.firestore_v1.base_query import FieldFilter

from .ledger import LedgerError, digest, document_id
from .ledger_models import exact_value
from .models import SUPPORTED_CURRENCIES
from .store import READ_OPTIONS, in_transaction

GROUPS = 4
MAX_HISTORY_DAYS = 366
KEY_PATTERN = r"^(price|fx):.{1,70}$"


def key_parts(key):
    if not isinstance(key, str) or not re.fullmatch(KEY_PATTERN, key):
        raise LedgerError(422, "Choose a price instrument or currency pair.")
    kind, target = key.split(":", 1)
    if kind == "price" and document_id(target):
        return kind, target, None
    if kind == "fx":
        first, _, second = target.partition("-")
        if first in SUPPORTED_CURRENCIES and second in SUPPORTED_CURRENCIES and first != second:
            return kind, first, second
    raise LedgerError(422, "Choose a price instrument or currency pair.")


def market_value(value):
    value = exact_value(value)
    if value.startswith("-") or value == "0":
        raise ValueError("A market price or exchange rate must be positive.")
    return value


@dataclass(frozen=True)
class MarketPoint:
    key: str
    value: str
    day: date
    observed_at: datetime
    source: str

    def record(self):
        return {
            "value": market_value(self.value), "day": self.day.isoformat(),
            "observed_at": self.observed_at, "source": self.source,
        }


def months(start, end):
    month = start.replace(day=1)
    while month <= end:
        yield month.strftime("%Y-%m")
        if month.year == end.year and month.month == end.month:
            return
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)


class MarketStore:
    def __init__(self, store):
        self.store = store
        self.client = store.client
        self.cache = self.client.collection("marketCache")
        self.series = self.client.collection("marketSeries")
        self.overrides = store.workspace.collection("priceOverrides")

    def group(self, key):
        slot = hashlib.sha256(key.encode()).digest()[0] % GROUPS
        return self.cache.document(f"main-{slot}")

    def month(self, key, month):
        return self.series.document(digest(key)).collection("months").document(month)

    def cache_groups(self):
        refs = [self.cache.document(f"main-{slot}") for slot in range(GROUPS)]
        return [group or {} for group in self.store._many(refs).values()]

    def latest(self):
        return self.visible_points(self.cache_groups())

    def visible_points(self, groups):
        result = {}
        for group in groups:
            result.update(group.get("entries", {}))
            for key, manual in group.get("manual", {}).items():
                if key not in result or manual["day"] >= result[key]["day"]:
                    result[key] = manual
        return result

    def history(self, key, start, end):
        key_parts(key)
        if end < start or (end - start).days >= MAX_HISTORY_DAYS:
            raise LedgerError(422, "Choose a history window of at most 366 days.")
        refs = [self.month(key, month) for month in months(start, end)]
        first, last = start.isoformat(), end.isoformat()
        days = {}
        for record in self.store._many(refs).values():
            for day, point in (record or {}).get("days", {}).items():
                if first <= day <= last:
                    days[day] = point
        query = self.overrides.where(filter=FieldFilter("key", "==", key))
        query = query.where(filter=FieldFilter("day", ">=", first)).where(filter=FieldFilter("day", "<=", last))
        for row in query.limit(MAX_HISTORY_DAYS).get(**READ_OPTIONS):
            days[row.get("day")] = row.get("point")
        return [days[day] for day in sorted(days)]

    def write(self, job, token, latest, historical):
        grouped, buckets, finalized = {}, {}, {}
        fetched_at = datetime.now(timezone.utc)
        for point in latest:
            entries = grouped.setdefault(self.group(point.key), {})
            if point.key not in entries or entries[point.key]["observed_at"] <= point.observed_at:
                entries[point.key] = point.record() | {"fetched_at": fetched_at}
        for point in historical:
            last_days = finalized.setdefault(self.group(point.key), {})
            date_key = point.day.isoformat()
            last_days[point.key] = max(last_days.get(point.key, ""), date_key)
            bucket = self.month(point.key, point.day.strftime("%Y-%m"))
            buckets.setdefault(bucket, (point.key, {}))[1][point.day.isoformat()] = point.record()
        if len(buckets) > 200:
            raise LedgerError(413, "Split historical market data into smaller windows.")

        def apply(tx):
            job.check(tx, token)
            existing = self.store._many([*grouped, *buckets, *finalized], tx)
            for ref in grouped.keys() | finalized.keys():
                incoming = grouped.get(ref, {})
                record = existing.get(ref) or {}
                entries = record.get("entries", {})
                merged = entries | {
                    key: point for key, point in incoming.items()
                    if key not in entries or point["observed_at"] >= entries[key]["observed_at"]
                }
                old_days = record.get("finalized", {})
                last_days = old_days | {key: day for key, day in finalized.get(ref, {}).items()
                                        if day > old_days.get(key, "")}
                if merged != entries or last_days != old_days:
                    tx.set(ref, {"entries": merged, "finalized": last_days}, merge=["entries", "finalized"])
            changed = False
            for ref, (key, incoming) in buckets.items():
                record = existing.get(ref) or {}
                days = record.get("days", {})
                if any(days.get(day) != point for day, point in incoming.items()):
                    tx.set(ref, {"key": key, "days": days | incoming})
                    changed = True
            if changed:
                self.store._advance_revision(tx)

        in_transaction(self.client, apply)

    def set_override(self, key, day, point=None, *, preserve_existing=False):
        kind, asset, _ = key_parts(key)
        ref = self.overrides.document(digest([key, day]))
        group = self.group(key)

        def apply(tx):
            if kind == "price" and not self.store._lookup(self.store.assets.document(asset), tx):
                raise LedgerError(404, "The instrument does not exist.")
            previous = self.store._lookup(ref, tx)
            old_point = (previous or {}).get("point")
            if old_point == point or (old_point and point and old_point["value"] == point["value"]):
                return False
            if old_point and preserve_existing:
                raise LedgerError(409, "An existing manual observation has a different value.")
            record = self.store._lookup(group, tx) or {}
            manual = record.get("manual", {})
            query = (self.overrides.where(filter=FieldFilter("key", "==", key))
                     .order_by("day", direction="DESCENDING").limit(2))
            candidates = [row.get("point") for row in query.get(transaction=tx, **READ_OPTIONS) if row.id != ref.id]
            if point is not None:
                candidates.append(point)
                tx.set(ref, {"key": key, "day": day, "point": point})
            else:
                tx.delete(ref)
            if candidates:
                manual[key] = max(candidates, key=lambda item: item["day"])
            else:
                manual.pop(key, None)
            tx.set(group, {"manual": manual}, merge=["manual"])
            self.store._advance_revision(tx)
            return True

        return in_transaction(self.client, apply)
