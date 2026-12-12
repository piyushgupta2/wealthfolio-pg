import os
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field, StringConstraints, model_validator

from .ledger import LedgerError, digest, document_id
from .ledger_models import Exact
from .models import ApiModel, Currency
from .portfolio import ProjectionStore, months
from .market_routes import DispatchReceipt, JobStatus, dispatch
from .store import READ_OPTIONS, in_transaction

routes = APIRouter(prefix="/api/v1/portfolio")
UTC = timezone.utc
MAX_PAGE = 100
CostBasis = Literal["FIFO", "LIFO", "HIFO", "WAC"]


class ObservedPosition(ApiModel):
    asset_id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    quantity: Exact
    basis: Exact | None = None
    currency: Currency


class Observation(ApiModel):
    positions: Annotated[list[ObservedPosition], Field(max_length=200)]
    cash: Annotated[dict[Currency, Exact], Field(max_length=20)]
    contributions: Annotated[dict[Currency, Exact], Field(max_length=20)]

    @model_validator(mode="after")
    def validate_assets(self):
        if len({row.asset_id for row in self.positions}) != len(self.positions):
            raise ValueError("Include each instrument once.")
        if any(not document_id(row.asset_id) for row in self.positions):
            raise ValueError("An instrument ID is invalid.")
        return self


class ReviewedObservation(Observation):
    version: str


class Policy(ApiModel):
    cost_basis_method: CostBasis


@routes.get("/status", response_model=JobStatus)
def status(request: Request):
    return JobStatus(**ProjectionStore(request.app.state.store).job.status())


@routes.post("/rebuild", response_model=DispatchReceipt, status_code=202)
def request_rebuild(request: Request):
    job = ProjectionStore(request.app.state.store).job
    dispatch(request.app.state.access_config, job,
             os.getenv("WEALTHFOLIO_CLOUD_RUN_REBUILD_JOB", ""))
    return DispatchReceipt(status_url="/api/v1/portfolio/status")


@routes.get("/accounts/{account_id}/policy", response_model=Policy)
def get_policy(request: Request, account_id: UUID):
    account = request.app.state.store.account(str(account_id))
    return Policy(cost_basis_method=account.get("cost_basis_method", "FIFO"))


@routes.put("/accounts/{account_id}/policy", status_code=204)
def policy(request: Request, account_id: UUID, body: Policy):
    store = request.app.state.store

    def apply(tx):
        account = store.account(str(account_id), tx, writable=True)
        if account.get("cost_basis_method", "FIFO") != body.cost_basis_method:
            tx.update(store.accounts.document(str(account_id)), {"cost_basis_method": body.cost_basis_method})
            store._advance_revision(tx)

    in_transaction(store.client, apply)
    return Response(status_code=204)


@routes.get("/accounts/{account_id}/observations/{day}", response_model=ReviewedObservation)
def get_observation(request: Request, account_id: UUID, day: date):
    store = request.app.state.store
    store.account(str(account_id))
    ref = store.workspace.collection("observedSnapshots").document(digest([str(account_id), day.isoformat()]))
    snapshot = ref.get(**READ_OPTIONS)
    current = snapshot.to_dict()
    if current is None:
        raise LedgerError(404, "There is no observation for this account and date.")
    return ReviewedObservation(version=snapshot.update_time.isoformat(),
                               **{key: current[key] for key in ("positions", "cash", "contributions")})


@routes.put("/accounts/{account_id}/observations/{day}", status_code=204)
def put_observation(request: Request, account_id: UUID, day: date, body: Observation,
                    expected_version: Annotated[str, Query(alias="expectedVersion", max_length=40)] = "new",
                    confirm_empty: Annotated[bool, Query(alias="confirmEmpty")] = False):
    return change_observation(request, account_id, day, body, expected_version, confirm_empty)


@routes.delete("/accounts/{account_id}/observations/{day}", status_code=204)
def delete_observation(request: Request, account_id: UUID, day: date,
                       expected_version: Annotated[str, Query(alias="expectedVersion", max_length=40)]):
    return change_observation(request, account_id, day, None, expected_version)


def change_observation(request, account_id, day, body, expected_version, confirm_empty=False):
    if day > datetime.now(UTC).date():
        raise LedgerError(422, "An observed snapshot cannot be dated in the future.")
    if body is not None and not (body.positions or body.cash or body.contributions or confirm_empty):
        raise LedgerError(422, "Confirm clearing the snapshot before saving an empty observation.")
    write_observation(request.app.state.store, str(account_id), day, body, expected_version=expected_version)
    return Response(status_code=204)


def write_observation(store, account_id, day, body, *, origin=None, dry_run=False, expected_version=None):
    day = day.isoformat()
    ref = store.workspace.collection("observedSnapshots").document(digest([account_id, day]))
    values = None if body is None else body.model_dump() | {"account_id": account_id, "day": day}

    def apply(tx):
        account = store.account(account_id, tx, writable=origin is None)
        if account.get("tracking_mode") != "HOLDINGS":
            raise LedgerError(422, "Set the account tracking mode to Holdings first.")
        snapshot = ref.get(transaction=tx, **READ_OPTIONS)
        current = snapshot.to_dict()
        version = snapshot.update_time.isoformat() if snapshot.exists else "new"
        if expected_version is not None and (expected_version != version or body is None and not snapshot.exists):
            raise LedgerError(409, "This snapshot changed. Reload it before saving or deleting.")
        if current is None and values is None or current and values and all(
            current.get(key) == value for key, value in values.items()
        ):
            return False
        if origin and current:
            raise LedgerError(409, "A different observation already exists on that date.")
        if body:
            assets = [store.assets.document(row.asset_id) for row in body.positions]
            if any(not item for item in store._many(assets, tx).values()):
                raise LedgerError(422, "Choose existing instruments for the snapshot.")
            if not dry_run:
                if origin:
                    values["legacy_source"] = origin
                tx.set(ref, (current or {}) | values)
        elif not dry_run:
            tx.delete(ref)
        if not dry_run:
            store._advance_revision(tx)
        return not dry_run

    return in_transaction(store.client, apply)


class DailyValue(ApiModel):
    day: date
    net_worth: str | None
    contribution: str | None
    internal_contribution: str | None
    realized: str | None
    income: str | None
    status: list[str]


class AccountResult(ApiModel):
    account_id: str
    account_type: str | None = None
    name: str
    archived: bool
    cash: dict[str, str]
    summary: DailyValue


class BalanceStatement(ApiModel):
    assets: dict[str, str]
    liabilities: dict[str, str]
    asset_total: str
    liability_total: str
    net_worth: str


class PortfolioSnapshot(ApiModel):
    version: str | None
    base_currency: str | None
    pending: bool
    as_of: date | None = None
    start: date | None = None
    published_at: datetime | None = None
    balance_statement: BalanceStatement | None = None
    accounts: list[AccountResult] = []


@routes.get("/snapshot", response_model=PortfolioSnapshot)
def snapshot(request: Request, version: Annotated[str | None, Query(max_length=32)] = None):
    projection = ProjectionStore(request.app.state.store)
    ref, root, info = projection.version(version)
    pending = root.get("input_revision", 0) != root.get("published_input_revision", 0)
    if ref is None:
        return PortfolioSnapshot(version=None, base_currency=root.get("base_currency"), pending=pending)
    records = [doc.to_dict() for doc in ref.collection("accounts").order_by("__name__").limit(50).get(**READ_OPTIONS)]
    missing = [projection.ledger.accounts.document(record["account_id"]) for record in records if not record.get("account_type")]
    types = {ref.id: row.get("account_type") for ref, row
             in projection.ledger._many(missing, field_paths=["account_type"]).items() if row}
    accounts = []
    for record in records:
        fields = {key: record.get(key) for key in AccountResult.model_fields}
        fields["account_type"] = fields["account_type"] or types.get(record["account_id"])
        fields["summary"] = public_daily(fields["summary"])
        accounts.append(AccountResult(**fields))
    return PortfolioSnapshot(version=ref.id, base_currency=info["base_currency"],
                             as_of=info["as_of"], start=info["start"], published_at=info["published_at"],
                             balance_statement=info.get("balance_statement"),
                             pending=pending, accounts=accounts)


def public_daily(row):
    return {key: row[key] for key in DailyValue.model_fields}


@routes.get("/accounts/{account_id}/history", response_model=list[DailyValue])
def history(request: Request, account_id: UUID, version: Annotated[str, Query(max_length=32)],
            start: date, end: date):
    if end < start or (end - start).days >= 3666:
        raise LedgerError(422, "Choose an ordered history range of up to 10 years.")
    store = request.app.state.store
    ref, _, _ = ProjectionStore(store).version(version)
    refs = [ref.collection("valuationMonths").document(digest([str(account_id), month]))
            for month in months(start, end)]
    rows = [row for bucket in store._many(refs).values() if bucket for row in bucket["rows"]
            if start.isoformat() <= row["day"] <= end.isoformat()]
    return [public_daily(row) for row in sorted(rows, key=lambda row: row["day"])]


class Holding(ApiModel):
    asset_id: str
    symbol: str
    quantity: str
    currency: str | None
    market_value: str | None
    basis: str | None
    basis_currency: str | None


class LotRow(ApiModel):
    asset_id: str
    symbol: str | None = None
    activity_id: str
    day: date
    quantity: str
    currency: str
    basis: str | None


class Disposal(LotRow):
    acquired: date
    gain: str | None
    value: str | None


class ResultPage(ApiModel):
    items: list[Holding | LotRow | Disposal]
    next_page: int | None


@routes.get("/accounts/{account_id}/{section}", response_model=ResultPage)
def result_page(request: Request, account_id: UUID,
                section: Literal["holdings", "lots", "disposals"],
                version: Annotated[str, Query(max_length=32)], page: Annotated[int, Query(ge=0, le=10_000)] = 0):
    store = request.app.state.store
    ref, _, _ = ProjectionStore(store).version(version)
    collection = ref.collection(section)
    identifier = str(account_id)
    row = store._lookup(collection.document(digest([identifier, page])))
    more = store._lookup(collection.document(digest([identifier, page + 1])))
    model = {"holdings": Holding, "lots": LotRow, "disposals": Disposal}[section]
    items = row["rows"] if row else []
    symbols = {}
    if section != "holdings":
        refs = [store.assets.document(asset_id) for asset_id in {item["asset_id"] for item in items}]
        symbols = {ref.id: record.get("symbol") for ref, record
                   in store._many(refs, field_paths=["symbol"]).items() if record}
    return ResultPage(items=[model(**{key: item.get(key, symbols.get(item["asset_id"]) if key == "symbol" else None)
                                     for key in model.model_fields}) for item in items],
                      next_page=page + 1 if more else None)
