import os
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from pydantic import AfterValidator, StringConstraints

from ..job_dispatch import dispatch
from ..job_schemas import DispatchReceipt, JobStatus
from ..jobs import Job
from ..ledger import LedgerError
from .observations import MarketPoint, market_value
from .store import MarketStore, key_parts
from .calendar import quote_poll_seconds
from ..models import ApiModel

routes = APIRouter(prefix="/api/v1/market-data")
UTC = timezone.utc


class Point(ApiModel):
    value: str
    day: date
    observed_at: datetime
    source: str
    fetched_at: datetime | None = None


class Latest(ApiModel):
    points: dict[str, Point]
    published_version: str | None = None
    pending: bool
    poll_after_seconds: int


class Override(ApiModel):
    key: Annotated[str, StringConstraints(max_length=77)]
    day: date
    value: Annotated[str, StringConstraints(strict=True, max_length=66), AfterValidator(market_value)]


@routes.get("/latest", response_model=Latest)
def latest(request: Request):
    store = request.app.state.store
    fields = store._lookup(store.workspace) or {}
    return Latest(points=MarketStore(store).latest(), published_version=fields.get("published_version"),
                  pending=fields.get("input_revision", 0) != fields.get("published_input_revision", 0),
                  poll_after_seconds=quote_poll_seconds(datetime.now(UTC)))


@routes.get("/history", response_model=list[Point])
def history(request: Request, key: Annotated[str, Query(max_length=77)], start: date, end: date):
    if end > datetime.now(UTC).date():
        raise LedgerError(422, "Market history ends no later than today.")
    return MarketStore(request.app.state.store).history(key, start, end)


@routes.get("/status", response_model=JobStatus)
def status(request: Request):
    return JobStatus(**Job(request.app.state.store, "quoteRefresh").status())


@routes.post("/sync", status_code=202, response_model=DispatchReceipt)
def sync(request: Request):
    job = Job(request.app.state.store, "quoteRefresh")
    dispatch(request.app.state.access_config, job, os.getenv("WEALTHFOLIO_CLOUD_RUN_QUOTE_JOB", ""))
    return {"statusUrl": "/api/v1/market-data/status"}


@routes.put("/override", status_code=204)
def set_override(request: Request, data: Override):
    now = datetime.now(UTC)
    if data.day > now.date():
        raise LedgerError(422, "A manual observation cannot be dated in the future.")
    point = MarketPoint(data.key, data.value, data.day, now, "manual")
    MarketStore(request.app.state.store).set_override(data.key, data.day.isoformat(), point.record())
    return Response(status_code=204)


@routes.delete("/override", status_code=204)
def remove_override(request: Request, key: Annotated[str, Query(max_length=77)], day: date):
    key_parts(key)
    MarketStore(request.app.state.store).set_override(key, day.isoformat())
    return Response(status_code=204)
