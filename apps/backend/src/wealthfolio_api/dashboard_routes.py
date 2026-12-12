"""Read-side dashboard projections and owner saved views."""

from collections import defaultdict
import json
import os
from datetime import date, datetime, timedelta, timezone
from decimal import localcontext
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field, StringConstraints, model_validator

from .asset_logos import saved_logo_url
from .holdings import ONE, PRECISION, ZERO, number, scalar
from .ledger import LedgerError, digest, document_id
from .market import MarketStore, months
from .market_provider import VENUES, eligible_day, last_trading_day, quote_poll_seconds
from .models import ApiModel
from .performance import Day, downsample, measure
from .portfolio import MAX_ACCOUNTS, ProjectionStore
from .store import READ_OPTIONS, in_transaction

routes = APIRouter(prefix="/api/v1/dashboard")
MAX_VIEWS = 25
MAX_BENCHMARKS = 5
Token = Annotated[str, Query(pattern=r"^[0-9a-f]{32}$")]
Scope = Annotated[list[UUID] | None, Query(alias="accountId", max_length=MAX_ACCOUNTS)]


class SavedViewInput(ApiModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    accounts: Annotated[list[UUID], Field(min_length=1, max_length=MAX_ACCOUNTS)]
    benchmark: Annotated[str, StringConstraints(max_length=64)] | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if len(set(self.accounts)) != len(self.accounts):
            raise ValueError("Select each account once.")
        if self.benchmark and not document_id(self.benchmark):
            raise ValueError("Select a valid benchmark instrument.")
        return self


class SavedView(SavedViewInput):
    id: UUID


class Point(ApiModel):
    day: date
    net_worth: str | None
    twr: str | None
    gain: str | None = None


class MonthlyIncome(ApiModel):
    month: str
    value: str | None


class Performance(ApiModel):
    version: str
    base_currency: str
    display_currency: str | None = None
    start: date
    end: date
    gain: str | None
    twr: str | None
    mwr: str | None
    xirr: str | None = None
    income: str | None
    realized: str | None
    net_worth_close: str | None = None
    opening_value: str | None
    closing_value: str | None
    net_flows: str | None
    benchmark_return: str | None = None
    notes: list[str]
    series: list[Point]
    monthly_income: list[MonthlyIncome]


class Allocation(ApiModel):
    id: str
    label: str
    kind: str
    value: str | None
    weight: str | None


class SourceFreshness(ApiModel):
    kind: str
    oldest_day: date | None
    newest_day: date | None
    oldest_observed_at: datetime | None = None
    newest_observed_at: datetime | None = None
    missing: int
    total: int
    sources: list[str]
    status: str = "unknown"


class IntradayPoint(ApiModel):
    at: datetime
    gain: str | None
    latest_input_at: datetime | None = None
    notes: list[str]


class Intraday(ApiModel):
    version: str
    display_currency: str
    published_at: datetime
    window_start: datetime
    points: list[IntradayPoint]


class Overview(ApiModel):
    version: str
    base_currency: str
    display_currency: str | None = None
    accounts: list[str]
    as_of: date
    published_at: datetime
    allocation: list[Allocation]
    by_class: list[Allocation]
    indicative_value: str | None
    standalone_value: str | None = None
    indicative_net_worth: str | None = None
    published_net_worth: str | None = None
    net_worth_change: str | None = None
    published_account_values: dict[str, str | None] = {}
    source_freshness: list[SourceFreshness] = []
    latest_input_at: datetime | None
    quote_range_start: datetime | None
    poll_after_seconds: int
    notes: list[str]


class PositionAccount(ApiModel):
    id: str
    name: str


class PortfolioPosition(ApiModel):
    asset_id: str
    symbol: str
    name: str | None = None
    logo_url: str | None = None
    venue: str | None = None
    kind: str
    currency: str | None
    quantity: str
    unit_price: str | None
    price_day: date | None = None
    base_unit_price: str | None
    market_value: str | None
    unrealized_gain: str | None
    unrealized_return: str | None
    accounts: list[PositionAccount]


class PortfolioPositions(ApiModel):
    version: str
    as_of: date
    base_currency: str
    items: list[PortfolioPosition]


def select_accounts(store, ref, account_ids):
    if account_ids:
        chosen = {str(account) for account in account_ids}
        found = store._many([ref.collection("accounts").document(id) for id in chosen])
        if len(found) != len(chosen) or any(not row for row in found.values()):
            raise LedgerError(404, "An account is missing from the published version.")
        return [row for row in found.values()]
    all_accounts = ref.collection("accounts").order_by("__name__").limit(MAX_ACCOUNTS).get(**READ_OPTIONS)
    return [row.to_dict() for row in all_accounts if not row.get("archived")]


def days_inclusive(start, end):
    for number in range((end - start).days + 1):
        yield start + timedelta(days=number)


def history(store, ref, ids, start, end):
    days = {day: Day(day) for day in days_inclusive(start, end)}
    for month in months(start, end):
        wanted = [ref.collection("valuationMonths").document(digest([id, month])) for id in ids]
        for bucket in store._many(wanted).values():
            if not bucket:
                continue
            for row in bucket["rows"]:
                day = date.fromisoformat(row["day"])
                if day in days:
                    days[day].merge(row, ids)
    for day in days.values():
        if day.account_count != len(ids):
            day.net_worth, day.available, day.income, day.realized = None, False, None, None
            day.statuses.add("missing_account_valuation")
    return list(days.values())


def display_rates(store, ref, start, end, base, target):
    if target == base:
        return {day.isoformat(): ONE for day in days_inclusive(start, end)}
    buckets = store._many([ref.collection("displayFxMonths").document(month)
                           for month in months(start, end)])
    return {day: number(rates.get(target)) for bucket in buckets.values() if bucket
            for day, rates in bucket.get("values", {}).items()}


def convert_days(rows, rates):
    for row in rows:
        rate = rates.get(row.day.isoformat())
        if rate is None:
            row.net_worth = row.income = row.realized = None
            row.available = False
            row.statuses.add("missing_fx")
            continue
        row.net_worth = row.net_worth * rate if row.net_worth is not None else None
        row.inflow *= rate
        row.outflow *= rate
        row.income = row.income * rate if row.income is not None else None
        row.realized = row.realized * rate if row.realized is not None else None


def benchmark_return(store, ref, key, start, end):
    refs = [ref.collection("benchmarkMonths").document(digest([key, month])) for month in months(start, end)]
    values = {row["day"]: number(row["value"]) for bucket in store._many(refs).values() if bucket
              for row in bucket["rows"]}
    first, last = values.get(start.isoformat()), values.get(end.isoformat())
    return scalar(last / first - ONE) if first and last is not None else None


@routes.get("/performance", response_model=Performance)
def performance(request: Request, version: Token, start: date, end: date,
                account_ids: Scope = None, benchmark: Annotated[str | None, Query(max_length=64)] = None,
                include_xirr: Annotated[bool, Query(alias="includeXirr")] = False,
                currency: Literal["INR", "USD"] | None = None):
    store = request.app.state.store
    ref, _, info = ProjectionStore(store).version(version)
    if end < start or (end - start).days >= 3666:
        raise LedgerError(422, "Choose a history range of at most ten years.")
    base_start, base_end = date.fromisoformat(info["start"]), date.fromisoformat(info["as_of"])
    inception = start <= base_start
    start, end = max(start, base_start), min(end, base_end)
    if start > end:
        raise LedgerError(422, "This date range is outside the published version.")
    accounts = select_accounts(store, ref, account_ids)
    include_balance = not account_ids and info.get("has_balance_sheet", False)
    if not accounts and not include_balance:
        raise LedgerError(422, "Choose at least one account with a published value.")
    ids = {row["account_id"] for row in accounts}
    target = currency or info["base_currency"]
    with localcontext() as context:
        context.prec = PRECISION
        rows = history(store, ref, ids, start, end)
        rates = display_rates(store, ref, start, end, info["base_currency"], target)
        if target != info["base_currency"]:
            convert_days(rows, rates)
        if inception and start > date.min:
            rows.insert(0, Day(start - timedelta(days=1)))
        stats = measure(rows, sample=not include_balance, include_xirr=include_xirr)
        stats["net_worth_close"] = stats["closing_value"]
        if include_balance:
            buckets = store._many([ref.collection("balanceMonths").document(month)
                                   for month in months(start, end)])
            balances = {day: number(value) for bucket in buckets.values() if bucket
                        for day, value in bucket["values"].items()}
            for point in stats["series"]:
                existing = number(point["net_worth"])
                rate = rates.get(point["day"].isoformat(), ONE if point["day"] < start else None)
                standalone = balances.get(point["day"].isoformat(), ZERO)
                standalone = standalone * rate if standalone is not None and rate is not None else None
                point["net_worth"] = scalar(existing + standalone) if existing is not None and standalone is not None else None
            stats["net_worth_close"] = stats["series"][-1]["net_worth"]
            stats["series"] = downsample(stats["series"])
        if benchmark and target != info["base_currency"]:
            stats["notes"].append("benchmark_requires_display_currency_prices")
        elif benchmark:
            if not document_id(benchmark):
                raise LedgerError(422, "Choose a valid benchmark.")
            stats["benchmark_return"] = benchmark_return(store, ref, benchmark, start, end)
            if stats["benchmark_return"] is None:
                stats["notes"].append("benchmark_requires_published_prices")
    return Performance(version=ref.id, base_currency=info["base_currency"], display_currency=target,
                       start=start, end=end, **stats)


def point_is_current(point, as_of, published_at=None):
    if not point:
        return False
    if point["day"] >= as_of:
        return True
    return bool(
        published_at and point.get("source") in {"yahoo-finance", "twelve-data", "twelve-data-fx"}
        and point.get("observed_at") and point["observed_at"] >= published_at
    )


def live_rate(points, base, currency, as_of, published_at=None):
    if currency == base:
        return ONE, None
    if not currency:
        return None, None
    point = points.get(f"fx:{base}-{currency}")
    if point_is_current(point, as_of, published_at):
        return ONE / number(point["value"]), point["observed_at"]
    point = points.get(f"fx:{currency}-{base}")
    return (number(point["value"]), point["observed_at"]) if point_is_current(point, as_of, published_at) else (None, None)


@lru_cache(maxsize=4)
def overview_inputs(store, ref, selected):
    accounts = select_accounts(store, ref, selected)
    keys = [ref.collection("holdings").document(digest([account["account_id"], index]))
            for account in accounts for index in (0, 1)]
    holdings = [holding | {"account_id": page["account_id"]}
                for page in store._many(keys).values() if page for holding in page["rows"]]
    return accounts, holdings


def total_or_unknown(values):
    return sum(values, ZERO) if all(value is not None for value in values) else None


def net_worth_totals(accounts, indicative, standalone):
    """Combine one published account scope and its standalone balance."""
    account_ids = {row["account_id"] for row in accounts}
    published = Day(date.min)
    for account in accounts:
        published.merge(account["summary"], account_ids)
    estimated_accounts = number(indicative) if accounts else ZERO
    estimated = total_or_unknown([estimated_accounts, standalone])
    complete = total_or_unknown([published.net_worth, standalone])
    change = estimated - complete if estimated is not None and complete is not None else None
    return scalar(estimated), scalar(complete), scalar(change)


def observation_status(holding, point, now, holidays):
    kind = holding.get("kind")
    if kind == "MUTUAL_FUND":
        if holding.get("currency") != "INR" or not str(holding.get("symbol", "")).isdigit():
            return "unknown"
        local = now.astimezone(ZoneInfo("Asia/Kolkata"))
        expected = last_trading_day(local.date() - timedelta(days=1), holidays.get("XNSE", []))
        # NAVs are published on the following day. Allow the same 18:00
        # refresh boundary used by the market job before flagging a delay.
        if local.hour < 18:
            expected = last_trading_day(expected - timedelta(days=1), holidays.get("XNSE", []))
        closed = True
    elif kind in {"EQUITY", "ETF"} and holding.get("venue") in VENUES:
        venue = holding["venue"]
        zone, opened, closed_at = VENUES[venue]
        local = now.astimezone(ZoneInfo(zone))
        trading = eligible_day(local.date(), holidays.get(venue, []))
        opened_at = datetime.combine(local.date(), opened, ZoneInfo(zone))
        closed = not trading or local.time() < opened or local.time() >= closed_at
        # Give the existing five-minute refresh several cycles after opening.
        today_expected = trading and local >= opened_at + timedelta(minutes=20)
        expected = last_trading_day(local.date() if today_expected else local.date() - timedelta(days=1),
                                    holidays.get(venue, []))
    else:
        return "unknown"
    if not point:
        return "unavailable"
    if point["day"] < expected.isoformat():
        return "overdue"
    return "closed" if closed else "current"


def source_freshness(accounts, holdings, points, base, as_of, target=None, *, now=None, holidays=None, published_at=None):
    """Summarize the observations used by the indicative account estimate."""
    groups = {"fx": [], "stocks": [], "funds": []}
    statuses = {"stocks": [], "funds": []}
    now = now or datetime.now(timezone.utc)
    if holidays is None:
        try:
            holidays = json.loads(os.getenv("WEALTHFOLIO_MARKET_HOLIDAYS", "{}"))
            if not isinstance(holidays, dict):
                holidays = {}
        except (TypeError, ValueError):
            holidays = {}
    currencies = set()
    if target and target != base:
        currencies.add(target)
    for account in accounts:
        currencies.update(currency for currency, value in account.get("cash", {}).items()
                          if number(value) and currency != base)
    seen = set()
    for holding in holdings:
        if holding.get("excluded"):
            continue
        currency = holding.get("currency")
        if currency and currency != base:
            currencies.add(currency)
        kind = holding.get("kind")
        group = "funds" if kind == "MUTUAL_FUND" else "stocks" if kind in {"EQUITY", "ETF"} else None
        key = holding["asset_id"]
        if group and key not in seen:
            point = points.get("price:" + key)
            groups[group].append(point)
            try:
                statuses[group].append(observation_status(holding, point, now, holidays))
            except (TypeError, ValueError):
                statuses[group].append("unknown")
            seen.add(key)
    for currency in currencies:
        direct = points.get(f"fx:{base}-{currency}")
        inverse = points.get(f"fx:{currency}-{base}")
        point = direct if point_is_current(direct, as_of, published_at) else inverse or direct
        groups["fx"].append(point)
    summaries = []
    for kind, values in groups.items():
        available = [point for point in values if point]
        current = [point for point in values if point_is_current(point, as_of, published_at)]
        days = [point["day"] for point in available]
        timed = [point["observed_at"] for point in available
                 if ((kind == "stocks" and point.get("source") in {"yahoo-finance", "twelve-data"})
                     or (kind == "fx" and point.get("source") == "twelve-data-fx"))
                 and point.get("observed_at")]
        if len(timed) != len(available):
            timed = []
        states = statuses.get(kind, [])
        if kind == "fx":
            for point in values:
                if not point:
                    states.append("unavailable")
                elif point.get("source") == "twelve-data-fx" and point.get("observed_at"):
                    states.append(
                        "closed" if now.weekday() >= 5 else
                        "overdue" if now - point["observed_at"] > timedelta(minutes=20) else "current"
                    )
                else:
                    states.append("unknown")
        status = ("not_required" if not values else "overdue" if "overdue" in states else
                  "unavailable" if "unavailable" in states else "unknown" if "unknown" in states else
                  "closed" if states and all(state == "closed" for state in states) else
                  "current" if states else "unknown")
        summaries.append(SourceFreshness(
            kind=kind, oldest_day=min(days) if days else None, newest_day=max(days) if days else None,
            oldest_observed_at=min(timed) if timed else None, newest_observed_at=max(timed) if timed else None,
            missing=len(values) - len(current), total=len(values),
            sources=sorted({point["source"] for point in available}),
            status=status,
        ))
    return summaries


def position_components(row, base_currency):
    units = number(row["quantity"])
    local = number(row.get("market_value"))
    base = number(row.get("base_value"))
    price = number(row.get("unit_price"))
    price_units = units * (number(row.get("multiplier")) or ONE)
    if price is None and local is not None and price_units:
        price = local / price_units
    base_price = price if row.get("currency") == base_currency else base / price_units if base is not None and price_units else None

    basis = number(row.get("basis"))
    if local is None or basis is None or row.get("basis_currency") != row.get("currency"):
        return price, base_price, base, None, None
    # Published market value provides the closing FX conversion on older builds.
    rate = ONE if row.get("currency") == base_currency else base / local if base is not None and local else None
    if rate is None:
        return price, base_price, base, None, None
    signed_basis = -basis if units < ZERO else basis
    return price, base_price, base, (local - signed_basis) * rate, abs(basis) * rate


def aggregate_positions(accounts, holdings, base_currency):
    names = {account["account_id"]: account["name"] for account in accounts}
    grouped = defaultdict(list)
    for row in holdings:
        if not row.get("excluded"):
            grouped[row["asset_id"]].append(row)

    positions = []
    for asset_id, rows in grouped.items():
        first = rows[0]
        prices, base_prices, values, gains, bases = zip(*(position_components(row, base_currency) for row in rows))
        market_value, gain, basis = map(total_or_unknown, (values, gains, bases))
        instrument_accounts = sorted(
            (PositionAccount(id=id, name=names[id]) for id in {row["account_id"] for row in rows}),
            key=lambda account: (account.name.casefold(), account.id),
        )
        positions.append(PortfolioPosition(
            asset_id=asset_id, symbol=first["symbol"], name=first.get("name"), venue=first.get("venue"),
            kind=first["kind"], currency=first["currency"],
            quantity=scalar(sum((number(row["quantity"]) for row in rows), ZERO)),
            unit_price=scalar(next((price for price in prices if price is not None), None)),
            price_day=first.get("price_day") if all(row.get("price_day") == first.get("price_day") for row in rows) else None,
            base_unit_price=scalar(next((price for price in base_prices if price is not None), None)),
            market_value=scalar(market_value), unrealized_gain=scalar(gain),
            unrealized_return=scalar(gain / basis) if gain is not None and basis else None,
            accounts=instrument_accounts,
        ))
    return sorted(positions, key=lambda row: (row.symbol.casefold(), row.asset_id))


@routes.get("/holdings", response_model=PortfolioPositions)
def portfolio_holdings(request: Request, version: Token, account_id: Annotated[UUID | None, Query(alias="accountId")] = None):
    store = request.app.state.store
    ref, _, info = ProjectionStore(store).version(version)
    accounts, holdings = overview_inputs(store, ref, (account_id,) if account_id else ())
    with localcontext() as context:
        context.prec = PRECISION
        items = aggregate_positions(accounts, holdings, info["base_currency"])
    refs = {item.asset_id: store.assets.document(item.asset_id) for item in items
            if item.kind in {"EQUITY", "ETF"}}
    instruments = store._many(refs.values(), field_paths=["yahoo_quote"])
    for item in items:
        item.logo_url = saved_logo_url(instruments.get(refs.get(item.asset_id)) or {})
    return PortfolioPositions(version=ref.id, as_of=info["as_of"], base_currency=info["base_currency"], items=items)


def allocation_data(accounts, holdings, base, points, as_of, published_at=None):
    aggregate, labels, kinds = {}, {}, {}
    notes = set()
    timestamps = []
    live = ZERO
    complete = bool(accounts)

    def record(key, name, kind, value):
        old = aggregate.get(key, ZERO)
        aggregate[key] = None if old is None or value is None else old + value
        labels[key] = name
        kinds[key] = kind

    def add_live(value, rate, rate_time=None, price_time=None):
        nonlocal live, complete
        if value is None or rate is None:
            complete = False
        else:
            live += value * rate
            timestamps.extend(when for when in (rate_time, price_time) if when)

    for account in accounts:
        cash = account.get("cash", {})
        if cash:
            record("cash", "Cash", "Cash", number(account.get("cash_base")))
            live_cash = [(number(value), *live_rate(points, base, currency, as_of, published_at))
                         for currency, value in cash.items() if number(value)]
            if any(rate is None for _, rate, _ in live_cash):
                add_live(number(account.get("cash_base")), ONE)
                notes.add("published_values_used_for_some_cash")
            else:
                for value, rate, quoted in live_cash:
                    add_live(value, rate, quoted)
    for holding in holdings:
        key = holding["asset_id"]
        if holding.get("excluded"):
            continue
        mark = points.get("price:" + key)
        record(key, holding["symbol"], holding.get("kind", "Other"), number(holding.get("base_value")))
        rate, rated_at = live_rate(points, base, holding["currency"], as_of, published_at)
        if point_is_current(mark, as_of, published_at) and rate is not None:
            value = number(mark["value"]) * number(holding["quantity"]) * number(holding.get("multiplier", "1"))
            add_live(value, rate, rated_at, mark["observed_at"])
        else:
            value = number(holding.get("base_value"))
            add_live(value, ONE)
            notes.add("published_values_used_for_some_positions")
    for account in accounts:
        summary = account["summary"]
        if summary["net_worth"] is None and not account.get("cash") and "missing_observation" in summary["status"]:
            complete = False
    scoped = {account["account_id"] for account in accounts}
    for account in accounts:
        transit = account["summary"].get("transit", {})
        for other, value in transit.items():
            if other in scoped:
                amount = number(value)
                record("in_transit", "In transit", "In transit", amount)
                add_live(amount, ONE)
                notes.add("in_transit_value_carried")
    if not complete:
        notes.add("indicative_value_unavailable")
    total = None if any(value is None for value in aggregate.values()) else sum(aggregate.values(), ZERO)
    rows = [Allocation(id=key, label=labels[key], kind=kinds[key], value=scalar(value),
                       weight=scalar(value / total) if total and value is not None else None)
            for key, value in sorted(aggregate.items(), key=lambda item: -abs(item[1] or ZERO))]
    classes = {}
    for key, amount in aggregate.items():
        name = kinds[key]
        previous = classes.get(name, ZERO)
        classes[name] = None if previous is None or amount is None else previous + amount
    by_class = [Allocation(id=kind, label=kind, kind=kind, value=scalar(value),
                           weight=scalar(value / total) if total and value is not None else None)
                for kind, value in sorted(classes.items(), key=lambda item: -abs(item[1] or ZERO))]
    return rows, by_class, scalar(live) if complete else None, timestamps, sorted(notes)


@routes.get("/overview", response_model=Overview)
def overview(request: Request, version: Token, account_ids: Scope = None,
             currency: Literal["INR", "USD"] | None = None):
    store = request.app.state.store
    ref, _, info = ProjectionStore(store).version(version)
    accounts, holdings = overview_inputs(store, ref, tuple(sorted(set(account_ids or ()))))
    base, day = info["base_currency"], info["as_of"]
    target = currency or base
    with localcontext() as context:
        context.prec = PRECISION
        points = MarketStore(store).latest()
        allocation, by_class, value, timestamps, notes = allocation_data(accounts, holdings, base, points, day, info["published_at"])
        freshness = source_freshness(accounts, holdings, points, base, day, target, published_at=info["published_at"])
    balance = info.get("balance_close") if not account_ids and info.get("has_balance_sheet") else None
    if not account_ids and info.get("has_balance_sheet"):
        notes.append("net_worth_includes_standalone_balances")
        if balance is None:
            notes.append("standalone_balances_require_fx")
    estimate = complete = change = None
    account_values = {}
    if not account_ids:
        with localcontext() as context:
            context.prec = PRECISION
            standalone = number(balance) if info.get("has_balance_sheet") else ZERO
            estimate, complete, change = net_worth_totals(accounts, value, standalone)
            rate = display_rates(store, ref, date.fromisoformat(day), date.fromisoformat(day), base, target).get(day)
            latest_rate, _ = live_rate(points, target, base, day, info["published_at"])
            if rate is None:
                notes.append("published_display_fx_unavailable")
            if target == base:
                latest_rate = ONE
            elif latest_rate is None and rate is not None:
                latest_rate = rate
                notes.append("published_fx_used_for_display")
            published_amount = number(complete)
            estimated_amount = number(estimate)
            complete = scalar(published_amount * rate) if published_amount is not None and rate is not None else None
            estimate = scalar(estimated_amount * latest_rate) if estimated_amount is not None and latest_rate is not None else None
            change = scalar(number(estimate) - number(complete)) if estimate is not None and complete is not None else None
            for account in accounts:
                account_value = number(account["summary"].get("net_worth"))
                account_values[account["account_id"]] = (
                    scalar(account_value * rate) if account_value is not None and rate is not None else None
                )
    return Overview(version=ref.id, base_currency=base, display_currency=target, accounts=[row["account_id"] for row in accounts],
                    as_of=day, published_at=info["published_at"], allocation=allocation, by_class=by_class,
                    indicative_value=value, standalone_value=balance, latest_input_at=max(timestamps) if timestamps else None,
                    indicative_net_worth=estimate, published_net_worth=complete, net_worth_change=change,
                    published_account_values=account_values,
                    source_freshness=freshness,
                    quote_range_start=min(timestamps) if timestamps else None,
                    poll_after_seconds=quote_poll_seconds(datetime.now(timezone.utc)), notes=notes)


@routes.get("/intraday", response_model=Intraday)
def intraday(request: Request, version: Token, currency: Literal["INR", "USD"] | None = None):
    from .intraday import recent

    store = request.app.state.store
    ref, _, info = ProjectionStore(store).version(version)
    target = currency or info["base_currency"]
    now = datetime.now(timezone.utc)
    samples = recent(store, ref, info["published_at"], now)
    return Intraday(
        version=ref.id, display_currency=target, published_at=info["published_at"],
        window_start=max(info["published_at"], now - timedelta(days=1)),
        points=[IntradayPoint(at=sample["at"], gain=sample["gain"].get(target),
                              latest_input_at=sample.get("latest_input_at"), notes=sample.get("notes", []))
                for sample in samples],
    )


@routes.get("/views", response_model=list[SavedView])
def views(request: Request):
    store = request.app.state.store
    refs = store.workspace.collection("savedViews")
    return [SavedView(id=row.id, **row.to_dict()) for row in refs.order_by("name").limit(MAX_VIEWS).get(**READ_OPTIONS)]


@routes.put("/views/{id}", response_model=SavedView)
def put_view(request: Request, id: UUID, data: SavedViewInput):
    store = request.app.state.store
    collection = store.workspace.collection("savedViews")
    ref = collection.document(str(id))
    fields = data.model_dump(mode="json")

    def apply(tx):
        existing = store._lookup(ref, tx)
        records = collection.limit(MAX_VIEWS).get(transaction=tx, **READ_OPTIONS)
        if existing is None and len(records) >= MAX_VIEWS:
            raise LedgerError(413, "Keep at most 25 saved views.")
        for account in data.accounts:
            store.account(str(account), tx)
        if data.benchmark and not store._lookup(store.assets.document(data.benchmark), tx):
            raise LedgerError(404, "The benchmark instrument no longer exists.")
        benchmarks = {row.get("benchmark") for row in records if row.id != str(id)} | {data.benchmark}
        if len(benchmarks - {None}) > MAX_BENCHMARKS:
            raise LedgerError(413, "Keep at most five distinct benchmarks across saved views.")
        if fields != existing:
            tx.set(ref, fields)
            if (existing or {}).get("benchmark") != data.benchmark:
                store._advance_revision(tx)

    in_transaction(store.client, apply)
    return SavedView(id=id, **fields)


@routes.delete("/views/{id}", status_code=204)
def delete_view(request: Request, id: UUID):
    store = request.app.state.store
    ref = store.workspace.collection("savedViews").document(str(id))

    def apply(tx):
        previous = store._lookup(ref, tx)
        if previous:
            tx.delete(ref)
            if previous.get("benchmark"):
                store._advance_revision(tx)

    in_transaction(store.client, apply)
    return Response(status_code=204)
