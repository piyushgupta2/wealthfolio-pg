from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.jobs import Job
from wealthfolio_api.main import create_app
from wealthfolio_api.market_data.observations import MarketPoint
from wealthfolio_api.market_data.store import MarketStore
from wealthfolio_api.portfolio.rebuild import rebuild


def test_linked_balance_sheet_publication_and_health_repair(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    origin = "http://127.0.0.1:8000"
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-balance-" + uuid4().hex[:7])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", origin)
    today = datetime.now(timezone.utc).date()
    initial = today - timedelta(days=91)
    previous = today - timedelta(days=1)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=origin, client=("127.0.0.1", 51000)) as http:
        def api(method, path, payload=None, status=200, params=None):
            response = http.request(method, "/api/v1" + path, headers={"Origin": origin},
                                    json=payload, params=params)
            assert response.status_code == status, response.text
            return response.json()

        api("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"})
        property_id, loan_id, account_id = [str(uuid4()) for _ in range(3)]
        house = {"id": property_id, "name": "Home", "kind": "PROPERTY", "currency": "USD",
                 "initial": {"day": initial.isoformat(), "value": "300000"}}
        loan = {"id": loan_id, "name": "Loan", "kind": "LOAN", "currency": "EUR",
                "linkedAssetId": property_id, "initial": {"day": previous.isoformat(), "value": "100000"}}
        assert "currency" in api("POST", "/balance-sheet", house | {"currency": "INVALID"}, 422)["fieldErrors"]
        assert "value" in api("POST", "/balance-sheet", house | {"initial": {"day": initial.isoformat(), "value": "-1"}}, 422)["fieldErrors"]
        assert "day" in api("POST", "/balance-sheet", house | {"initial": {"day": "invalid", "value": "1"}}, 422)["fieldErrors"]
        api("POST", "/balance-sheet", loan, 422)
        for item in (house, loan):
            assert api("POST", "/balance-sheet", item, 201)["version"] == 1

        api("POST", "/accounts", {"id": account_id, "name": "Cash", "accountType": "CASH",
                                 "currency": "USD", "trackingMode": "NOT_SET"}, 201)
        issues = {row["code"]: row for row in api("GET", "/health")}
        assert issues["tracking_mode"]["subject"] == "Cash"
        assert issues["stale_balance"]["repairPath"] == f"/balance-sheet?item={property_id}"

        update = {"day": today.isoformat(), "value": "350000", "version": 1}
        for _ in range(2):
            assert api("PUT", f"/balance-sheet/{property_id}/valuation", update)["version"] == 2
        api("PUT", f"/balance-sheet/{property_id}/valuation", update | {"value": "1"}, 409)
        api("PUT", f"/accounts/{account_id}", {"name": "Cash", "accountType": "CASH",
                                             "currency": "USD", "trackingMode": "TRANSACTIONS"})
        api("POST", "/activities", {"operationId": str(uuid4()), "accountId": account_id,
                                   "activityDate": previous.isoformat(), "activityType": "DEPOSIT",
                                   "amount": "10000", "currency": "USD"}, 201)
        store = app.state.store
        version = rebuild(store, today)["version"]
        assert api("GET", "/portfolio/snapshot", params={"version": version})["balanceStatement"] is None
        assert [row["code"] for row in api("GET", "/health")] == ["missing_fx"]
        params = {"version": version, "start": previous.isoformat(), "end": today.isoformat()}
        missing = api("GET", "/dashboard/performance", params=params)
        assert missing["closingValue"] == "10000" and missing["netWorthClose"] is None

        assert http.put("/api/v1/market-data/override", headers={"Origin": origin}, json={
            "key": "fx:EUR-USD", "day": previous.isoformat(), "value": "1.2",
        }).status_code == 204
        pending = api("GET", "/health/report")
        assert pending == {"issues": [], "publicationChecksPending": True}
        latest = rebuild(store, today)["version"]
        assert api("GET", "/health/report") == {"issues": [], "publicationChecksPending": False}
        assert api("GET", "/health") == []
        assert api("GET", "/dashboard/performance", params=params)["netWorthClose"] is None
        whole = api("GET", "/dashboard/performance", params=params | {"version": latest})
        assert whole["closingValue"] == "10000"
        assert whole["netWorthClose"] == "240000"
        assert [point["netWorth"] for point in whole["series"]] == ["190000", "240000"]
        scoped = api("GET", "/dashboard/performance", params=params | {"version": latest, "accountId": account_id})
        assert scoped["netWorthClose"] == "10000"
        overview = api("GET", "/dashboard/overview", params={"version": latest})
        assert overview["standaloneValue"] == "230000" and overview["indicativeValue"] == "10000"
        statement = api("GET", "/portfolio/snapshot", params={"version": latest})["balanceStatement"]
        assert statement["assets"] == {"Cash": "10000", "Manual assets": "350000"}
        assert statement["liabilities"] == {"Manual liabilities": "120000"}
        assert statement["assetTotal"] == "360000" and statement["liabilityTotal"] == "120000"
        assert statement["netWorth"] == overview["publishedNetWorth"] == "240000"
        api("PUT", f"/balance-sheet/{property_id}/valuation", {"day": today.isoformat(), "value": "400000", "version": 2})
        pinned = api("GET", "/portfolio/snapshot", params={"version": latest})
        assert pinned["pending"] and pinned["balanceStatement"] == statement


def test_reciprocal_manual_fx_values_cash_and_liabilities(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    origin = "http://127.0.0.1:8000"
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-fx-balance-" + uuid4().hex[:7])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", origin)
    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=origin, client=("127.0.0.1", 51000)) as http:
        def api(method, path, payload=None, status=200, **params):
            response = http.request(method, "/api/v1" + path, headers={"Origin": origin},
                                    json=payload, params=params)
            assert response.status_code == status, response.text
            return response.json() if response.content else None

        api("PUT", "/settings", {"baseCurrency": "INR", "timezone": "UTC"})
        account = str(uuid4())
        api("POST", "/accounts", {"id": account, "name": "USD cash", "accountType": "CASH",
                                 "currency": "USD", "trackingMode": "TRANSACTIONS"}, 201)
        api("POST", "/activities", {"operationId": str(uuid4()), "accountId": account,
                                   "activityDate": yesterday.isoformat(), "activityType": "DEPOSIT",
                                   "amount": "10", "currency": "USD"}, 201)
        api("POST", "/balance-sheet", {"id": str(uuid4()), "name": "USD loan", "kind": "LOAN",
                                      "currency": "USD", "initial": {"day": yesterday.isoformat(),
                                                                    "value": "2"}}, 201)
        store = app.state.store
        market = MarketStore(store)
        job = Job(store, "quoteRefresh")

        def publish_provider_rate(day, value):
            # Provider quotes use the workspace base currency as the first currency.
            point = MarketPoint("fx:INR-USD", value, day, datetime.now(timezone.utc), "fixture")
            token = job.reserve()
            market.write(job, token, [point], [point])
            job.finish(token, completed=1)

        publish_provider_rate(yesterday, "0.01")
        original = rebuild(store, yesterday)["version"]
        before = api("GET", "/dashboard/overview", version=original)
        assert before["publishedNetWorth"] == before["indicativeNetWorth"] == "800"

        api("PUT", "/market-data/override", {"key": "fx:USD-INR", "day": yesterday.isoformat(),
                                            "value": "90.25"}, 204)
        publish_provider_rate(yesterday, "0.0125")
        pending = api("GET", "/dashboard/overview", version=original)
        assert pending["publishedNetWorth"] == "800"
        assert pending["indicativeValue"] == "902.5"
        assert pending["indicativeNetWorth"] == "702.5"  # Standalone balances stay published.
        assert next(row for row in pending["sourceFreshness"] if row["kind"] == "fx")["sources"] == ["manual"]

        corrected = rebuild(store, yesterday)["version"]
        statement = api("GET", "/portfolio/snapshot", version=corrected)["balanceStatement"]
        assert statement["assets"] == {"Cash": "902.5"}
        assert statement["liabilities"] == {"Manual liabilities": "180.5"}
        assert statement["netWorth"] == "722"
        assert api("GET", "/dashboard/overview", version=corrected)["publishedNetWorth"] == "722"
        assert api("GET", "/dashboard/overview", version=original)["publishedNetWorth"] == "800"

        publish_provider_rate(today, "0.02")
        newer = api("GET", "/dashboard/overview", version=corrected)
        assert newer["publishedNetWorth"] == "722" and newer["indicativeValue"] == "500"
        current = rebuild(store, today)["version"]
        assert api("GET", "/dashboard/overview", version=current)["publishedNetWorth"] == "400"
        assert api("GET", "/dashboard/overview", version=corrected)["publishedNetWorth"] == "722"
        performance = api("GET", "/dashboard/performance", version=current,
                          start=yesterday.isoformat(), end=today.isoformat())
        by_day = {point["day"]: point["netWorth"] for point in performance["series"]}
        assert by_day[yesterday.isoformat()] == "722"
        assert by_day[today.isoformat()] == "400"
