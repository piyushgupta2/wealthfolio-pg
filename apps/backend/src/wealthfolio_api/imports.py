"""Local, emulator-only ledger import commands."""

import argparse
import json
import os
import re
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime
from itertools import islice
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from google.api_core.exceptions import GoogleAPIError
from google.cloud import firestore
from pydantic import ValidationError

from .ledger import LedgerError, LedgerStore, UTC
from .ledger_csv import csv_rows, parse_row, row_error
from .legacy_sqlite import (
    PHASES, add_aggregates, comparable, file_hash, inventory, legacy_entry,
    no_sidecar, open_snapshot, read_rows, to_record,
)
from .store import in_transaction

BATCH = 50
MAX_WRITES = 12_000


@contextmanager
def local_store(project):
    emulator = os.getenv("FIRESTORE_EMULATOR_HOST", "")
    match = re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\]):([0-9]{1,5})", emulator)
    if not match or not 0 < int(match[1]) <= 65535 or not re.fullmatch(r"demo-[a-z0-9-]{1,25}", project):
        raise LedgerError(422, "Use a demo project and a loopback FIRESTORE_EMULATOR_HOST.")
    client = firestore.Client(project=project)
    try:
        yield LedgerStore(client)
    finally:
        client._firestore_api.transport.close()
        client.close()


def read_checkpoint(path, binding):
    if not path.exists():
        return {"binding": binding, "phase": 0, "after": None}
    state = json.loads(path.read_text())
    if state.get("binding") != binding:
        raise LedgerError(409, "The checkpoint belongs to different source data, settings, or target.")
    if type(state.get("phase")) is not int or not 0 <= state["phase"] <= len(PHASES):
        raise LedgerError(422, "Invalid checkpoint phase.")
    return state


def checkpoint(path, state):
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(state, stream)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def metadata_batch(store, table, rows):
    collection = store.accounts if table == "accounts" else store.assets
    refs = {collection.document(id): fields for id, fields in rows}
    if len(refs) != len(rows):
        raise LedgerError(409, "Two legacy records resolved to the same document ID.")

    def apply(tx):
        current = store._many(refs, tx)
        pending = {}
        attach_provenance = {}
        for ref, fields in refs.items():
            existing = current.get(ref)
            if existing is None:
                pending[ref] = fields
                continue
            original = existing.get("legacy")
            if original is not None:
                if original != fields["legacy"]:
                    raise LedgerError(409, f"A migrated {table} record conflicts with the snapshot.")
            elif any(existing.get(key) != value for key, value in fields.items() if key != "legacy"):
                raise LedgerError(409, f"An existing {table} record conflicts with the snapshot.")
            else:
                attach_provenance[ref] = fields["legacy"]
        for ref, fields in pending.items():
            tx.create(ref, fields)
        for ref, provenance in attach_provenance.items():
            tx.update(ref, {"legacy": provenance})
        if pending:
            store._advance_revision(tx)
        return len(pending) + len(attach_provenance) + bool(pending)

    return in_transaction(store.client, apply)


def sqlite_apply(conn, store, args, binding, source_report):
    if any(source_report[key] for key in ("invalid", "dangling", "duplicate_identities")):
        raise LedgerError(422, "Resolve the source inventory errors before applying.")
    state = read_checkpoint(args.checkpoint, binding)
    writes = 0
    for phase in range(state["phase"], len(PHASES)):
        table = PHASES[phase]
        rows = iter(read_rows(conn, table, state["after"]))
        factor = 2 if table == "activities" else 1
        while True:
            room = min(BATCH, (args.write_limit - writes - 1) // factor)
            batch = list(islice(rows, max(1, room)))
            if not batch:
                break
            if room < 1:
                return {"complete": False, "writes": writes, "phase": table}
            records = [to_record(table, row, args.workspace_id) for row in batch]
            if table == "activities":
                committed = store.write_entries(
                    [legacy_entry(id, fields) for id, fields in records], archived=True,
                ).committed
                writes += committed * 2 + bool(committed)
            else:
                writes += metadata_batch(store, table, records)
            state["after"] = batch[-1]["id"]
            checkpoint(args.checkpoint, state)
        state = {"binding": binding, "phase": phase + 1, "after": None}
        checkpoint(args.checkpoint, state)
    return {"complete": True, "writes": writes}


def reconcile(conn, store, lineage):
    source_totals, target_totals, counts = {}, {}, {}
    for table in PHASES:
        collection = {"accounts": store.accounts, "assets": store.assets, "activities": store.activities}[table]
        rows = iter(read_rows(conn, table))
        count = counts[table] = {"expected": 0, "missing": 0, "different": 0}
        while batch := list(islice(rows, BATCH)):
            expected = {collection.document(id): fields
                        for id, fields in (to_record(table, row, lineage) for row in batch)}
            current = store._many(expected)
            for ref, fields in expected.items():
                count["expected"] += 1
                target = current.get(ref)
                if target is None:
                    count["missing"] += 1
                elif not comparable(target, fields):
                    count["different"] += 1
                if table == "activities":
                    add_aggregates(source_totals, fields)
                    if target:
                        add_aggregates(target_totals, target)
    groups = [
        {"account_id": key[0], "currency": key[1], "status": key[2],
         "source": source_totals.get(key), "target": target_totals.get(key)}
        for key in sorted(source_totals.keys() | target_totals.keys())
    ]
    return {"records": counts, "aggregates": groups,
            "matched": all(not count["missing"] and not count["different"] for count in counts.values())}


def sqlite_command(args):
    source = args.source.resolve(strict=True)
    no_sidecar(source)
    binding = {"sha256": file_hash(source), "project": args.project, "database": "(default)",
               "workspace": args.workspace_id, "operation": "sqlite"}
    with open_snapshot(source) as conn:
        report = inventory(conn, args.workspace_id)
        invalid = any(report[key] for key in ("invalid", "dangling", "duplicate_identities"))
        if args.action == "inventory" or args.dry_run:
            return report, int(invalid)
        if invalid:
            return report, 1
        if file_hash(source) != binding["sha256"]:
            raise LedgerError(409, "The source changed during preflight.")
        with local_store(args.project) as store:
            if args.action == "apply":
                return sqlite_apply(conn, store, args, binding, report), 0
            result = reconcile(conn, store, args.workspace_id)
            return result, int(not result["matched"])


def csv_entries(store, path, account, zone, source_hash):
    now = datetime.now(UTC)
    instruments = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for line, values in csv_rows(stream):
            if len(instruments) >= BATCH:
                instruments.clear()
            try:
                entry, _ = parse_row(store, values, account, zone, source_hash, line, now, instruments)
            except (LedgerError, ValidationError) as exc:
                yield line, None, row_error(exc)
            else:
                yield line, entry, None


def csv_command(args):
    source_hash = file_hash(args.source)
    with local_store(args.project) as store:
        account = args.account
        store.account(str(account), writable=True)
        zone = store.zone()
        binding = {"operation": "csv", "sha256": source_hash, "project": args.project,
                   "database": "(default)", "account": str(account), "zone": zone}
        failures, rows, invalid = [], 0, 0
        for line, _, issue in csv_entries(store, args.source, account, zone, source_hash):
            rows += 1
            if issue:
                invalid += 1
                if len(failures) < 30:
                    failures.append({"row": line, "error": issue})
        if not rows:
            raise LedgerError(422, "The CSV has no activity rows.")
        report = {"rows": rows, "invalid": invalid, "samples": failures,
                  "estimated_writes": 2 * rows + (rows + BATCH - 1) // BATCH}
        if invalid or args.dry_run:
            return report, int(bool(invalid))
        if file_hash(args.source) != source_hash:
            raise LedgerError(409, "The source changed during preflight.")
        state = read_checkpoint(args.checkpoint, binding)
        stream = ((line, entry, issue) for line, entry, issue in
                  csv_entries(store, args.source, account, zone, source_hash)
                  if line > (state["after"] or 0))
        writes, skipped = 0, 0
        while True:
            room = min(BATCH, (args.write_limit - writes - 1) // 2)
            chunk = list(islice(stream, max(1, room)))
            if not chunk:
                return {"complete": True, "writes": writes, "skipped": skipped}, 0
            if room < 1:
                return {"complete": False, "writes": writes, "skipped": skipped}, 0
            if any(issue for _, _, issue in chunk):
                raise LedgerError(422, "The CSV changed or no longer validates.")
            receipt = store.write_entries([entry for _, entry, _ in chunk], zone=zone)
            writes += receipt.committed * 2 + bool(receipt.committed)
            skipped += receipt.skipped
            state["after"] = chunk[-1][0]
            checkpoint(args.checkpoint, state)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="kind", required=True)
    for kind, actions in {"sqlite": ("inventory", "apply", "reconcile"), "csv": ("apply",)}.items():
        part = subparsers.add_parser(kind)
        part.add_argument("action", choices=actions)
        part.add_argument("--source", type=Path, required=True)
        part.add_argument("--project", default="demo-wealthfolio")
        part.add_argument("--dry-run", action="store_true")
        part.add_argument("--checkpoint", type=Path)
        part.add_argument("--write-limit", type=int, default=MAX_WRITES)
        if kind == "sqlite":
            part.add_argument("--workspace-id", required=True)
        else:
            part.add_argument("--account", type=UUID, required=True)
    args = parser.parse_args(argv)
    if not 3 <= args.write_limit <= MAX_WRITES:
        parser.error("write limit must be between 3 and 12000")
    if args.action == "apply" and not args.dry_run:
        if args.checkpoint is None or args.checkpoint.resolve() == args.source.resolve():
            parser.error("apply requires a checkpoint path distinct from the source")
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        report, code = (sqlite_command(args) if args.kind == "sqlite" else csv_command(args))
    except LedgerError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, ValueError, GoogleAPIError):
        print("Could not read, verify, or apply the import. Check the local source, checkpoint, and emulator.",
              file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, default=str))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
