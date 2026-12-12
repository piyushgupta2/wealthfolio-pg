from datetime import date, timedelta
from functools import lru_cache

from ..holdings import ONE, number, scalar
from ..ledger import LedgerError, digest
from ..market_data.store import months
from ..performance import Day
from ..store import READ_OPTIONS
from .limits import MAX_ACCOUNTS


def select_accounts(store, ref, account_ids):
    if account_ids:
        chosen = {str(account) for account in account_ids}
        found = store._many([ref.collection("accounts").document(id) for id in chosen])
        if len(found) != len(chosen) or any(not row for row in found.values()):
            raise LedgerError(404, "An account is missing from the published version.")
        return [row for row in found.values()]
    all_accounts = ref.collection("accounts").order_by("__name__").limit(MAX_ACCOUNTS).get(**READ_OPTIONS)
    return [row.to_dict() for row in all_accounts if not row.get("archived")]


def days_inclusive(start, end):
    for number in range((end - start).days + 1):
        yield start + timedelta(days=number)


def history(store, ref, ids, start, end):
    days = {day: Day(day) for day in days_inclusive(start, end)}
    for month in months(start, end):
        wanted = [ref.collection("valuationMonths").document(digest([id, month])) for id in ids]
        for bucket in store._many(wanted).values():
            if not bucket:
                continue
            for row in bucket["rows"]:
                day = date.fromisoformat(row["day"])
                if day in days:
                    days[day].merge(row, ids)
    for day in days.values():
        if day.account_count != len(ids):
            day.net_worth, day.available, day.income, day.realized = None, False, None, None
            day.statuses.add("missing_account_valuation")
    return list(days.values())


def display_rates(store, ref, start, end, base, target):
    if target == base:
        return {day.isoformat(): ONE for day in days_inclusive(start, end)}
    buckets = store._many([ref.collection("displayFxMonths").document(month)
                           for month in months(start, end)])
    return {day: number(rates.get(target)) for bucket in buckets.values() if bucket
            for day, rates in bucket.get("values", {}).items()}


def benchmark_return(store, ref, key, start, end):
    endpoints = {day.isoformat()[:7] for day in (start, end)}
    refs = [ref.collection("benchmarkMonths").document(digest([key, month])) for month in endpoints]
    values = {row["day"]: number(row["value"]) for bucket in store._many(refs).values() if bucket
              for row in bucket["rows"]}
    first, last = values.get(start.isoformat()), values.get(end.isoformat())
    return scalar(last / first - ONE) if first and last is not None else None


@lru_cache(maxsize=4)
def overview_inputs(store, ref, selected):
    accounts = select_accounts(store, ref, selected)
    keys = [ref.collection("holdings").document(digest([account["account_id"], index]))
            for account in accounts for index in (0, 1)]
    holdings = [holding | {"account_id": page["account_id"]}
                for page in store._many(keys).values() if page for holding in page["rows"]]
    return accounts, holdings
