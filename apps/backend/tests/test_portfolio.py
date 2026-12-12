import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.holdings import Replay
from wealthfolio_api.ledger import LedgerError
from wealthfolio_api.main import create_app
from wealthfolio_api.portfolio.projections import ProjectionStore
from wealthfolio_api.portfolio.rebuild import rebuild
from wealthfolio_api.observed_migration import import_observed

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ORIGIN = "http://127.0.0.1:8000"
HEADERS = {"Origin": ORIGIN}


def test_shared_cash_reconciliations():
    data = json.loads((FIXTURES / "ledger_scenarios.json").read_text())
    for scenario in data["scenarios"]:
        replay = Replay([{"id": "account", "currency": "USD", "account_type": scenario["accountType"]}], {})
        for i, event in enumerate(scenario["activities"]):
            replay.day(date(2024, 1, event["day"]), [{
                "id": str(i), "account_id": "account", "currency": "USD",
                "effective_type": event["activityType"], "status": "POSTED",
                "amount": event.get("amount"), "subtype": event.get("subtype"),
                "external_transfer": event.get("isExternal"),
            }], {})
        state = replay.accounts["account"]
        expected = scenario["expected"]
        assert state.cash["USD"] == Decimal(expected["endingCash"]), scenario["name"]
        assert state.contribution["USD"] == Decimal(expected["netContribution"]), scenario["name"]
        assert state.cash["USD"] - state.contribution["USD"] == Decimal(expected["gain"]), scenario["name"]


def test_projection_isolation_and_lots(monkeypatch, tmp_path):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-holdings-" + uuid4().hex[:8])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        def call(method, path, body, code):
            response = http.request(method, "/api/v1" + path, json=body, headers=HEADERS)
            assert response.status_code == code, response.text
            return response.json() if response.content else None

        call("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"}, 200)
        id = str(uuid4())
        call("POST", "/accounts", {"id": id, "name": "Brokerage", "accountType": "SECURITIES",
                                  "currency": "USD", "trackingMode": "TRANSACTIONS"}, 201)
        asset = call("POST", "/assets", {"symbol": "AAPL", "kind": "EQUITY", "currency": "USD"}, 200)["id"]
        call("PUT", "/market-data/override", {"key": "price:" + asset,
                                              "day": "2024-05-07", "value": "12"}, 204)
        for day, kind, values in [
            ("2024-05-06", "DEPOSIT", {"amount": "100"}),
            ("2024-05-06", "BUY", {"assetId": asset, "quantity": "2", "unitPrice": "10", "fee": "1"}),
            ("2024-05-07", "SELL", {"assetId": asset, "quantity": "1", "unitPrice": "12"}),
        ]:
            call("POST", "/activities", {"accountId": id, "activityDate": day, "activityType": kind,
                                          "currency": "USD", "operationId": str(uuid4()), **values}, 201)
        assert call("POST", "/portfolio/rebuild", {}, 202)["statusUrl"]
        store = app.state.store
        as_of = date(2024, 5, 7)
        version = rebuild(store, as_of)["version"]
        snapshot = http.get("/api/v1/portfolio/snapshot").json()
        assert snapshot["version"] == version and snapshot["accounts"][0]["summary"]["netWorth"] == "103"
        rows = http.get(f"/api/v1/portfolio/accounts/{id}/lots", params={"version": version}).json()
        assert rows["items"][0]["quantity"] == "1" and rows["items"][0]["basis"] == "10.5"
        rows = http.get(f"/api/v1/portfolio/accounts/{id}/disposals", params={"version": version}).json()
        assert rows["items"][0]["gain"] == "1.5"

        def concurrent_change():
            assert http.get("/api/v1/portfolio/snapshot").json()["version"] == version
            call("PUT", "/market-data/override", {"key": "price:" + asset,
                                                  "day": "2024-05-07", "value": "15"}, 204)

        with pytest.raises(LedgerError, match="inputs changed"):
            rebuild(store, as_of, before_publish=concurrent_change)
        assert http.get("/api/v1/portfolio/snapshot").json()["version"] == version
        assert http.get("/api/v1/portfolio/status").json()["state"] == "failed"

        def expire_claim():
            ProjectionStore(store).job.ref.update({
                "expires_at": datetime.now(timezone.utc) - timedelta(seconds=1),
            })

        with pytest.raises(LedgerError, match="claim has expired"):
            rebuild(store, as_of, before_publish=expire_claim)
        assert http.get("/api/v1/portfolio/snapshot").json()["version"] == version
        assert http.get("/api/v1/portfolio/status").json()["state"] == "expired"

        newer = rebuild(store, as_of)["version"]
        assert newer != version
        assert http.get("/api/v1/portfolio/snapshot", params={"version": version}).json()["accounts"][0]["summary"]["netWorth"] == "103"
        assert http.get("/api/v1/portfolio/snapshot").json()["accounts"][0]["summary"]["netWorth"] == "106"


        observed_id = str(uuid4())
        call("POST", "/accounts", {"id": observed_id, "name": "Observed brokerage", "accountType": "SECURITIES",
                                  "currency": "USD", "trackingMode": "HOLDINGS"}, 201)
        observed_url = f"/portfolio/accounts/{observed_id}/observations/2024-05-07"
        observed = {"positions": [{"assetId": asset, "quantity": "2", "currency": "USD", "basis": "25"}],
                    "cash": {"USD": "7"}, "contributions": {"USD": "30"}}
        call("PUT", observed_url, observed, 204)
        reviewed = http.get("/api/v1" + observed_url).json()
        version_before_save = reviewed.pop("version")
        assert reviewed == observed
        call("PUT", observed_url, observed | {"cash": {"USD": "8"}}, 409)
        empty = {"positions": [], "cash": {}, "contributions": {}}
        query = "?expectedVersion=" + version_before_save.replace("+", "%2B")
        call("PUT", observed_url + query, empty, 422)
        call("PUT", observed_url + query, observed | {"cash": {"USD": "8"}}, 204)
        call("PUT", observed_url + query + "&confirmEmpty=true", empty, 409)
        call("DELETE", observed_url + query, None, 409)
        reloaded = http.get("/api/v1" + observed_url).json()
        assert reloaded["cash"] == {"USD": "8"}
        updated_query = "?expectedVersion=" + reloaded["version"].replace("+", "%2B")
        call("PUT", observed_url + updated_query, observed, 204)
        assert http.delete(f"/api/v1/accounts/{observed_id}?confirmed=true", headers=HEADERS).status_code == 409
        event = str(uuid4())
        bundle = {"operationId": event, "action": "FX_CONVERSION", "accountId": id,
                  "day": "2024-05-07", "currency": "USD", "targetCurrency": "INR",
                  "amount": "2", "targetAmount": "170"}
        receipt = call("POST", "/portfolio/events", bundle, 201)
        assert receipt["committed"] == 2 and len(receipt["ids"]) == 2
        assert call("POST", "/portfolio/events", bundle, 200)["skipped"] == 2
        call("DELETE", f"/portfolio/events/{event}?confirmed=true", None, 204)
        assert all(not store.activities.document(leg).get().exists for leg in receipt["ids"])
        rebuild(store, as_of)
        records = http.get("/api/v1/portfolio/snapshot").json()["accounts"]
        observation = next(row["summary"] for row in records if row["accountId"] == observed_id)
        assert observation["netWorth"] == "37" and observation["contribution"] == "30"
        source = tmp_path / "observations.sqlite"
        with sqlite3.connect(source) as conn:
            conn.executescript("""
                CREATE TABLE holdings_snapshots (id TEXT, account_id TEXT, snapshot_date TEXT,
                    cash_balances TEXT, currency TEXT, net_contribution TEXT, source TEXT);
                CREATE TABLE snapshot_positions (id INTEGER, snapshot_id TEXT, asset_id TEXT, quantity TEXT,
                    currency TEXT, total_cost_basis TEXT);
            """)
            conn.execute("INSERT INTO holdings_snapshots VALUES ('legacy', ?, '2024-05-06', ?, 'USD', '20', 'MANUAL_ENTRY')",
                         (observed_id, '{"USD":"8"}'))
            conn.execute("INSERT INTO snapshot_positions VALUES (1, 'legacy', ?, '1', 'USD', '12')", (asset,))
        assert import_observed(store, source, "demo", None, dry_run=True)["committed"] == 0
        assert import_observed(store, source, "demo", None, dry_run=False)["committed"] == 1
        assert import_observed(store, source, "demo", None, dry_run=False)["committed"] == 0
        projection = ProjectionStore(store)
        obsolete = projection.versions.document("obsolete")
        obsolete.set({"created_at": datetime.now(timezone.utc) - timedelta(days=2)})
        obsolete.collection("lots").document("old").set({"rows": []})
        obsolete.collection("displayFxMonths").document("2024-05").set({"values": {}})
        assert projection.prune() == 3 and not obsolete.get().exists
        assert projection.versions.document(newer).get().exists


def test_transfer_split_and_option_short_keep_lot_basis():
    replay = Replay([
        {"id": "sender", "currency": "USD"}, {"id": "receiver", "currency": "USD"},
    ], {"equity": {"kind": "EQUITY"}, "option": {"kind": "OPTION"}})

    def event(id, owner, kind, asset="equity", **values):
        return {"id": id, "account_id": owner, "effective_type": kind, "status": "POSTED",
                "currency": "USD", "asset_id": asset, **values}

    first, second = date(2024, 1, 1), date(2024, 1, 2)
    replay.day(first, [event("buy", "sender", "BUY", amount="20", quantity="2")], {})
    replay.day(second, [
        event("in", "receiver", "TRANSFER_IN", quantity="2"),
        event("split", "sender", "SPLIT", amount="2"),
        event("out", "sender", "TRANSFER_OUT", quantity="2"),
        event("short", "sender", "SELL", "option", amount="300", quantity="1", unit_price="3"),
        event("cover", "sender", "BUY", "option", amount="200", quantity="1",
              unit_price="2", subtype="POSITION_CLOSE"),
    ], {"in": "out", "out": "in"})
    sender, receiver = replay.accounts["sender"], replay.accounts["receiver"]
    assert [(lot.quantity, lot.basis) for lot in sender.lots["equity"]] == [(Decimal(2), Decimal(10))]
    assert [(lot.day, lot.quantity, lot.basis) for lot in receiver.lots["equity"]] == [(first, Decimal(2), Decimal(10))]
    assert sender.realized["USD"] == Decimal(100) and not sender.lots["option"]
