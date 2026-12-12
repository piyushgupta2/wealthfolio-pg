"""Owner planning and spending reports over the published portfolio and posted ledger."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import localcontext
from itertools import islice
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Request, Response
from google.cloud.firestore_v1.base_query import FieldFilter
from pydantic import Field, StringConstraints, field_validator, model_validator

from .portfolio.published import overview_inputs
from .portfolio.valuation import allocation_data
from .holdings import PRECISION, ZERO, number, scalar
from .ledger import LedgerError, day_start
from .ledger_models import Exact
from .market_data.store import MarketStore
from .models import ApiModel, Currency
from .portfolio.inputs import MonthPrices, iterate
from .portfolio.projections import ProjectionStore
from .store import READ_OPTIONS, in_transaction

routes = APIRouter(prefix="/api/v1/planning")
MAX_REPORT_ROWS = 3000
SPENDING_ACCOUNTS = {"CASH", "CREDIT_CARD"}
BUCKETS = {"Cash", "EQUITY", "ETF", "MUTUAL_FUND", "BOND", "CRYPTO", "OPTION", "OTHER", "Other", "In transit"}


class Targets(ApiModel):
    weights: Annotated[dict[str, Exact], Field(max_length=len(BUCKETS))]

    @field_validator("weights")
    @classmethod
    def check_weights(cls, values):
        if not values.keys() <= BUCKETS or any(number(weight) < ZERO for weight in values.values()):
            raise ValueError("Choose valid asset classes and non-negative percentages.")
        with localcontext() as context:
            context.prec = PRECISION
            if values and sum(map(number, values.values()), ZERO) != 100:
                raise ValueError("Allocation targets must add up to 100 percent.")
        return values


class Goal(ApiModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    account_id: UUID
    target: Exact
    currency: Currency
    annual_limit: Exact | None = None
    limit_currency: Currency

    @model_validator(mode="after")
    def check_amounts(self):
        if number(self.target) <= ZERO or self.annual_limit is not None and number(self.annual_limit) <= ZERO:
            raise ValueError("Enter positive amounts.")
        return self


class Spending(ApiModel):
    accounts: Annotated[list[UUID], Field(max_length=10)]
    budget: Exact | None = None
    currency: Currency

    @model_validator(mode="after")
    def check_values(self):
        if len(set(self.accounts)) != len(self.accounts) or self.budget is not None and number(self.budget) <= ZERO:
            raise ValueError("Choose each account once and enter a positive budget.")
        return self


class Settings(ApiModel):
    targets: Targets = Field(default_factory=lambda: Targets(weights={}))
    goal: Goal | None = None
    spending: Spending | None = None


class RebalanceLine(ApiModel):
    kind: str
    actual: str
    weight: str
    target_weight: str
    adjustment: str


class Worksheet(ApiModel):
    version: str
    currency: str
    total: str | None
    rows: list[RebalanceLine]


class GoalReport(ApiModel):
    as_of: date | None = None
    value: str | None = None
    contributed: str | None = None
    remaining: str | None = None
    year: int
    missing: int = 0


class SpendingReport(ApiModel):
    month: str
    currency: str
    known_spending: str
    budget: str | None
    remaining: str | None
    entries: int
    missing: int


def settings_ref(store):
    return store.workspace.collection("planning").document("settings")


def read_settings(store):
    return Settings(**(store._lookup(settings_ref(store)) or {}))


@routes.get("/settings", response_model=Settings)
def settings(request: Request):
    return read_settings(request.app.state.store)


@routes.put("/targets", response_model=Targets)
def targets(request: Request, data: Targets):
    settings_ref(request.app.state.store).set({"targets": data.model_dump(mode="json")}, merge=["targets"], **READ_OPTIONS)
    return data


@routes.put("/goal", response_model=Goal)
def goal(request: Request, data: Goal):
    store = request.app.state.store

    def apply(tx):
        account = store.account(str(data.account_id), tx, writable=True)
        root = store._lookup(store.workspace, tx) or {}
        if account["currency"] != data.limit_currency or root.get("base_currency") != data.currency:
            raise LedgerError(409, "Reload planning to use the current workspace and account currencies.")
        tx.set(settings_ref(store), {"goal": data.model_dump(mode="json")}, merge=["goal"])

    in_transaction(store.client, apply)
    return data


@routes.delete("/goal", status_code=204)
def clear_goal(request: Request):
    settings_ref(request.app.state.store).set({"goal": None}, merge=["goal"], **READ_OPTIONS)
    return Response(status_code=204)


@routes.put("/spending", response_model=Spending)
def spending(request: Request, data: Spending):
    store = request.app.state.store

    def apply(tx):
        for id in data.accounts:
            if store.account(str(id), tx, writable=True)["account_type"] not in SPENDING_ACCOUNTS:
                raise LedgerError(422, "Choose cash or credit-card accounts for spending.")
        root = store._lookup(store.workspace, tx) or {}
        if root.get("base_currency") != data.currency:
            raise LedgerError(409, "Reload planning to use the current workspace currency.")
        tx.set(settings_ref(store), {"spending": data.model_dump(mode="json")}, merge=["spending"])

    in_transaction(store.client, apply)
    return data


@routes.get("/rebalance", response_model=Worksheet)
def rebalance(request: Request, version: Annotated[str, Query(pattern=r"^[0-9a-f]{32}$")]):
    store = request.app.state.store
    ref, _, info = ProjectionStore(store).version(version)
    currency = info["base_currency"]
    desired = read_settings(store).targets.weights
    accounts, holdings = overview_inputs(store, ref, ())
    with localcontext() as context:
        context.prec = PRECISION
        _, classes, _, _, _ = allocation_data(accounts, holdings, currency, {}, info["as_of"])
        values = {row["kind"]: number(row["value"]) for row in classes}
        for account in accounts:
            if account["summary"]["net_worth"] is None:
                return Worksheet(version=version, currency=currency, total=None, rows=[])
        total = sum(values.values(), ZERO) if all(value is not None for value in values.values()) else None
        rows = []
        if total and total > ZERO and desired and all(value >= ZERO for value in values.values()):
            for kind in sorted(values.keys() | desired.keys()):
                value = values.get(kind, ZERO)
                weight = number(desired.get(kind, "0"))
                rows.append(RebalanceLine(kind=kind, actual=scalar(value), weight=scalar(value / total * 100),
                                          target_weight=scalar(weight), adjustment=scalar(total * weight / 100 - value)))
    return Worksheet(version=version, currency=currency, total=scalar(total), rows=rows)


def rows_in_period(store, zone, start, end, ids, field, value):
    query = store.activities
    for key, op, predicate in (
        ("account_id", "in", ids),
        (field, "==", value),
        ("occurred_at", ">=", day_start(start, zone.key)),
        ("occurred_at", "<", day_start(end + timedelta(days=1), zone.key)),
    ):
        query = query.where(filter=FieldFilter(key, op, predicate))
    query = query.order_by("occurred_at").order_by("__name__").select([
        "occurred_at", "effective_type", "status", "currency", "amount", "account_id",
    ])
    for index, doc in enumerate(islice(iterate(query), MAX_REPORT_ROWS + 1)):
        if index >= MAX_REPORT_ROWS:
            raise LedgerError(413, "This report exceeds its 3,000 ledger row limit.")
        row = doc.to_dict()
        if row["status"] == "POSTED":
            yield row


def report_amounts(store, zone, start, end, rows, currency):
    market = MarketStore(store)
    carry = {}
    groups = defaultdict(list)
    for row in rows:
        day = row["occurred_at"].astimezone(zone).date()
        groups[day.strftime("%Y-%m")].append((day, row))
    known, missing, entries = ZERO, 0, 0
    with localcontext() as context:
        context.prec = PRECISION
        for values in groups.values():
            first, last = values[0][0], values[-1][0]
            prices = MonthPrices(market, max(first, start), min(last, end), currency, carry)
            for day, row in values:
                amount = number(row.get("amount"))
                rate, _ = prices.fx(row["currency"], day)
                if amount is None or rate is None:
                    missing += 1
                else:
                    known += abs(amount) * rate
                entries += 1
    return known, missing, entries


@routes.get("/goal", response_model=GoalReport)
def goal_progress(request: Request, year: Annotated[int, Query(ge=1900, le=9998)]):
    store = request.app.state.store
    saved = read_settings(store).goal
    if not saved:
        return GoalReport(year=year)
    ref, _, info = ProjectionStore(store).version()
    if ref and info["base_currency"] == saved.currency:
        account = store._lookup(ref.collection("accounts").document(str(saved.account_id)))
        current = account["summary"]["net_worth"] if account else None
    else:
        current = None
    start, end = date(year, 1, 1), date(year, 12, 31)
    zone = ZoneInfo(store.zone(required=False))
    end = min(end, datetime.now(zone).date())
    rows = rows_in_period(store, zone, start, end, [str(saved.account_id)], "effective_type", "DEPOSIT") if start <= end else []
    known, missing, _ = report_amounts(store, zone, start, end, rows, saved.limit_currency)
    return GoalReport(as_of=info["as_of"] if info and current is not None else None, value=current, year=year,
                      contributed=scalar(known) if not missing else None, missing=missing,
                      remaining=scalar(number(saved.annual_limit) - known) if saved.annual_limit and not missing else None)


@routes.get("/spending", response_model=SpendingReport)
def spending_report(request: Request, month: Annotated[str, Query(pattern=r"^(19\d\d|20\d\d)-(0[1-9]|1[0-2])$")]):
    store = request.app.state.store
    root = store.get_settings()
    if not root.base_currency or not root.timezone:
        raise LedgerError(422, "Set a base currency and timezone before running the spending report.")
    saved = read_settings(store).spending
    start = date.fromisoformat(month + "-01")
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    zone = ZoneInfo(root.timezone)
    budget = saved.budget if saved and saved.currency == root.base_currency else None
    accounts = saved.accounts if saved else []
    known, missing, entries = ZERO, 0, 0
    if accounts:
        # Keep archived cards in historical reports and ignore any account that has changed type.
        refs = store._many([store.accounts.document(str(id)) for id in accounts])
        eligible = {ref.id: row["account_type"] for ref, row in refs.items()
                    if row and row["account_type"] in SPENDING_ACCOUNTS}
        if eligible:
            posted = rows_in_period(store, zone, start, end, list(eligible), "subtype", "SPENDING")
            charges = (row for row in posted if row["effective_type"] in {"WITHDRAWAL", "FEE", "TAX"}
                       or row["effective_type"] == "INTEREST" and eligible[row["account_id"]] == "CREDIT_CARD")
            known, missing, entries = report_amounts(store, zone, start, end, charges, root.base_currency)
    return SpendingReport(month=month, currency=root.base_currency, known_spending=scalar(known),
                          budget=budget, remaining=scalar(number(budget) - known) if budget and not missing else None,
                          entries=entries, missing=missing)
