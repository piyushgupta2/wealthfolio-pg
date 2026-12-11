from datetime import date, datetime, timezone
from decimal import Decimal
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.main import create_app
from wealthfolio_api.performance import Day, downsample, measure
from wealthfolio_api.portfolio import rebuild

ORIGIN = "http://127.0.0.1:8000"
HEADERS = {"Origin": ORIGIN}


def test_return_math_and_missing_flow():
    rows = [Day(date(2024, 1, 1), Decimal(100)),
            Day(date(2024, 1, 2), Decimal(220), inflow=Decimal(100)),
            Day(date(2024, 1, 3), Decimal(220), outflow=Decimal(20))]
    result = measure(rows)
    assert Decimal(result["twr"]).quantize(Decimal(".01")) == Decimal(".20")
    assert Decimal(result["mwr"]).quantize(Decimal(".01")) == Decimal(".20")
    assert result["gain"] == "40" and result["net_flows"] == "80"
    rows[-1].available = False
    result = measure(rows)
    assert result["gain"] is None and result["twr"] is None and result["mwr"] is None
    values = [{"day": i, "net_worth": None if i == 202 else str(i)} for i in range(500)]
    reduced = downsample(values)
    assert len(reduced) == 240 and reduced[0] == values[0] and reduced[-1] == values[-1]
    assert values[202] in reduced


def test_pinned_dashboard_saved_benchmark_transfer_and_event_fx(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-dashboard-" + uuid4().hex[:7])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        def api(method, path, payload=None, status=200, params=None):
            r = http.request(method, "/api/v1" + path, headers=HEADERS, json=payload, params=params)
            assert r.status_code == status, r.text
            return r.json() if r.content else None

        start, end = "2024-05-06", "2024-05-08"
        api("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"})

        def account(name, currency="USD"):
            return api("POST", "/accounts", {
                "id": str(uuid4()), "name": name, "accountType": "SECURITIES",
                "currency": currency, "trackingMode": "TRANSACTIONS",
            }, 201)["id"]

        sender, receiver, foreign = account("Sender"), account("Receiver"), account("Rupee account", "INR")
        for id, currency in ((sender, "USD"), (foreign, "INR")):
            api("POST", "/activities", {
                "operationId": str(uuid4()), "accountId": id, "activityDate": start,
                "activityType": "DEPOSIT", "currency": currency, "amount": "100",
            }, 201)
        store = app.state.store

        # Legacy paired transfers can settle on different dates.
        for id, action, when in [(sender, "TRANSFER_OUT", "2024-05-07"), (receiver, "TRANSFER_IN", end)]:
            instant = datetime.fromisoformat(when).replace(tzinfo=timezone.utc)
            ref = store.activities.document(uuid4().hex)
            ref.set({"account_id": id, "currency": "USD", "status": "POSTED",
                     "effective_type": action, "source_group_id": "legacy-pair",
                     "amount": "100", "occurred_at": instant, "created_at": instant})
        asset = api("POST", "/assets", {"symbol": "SPY", "currency": "USD", "kind": "ETF"})["id"]
        view = str(uuid4())
        api("PUT", f"/dashboard/views/{view}", {"name": "Transfer pair", "accounts": [sender, receiver], "benchmark": asset})
        assert api("GET", "/dashboard/views")[0]["id"] == view
        for key, first, last in (("fx:USD-INR", "100", "50"), ("price:" + asset, "100", "110")):
            for day, value in ((start, first), (end, last)):
                api("PUT", "/market-data/override", {"key": key, "day": day, "value": value}, 204)
        version = rebuild(store, date.fromisoformat(end))["version"]
        common = [("version", version), ("start", start), ("end", end)]
        selected = [("accountId", sender), ("accountId", receiver)]
        pair = api("GET", "/dashboard/performance", params=common + selected + [("benchmark", asset)])
        assert [row["netWorth"] for row in pair["series"]][-3:] == ["100", "100", "100"]
        assert pair["gain"] == "0" and pair["twr"] == "0" and pair["benchmarkReturn"] == "0.1"
        india = api("GET", "/dashboard/performance", params=common + [("accountId", foreign)])
        assert india["netFlows"] == "1" and india["gain"] == "1" and india["twr"] == "1"
        assert india["monthlyIncome"] == [{"month": "2024-05", "value": "0"}]
        overview = api("GET", "/dashboard/overview", params=[("version", version)] + selected)
        assert overview["allocation"][0]["value"] == "100" and overview["indicativeValue"] == "100"
        api("PUT", "/market-data/override", {"key": "price:" + asset, "day": end, "value": "120"}, 204)
        latest = rebuild(store, date.fromisoformat(end))["version"]
        assert latest != version
        again = api("GET", "/dashboard/performance", params=common + selected + [("benchmark", asset)])
        assert again["version"] == version and again["benchmarkReturn"] == "0.1"
        api("DELETE", f"/dashboard/views/{view}", status=204)

        # Portfolio positions merge the same security without including archived accounts.
        for id, quantity, price in ((sender, "1", "90"), (receiver, "2", "100"), (foreign, "3", "110")):
            api("POST", "/activities", {
                "operationId": str(uuid4()), "accountId": id, "activityDate": end,
                "activityType": "BUY", "currency": "USD", "assetId": asset,
                "quantity": quantity, "unitPrice": price,
            }, 201)
        api("PUT", f"/accounts/{foreign}/archive", {"isArchived": True})
        published = rebuild(store, date.fromisoformat(end))["version"]
        result = api("GET", "/dashboard/holdings", params={"version": published})
        assert result["version"] == published and result["asOf"] == end and result["baseCurrency"] == "USD"
        row, = result["items"]
        assert row["assetId"] == asset and row["quantity"] == "3" and row["unitPrice"] == "120"
        assert row["marketValue"] == "360" and row["unrealizedGain"] == "70"
        assert {account["id"] for account in row["accounts"]} == {sender, receiver}
