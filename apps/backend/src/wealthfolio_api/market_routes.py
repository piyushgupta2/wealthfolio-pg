import os
import re
from datetime import date, datetime, timezone
from typing import Annotated

import google.auth
from fastapi import APIRouter, Query, Request, Response
from google.auth.transport.requests import AuthorizedSession
from pydantic import AfterValidator, StringConstraints
from requests import RequestException

from .jobs import Job
from .ledger import LedgerError
from .market import MarketPoint, MarketStore, key_parts, market_value
from .market_provider import quote_poll_seconds
from .models import ApiModel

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


class JobStatus(ApiModel):
    state: str
    updated_at: datetime | None = None
    completed: int = 0
    failed: int = 0
    sources: dict[str, int] = {}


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


class DispatchReceipt(ApiModel):
    status_url: str


@routes.post("/sync", status_code=202, response_model=DispatchReceipt)
def sync(request: Request):
    job = Job(request.app.state.store, "quoteRefresh")
    dispatch(request.app.state.access_config, job, os.getenv("WEALTHFOLIO_CLOUD_RUN_QUOTE_JOB", ""))
    return {"statusUrl": "/api/v1/market-data/status"}


def dispatch(config, job, resource):
    if config.mode != "local" and not re.fullmatch(
        r"projects/[a-zA-Z0-9-]+/locations/[a-z0-9-]+/jobs/[a-z0-9-]+", resource
    ):
        raise LedgerError(503, "Background job dispatch is not configured.")
    token = job.reserve(queue=True)
    if token and config.mode != "local":
        try:
            credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            with AuthorizedSession(credentials) as session:
                response = session.post("https://run.googleapis.com/v2/" + resource + ":run", json={}, timeout=8)
                response.raise_for_status()
        except (google.auth.exceptions.GoogleAuthError, RequestException):
            job.finish(token, failed=1, dispatch_failed=True)
            raise LedgerError(503, "The background job could not be dispatched.") from None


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
