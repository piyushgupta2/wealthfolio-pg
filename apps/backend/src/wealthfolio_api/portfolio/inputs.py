from collections import defaultdict
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from google.cloud.firestore_v1.base_query import FieldFilter

from ..holdings import ONE, ZERO, metadata, number
from ..ledger import LedgerError, day_start
from ..market_data.observations import preferred_fx_point
from ..models import SUPPORTED_CURRENCIES
from ..store import READ_OPTIONS
from .limits import MAX_ACCOUNTS, MAX_ASSETS, PAGE


def iterate(query):
    cursor = None
    while True:
        page = (query.start_after(cursor) if cursor else query).limit(PAGE).get(**READ_OPTIONS)
        if not page:
            return
        yield from page
        if len(page) < PAGE:
            return
        cursor = page[-1]


def pair_transfers(store, accounts, end, zone):
    activities = store.activities
    groups = defaultdict(list)
    for field, values in (("effective_type", ["TRANSFER_IN", "TRANSFER_OUT"]),
                          ("subtype", ["CONVERSION_IN", "CONVERSION_OUT"])):
        query = activities.where(filter=FieldFilter(field, "in", values)).order_by("__name__")
        for doc in iterate(query.select(["account_id", "asset_id", "status", "subtype", "effective_type",
                                        "source_group_id", "occurred_at", "currency", "legacy", "metadata",
                                        "quantity", "external_transfer"])):
            row = doc.to_dict()
            group = row.get("source_group_id")
            if (not group or row["account_id"] not in accounts or row["status"] != "POSTED"
                    or row["occurred_at"].astimezone(zone).date() > end):
                continue
            account = accounts[row["account_id"]]
            flow = metadata(row).get("flow")
            if (account.get("tracking_mode") == "HOLDINGS" or row.get("external_transfer") is True
                    or isinstance(flow, dict) and flow.get("is_external") is True):
                continue
            groups[group].append(row | {"id": doc.id})
            if len(groups) > 50_000:
                raise LedgerError(413, "Transfer pair indexing exceeds the rebuild input limit.")
    paired = {}
    owners = {}
    for group in groups.values():
        unique = {row["id"]: row for row in group}
        if len(unique) != 2:
            continue
        outgoing = [row for row in unique.values() if row["effective_type"] == "TRANSFER_OUT"
                    or row.get("subtype") == "CONVERSION_OUT"]
        if len(outgoing) != 1:
            continue
        left = outgoing[0]
        right = next(row for row in unique.values() if row["id"] != left["id"])
        conversion = left.get("subtype") == "CONVERSION_OUT"
        if conversion:
            if (right.get("subtype") != "CONVERSION_IN" or left["account_id"] != right["account_id"]
                    or not left.get("asset_id") or not right.get("asset_id")):
                continue
        elif right["effective_type"] != "TRANSFER_IN" or left.get("asset_id") != right.get("asset_id"):
            continue
        elif left.get("asset_id") and number(left.get("quantity")) != number(right.get("quantity")):
            continue
        if left["occurred_at"].astimezone(zone).date() > right["occurred_at"].astimezone(zone).date():
            continue
        paired[left["id"]], paired[right["id"]] = right["id"], left["id"]
        owners[left["id"]], owners[right["id"]] = left["account_id"], right["account_id"]
    return paired, owners


class MonthPrices:
    def __init__(self, market, first, last, base, carry):
        self.market = market
        self.first = first
        self.last = last
        self.base = base
        self.carry = carry
        self.points = {}

    def get(self, key, day):
        point = self.point(key, day)
        return (number(point["value"]), point["day"] != day.isoformat()) if point else (None, False)

    def point(self, key, day):
        if key not in self.points:
            lookback = date.fromordinal(max(1, self.first.toordinal() - 31))
            previous, last = self.carry.get(key, (None, None))
            adjoining = previous is not None and previous + timedelta(days=1) == self.first
            values = self.market.history(key, self.first if adjoining else lookback, self.last)
            if adjoining and last and last["day"] >= lookback.isoformat():
                values.insert(0, last)
            self.points[key] = values
            self.carry[key] = (self.last, values[-1] if values else None)
        for row in reversed(self.points[key]):
            if row["day"] <= day.isoformat():
                return row
        return None

    def fx(self, currency, day):
        if currency == self.base:
            return ONE, False
        if currency not in SUPPORTED_CURRENCIES:
            return None, False
        forward = f"fx:{self.base}-{currency}"
        inverse = f"fx:{currency}-{self.base}"
        key, point = preferred_fx_point((pair, self.point(pair, day)) for pair in (forward, inverse))
        if point is None:
            return None, False
        rate = number(point["value"])
        return (ONE / rate if key == forward else rate), point["day"] != day.isoformat()

    def sum_fx(self, amounts, day, quality):
        total = ZERO
        for currency, amount in amounts.items():
            if not amount:
                continue
            rate, carried = self.fx(currency, day)
            if rate is None:
                quality.add("missing_fx")
                return None
            if carried:
                quality.add("carried_fx")
            total += amount * rate
        return total


def load_rebuild_inputs(store, end):
    root = store._lookup(store.workspace) or {}
    revision = root.get("input_revision", 0)
    base = root.get("base_currency")
    if not base or not root.get("timezone"):
        raise LedgerError(422, "Set the base currency and timezone before rebuilding.")
    zone = ZoneInfo(root["timezone"])
    account_docs = store.accounts.limit(MAX_ACCOUNTS + 1).get(**READ_OPTIONS)
    asset_docs = store.assets.limit(MAX_ASSETS + 1).get(**READ_OPTIONS)
    if len(account_docs) > MAX_ACCOUNTS or len(asset_docs) > MAX_ASSETS:
        raise LedgerError(413, "The rebuild exceeds the supported portfolio size.")
    accounts = {doc.id: doc.to_dict() | {"id": doc.id} for doc in account_docs}
    assets = {doc.id: doc.to_dict() for doc in asset_docs}
    activities = store.activities.order_by("occurred_at").order_by("created_at").order_by("__name__")
    activities = activities.where(filter=FieldFilter(
        "occurred_at", "<", day_start(end + timedelta(days=1), zone.key)
    ))
    observed = store.workspace.collection("observedSnapshots").where(
        filter=FieldFilter("day", "<=", end.isoformat())).order_by("day").order_by("__name__")
    activity_rows = ((doc.get("occurred_at").astimezone(zone).date(), doc.to_dict() | {"id": doc.id})
                     for doc in iterate(activities))
    snapshot_rows = ((date.fromisoformat(doc.get("day")), doc.to_dict() | {"id": doc.id})
                     for doc in iterate(observed))
    return revision, base, zone, accounts, assets, activity_rows, snapshot_rows
