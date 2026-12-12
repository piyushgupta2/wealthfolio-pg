"""Background worker for rebuilding a complete portfolio projection."""

import argparse
import json
import os
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from google.api_core.exceptions import GoogleAPIError
from google.cloud import firestore

from .imports import local_store
from .ledger import LedgerError, LedgerStore
from .portfolio.projections import ProjectionStore
from .portfolio.rebuild import rebuild
from .observed_migration import import_observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default=os.getenv("WEALTHFOLIO_PROJECT", "demo-wealthfolio"))
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--prune", action="store_true")
    parser.add_argument("--observed-snapshot", type=Path)
    parser.add_argument("--workspace-id")
    parser.add_argument("--after")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    today = datetime.now(timezone.utc).date()
    if args.as_of and args.as_of > today:
        parser.error("rebuild cannot run for a future date")
    if args.observed_snapshot and (not args.workspace_id or not os.getenv("FIRESTORE_EMULATOR_HOST")):
        parser.error("observed snapshot migration requires the emulator and original workspace ID")

    def run(store):
        if args.observed_snapshot:
            return import_observed(store, args.observed_snapshot, args.workspace_id, args.after,
                                   dry_run=args.dry_run)
        if args.prune:
            return {"deleted": ProjectionStore(store).prune()}
        return rebuild(store, args.as_of or today)

    try:
        if os.getenv("FIRESTORE_EMULATOR_HOST"):
            with local_store(args.project) as store:
                result = run(store)
        else:
            if args.project.startswith("demo-"):
                parser.error("demo projects require the Firestore emulator")
            client = firestore.Client(project=args.project)
            try:
                result = run(LedgerStore(client))
            finally:
                client._firestore_api.transport.close()
                client.close()
        print(json.dumps(result))
        return 0
    except LedgerError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (GoogleAPIError, ValueError, OSError, ArithmeticError, sqlite3.Error):
        print("The portfolio rebuild failed. The last completed version is still available.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
