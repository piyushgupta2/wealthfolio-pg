from datetime import date
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.main import create_app
from wealthfolio_api.portfolio.rebuild import rebuild


def test_planning_slices_use_published_holdings_and_posted_ledger(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    origin = "http://127.0.0.1:8000"
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-planning-" + uuid4().hex[:7])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", origin)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=origin, client=("127.0.0.1", 51000)) as http:
        def api(method, path, payload=None, status=200, params=None):
            result = http.request(method, "/api/v1" + path, headers={"Origin": origin}, json=payload, params=params)
            assert result.status_code == status, result.text
            return result.json() if result.content else None

        day = "2024-05-06"
        api("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"})
        api("PUT", "/planning/targets", {"weights": {"Cash": "60"}}, 422)
        api("PUT", "/planning/targets", {"weights": {"Cash": "50", "ETF": "50"}})
        account, card = str(uuid4()), str(uuid4())
        for id, name, account_type in ((account, "Investing", "SECURITIES"), (card, "Card", "CREDIT_CARD")):
            api("POST", "/accounts", {"id": id, "name": name, "accountType": account_type,
                                     "currency": "USD", "trackingMode": "TRANSACTIONS"}, 201)
        asset = api("POST", "/assets", {"symbol": "SPY", "currency": "USD", "kind": "ETF"})["id"]

        def record(id, kind, value=None, currency="USD", **fields):
            api("POST", "/activities", {
                "operationId": str(uuid4()), "accountId": id, "activityDate": day,
                "activityType": kind, "amount": value, "currency": currency, **fields,
            }, 201)

        record(account, "DEPOSIT", "1000")
        record(account, "BUY", assetId=asset, quantity="1", unitPrice="300")
        api("PUT", "/market-data/override", {"key": "price:" + asset, "day": day, "value": "300"}, 204)
        version = rebuild(app.state.store, date.fromisoformat(day))["version"]
        sheet = api("GET", "/planning/rebalance", params={"version": version})
        assert {row["kind"]: row["adjustment"] for row in sheet["rows"]} == {"Cash": "-200", "ETF": "200"}

        api("PUT", "/planning/goal", {
            "name": "Emergency fund", "accountId": account, "currency": "USD", "target": "2000",
            "limitCurrency": "USD", "annualLimit": "1500",
        })
        progress = api("GET", "/planning/goal", params={"year": 2024})
        assert progress["value"] == "1000" and progress["contributed"] == "1000" and progress["remaining"] == "500"

        api("PUT", "/planning/spending", {"accounts": [account], "budget": "100", "currency": "USD"}, 422)
        api("PUT", "/planning/spending", {"accounts": [card], "budget": "100", "currency": "USD"})
        assert api("GET", "/planning/settings")["targets"]["weights"] == {"Cash": "50", "ETF": "50"}
        record(card, "WITHDRAWAL", "20", subtype="SPENDING")
        record(card, "WITHDRAWAL", "10", currency="EUR", subtype="SPENDING")
        record(card, "WITHDRAWAL", "50")
        record(card, "DEPOSIT", "20")
        spending = api("GET", "/planning/spending", params={"month": "2024-05"})
        assert spending["entries"] == 2 and spending["knownSpending"] == "20"
        assert spending["missing"] == 1 and spending["remaining"] is None
        api("PUT", "/market-data/override", {"key": "fx:EUR-USD", "day": day, "value": "1.2"}, 204)
        spending = api("GET", "/planning/spending", params={"month": "2024-05"})
        assert spending["entries"] == 2 and spending["knownSpending"] == "32"
        assert spending["missing"] == 0 and spending["remaining"] == "68"
