"""Transfer original observed facts from a read-only SQLite workspace snapshot."""

import json
import sqlite3
from contextlib import closing
from datetime import date

from .ledger import LedgerError
from .legacy_sqlite import mapped_id, no_sidecar
from .portfolio.observations import Observation, write_observation


def import_observed(store, source, workspace, after, *, dry_run):
    source = source.resolve(strict=True)
    no_sidecar(source)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
        selected = list(conn.execute("""
            SELECT id, account_id, snapshot_date, cash_balances, currency, net_contribution, source
            FROM holdings_snapshots
            WHERE source IN ('MANUAL_ENTRY', 'CSV_IMPORT', 'BROKER_IMPORTED') AND id > ?
            ORDER BY id LIMIT 26
        """, (after or "",)))
        records = []
        for row in selected[:25]:
            entries = list(conn.execute("""
                SELECT asset_id, quantity, currency, total_cost_basis FROM snapshot_positions
                WHERE snapshot_id = ? ORDER BY id LIMIT 201
            """, (row["id"],)))
            if len(entries) > 200:
                raise LedgerError(413, "An observed snapshot exceeds the current position limit.")
            records.append((
                mapped_id("accounts", workspace, row["account_id"]),
                date.fromisoformat(row["snapshot_date"]),
                Observation(
                    cash=json.loads(row["cash_balances"]),
                    contributions={row["currency"]: row["net_contribution"]},
                    positions=[{
                        "asset_id": mapped_id("assets", workspace, item["asset_id"]),
                        "quantity": item["quantity"], "currency": item["currency"],
                        "basis": item["total_cost_basis"],
                    } for item in entries],
                ),
                {"id": row["id"], "source": row["source"], "workspace": workspace},
            ))
    count = 0
    for id, day, body, origin in records:
        count += write_observation(store, id, day, body, origin=origin, dry_run=dry_run)
    return {"examined": len(records), "committed": count,
            "nextAfter": selected[24]["id"] if len(selected) > 25 else None}
