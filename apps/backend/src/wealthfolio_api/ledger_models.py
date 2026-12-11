import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from pydantic_core import PydanticCustomError

from .models import ApiModel, Currency

ActivityType = Literal[
    "BUY", "SELL", "DIVIDEND", "INTEREST", "DEPOSIT", "WITHDRAWAL", "FEE", "TAX", "CREDIT"
]
AssetKind = Literal["EQUITY", "ETF", "MUTUAL_FUND", "BOND", "CRYPTO", "OPTION", "OTHER"]
MONEY_FIELDS = ("quantity", "unit_price", "amount", "fee", "tax", "fx_rate")
SYMBOL = r"^[A-Z0-9][A-Z0-9._^&=-]{0,39}$"
CSV_ROWS = 50
CSV_BYTES = 64 * 1024


def exact_value(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[+-]?\d{1,32}(?:\.\d{1,32})?", value, re.ASCII):
        raise ValueError("Enter a decimal string with at most 32 digits on either side of the point.")
    number = Decimal(value)
    if not number:
        return "0"
    fixed = format(number, "f")
    return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed


Exact = Annotated[str, StringConstraints(strict=True, max_length=66), AfterValidator(exact_value)]
Symbol = Annotated[str, StringConstraints(pattern=SYMBOL)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class InstrumentInput(ApiModel):
    symbol: Symbol
    kind: AssetKind
    currency: Currency
    venue: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{2,12}$")] | None = None
    contract_multiplier: Exact | None = None

    @model_validator(mode="after")
    def validate_multiplier(self):
        if self.contract_multiplier is not None and Decimal(self.contract_multiplier) <= 0:
            raise ValueError("A contract multiplier must be positive.")
        return self


class Instrument(ApiModel):
    id: str
    symbol: str
    kind: str
    currency: str
    venue: str | None = None
    contract_multiplier: str | None = None


class ActivityInput(ApiModel):
    account_id: UUID
    activity_date: date
    settlement_date: date | None = None
    activity_type: ActivityType
    asset_id: ShortText | None = None
    currency: Currency
    quantity: Exact | None = None
    unit_price: Exact | None = None
    amount: Exact | None = None
    fee: Exact | None = None
    tax: Exact | None = None
    fx_rate: Exact | None = None
    notes: Annotated[str, StringConstraints(max_length=400)] | None = None
    subtype: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_]{1,48}$")] | None = None

    @model_validator(mode="after")
    def validate_economics(self):
        if self.settlement_date and self.settlement_date < self.activity_date:
            raise PydanticCustomError("ledger_economics", "Settlement cannot precede the activity.")
        if any(Decimal(getattr(self, field) or "0") < 0 for field in MONEY_FIELDS):
            raise PydanticCustomError("ledger_economics", "Use non-negative numbers and select the activity type for its direction.")
        if self.fx_rate == "0":
            raise PydanticCustomError("ledger_economics", "An FX rate must be positive.")
        if self.activity_type in {"BUY", "SELL"}:
            if not self.asset_id or self.quantity in {None, "0"} or self.unit_price is None:
                raise PydanticCustomError("ledger_economics", "A trade requires an asset, positive quantity, and unit price.")
        elif self.activity_type == "DIVIDEND":
            if not self.asset_id or (
                self.amount is None and (self.quantity in {None, "0"} or self.unit_price is None)
            ):
                raise PydanticCustomError("ledger_economics", "A dividend requires an asset and either an amount or quantity and unit price.")
        elif self.asset_id or self.amount is None or self.quantity is not None or self.unit_price is not None:
            raise PydanticCustomError("ledger_economics", "A cash activity requires an amount and has no instrument, quantity, or unit price.")
        return self


class ManualActivity(ActivityInput):
    operation_id: UUID


class UpdateActivity(ActivityInput):
    version: Annotated[int, Field(strict=True, ge=1)]


class Activity(ApiModel):
    id: str
    account_id: str
    asset_id: str | None = None
    asset_symbol: str | None = None
    asset_logo_url: str | None = None
    activity_date: date
    occurred_at: datetime
    settlement_date: date | None = None
    activity_type: str
    subtype: str | None = None
    status: str
    needs_review: bool = False
    currency: str
    quantity: str | None = None
    unit_price: str | None = None
    amount: str | None = None
    fee: str | None = None
    tax: str | None = None
    fx_rate: str | None = None
    notes: str | None = None
    version: int
    editable: bool


class LedgerPage(ApiModel):
    items: list[Activity]
    next_cursor: str | None = None


class CsvInput(ApiModel):
    account_id: UUID
    content: Annotated[str, StringConstraints(min_length=1)]


class CsvCommit(CsvInput):
    digest: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ImportRow(ApiModel):
    row: int
    activity: Activity | None = None
    error: str | None = None


class ImportPreview(ApiModel):
    digest: str
    rows: list[ImportRow]


class ImportReceipt(ApiModel):
    committed: int
    skipped: int
    ids: list[str]
