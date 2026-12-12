from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from ..ledger import document_id
from ..models import ApiModel
from ..portfolio.limits import MAX_ACCOUNTS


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
