"""Read-only migration of manual observations from a selected SQLite snapshot."""

import sqlite3
from contextlib import closing
from datetime import date

from .ledger import LedgerError, UTC
from .legacy_sqlite import mapped_id, no_sidecar, old_instant
from .market_data.observations import MarketPoint
from .market_data.store import MarketStore, key_parts
from .models import SUPPORTED_CURRENCIES


def import_overrides(store, source, workspace, after, *, dry_run=False):
    source = source.resolve(strict=True)
    no_sidecar(source)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        rows = list(conn.execute("""
            SELECT q.id, q.asset_id, q.day, q.close, q.currency, q.timestamp,
                   a.instrument_type, a.instrument_symbol, a.quote_ccy
            FROM quotes q LEFT JOIN assets a ON a.id = q.asset_id
            WHERE upper(q.source) = 'MANUAL' AND q.id > ?
            ORDER BY q.id LIMIT 51
        """, (after or "",)))
    market = MarketStore(store)
    points = []
    for row in rows[:50]:
        if not row["quote_ccy"] or row["currency"] != row["quote_ccy"]:
            raise LedgerError(422, "A manual quote currency differs from its source asset.")
        if row["instrument_type"] == "FX":
            base = row["instrument_symbol"]
            if base not in SUPPORTED_CURRENCIES:
                raise LedgerError(422, "A manual exchange rate has an unsupported base currency.")
            key = f"fx:{base}-{row['quote_ccy']}"
        else:
            key = f"price:{mapped_id('assets', workspace, row['asset_id'])}"
        key_parts(key)
        day = date.fromisoformat(row["day"])
        observed = old_instant(row["timestamp"]).astimezone(UTC)
        points.append(MarketPoint(key, row["close"], day, observed, "manual"))
    records = [(point, point.record()) for point in points]
    committed = 0
    if not dry_run:
        for point, record in records:
            committed += market.set_override(point.key, record["day"], record, preserve_existing=True)
    return {"state": "complete", "examined": len(points), "committed": committed,
            "nextAfter": rows[49]["id"] if len(rows) > 50 else None}
