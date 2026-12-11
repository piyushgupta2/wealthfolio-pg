"""Atomic owner entry for transactions whose legs must commit together."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import StringConstraints

from .holdings import ZERO, number
from .ledger import LedgerEntry, LedgerError, UTC, day_start, digest, document_id, stable_id
from .ledger_models import Exact, ImportReceipt
from .models import ApiModel, Currency
from .store import in_transaction

routes = APIRouter(prefix="/api/v1/portfolio")
Kinds = Literal["CASH_TRANSFER", "SECURITY_TRANSFER", "FX_CONVERSION", "SECURITY_CONVERSION",
                "SPLIT", "OPTION_EXPIRY", "RETURN_OF_CAPITAL", "NOTIONAL_DISTRIBUTION"]


class PortfolioEvent(ApiModel):
    operation_id: UUID
    action: Kinds
    account_id: UUID
    target_account_id: UUID | None = None
    day: date
    currency: Currency
    target_currency: Currency | None = None
    asset_id: Annotated[str, StringConstraints(max_length=64)] | None = None
    target_asset_id: Annotated[str, StringConstraints(max_length=64)] | None = None
    amount: Exact
    target_amount: Exact | None = None


def leg_id(group, leg):
    return stable_id("portfolio-event", group, str(leg))


def event_entries(data, zone):
    group = str(data.operation_id)
    when = datetime.now(UTC)
    if data.day > when.date():
        raise LedgerError(422, "The event date cannot be in the future.")
    key = digest(data.model_dump(mode="json"))
    account = str(data.account_id)
    target = str(data.target_account_id) if data.target_account_id else None
    action = data.action
    if number(data.amount) <= ZERO or data.target_amount is not None and number(data.target_amount) <= ZERO:
        raise LedgerError(422, "Event amounts and ratios must be positive.")
    for asset in (data.asset_id, data.target_asset_id):
        if asset and not document_id(asset):
            raise LedgerError(422, "Choose an existing instrument.")
    paired = action in {"CASH_TRANSFER", "SECURITY_TRANSFER", "FX_CONVERSION", "SECURITY_CONVERSION"}
    asset = data.asset_id
    receiving_asset = asset
    receiving_currency = data.target_currency or data.currency
    if action in {"CASH_TRANSFER", "SECURITY_TRANSFER"}:
        if not target or account == target or receiving_currency != data.currency:
            raise LedgerError(422, "A transfer requires different source and destination accounts in one currency.")
        if action == "CASH_TRANSFER" and asset or action == "SECURITY_TRANSFER" and not asset:
            raise LedgerError(422, "Select an instrument for security transfers only.")
    elif action == "FX_CONVERSION":
        if data.currency == receiving_currency or data.target_amount is None or asset:
            raise LedgerError(422, "An FX conversion requires two different currencies and both amounts.")
        target = account
    elif action == "SECURITY_CONVERSION":
        if not asset or not data.target_asset_id or asset == data.target_asset_id or data.target_amount is None:
            raise LedgerError(422, "A security conversion requires two different instruments and both quantities.")
        target, receiving_asset = account, data.target_asset_id
    elif not asset:
        raise LedgerError(422, "Choose the instrument affected by the event.")

    def leg(index, owner, instrument, currency, amount, kind, subtype=None):
        uses_quantity = bool(instrument) and (paired or action == "OPTION_EXPIRY")
        return LedgerEntry(leg_id(group, index), digest(["portfolio-event", group, index]), key, {
            "account_id": owner, "asset_id": instrument, "activity_date": data.day.isoformat(),
            "occurred_at": day_start(data.day, zone), "created_at": when, "updated_at": when,
            "activity_type": kind, "effective_type": kind, "subtype": subtype, "currency": currency,
            "quantity": amount if uses_quantity else None, "amount": None if uses_quantity else amount,
            "source_group_id": group, "external_transfer": False, "event_group": group,
            "fx_conversion": action == "FX_CONVERSION", "status": "POSTED", "version": 1,
            "editable": False, "needs_review": False,
        })

    if not paired:
        return [leg(0, account, asset, data.currency, data.amount,
                    "SPLIT" if action == "SPLIT" else "ADJUSTMENT",
                    None if action == "SPLIT" else action)]
    conversion = action == "SECURITY_CONVERSION"
    return [
        leg(0, account, asset, data.currency, data.amount, "ADJUSTMENT" if conversion else "TRANSFER_OUT",
            "CONVERSION_OUT" if conversion else None),
        leg(1, target, receiving_asset, receiving_currency,
            data.target_amount if action.endswith("CONVERSION") else data.amount,
            "ADJUSTMENT" if conversion else "TRANSFER_IN", "CONVERSION_IN" if conversion else None),
    ]


@routes.post("/events", response_model=ImportReceipt, status_code=201)
def add_event(request: Request, data: PortfolioEvent, response: Response):
    store = request.app.state.store
    zone = store.zone()
    receipt = store.write_entries(event_entries(data, zone), zone=zone, requires_transactions=True)
    if not receipt.committed:
        response.status_code = 200
    return receipt


@routes.delete("/events/{group}", status_code=204)
def delete_event(request: Request, group: UUID, confirmed: Literal["true"]):
    store = request.app.state.store
    refs = [store.activities.document(leg_id(str(group), index)) for index in (0, 1)]

    def apply(tx):
        rows = store._many(refs, tx)
        for row in rows.values():
            if row and row.get("event_group") != str(group):
                raise LedgerError(409, "The selected activities do not belong to this event.")
        for account in {row["account_id"] for row in rows.values() if row}:
            store.account(account, tx, writable=True)
        if any(rows.values()):
            for ref, row in rows.items():
                if row:
                    tx.delete(ref)
            store._advance_revision(tx)

    in_transaction(store.client, apply)
    return Response(status_code=204)
