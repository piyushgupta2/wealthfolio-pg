"""Build, stage and publish authoritative Wave 4 portfolio projections."""

from collections import defaultdict
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from decimal import localcontext
from itertools import groupby, islice
from zoneinfo import ZoneInfo

from google.cloud.firestore_v1.base_query import FieldFilter

from .balance_sheet import Balances
from .holdings import Flow, Lot, ONE, PRECISION, Replay, ZERO, metadata, multiplier, number, scalar
from .jobs import Job
from .ledger import LedgerError, day_start, digest
from .market import MarketStore, months
from .models import SUPPORTED_CURRENCIES
from .store import READ_OPTIONS, in_transaction

UTC = timezone.utc
PAGE = 100
MAX_ACCOUNTS = 50
MAX_ASSETS = 200
MAX_FOLD_DAYS = 3666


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
        forward, carried = self.get(f"fx:{self.base}-{currency}", day)
        if forward:
            return ONE / forward, carried
        return self.get(f"fx:{currency}-{self.base}", day)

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


def apply_observations(replay, snapshots):
    for row in snapshots:
        state = replay.accounts[row["account_id"]]
        state.cash.clear()
        state.lots.clear()
        before = dict(state.contribution)
        state.contribution.clear()
        state.internal_contribution.clear()
        state.cash.update({currency: number(value) for currency, value in row["cash"].items()})
        state.contribution.update({currency: number(value) for currency, value in row.get("contributions", {}).items()})
        for currency in before.keys() | state.contribution.keys():
            change = state.contribution.get(currency, ZERO) - before.get(currency, ZERO)
            if change:
                state.flows.append(Flow(currency, change))
        for position in row["positions"]:
            quantity = number(position["quantity"])
            if quantity:
                state.lots[position["asset_id"]].append(Lot(
                    row["id"], date.fromisoformat(row["day"]), quantity,
                    number(position.get("basis")), position["currency"],
                ))
        state.observed = True


def value_account(state, assets, prices, day):
    quality = set(state.diagnostics)
    if state.record.get("tracking_mode") == "HOLDINGS" and not state.observed:
        quality.add("missing_observation")
    amounts = defaultdict(type(ZERO), state.cash)
    positions = []
    complete = "missing_observation" not in quality
    for asset_id, lots in state.lots.items():
        if not lots:
            continue
        asset = assets.get(asset_id, {})
        quantity = sum((lot.quantity for lot in lots), ZERO)
        value = None
        point = None if asset.get("alternative") else prices.point(f"price:{asset_id}", day)
        price = number(point["value"]) if point else None
        carried = bool(point and point["day"] != day.isoformat())
        if not asset.get("alternative"):
            if price is None or not asset.get("currency"):
                quality.add("missing_price")
                complete = False
            else:
                if carried:
                    quality.add("carried_price")
                value = quantity * price * multiplier(asset)
                amounts[asset["currency"]] += value
        rate, _ = prices.fx(asset.get("currency"), day) if value is not None else (None, False)
        positions.append({
            "asset_id": asset_id, "symbol": asset.get("symbol", asset_id), "quantity": scalar(quantity),
            "name": asset.get("name") or (asset.get("legacy") or {}).get("record", {}).get("name"),
            "venue": asset.get("venue"), "unit_price": scalar(price),
            "price_day": point["day"] if point else None,
            "currency": asset.get("currency"), "market_value": scalar(value),
            "base_value": scalar(value * rate) if rate is not None else None,
            "kind": asset.get("kind", "Other"), "multiplier": scalar(multiplier(asset)),
            "excluded": bool(asset.get("alternative")),
            "basis": scalar(sum((lot.basis for lot in lots), ZERO))
            if all(lot.basis is not None and lot.currency == lots[0].currency for lot in lots) else None,
            "basis_currency": lots[0].currency if all(lot.currency == lots[0].currency for lot in lots) else None,
        })
    total = prices.sum_fx(amounts, day, quality) if complete else None
    contributions = prices.sum_fx(state.contribution, day, quality)
    return {
        "day": day.isoformat(), "net_worth": scalar(total), "contribution": scalar(contributions),
        "internal_contribution": scalar(prices.sum_fx(state.internal_contribution, day, quality)),
        "income": scalar(prices.sum_fx(state.income, day, quality)), "realized": scalar(prices.sum_fx(state.realized, day, quality)),
        "status": sorted(quality),
    }, positions


def day_flows(state, assets, prices, day):
    rows = []
    for flow in state.flows:
        currency = flow.currency
        amount = flow.amount
        if flow.units is not None:
            asset = assets.get(flow.asset_id, {})
            price, _ = prices.get(f"price:{flow.asset_id}", day)
            amount = flow.units * price * multiplier(asset) if price is not None else None
            currency = asset.get("currency")
        if amount is not None:
            rate, _ = prices.fx(currency, day)
            amount = amount * rate if rate is not None else None
        rows.append({"value": scalar(amount), "other": flow.other, "outgoing": flow.outgoing, "link": flow.link})
    return rows


def daily_delta(before, after, prices, day):
    delta = {code: after.get(code, ZERO) - before.get(code, ZERO)
             for code in before.keys() | after.keys()}
    return scalar(prices.sum_fx(delta, day, set()))


def balance_statement(states, positions, balances, prices, day, summaries):
    """Freeze the components needed to reconcile the published total.

    Storing these totals with the version prevents later manual edits or FX
    updates from being mixed into an older statement. A missing input makes the
    whole breakdown unavailable rather than silently understating either side.
    """
    active = {key for key, state in states.items() if not state.record.get("is_archived")}
    assets, liabilities = defaultdict(type(ZERO)), defaultdict(type(ZERO))
    expected = ZERO

    def record(category, value):
        if value is None:
            return False
        if value >= ZERO:
            assets[category] += value
        else:
            liabilities[category] -= value
        return True

    for key in active:
        state = states[key]
        summary = summaries[key]
        total = number(summary.get("net_worth"))
        if total is None:
            return None
        expected += total
        for currency, amount in state.cash.items():
            if not amount:
                continue
            rate, _ = prices.fx(currency, day)
            if not record("Cash", amount * rate if rate is not None else None):
                return None
        for row in positions[key]:
            if not row.get("excluded") and not record("Investments", number(row.get("base_value"))):
                return None
        for other, value in summary.get("transit", {}).items():
            if other in active:
                amount = number(value)
                if not record("Transfers in transit", amount):
                    return None
                expected += amount
    for currency, debt, days, values in balances.rows:
        index = bisect_right(days, day.isoformat()) - 1
        if index >= 0:
            rate, _ = prices.fx(currency, day)
            amount = values[index] * rate if rate is not None else None
            if not record("Manual liabilities" if debt else "Manual assets", -amount if debt and amount is not None else amount):
                return None
    standalone = number(balances.value(day, prices)) if balances.rows else ZERO
    if standalone is None:
        return None
    expected += standalone
    difference = expected - (sum(assets.values(), ZERO) - sum(liabilities.values(), ZERO))
    if difference:
        record("Conversion rounding", difference)
    return {"assets": {key: scalar(value) for key, value in assets.items()},
            "liabilities": {key: scalar(value) for key, value in liabilities.items()},
            "asset_total": scalar(sum(assets.values(), ZERO)),
            "liability_total": scalar(sum(liabilities.values(), ZERO)), "net_worth": scalar(expected)}


class ProjectionStore:
    def __init__(self, ledger):
        self.ledger = ledger
        self.client = ledger.client
        self.workspace = ledger.workspace
        self.versions = self.workspace.collection("projections")
        self.job = Job(ledger, "rebuild")
        self.staged = 0

    def head(self):
        state = self.ledger._lookup(self.workspace) or {}
        return state.get("published_version"), state.get("input_revision", 0) != state.get("published_input_revision", 0)

    def stage(self, token, collection, documents):
        pending = iter(documents)
        target = self.versions.document(token).collection(collection)
        count = 0
        while chunk := list(islice(pending, 40)):
            if self.staged + len(chunk) > 10_000:
                raise LedgerError(413, "The rebuild exceeds its document write budget.")
            batch = self.client.batch()
            for key, data in chunk:
                batch.set(target.document(key), data)
            batch.commit(**READ_OPTIONS)
            count += len(chunk)
            self.staged += len(chunk)
        return count

    def publish(self, token, revision, info):
        ref = self.versions.document(token)

        def apply(tx):
            job = self.job.check(tx, token)
            workspace = self.ledger._lookup(self.workspace, tx) or {}
            if workspace.get("input_revision", 0) != revision:
                raise LedgerError(409, "Portfolio inputs changed during the rebuild. Run it again.")
            tx.set(ref, info | {"state": "complete", "source_revision": revision,
                                "published_at": datetime.now(UTC)})
            tx.set(self.workspace, {
                "published_version": token, "published_input_revision": revision,
                "previous_published_version": workspace.get("published_version"),
            }, merge=True)
            tx.update(self.job.ref, {"state": "complete", "updated_at": datetime.now(UTC),
                                     "completed": 1, "failed": 0, "token": job["token"]})

        return in_transaction(self.client, apply)

    def prune(self, limit=200):
        """Keep the active and previous builds and bound Firestore cleanup work."""
        cutoff = datetime.now(UTC) - timedelta(days=1)
        root = self.ledger._lookup(self.workspace) or {}
        keep = {root.get("published_version"), root.get("previous_published_version")}
        query = self.versions.where(filter=FieldFilter("created_at", "<", cutoff)).order_by("created_at")
        removed = 0
        for version in query.limit(5).get(**READ_OPTIONS):
            if version.id in keep or removed >= limit:
                continue
            for collection in ("valuationMonths", "balanceMonths", "benchmarkMonths", "displayFxMonths", "intradayDays", "holdings", "lots", "disposals", "accounts"):
                remaining = limit - removed
                if not remaining:
                    return removed
                children = version.reference.collection(collection).limit(remaining).get(**READ_OPTIONS)
                if children:
                    batch = self.client.batch()
                    for child in children:
                        batch.delete(child.reference)
                    batch.commit(**READ_OPTIONS)
                    removed += len(children)
            if removed < limit:
                version.reference.delete(**READ_OPTIONS)
                removed += 1
        return removed

    def version(self, token=None):
        root = self.ledger._lookup(self.workspace) or {}
        token = token or root.get("published_version")
        if token is None:
            return None, root, None
        if token not in {root.get("published_version"), root.get("previous_published_version")}:
            raise LedgerError(404, "This portfolio version is no longer available.")
        ref = self.versions.document(token)
        info = self.ledger._lookup(ref)
        if not info or info.get("state") != "complete":
            raise LedgerError(409, "This portfolio version is unavailable.")
        return ref, root, info


def rebuild(store, end, *, before_publish=None):
    projection = ProjectionStore(store)
    token = projection.job.reserve(seconds=1800)
    if not token:
        return {"state": "already_running"}
    try:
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
        event_groups = iter(groupby(activity_rows, key=lambda item: item[0]))
        observed_groups = iter(groupby(snapshot_rows, key=lambda item: item[0]))
        next_event = next(event_groups, None)
        next_observed = next(observed_groups, None)
        balances = Balances(store)
        # Carry the last known standalone value into the rebuild window.
        balance_start = max(balances.start(end), end - timedelta(days=MAX_FOLD_DAYS - 1))
        start = min(balance_start, (next_event or (end,))[0], (next_observed or (end,))[0])
        if (end - start).days >= MAX_FOLD_DAYS:
            raise LedgerError(413, "This portfolio exceeds the 10-year rebuild window.")
        views = store.workspace.collection("savedViews").limit(25).get(**READ_OPTIONS)
        benchmarks = {view.get("benchmark") for view in views} & assets.keys()
        replay = Replay(accounts.values(), assets)
        pairs, replay.transfer_accounts = pair_transfers(store, accounts, end, zone)
        market = MarketStore(store)
        projection.versions.document(token).set({
            "state": "staging", "created_at": datetime.now(UTC), "source_revision": revision,
        })
        positions_by_account = {}
        carried_prices = {}
        disposal_pages = defaultdict(int)
        outstanding = defaultdict(dict)
        staged = 1
        with localcontext() as context:
            context.prec = PRECISION
            for month in months(start, end):
                first = max(start, date.fromisoformat(month + "-01"))
                end_of_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
                last = min(end, end_of_month)
                prices = MonthPrices(market, first, last, base, carried_prices)
                values = defaultdict(list)
                comparisons = defaultdict(list)
                standalones = {}
                display_rates = {}
                day = first
                while day <= last:
                    display_rates[day.isoformat()] = {}
                    for target in ("INR", "USD"):
                        if target == base:
                            display_rates[day.isoformat()][target] = "1"
                        else:
                            rate, _ = prices.fx(target, day)
                            display_rates[day.isoformat()][target] = scalar(ONE / rate) if rate else None
                    before = {key: (dict(state.income), dict(state.realized)) for key, state in replay.accounts.items()}
                    for state in replay.accounts.values():
                        state.flows.clear()
                    if next_event and next_event[0] == day:
                        events = [row for _, row in islice(next_event[1], 5001)]
                        if len(events) > 5000:
                            raise LedgerError(413, "A ledger day exceeds the replay input limit.")
                        replay.day(day, [row for row in events if row["account_id"] in accounts], pairs)
                        next_event = next(event_groups, None)
                    if next_observed and next_observed[0] == day:
                        snapshots = (row for _, row in next_observed[1] if row["account_id"] in accounts)
                        apply_observations(replay, snapshots)
                        next_observed = next(observed_groups, None)
                    flows_by_account = {key: day_flows(state, assets, prices, day)
                                        for key, state in replay.accounts.items()}
                    # Keep unsettled transfers part of both-account scopes until the receipt day.
                    for account_id, flows in flows_by_account.items():
                        for flow in flows:
                            other, link = flow["other"], flow["link"]
                            if other and other != account_id and link:
                                if flow["outgoing"]:
                                    value = number(flow["value"])
                                    outstanding[account_id][link] = (other, None if value is None else -value)
                    for account_id, flows in flows_by_account.items():
                        for flow in flows:
                            if flow["link"] and not flow["outgoing"]:
                                outstanding[flow["other"]].pop(flow["link"], None)
                    for account_id, state in replay.accounts.items():
                        row, holdings = value_account(state, assets, prices, day)
                        income, realized = before[account_id]
                        transit = {}
                        for other, amount in outstanding[account_id].values():
                            current = transit.get(other, ZERO)
                            transit[other] = None if amount is None or current is None else current + amount
                        row.update({
                            "flows": [{key: value for key, value in flow.items() if key != "link"}
                                      for flow in flows_by_account[account_id]],
                            "transit": {other: scalar(total) for other, total in transit.items()},
                            "daily_income": daily_delta(income, state.income, prices, day),
                            "daily_realized": daily_delta(realized, state.realized, prices, day),
                        })
                        values[account_id].append(row)
                        if day == end:
                            positions_by_account[account_id] = holdings
                    for benchmark in benchmarks:
                        price, _ = prices.get(f"price:{benchmark}", day)
                        rate, _ = prices.fx(assets[benchmark].get("currency"), day)
                        comparisons[benchmark].append({"day": day.isoformat(),
                                                       "value": scalar(price * rate) if rate and price else None})
                    if balances.rows:
                        standalones[day.isoformat()] = balances.value(day, prices)
                    day += timedelta(days=1)
                if standalones:
                    staged += projection.stage(token, "balanceMonths", [(month, {"values": standalones})])
                staged += projection.stage(token, "displayFxMonths", [(month, {"values": display_rates})])
                staged += projection.stage(token, "benchmarkMonths", (
                    (digest([benchmark, month]), {"benchmark": benchmark, "month": month, "rows": rows})
                    for benchmark, rows in comparisons.items()
                ))
                staged += projection.stage(token, "valuationMonths", (
                    (digest([account_id, month]), {"account_id": account_id, "month": month, "rows": rows})
                    for account_id, rows in values.items()
                ))
                for account_id, state in replay.accounts.items():
                    if sum(map(len, state.lots.values())) > 25_000:
                        raise LedgerError(413, "An account exceeds the open-lot budget.")
                    for offset in range(0, len(state.disposals), PAGE):
                        index = disposal_pages[account_id]
                        staged += projection.stage(token, "disposals", [(
                            digest([account_id, index]),
                            {"account_id": account_id, "index": index, "rows": state.disposals[offset:offset + PAGE]},
                        )])
                        disposal_pages[account_id] += 1
                    state.disposals.clear()
                if staged > 10_000:
                    raise LedgerError(413, "The rebuild exceeds its document write budget.")
            for account_id, state in replay.accounts.items():
                pages = (
                    (collection, records)
                    for collection, records in [
                        ("holdings", iter(positions_by_account[account_id])),
                        ("lots", (lot.to_record() | {"asset_id": asset_id}
                                  for asset_id, lots in state.lots.items() for lot in lots)),
                    ]
                )
                for collection, records in pages:
                    def chunks(records=records):
                        index = 0
                        while page := list(islice(records, PAGE)):
                            yield digest([account_id, index]), {"account_id": account_id, "index": index, "rows": page}
                            index += 1
                    staged += projection.stage(token, collection, chunks())
                    if staged > 10_000:
                        raise LedgerError(413, "The rebuild exceeds its document write budget.")
                cash = {currency: scalar(value) for currency, value in state.cash.items()}
                ending = values[account_id][-1]
                staged += projection.stage(token, "accounts", [(account_id, {
                    "account_id": account_id, "name": state.record["name"], "cash": cash,
                    "account_type": state.record["account_type"],
                    "archived": state.record["is_archived"], "summary": ending,
                    "cash_base": scalar(prices.sum_fx(state.cash, end, set())),
                })])
        if before_publish:
            before_publish()
        with localcontext() as context:
            context.prec = PRECISION
            statement = balance_statement(replay.accounts, positions_by_account, balances, prices, end,
                                          {key: values[key][-1] for key in replay.accounts})
        projection.publish(token, revision, {"base_currency": base, "as_of": end.isoformat(),
                                            "start": start.isoformat(), "replay_documents": staged,
                                            "balance_close": standalones.get(end.isoformat(), "0"),
                                            "has_balance_sheet": bool(balances.rows),
                                            "balance_statement": statement,
                                            "created_at": datetime.now(UTC)})
        return {"state": "complete", "version": token, "input_revision": revision}
    except Exception:
        projection.job.finish(token, failed=1)
        raise
