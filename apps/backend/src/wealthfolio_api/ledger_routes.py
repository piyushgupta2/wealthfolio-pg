from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from .ledger import LedgerError
from .ledger_csv import prepare_csv
from .ledger_models import (
    Activity, CsvCommit, CsvInput, ImportPreview, ImportReceipt, Instrument,
    InstrumentInput, LedgerPage, ManualActivity, Symbol, UpdateActivity,
)

routes = APIRouter(prefix="/api/v1")


@routes.get("/activities", response_model=LedgerPage)
def get_activities(
    request: Request, account_id: Annotated[UUID, Query(alias="accountId")],
    start: date | None = None, end: date | None = None,
    activity_type: Annotated[str | None, Query(alias="type", max_length=48)] = None,
    cursor: Annotated[str | None, Query(max_length=750)] = None,
):
    return request.app.state.store.page(account_id, start, end, activity_type, cursor)


@routes.post("/activities", response_model=ImportReceipt, status_code=201,
             responses={200: {"model": ImportReceipt}})
def add_activity(request: Request, response: Response, data: ManualActivity):
    receipt = request.app.state.store.save_manual(data)
    if not receipt.committed:
        response.status_code = 200
    return receipt


@routes.put("/activities/{id}", response_model=Activity)
def change_activity(request: Request, id: str, data: UpdateActivity):
    return request.app.state.store.change(id, data)


@routes.delete("/activities/{id}", status_code=204)
def delete_activity(request: Request, id: str, confirmed: Literal["true"]):
    request.app.state.store.change(id)
    return Response(status_code=204)


@routes.get("/assets", response_model=list[Instrument])
def assets(request: Request, symbol: Symbol | None = None):
    return request.app.state.store.find_assets(symbol or "")


@routes.post("/assets", response_model=Instrument)
def create_asset(request: Request, data: InstrumentInput):
    return request.app.state.store.add_asset(data)


@routes.post("/activities/import/preview", response_model=ImportPreview)
def preview(request: Request, data: CsvInput):
    result, _, _ = prepare_csv(request.app.state.store, data.account_id, data.content)
    return result


@routes.post("/activities/import", response_model=ImportReceipt)
def import_csv(request: Request, data: CsvCommit):
    store = request.app.state.store
    preview_result, entries, zone = prepare_csv(store, data.account_id, data.content)
    if any(row.error for row in preview_result.rows):
        raise LedgerError(422, "Fix all CSV row errors before confirming the import.")
    if preview_result.digest != data.digest:
        raise LedgerError(409, "The import changed. Preview the file again.")
    return store.write_entries(entries, zone=zone)
