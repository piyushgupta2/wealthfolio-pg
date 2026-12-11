"""Owner-entered valuations and outstanding balances for standalone assets and debts."""

from bisect import bisect_right
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import Field, StringConstraints, field_validator

from .holdings import ZERO, number, scalar
from .ledger import LedgerError
from .ledger_models import Exact
from .models import ApiModel, Currency
from .store import READ_OPTIONS, in_transaction

routes = APIRouter(prefix="/api/v1/balance-sheet")
MAX_ITEMS = 40
MAX_VALUES = 180
Kind = Literal["PROPERTY", "VEHICLE", "COLLECTIBLE", "METALS", "OTHER", "LOAN"]


class Valuation(ApiModel):
    day: date
    value: Exact

    @field_validator("value")
    @classmethod
    def non_negative(cls, value):
        if number(value) < ZERO:
            raise ValueError("Enter a non-negative value or outstanding balance.")
        return value


class CreateItem(ApiModel):
    id: UUID
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    currency: Currency
    kind: Kind
    linked_asset_id: UUID | None = None
    initial: Valuation


class UpdateValue(Valuation):
    version: Annotated[int, Field(strict=True, ge=1)]


class Item(CreateItem):
    version: int
    valuations: list[Valuation]


def records(store):
    return store.workspace.collection("balanceSheet")


def local_today(store, tx=None):
    return datetime.now(ZoneInfo(store.zone(tx, required=False))).date()


def check_date(day, today):
    if day > today or (today - day).days >= 3666:
        raise LedgerError(422, "Choose a date within the last ten years.")


@routes.get("", response_model=list[Item])
def list_items(request: Request):
    store = request.app.state.store
    return [Item(id=doc.id, **doc.to_dict()) for doc in records(store).order_by("name").limit(MAX_ITEMS).get(**READ_OPTIONS)]


@routes.post("", response_model=Item, status_code=201)
def create_item(request: Request, data: CreateItem):
    store = request.app.state.store
    collection = records(store)
    ref = collection.document(str(data.id))
    fields = data.model_dump(mode="json", exclude={"id"})

    def apply(tx):
        current = store._lookup(ref, tx)
        if current:
            if any(current[key] != value for key, value in fields.items()):
                raise LedgerError(409, "This item ID is already in use.")
            return current
        check_date(data.initial.day, local_today(store, tx))
        if len(collection.limit(MAX_ITEMS).get(transaction=tx, **READ_OPTIONS)) >= MAX_ITEMS:
            raise LedgerError(413, "Keep at most 40 balance sheet items.")
        if data.linked_asset_id:
            target = store._lookup(collection.document(str(data.linked_asset_id)), tx)
            if data.kind != "LOAN" or not target or target["kind"] == "LOAN":
                raise LedgerError(422, "Choose an existing asset to link to this loan.")
        record = fields | {"version": 1, "valuations": [fields["initial"]]}
        # Serialize additions against the workspace revision used by every projection build.
        tx.create(ref, record)
        store._advance_revision(tx)
        return record

    return Item(id=data.id, **in_transaction(store.client, apply))


@routes.put("/{id}/valuation", response_model=Item)
def put_value(request: Request, id: UUID, data: UpdateValue):
    store = request.app.state.store
    ref = records(store).document(str(id))
    point = data.model_dump(mode="json", exclude={"version"})

    def apply(tx):
        current = store._lookup(ref, tx)
        if not current:
            raise LedgerError(404, "This balance sheet item no longer exists.")
        check_date(data.day, local_today(store, tx))
        points = {row["day"]: row for row in current["valuations"]}
        if points.get(point["day"]) == point:
            return current
        if current["version"] != data.version:
            raise LedgerError(409, "Reload this item before editing its valuation.")
        points[point["day"]] = point
        if len(points) > MAX_VALUES:
            raise LedgerError(413, "Keep at most 180 valuations per item.")
        changes = {"valuations": [points[key] for key in sorted(points)], "version": current["version"] + 1}
        tx.update(ref, changes)
        store._advance_revision(tx)
        return current | changes

    return Item(id=id, **in_transaction(store.client, apply))


class Balances:
    def __init__(self, store):
        self.rows = [(row["currency"], row["kind"] == "LOAN", [point["day"] for point in row["valuations"]],
                      [number(point["value"]) for point in row["valuations"]])
                     for doc in records(store).limit(MAX_ITEMS).get(**READ_OPTIONS) if (row := doc.to_dict())]

    def start(self, end):
        return min([end, *(date.fromisoformat(days[0]) for _, _, days, _ in self.rows)])

    def value(self, day, prices):
        amounts = {}
        for currency, debt, days, values in self.rows:
            index = bisect_right(days, day.isoformat()) - 1
            if index >= 0:
                amount = values[index]
                amounts[currency] = amounts.get(currency, ZERO) + (-amount if debt else amount)
        return scalar(prices.sum_fx(amounts, day, set()))
