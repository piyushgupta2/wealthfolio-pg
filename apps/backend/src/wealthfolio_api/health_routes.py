"""Repair links for owner-visible account and valuation issues."""

from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from google.cloud.firestore_v1.base_query import FieldFilter

from .balance_records import MAX_ITEMS, records
from .balance_sheet import local_today
from .ledger import digest
from .models import ApiModel
from .portfolio.limits import MAX_ACCOUNTS, MAX_ASSETS, PAGE
from .portfolio.projections import ProjectionStore
from .store import READ_OPTIONS

routes = APIRouter(prefix="/api/v1/health")


class Issue(ApiModel):
    code: str
    subject: str
    repair_path: str


class HealthReport(ApiModel):
    issues: list[Issue]
    publication_checks_pending: bool


def repair_link(path, **fields):
    return path + "?" + urlencode(fields)


@routes.get("/report", response_model=HealthReport)
def health_report(request: Request):
    return collect_report(request.app.state.store)


@routes.get("", response_model=list[Issue])
def health(request: Request):
    return collect_issues(request.app.state.store)


def collect_issues(store):
    return collect_report(store).issues


def collect_report(store):
    issues = []
    accounts = store.accounts.where(filter=FieldFilter("is_archived", "==", False)).limit(MAX_ACCOUNTS)
    for account in accounts.select(["name", "tracking_mode"]).get(**READ_OPTIONS):
        if account.get("tracking_mode") == "NOT_SET":
            issues.append(Issue(code="tracking_mode", subject=account.get("name"), repair_path=repair_link("/settings/accounts", account=account.id)))
    today = local_today(store)
    for item in records(store).select(["name", "valuations"]).limit(MAX_ITEMS).get(**READ_OPTIONS):
        last = date.fromisoformat(item.get("valuations")[-1]["day"])
        if (today - last).days > 90:
            issues.append(Issue(code="stale_balance", subject=item.get("name"),
                                repair_path=f"/balance-sheet?item={item.id}"))
    ref, root, info = ProjectionStore(store).version()
    pending = not ref or root.get("published_input_revision", 0) != root.get("input_revision", 0)
    if not pending:
        for account in ref.collection("accounts").limit(MAX_ACCOUNTS).get(**READ_OPTIONS):
            row = account.to_dict()
            if row["archived"]:
                continue
            flags = row["summary"]["status"]
            if "missing_observation" in flags:
                issues.append(Issue(code="missing_observation", subject=row["name"],
                                    repair_path=repair_link("/holdings", account=account.id, day=info["as_of"])))
            if "missing_price" in flags:
                keys = [ref.collection("holdings").document(digest([account.id, index]))
                        for index in range((MAX_ASSETS + PAGE - 1) // PAGE)]
                missing = [position for bucket in store._many(keys).values() if bucket
                           for position in bucket["rows"] if not position.get("excluded") and position.get("market_value") is None]
                for position in missing:
                    issues.append(Issue(code="missing_price", subject=f'{row["name"]} · {position["symbol"]}',
                                        repair_path=repair_link("/markets", asset=position["asset_id"],
                                                                symbol=position["symbol"], day=info["as_of"])))
            if "missing_fx" in flags:
                issues.append(Issue(code="missing_fx", subject=row["name"],
                                    repair_path=repair_link("/markets", kind="fx", base=info["base_currency"],
                                                            day=info["as_of"])))
        if info.get("has_balance_sheet") and info.get("balance_close") is None:
            issues.append(Issue(code="missing_fx", subject="Standalone balances", repair_path="/markets"))
    return HealthReport(issues=issues, publication_checks_pending=pending)
