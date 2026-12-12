"""Quote refresh and bounded historical backfill entry points."""

import argparse
import json
import logging
import os
import re
import sqlite3
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import DecimalException
from pathlib import Path
from zoneinfo import ZoneInfo

from google.api_core.exceptions import GoogleAPIError
from google.cloud import firestore

from .asset_logos import refresh_yahoo_logos
from .imports import local_store
from .jobs import Job
from .ledger import LedgerError, LedgerStore
from .market import MAX_HISTORY_DAYS, MarketPoint, MarketStore, key_parts
from .ledger_models import SYMBOL
from .market_migration import import_overrides
from .market_provider import (
    VENUES, configured_equity_provider, configured_key, configured_nav_provider,
    equity_batch, equity_history, fx_quotes, eligible_day, intraday_fx_quote, last_trading_day,
    nav_history, nav_quotes, yahoo_batch, yahoo_history,
)
from .models import SUPPORTED_CURRENCIES
from .store import READ_OPTIONS, in_transaction

UTC = timezone.utc
ASSET_LIMIT = 200


def credit_budget(job, token, credits, *, provider):
    if not credits:
        return 0
    default_cap = "400" if provider == "yahoo-finance" else "0"
    cap = int(os.getenv("WEALTHFOLIO_EQUITY_DAILY_CREDITS", default_cap))
    day = datetime.now(UTC).date().isoformat()

    def apply(tx):
        state = job.check(tx, token)
        used = state.get("equity_credits", 0) if state.get("equity_day") == day else 0
        granted = max(0, min(credits, cap - used))
        if granted:
            tx.update(job.ref, {"equity_day": day, "equity_credits": used + granted})
        return granted

    return in_transaction(job.store.client, apply)


def fx_credit_budget(job, token, credits):
    cap = max(0, int(os.getenv("WEALTHFOLIO_FX_DAILY_CREDITS", "288")))
    day = datetime.now(UTC).date().isoformat()

    def apply(tx):
        state = job.check(tx, token)
        used = state.get("fx_credits", 0) if state.get("fx_day") == day else 0
        granted = max(0, min(credits, cap - used))
        if granted:
            tx.update(job.ref, {"fx_day": day, "fx_credits": used + granted})
        return granted

    return in_transaction(job.store.client, apply)


def market_sources(store, market, job, token, *, force=False):
    now = datetime.now(UTC)
    settings = store._lookup(store.workspace) or {}
    base = settings.get("base_currency")
    accounts = list(store.accounts.select(["currency"]).limit(ASSET_LIMIT + 1).get(**READ_OPTIONS))
    assets = list(store.assets.select(["symbol", "venue", "currency", "kind", "yahoo_logo_refresh_at"])
                  .limit(ASSET_LIMIT + 1).get(**READ_OPTIONS))
    if len(accounts) > ASSET_LIMIT or len(assets) > ASSET_LIMIT:
        raise LedgerError(413, "The market job covers at most 200 accounts and 200 instruments.")
    currencies = (
        ({row.get("currency") for row in [*accounts, *assets]} & SUPPORTED_CURRENCIES)
        | {"INR", "USD"}
    ) - {base}
    holidays = json.loads(os.getenv("WEALTHFOLIO_MARKET_HOLIDAYS", "{}"))
    groups = market.cache_groups()
    current = market.visible_points(groups)
    finalized_days = {key: day for group in groups for key, day in group.get("finalized", {}).items()}
    provider = configured_equity_provider()
    api_key = configured_key() if provider == "twelve-data" else ""
    calls, navs = [], {}
    for row in assets:
        asset = row.to_dict()
        key = f"price:{row.id}"
        venue = asset.get("venue")
        kind = asset.get("kind")
        if kind == "MUTUAL_FUND" and asset.get("currency") == "INR" and asset["symbol"].isdigit():
            local = now.astimezone(ZoneInfo("Asia/Kolkata"))
            if force or (local.weekday() < 5 and local.hour >= 18
                         and current.get(key, {}).get("day", "") < local.date().isoformat()):
                navs[key] = asset
        elif venue in VENUES and kind in {"EQUITY", "ETF"} and re.fullmatch(SYMBOL, asset["symbol"]):
            zone, opened, closed = VENUES[venue]
            local = now.astimezone(ZoneInfo(zone))
            day = local.date()
            closed_at = datetime.combine(day, closed, ZoneInfo(zone)) + timedelta(minutes=20)
            holidays_for_venue = holidays.get(venue, [])
            if force or eligible_day(day, holidays_for_venue) and opened <= local.time() < closed:
                calls.append((key, asset, None))
            if local >= closed_at or not eligible_day(day, holidays_for_venue):
                finalized = last_trading_day(day, holidays_for_venue)
                if force or finalized_days.get(key, "") < finalized.isoformat():
                    calls.append((key, asset, finalized))

    latest, historical = [], []
    # Multiple internal instruments can resolve to one venue/symbol. Spend one credit.
    grouped = {}
    for key, asset, day in calls:
        grouped.setdefault((asset["venue"], asset["symbol"], asset["currency"], day), []).append((key, asset))
    equity_failed = len(grouped)
    # Reserve before contacting the provider. Failed requests can still consume credits.
    desired = max(0, min(len(grouped), int(os.getenv("WEALTHFOLIO_EQUITY_RUN_CREDITS", "8"))))
    if provider == "yahoo-finance":
        desired = min(desired, 20)
    equity_enabled = provider == "yahoo-finance" or bool(api_key)
    granted = credit_budget(job, token, desired, provider=provider) if equity_enabled else 0
    requests = {}
    aliases = {}
    roster = list(grouped.items())
    offset = (int(now.timestamp()) // 300 * max(desired, 1)) % max(1, len(roster))
    for (venue, _, currency, day), items in (roster[offset:] + roster[:offset])[:granted]:
        key, asset = items[0]
        requests.setdefault((venue, currency, day), []).append((key, asset))
        aliases[key] = [alias for alias, _ in items[1:]]
    for (_, _, day), items in requests.items():
        for offset in range(0, len(items), 20):
            batch = items[offset:offset + 20]
            points, failures = (
                yahoo_batch(batch, day) if provider == "yahoo-finance" else equity_batch(api_key, batch, day)
            )
            equity_failed -= len(batch) - failures
            expanded = [replace(point, key=key) for point in points for key in [point.key, *aliases[point.key]]]
            latest.extend(expanded)
            if day:
                historical.extend(expanded)
    failures = {provider: equity_failed}
    nav_provider = configured_nav_provider()
    try:
        points = nav_quotes(navs, provider=nav_provider)
        latest.extend(points)
        historical.extend(points)
        failures[nav_provider] = len(navs) - len({point.key for point in points})
    except (OSError, ValueError, KeyError, TypeError):
        failures[nav_provider] = len(navs)
    fx_due = {
        currency for currency in currencies
        if force or now.weekday() < 5 and current.get(f"fx:{base}-{currency}", {}).get("day", "") < now.date().isoformat()
    }
    if base and fx_due:
        try:
            points = fx_quotes(base, fx_due)
            latest.extend(points)
            historical.extend(points)
            failures["frankfurter"] = len(fx_due) - len({point.key for point in points})
        except (OSError, ValueError, KeyError, TypeError):
            failures["frankfurter"] = len(fx_due)
    fx_provider = os.getenv("WEALTHFOLIO_FX_PROVIDER", "frankfurter")
    if fx_provider not in {"frankfurter", "twelve-data"}:
        raise ValueError("Choose frankfurter or twelve-data as the FX provider.")
    if base and fx_provider == "twelve-data" and (force or now.weekday() < 5):
        key = configured_key()
        pairs = sorted({"INR", "USD"} - {base})
        granted = fx_credit_budget(job, token, len(pairs)) if key else 0
        failures["twelve-data-fx"] = len(pairs) - granted
        for currency in pairs[:granted]:
            try:
                latest.append(intraday_fx_quote(base, currency, key))
            except (OSError, ValueError, KeyError, TypeError, OverflowError, DecimalException):
                failures["twelve-data-fx"] += 1
    return latest, historical, {key: count for key, count in failures.items() if count}, assets


def load_fixture(path):
    with path.open("rb") as stream:
        body = stream.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("The market fixture exceeds the supported size.")
    raw = json.loads(body)

    def parse(items):
        points = []
        for item in items:
            key_parts(item["key"])
            observed = datetime.fromisoformat(item["observed_at"])
            if observed.tzinfo is None:
                raise ValueError("Market observation timestamps must include a timezone.")
            points.append(MarketPoint(item["key"], item["value"], date.fromisoformat(item["day"]),
                                      observed.astimezone(UTC), "fixture"))
        return points

    return parse(raw.get("latest", [])), parse(raw.get("historical", [])), {}


def backfill(store, job, token, key, start, end):
    kind, first, second = key_parts(key)
    if end >= datetime.now(UTC).date() or end < start or (end - start).days >= MAX_HISTORY_DAYS:
        raise LedgerError(422, "Backfill up to 366 completed calendar days per run.")
    if kind == "fx":
        return fx_quotes(first, {second}, start, end)
    asset = store._lookup(store.assets.document(first))
    if not asset:
        raise LedgerError(404, "The instrument does not exist.")
    if asset["kind"] == "MUTUAL_FUND" and asset["currency"] == "INR" and asset["symbol"].isdigit():
        return nav_history(key, asset, start, end, provider=configured_nav_provider())
    provider = configured_equity_provider()
    api_key = configured_key() if provider == "twelve-data" else ""
    if (asset.get("venue") not in VENUES or asset["kind"] not in {"EQUITY", "ETF"}
            or (provider == "twelve-data" and not api_key)
            or not credit_budget(job, token, 1, provider=provider)):
        raise LedgerError(503, "Equity coverage or provider credits are unavailable.")
    if provider == "yahoo-finance":
        try:
            return yahoo_history(key, asset, start, end)
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, DecimalException):
            raise LedgerError(503, "Yahoo Finance history is unavailable for this instrument.") from None
    return equity_history(key, asset, api_key, start, end)


def execute(store, args):
    market = MarketStore(store)
    job = Job(store, "quoteRefresh")
    token = job.reserve(seconds=1800)
    if not token:
        return {"state": "already_running"}
    try:
        logo_assets = []
        if args.fixture:
            latest, historical, failed = load_fixture(args.fixture)
        elif args.action == "backfill":
            historical = backfill(store, job, token, args.key, args.start, args.end)
            latest, failed = [], {}
        else:
            # A user may enqueue a refresh ahead of the scheduled window.
            state = job.ref.get(**READ_OPTIONS).to_dict() or {}
            latest, historical, failed, logo_assets = market_sources(
                store, market, job, token, force=state.get("manual", False),
            )
        market.write(job, token, latest, historical)
        if args.action == "refresh":
            try:
                from .intraday import capture
                capture(store, job, token)
            except (LedgerError, GoogleAPIError, OSError, ValueError, KeyError, TypeError):
                failed["intraday"] = 1
        if logo_assets and configured_equity_provider() == "yahoo-finance":
            try:
                refresh_yahoo_logos(logo_assets, job, token, datetime.now(UTC))
            except GoogleAPIError:
                logging.getLogger(__name__).warning("Could not persist Yahoo Finance logo metadata.")
        completed = len({point.key for point in [*latest, *historical]})
        job.finish(token, completed=completed, failed=sum(failed.values()), sources=failed)
        return job.status()
    except (LedgerError, GoogleAPIError, OSError, ValueError, KeyError, TypeError):
        job.finish(token, failed=1)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["refresh", "backfill", "sqlite-overrides"])
    parser.add_argument("--project", default=os.getenv("WEALTHFOLIO_PROJECT", "demo-wealthfolio"))
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--key")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--workspace-id")
    parser.add_argument("--after")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "backfill" and not (args.fixture or args.key and args.start and args.end):
        parser.error("backfill requires a key and date window")
    if args.action == "sqlite-overrides" and not (args.source and args.workspace_id):
        parser.error("sqlite-overrides requires a snapshot and the original migration workspace ID")
    try:
        if args.action == "sqlite-overrides":
            with local_store(args.project) as store:
                result = import_overrides(store, args.source, args.workspace_id, args.after, dry_run=args.dry_run)
        elif os.getenv("FIRESTORE_EMULATOR_HOST"):
            if not args.fixture:
                parser.error("emulator runs require a local synthetic market fixture")
            with local_store(args.project) as store:
                result = execute(store, args)
        else:
            if args.fixture or args.project.startswith("demo-"):
                parser.error("fixtures and demo projects require the Firestore emulator")
            client = firestore.Client(project=args.project)
            try:
                result = execute(LedgerStore(client), args)
            finally:
                client._firestore_api.transport.close()
                client.close()
        print(json.dumps(result, default=str))
        return int(result["state"] == "failed")
    except (LedgerError, GoogleAPIError, OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        print("Market job failed. Check the configured provider, fixture, and Firestore status.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
