"""Local stdio MCP server for explicitly scoped, aggregate portfolio reads."""

import argparse
from contextlib import contextmanager
from collections import Counter
import os

from google.api_core.exceptions import GoogleAPIError
from google.cloud import firestore
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from .assistant_summary import Summary, published_summary
from .health_routes import collect_issues
from .imports import local_store
from .ledger import LedgerError, LedgerStore

SCOPES = ("portfolio:summary", "health:summary")


class HealthSummary(BaseModel):
    counts_by_code: dict[str, int]


@contextmanager
def open_store(project, live):
    if not live:
        with local_store(project) as store:
            yield store
        return
    if os.getenv("FIRESTORE_EMULATOR_HOST") or project.startswith("demo-"):
        raise LedgerError(422, "Live MCP access requires a real project and no emulator configuration.")
    client = firestore.Client(project=project)
    try:
        yield LedgerStore(client)
    finally:
        client._firestore_api.transport.close()
        client.close()


def server(project, scopes, *, live=False):
    mcp = MCPServer("Wealthfolio")
    read_only = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)

    if "portfolio:summary" in scopes:
        @mcp.tool(annotations=read_only)
        def get_portfolio_summary() -> Summary:
            """Read the latest published net worth and account totals in base currency."""
            try:
                with open_store(project, live) as store:
                    return published_summary(store)[1]
            except (GoogleAPIError, LedgerError):
                raise RuntimeError("No published portfolio summary is available.") from None

    if "health:summary" in scopes:
        @mcp.tool(annotations=read_only)
        def get_health_summary() -> HealthSummary:
            """Count repairable data issues without returning account or asset names."""
            try:
                with open_store(project, live) as store:
                    counts = Counter(issue.code for issue in collect_issues(store))
                    return HealthSummary(counts_by_code=dict(counts))
            except (GoogleAPIError, LedgerError):
                raise RuntimeError("Data health is unavailable.") from None

    return mcp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--scope", action="append", choices=SCOPES, required=True)
    parser.add_argument("--live", action="store_true", help="Allow reads from a real project using Application Default Credentials.")
    args = parser.parse_args()
    emulator = os.getenv("FIRESTORE_EMULATOR_HOST")
    if args.live and (emulator or args.project.startswith("demo-")):
        parser.error("Live MCP access requires a real project and no emulator configuration.")
    if not args.live:
        try:
            with local_store(args.project):
                pass
        except LedgerError as exc:
            parser.error(str(exc))
    server(args.project, args.scope, live=args.live).run()


if __name__ == "__main__":
    main()
