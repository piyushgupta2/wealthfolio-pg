"""Quote refresh and bounded historical backfill entry points."""

import argparse
import json
import os
import sqlite3
import sys
from datetime import date
from pathlib import Path

from google.api_core.exceptions import GoogleAPIError
from google.cloud import firestore

from .imports import local_store
from .ledger import LedgerError, LedgerStore
from .market_data import refresh
from .market_migration import import_overrides
from .reporting.intraday import capture


def execute(store, args):
    return refresh.execute(store, args, capture_intraday=capture)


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
