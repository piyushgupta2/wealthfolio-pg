from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from google.api_core.exceptions import GoogleAPIError, ResourceExhausted
from google.cloud import firestore
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .auth import AccessConfig, authorize
from .assistant_routes import routes as assistant_routes
from .balance_sheet import routes as balance_routes
from .health_routes import routes as health_routes
from .reporting.routes import routes as dashboard_routes
from .ledger import LedgerError, LedgerStore
from .ledger_routes import routes as ledger_routes
from .market_data.routes import routes as market_routes
from .models import Account, AccountDetails, AccountPage, ArchiveAccount, CreateAccount
from .models import SaveSettings, Settings
from .planning_routes import routes as planning_routes
from .portfolio_events import routes as portfolio_event_routes
from .portfolio.routes import routes as portfolio_routes
from .store import AccountConflict, AccountMissing

API = "/api/v1"
DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
ERROR_FIELDS = {
    "name", "accountType", "account_type", "currency", "trackingMode", "tracking_mode",
    "baseCurrency", "base_currency", "timezone", "id", "isArchived", "is_archived",
    "archived", "cursor", "confirmed", "activityDate", "settlementDate", "activityType",
    "assetId", "accountId", "operationId", "version", "quantity", "unitPrice", "amount",
    "fee", "tax", "fxRate", "notes", "subtype", "symbol", "kind", "venue", "content", "digest",
    "start", "end", "type", "weights", "linkedAssetId", "day", "value",
}
MAX_BODY_BYTES = 4096
CSV_BODY_PATHS = {"/api/v1/activities/import", "/api/v1/activities/import/preview"}
CSV_BODY_BYTES = 128 * 1024


def error(status: int, code: str, message: str, fields: dict[str, str] | None = None):
    body = {"code": code, "message": message}
    if fields:
        body["fieldErrors"] = fields
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


# @covers AC-OWNER-10
class PrivateWorkspace:
    def __init__(self, app: ASGIApp, config: AccessConfig):
        self.app = app
        self.config = config

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        access = await run_in_threadpool(authorize, request, self.config)
        if access == 401:
            await error(401, "sign_in_required", "Sign in again to open Wealthfolio.")(scope, receive, send)
            return
        if access == 403:
            await error(403, "forbidden", "You do not have access to this workspace.")(scope, receive, send)
            return
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get("origin") != self.config.origin:
                await error(403, "forbidden", "The request origin is not allowed.")(scope, receive, send)
                return
        if request.method in {"POST", "PUT", "PATCH"}:
            content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                await error(415, "unsupported_media_type", "Send a JSON request.")(scope, receive, send)
                return
            path = scope["path"]
            cap = CSV_BODY_BYTES if path in CSV_BODY_PATHS else MAX_BODY_BYTES
            if path.startswith("/api/v1/portfolio/accounts/") and "/observations/" in path:
                cap = 64 * 1024
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > cap:
                    await error(413, "request_too_large", "The request is too large.")(scope, receive, send)
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break
            upstream_receive = receive
            pending = True

            async def receive_body() -> Message:
                nonlocal pending
                if pending:
                    pending = False
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await upstream_receive()

            receive = receive_body

        async def send_private(message: Message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self.app(scope, receive, send_private)


def create_app(config: AccessConfig | None = None, dist: Path = DIST) -> FastAPI:
    config = config or AccessConfig.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        client = firestore.Client(project=config.project)
        # Client.close() closes the HTTP session. Firestore uses this gRPC transport.
        transport = client._firestore_api.transport
        app.state.store = LedgerStore(client)
        try:
            yield
        finally:
            transport.close()
            client.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.access_config = config
    app.add_middleware(PrivateWorkspace, config=config)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        fields = {}
        for item in exc.errors():
            if item["type"] == "ledger_economics":
                fields.setdefault("activityType", item["msg"])
                continue
            field = item["loc"][-1] if item["loc"] else None
            if isinstance(field, str) and field in ERROR_FIELDS and item["type"] != "extra_forbidden":
                fields.setdefault(field, item["msg"])
        return error(422, "invalid_input", "Check the submitted values.", fields)

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return error(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(AccountMissing)
    async def account_missing(_request: Request, _exc: AccountMissing):
        return error(404, "account_not_found", "This account no longer exists.")

    @app.exception_handler(AccountConflict)
    async def account_conflict(_request: Request, exc: AccountConflict):
        return error(409, "account_conflict", str(exc))

    @app.exception_handler(GoogleAPIError)
    async def firestore_error(_request: Request, exc: GoogleAPIError):
        if isinstance(exc, ResourceExhausted):
            return error(503, "quota_exhausted", "Firestore capacity was exhausted. Try again later.")
        return error(503, "storage_unavailable", "The workspace could not be reached. Try again later.")

    @app.get(API + "/accounts", response_model=AccountPage)
    def get_accounts(
        request: Request,
        archived: bool = False,
        cursor: Annotated[str | None, Query(max_length=38)] = None,
    ):
        after = None
        if cursor is not None:
            try:
                state, _, value = cursor.partition(":")
                after = UUID(value)
                if state != str(int(archived)) or value != str(after):
                    raise ValueError
            except ValueError:
                return error(422, "invalid_cursor", "The cursor is invalid for this account list.")
        return request.app.state.store.account_page(archived, after)

    @app.get(API + "/accounts/{account_id}", response_model=Account,
             responses={404: {"description": "Account not found"}})
    def get_account(request: Request, account_id: UUID):
        return request.app.state.store.get_account(account_id)

    @app.post(API + "/accounts", response_model=Account, status_code=201, responses={200: {"model": Account}})
    def create_account(request: Request, response: Response, data: CreateAccount):
        account, created = request.app.state.store.create_account(data)
        if not created:
            response.status_code = 200
        return account

    @app.put(API + "/accounts/{account_id}", response_model=Account)
    def edit_account(request: Request, account_id: UUID, data: AccountDetails):
        return request.app.state.store.edit_account(account_id, data)

    @app.put(API + "/accounts/{account_id}/archive", response_model=Account)
    def archive_account(request: Request, account_id: UUID, data: ArchiveAccount):
        return request.app.state.store.archive_account(account_id, data.is_archived)

    @app.delete(API + "/accounts/{account_id}", status_code=204)
    def delete_account(request: Request, account_id: UUID, confirmed: Literal["true"]):
        request.app.state.store.delete_account(account_id)
        return Response(status_code=204)

    @app.get(API + "/settings", response_model=Settings)
    def get_settings(request: Request):
        return request.app.state.store.get_settings()

    @app.put(API + "/settings", response_model=Settings)
    def save_settings(request: Request, data: SaveSettings):
        return request.app.state.store.save_settings(data)

    @app.exception_handler(LedgerError)
    async def ledger_error(_request: Request, exc: LedgerError):
        return error(exc.status, "ledger_error", str(exc))

    app.include_router(ledger_routes)
    app.include_router(market_routes)
    app.include_router(portfolio_event_routes)
    app.include_router(portfolio_routes)
    app.include_router(dashboard_routes)
    app.include_router(balance_routes)
    app.include_router(health_routes)
    app.include_router(planning_routes)
    app.include_router(assistant_routes)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
    def unknown_api(path: str):
        return error(404, "not_found", "This resource does not exist.")

    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def browser_route(path: str):
        if path.split("/", 1)[0] in {"api", "assets"} or "." in path.rsplit("/", 1)[-1]:
            return error(404, "not_found", "This resource does not exist.")
        index = dist / "index.html"
        if not index.is_file():
            return error(404, "frontend_not_built", "Build the frontend with pnpm build first.")
        return FileResponse(index, media_type="text/html")

    return app
