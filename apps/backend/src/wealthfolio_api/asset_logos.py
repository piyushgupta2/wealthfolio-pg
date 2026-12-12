"""Validate and persist the logo fields from public Yahoo Finance quotes."""

import json
import re
from datetime import timedelta
from urllib.parse import quote

from .ledger_models import SYMBOL
from .store import in_transaction

LOGO_FIELDS = ("logoUrl", "companyLogoUrl")
LOGO_LOOKUP_LIMIT = 4
YAHOO_QUOTE = "https://finance.yahoo.com/quote/"
FETCHED_QUOTE = re.compile(
    rb'<script\b[^>]*\bdata-sveltekit-fetched\b[^>]*'
    rb'\bdata-url="https://query[12]\.finance\.yahoo\.com/v7/finance/quote\?[^"]*"'
    rb'[^>]*>(.*?)</script>', re.DOTALL,
)
YAHOO_LOGO = re.compile(
    r"https://s\.yimg\.com/(?:lo/mysterio/api/[a-f0-9]+/finance/"
    r"resizefill_w\d+_h\d+/https://s\.yimg\.com/)?"
    r"lg/logos/[A-Z0-9]{12}/(?:light|dark)/[a-f0-9]+\.png"
)
YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0"}


def logo_fields(row):
    return {field: row[field] for field in LOGO_FIELDS
            if isinstance(row.get(field), str) and YAHOO_LOGO.fullmatch(row[field])}


def saved_logo_url(fields):
    metadata = fields.get("yahoo_quote")
    logos = logo_fields(metadata) if isinstance(metadata, dict) else {}
    return logos.get("logoUrl") or logos.get("companyLogoUrl")


def yahoo_logo_quote(page, symbol, exchanges, currency):
    for script in FETCHED_QUOTE.finditer(page):
        try:
            envelope = json.loads(script[1])
            quotes = json.loads(envelope["body"])["quoteResponse"]["result"]
        except (KeyError, TypeError, ValueError):
            continue
        if not isinstance(quotes, list):
            continue
        for row in quotes:
            if (
                not isinstance(row, dict) or row.get("symbol") != symbol
                or not isinstance(row.get("exchange"), str) or row["exchange"] not in exchanges
                or row.get("currency") != currency
            ):
                continue
            logos = logo_fields(row)
            if logos:
                return {"symbol": symbol, "exchange": row["exchange"], "currency": currency, **logos}
    return None


def refresh_yahoo_logos(assets, job, token, now):
    from .market_data import transport
    from .market_data.yahoo import YAHOO_EXCHANGES, yahoo_symbol

    us_exchanges = frozenset().union(*(YAHOO_EXCHANGES[venue] for venue in ("XNAS", "XNYS", "ARCX")))
    due = {}
    for row in assets:
        asset = row.to_dict()
        venue, currency = asset.get("venue"), asset.get("currency")
        if (asset.get("kind") not in {"EQUITY", "ETF"} or not re.fullmatch(SYMBOL, asset.get("symbol") or "")
                or (venue not in YAHOO_EXCHANGES and not (venue is None and currency == "USD"))
                or (asset.get("yahoo_logo_refresh_at") or now) > now):
            continue
        symbol = yahoo_symbol(asset["symbol"], venue)
        due.setdefault((symbol, venue, currency), []).append(row)

    roster = sorted(due.items(), key=lambda item: min(
        row.to_dict().get("yahoo_logo_refresh_at") or now - timedelta(days=30) for row in item[1]
    ))
    updates = []
    for (symbol, venue, currency), rows in roster[:LOGO_LOOKUP_LIMIT]:
        try:
            page = transport.download(f"{YAHOO_QUOTE}{quote(symbol, safe='')}/", headers=YAHOO_HEADERS)
            metadata = yahoo_logo_quote(page, symbol, YAHOO_EXCHANGES.get(venue, us_exchanges), currency)
        except (OSError, ValueError):
            metadata = None
        fields = {"yahoo_logo_refresh_at": now + timedelta(days=30 if metadata else 1)}
        if metadata:
            fields["yahoo_quote"] = metadata
        updates.extend((row.reference, fields) for row in rows)

    if updates:
        def apply(tx):
            job.check(tx, token)
            for ref, fields in updates:
                tx.update(ref, fields)

        in_transaction(job.store.client, apply)
