from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.reporting.routes import aggregate_positions, source_freshness
from wealthfolio_api.portfolio.valuation import live_rate, net_worth_totals
from wealthfolio_api.main import create_app
from wealthfolio_api.reporting.intraday import capture
from wealthfolio_api.jobs import Job
from wealthfolio_api.performance import Day, annualized_money_weighted, downsample, measure
from wealthfolio_api.portfolio.rebuild import rebuild

ORIGIN = "http://127.0.0.1:8000"
HEADERS = {"Origin": ORIGIN}


def test_positions_keep_missing_prices_and_legacy_price_dates_unknown():
    account = {"account_id": "a", "name": "Broker"}
    row = {"account_id": "a", "asset_id": "asset", "symbol": "TEST", "kind": "EQUITY",
           "currency": "USD", "quantity": "2", "market_value": None, "base_value": None,
           "unit_price": None, "basis": "100", "basis_currency": "USD"}
    missing, = aggregate_positions([account], [row], "USD")
    assert missing.unit_price is None and missing.price_day is None and missing.market_value is None
    legacy, = aggregate_positions([account], [row | {"unit_price": "10", "market_value": "20", "base_value": "20"}], "USD")
    assert legacy.unit_price == "10" and legacy.price_day is None


def test_intraday_rate_after_publication_survives_utc_date_boundary():
    published = datetime(2024, 5, 6, 18, 30, tzinfo=timezone.utc)
    observed = published + timedelta(minutes=30)
    points = {"fx:USD-INR": {"day": "2024-05-06", "observed_at": observed,
                             "source": "twelve-data-fx", "value": "83"}}
    assert live_rate(points, "INR", "USD", "2024-05-07", published) == (Decimal("83"), observed)
    points["fx:USD-INR"]["source"] = "frankfurter"
    assert live_rate(points, "INR", "USD", "2024-05-07", published) == (None, None)


def test_simultaneous_manual_fx_quotes_are_consistent_in_both_directions():
    observed = datetime(2024, 5, 6, 12, tzinfo=timezone.utc)
    day = observed.date().isoformat()
    common = {"day": day, "observed_at": observed, "source": "manual"}
    points = {
        "fx:INR-USD": common | {"value": "0.0125"},
        "fx:USD-INR": common | {"value": "100"},
    }
    to_inr, _ = live_rate(points, "INR", "USD", day)
    to_usd, _ = live_rate(points, "USD", "INR", day)
    assert to_inr * to_usd == Decimal("1")


def test_net_worth_totals_preserve_missing_and_standalone_values():
    accounts = [
        {"account_id": "a", "summary": {"net_worth": "100.12", "transit": {}, "status": []}},
        {"account_id": "b", "summary": {"net_worth": "-20.01", "transit": {}, "status": []}},
    ]
    assert net_worth_totals(accounts, "90.11", Decimal("-10.02")) == ("80.09", "70.09", "10")
    assert net_worth_totals(accounts, None, Decimal("0")) == (None, "80.11", None)
    assert net_worth_totals(accounts, "90", None) == (None, None, None)
    assert net_worth_totals([], None, Decimal("15")) == ("15", "15", "0")
    accounts[0]["summary"]["net_worth"] = None
    assert net_worth_totals(accounts, "90", Decimal("0")) == ("90", None, None)


def test_source_freshness_exposes_stale_and_missing_inputs():
    day = "2024-01-02"
    accounts = [{"cash": {"USD": "10", "INR": "20"}}]
    holdings = [
        {"asset_id": "stock", "kind": "EQUITY", "currency": "USD"},
        {"asset_id": "fund", "kind": "MUTUAL_FUND", "currency": "INR"},
        {"asset_id": "fund", "kind": "MUTUAL_FUND", "currency": "INR"},
    ]
    points = {
        "fx:USD-INR": {"day": day, "source": "frankfurter"},
        "price:stock": {"day": day, "source": "yahoo-finance",
                        "observed_at": datetime(2024, 1, 2, 10, tzinfo=timezone.utc)},
        "price:fund": {"day": "2024-01-01", "source": "nav"},
    }
    result = {row.kind: row for row in source_freshness(accounts, holdings, points, "INR", day)}
    assert result["fx"].oldest_day == date.fromisoformat(day) and result["fx"].sources == ["frankfurter"]
    assert result["stocks"].total == 1 and result["stocks"].missing == 0
    assert result["stocks"].oldest_observed_at == datetime(2024, 1, 2, 10, tzinfo=timezone.utc)
    assert result["fx"].oldest_observed_at is None
    assert result["funds"].total == 1 and result["funds"].missing == 1
    assert result["funds"].oldest_day == date(2024, 1, 1)


def test_source_freshness_respects_weekends_and_configured_holidays():
    now = datetime(2024, 5, 13, 5, 0, tzinfo=timezone.utc)  # Monday 10:30 in India.
    stocks = {"asset_id": "stock", "kind": "EQUITY", "currency": "INR", "venue": "XNSE"}
    fund = {"asset_id": "fund", "kind": "MUTUAL_FUND", "currency": "INR", "symbol": "125497"}
    points = {
        "price:stock": {"day": "2024-05-13", "source": "yahoo-finance", "observed_at": now},
        "price:fund": {"day": "2024-05-10", "source": "mfapi"},
    }
    report = {item.kind: item for item in source_freshness([], [stocks, fund], points, "INR",
                                                           "2024-05-10", now=now, holidays={})}
    assert report["stocks"].status == "current"
    assert report["funds"].status == "closed"
    points["price:fund"]["day"] = "2024-05-09"
    evening = datetime(2024, 5, 13, 14, 0, tzinfo=timezone.utc)
    report = {item.kind: item for item in source_freshness([], [fund], points, "INR",
                                                           "2024-05-09", now=evening, holidays={})}
    assert report["funds"].status == "overdue"
    report = {item.kind: item for item in source_freshness([], [fund], points, "INR",
                         "2024-05-09", now=evening, holidays={"XNSE": ["2024-05-10"]})}
    assert report["funds"].status == "closed"
    saturday = datetime(2024, 5, 11, 5, 0, tzinfo=timezone.utc)
    points["price:stock"]["day"] = "2024-05-10"
    report = {item.kind: item for item in source_freshness([], [stocks], points, "INR",
                                                           "2024-05-10", now=saturday, holidays={})}
    assert report["stocks"].status == "closed"
    fx = {"fx:INR-USD": {"day": "2024-05-13", "source": "twelve-data-fx", "observed_at": now}}
    report = {item.kind: item for item in source_freshness([], [], fx, "INR", "2024-05-10",
                                                           "USD", now=now, holidays={})}
    assert report["fx"].status == "current" and report["fx"].oldest_observed_at == now
    fx["fx:INR-USD"]["observed_at"] = now - timedelta(minutes=21)
    report = {item.kind: item for item in source_freshness([], [], fx, "INR", "2024-05-10",
                                                           "USD", now=now, holidays={})}
    assert report["fx"].status == "overdue"


def test_return_math_and_missing_flow():
    rows = [Day(date(2024, 1, 1), Decimal(100)),
            Day(date(2024, 1, 2), Decimal(220), inflow=Decimal(100)),
            Day(date(2024, 1, 3), Decimal(220), outflow=Decimal(20))]
    result = measure(rows)
    assert Decimal(result["twr"]).quantize(Decimal(".01")) == Decimal(".20")
    assert Decimal(result["mwr"]).quantize(Decimal(".01")) == Decimal(".20")
    assert result["gain"] == "40" and result["net_flows"] == "80"
    assert [row["gain"] for row in result["series"]] == ["0", "20", "40"]
    rows[-1].available = False
    result = measure(rows)
    assert result["gain"] is None and result["twr"] is None and result["mwr"] is None
    assert [row["gain"] for row in result["series"]] == ["0", "20", None]
    values = [{"day": i, "net_worth": None if i == 202 else str(i)} for i in range(500)]
    reduced = downsample(values)
    assert len(reduced) == 240 and reduced[0] == values[0] and reduced[-1] == values[-1]
    assert values[202] in reduced
    gain_gap = [{"day": i, "net_worth": str(i), "gain": None if i == 202 else str(i)}
                for i in range(500)]
    assert gain_gap[202] in downsample(gain_gap)


def test_unfunded_days_do_not_report_a_measured_return():
    rows = [Day(date(2024, 5, 6)), Day(date(2024, 5, 7))]
    result = measure(rows)
    assert result["twr"] is None
    assert "insufficient_funded_closes" in result["notes"]


def test_inception_return_includes_first_funded_day_and_fractional_capital(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-funded-" + uuid4().hex[:7])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        def api(method, path, payload=None, status=200, **params):
            response = http.request(method, "/api/v1" + path, headers=HEADERS, json=payload, params=params)
            assert response.status_code == status, response.text
            return response.json() if response.content else None

        start, end = "2024-05-06", "2024-05-07"
        api("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"})
        account = api("POST", "/accounts", {
            "id": str(uuid4()), "name": "Fractional portfolio", "accountType": "SECURITIES",
            "currency": "USD", "trackingMode": "TRANSACTIONS",
        }, 201)["id"]
        asset = api("POST", "/assets", {"symbol": "FUND", "kind": "ETF", "currency": "USD"})["id"]
        activity = {"accountId": account, "activityDate": start, "currency": "USD"}
        api("POST", "/activities", activity | {"operationId": str(uuid4()), "activityType": "DEPOSIT",
                                               "amount": "0.5"}, 201)
        api("POST", "/activities", activity | {"operationId": str(uuid4()), "activityType": "BUY",
                                               "assetId": asset, "quantity": "1", "unitPrice": "0.5"}, 201)
        api("PUT", f"/dashboard/views/{uuid4()}", {"name": "First funded interval",
                                                   "accounts": [account], "benchmark": asset})
        for day, mark in [("2024-05-05", "0.5"), (start, "0.6"), (end, "0.66")]:
            api("PUT", "/market-data/override", {"key": f"price:{asset}", "day": day, "value": mark}, 204)

        version = rebuild(app.state.store, date.fromisoformat(end))["version"]
        performance = api("GET", "/dashboard/performance", version=version,
                          start=start, end=end, accountId=account, benchmark=asset)
        assert performance["netFlows"] == "0.5" and performance["gain"] == "0.16"
        assert performance["twr"] == "0.32"
        assert performance["benchmarkReturn"] == "0.32"
        assert [(point["day"], point["twr"]) for point in performance["series"]][-2:] == [
            (start, "0.2"), (end, "0.32"),
        ]
        api("DELETE", "/market-data/override", status=204, key=f"price:{asset}", day="2024-05-05")
        missing_version = rebuild(app.state.store, date.fromisoformat(end))["version"]
        missing = api("GET", "/dashboard/performance", version=missing_version,
                      start=start, end=end, accountId=account, benchmark=asset)
        assert missing["benchmarkReturn"] is None
        assert "benchmark_requires_published_prices" in missing["notes"]
        pinned = api("GET", "/dashboard/performance", version=version,
                     start=start, end=end, accountId=account, benchmark=asset)
        assert pinned["benchmarkReturn"] == "0.32"


def test_cumulative_gain_keeps_missing_flows_unavailable():
    rows = [
        Day(date(2024, 1, 1), Decimal(100)),
        Day(date(2024, 1, 2), Decimal(150), inflow=Decimal(40)),
        Day(date(2024, 1, 3), Decimal(160), available=False),
        Day(date(2024, 1, 4), Decimal(170)),
    ]
    assert [row["gain"] for row in measure(rows)["series"]] == ["0", "10", None, None]


def test_annualized_money_weighted_uses_actual_cash_flow_dates():
    unchanged = [Day(date(2023, 1, 1), Decimal("100")),
                 Day(date(2024, 1, 1), Decimal("100"))]
    assert annualized_money_weighted(unchanged) == Decimal("0")
    rows = [Day(date(2023, 1, 1), Decimal("100")),
            Day(date(2024, 1, 1), Decimal("110"))]
    assert annualized_money_weighted(rows).quantize(Decimal(".0001")) == Decimal(".1000")
    assert measure(rows)["xirr"] is None
    assert Decimal(measure(rows, include_xirr=True)["xirr"]).quantize(Decimal(".0001")) == Decimal(".1000")
    rows = [Day(date(2024, 1, 1), Decimal("100")),
            Day(date(2024, 7, 1), Decimal("110"))]
    assert annualized_money_weighted(rows).quantize(Decimal(".01")) == Decimal(".21")
    rows[1].net_worth = Decimal("0")
    assert annualized_money_weighted(rows) == Decimal("-1")
    rows[1].available = False
    assert annualized_money_weighted(rows) is None


def test_money_weighted_return_rejects_multiple_positive_roots():
    # The cash flows form 2z³ - 7z² + 7z - 2, with growth roots ½, 1 and 2.
    rows = [
        Day(date(2024, 5, 6), Decimal("2")),
        Day(date(2024, 5, 7), Decimal("1"), outflow=Decimal("7")),
        Day(date(2024, 5, 8), Decimal("1")),
        Day(date(2024, 5, 9), Decimal("2"), inflow=Decimal("7")),
    ]
    stats = measure(rows)
    assert stats["gain"] == "0"
    assert stats["mwr"] is None
    assert "money_weighted_return_unavailable" in stats["notes"]


def test_money_weighted_return_can_prove_uniqueness_with_alternating_cash_flows():
    # (4z - 5)(z² - z + 2) has the single positive root 5/4.
    rows = [
        Day(date(2024, 5, 6), Decimal("4")),
        Day(date(2024, 5, 7), Decimal("1"), outflow=Decimal("9")),
        Day(date(2024, 5, 8), Decimal("1")),
        Day(date(2024, 5, 9), Decimal("10"), inflow=Decimal("13")),
    ]
    assert Decimal(measure(rows)["mwr"]).quantize(Decimal(".000001")) == Decimal(".953125")


def test_annualized_return_can_prove_uniqueness_with_alternating_cash_flows():
    origin = date(2023, 1, 1)
    rows = [
        Day(origin, Decimal("10")),
        Day(origin + timedelta(days=365), Decimal("1"), outflow=Decimal("13")),
        Day(origin + timedelta(days=730), Decimal("1"), inflow=Decimal("9")),
        Day(origin + timedelta(days=1095), Decimal("4")),
    ]
    assert annualized_money_weighted(rows).quantize(Decimal(".000001")) == Decimal("-.2")


def test_money_weighted_return_combines_cash_flows_with_the_same_timing():
    rows = [
        Day(date(2024, 5, 6), Decimal("100")),
        Day(date(2024, 5, 7), Decimal("70"), outflow=Decimal("30")),
        Day(date(2024, 5, 8), Decimal("120"), inflow=Decimal("30")),
    ]
    assert measure(rows)["mwr"] == "0.2"


def test_dashboard_reports_ambiguous_money_weighted_return_as_unavailable(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-mwr-" + uuid4().hex[:7])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        def api(method, path, payload=None, status=200, **params):
            response = http.request(method, "/api/v1" + path, headers=HEADERS, json=payload, params=params)
            assert response.status_code == status, response.text
            return response.json() if response.content else None

        api("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"})
        account = api("POST", "/accounts", {
            "id": str(uuid4()), "name": "Alternating flows", "accountType": "SECURITIES",
            "currency": "USD", "trackingMode": "TRANSACTIONS",
        }, 201)["id"]
        asset = api("POST", "/assets", {"symbol": "FUND", "kind": "ETF", "currency": "USD"})["id"]
        for day, action, amount in [
            ("2024-05-05", "DEPOSIT", "2"), ("2024-05-05", "BUY", "2"),
            ("2024-05-07", "SELL", "8"), ("2024-05-07", "WITHDRAWAL", "7"),
            ("2024-05-09", "DEPOSIT", "7"), ("2024-05-09", "BUY", "8"),
        ]:
            fields = {"assetId": asset, "quantity": "1", "unitPrice": amount} if action in {"BUY", "SELL"} else {"amount": amount}
            api("POST", "/activities", fields | {"accountId": account, "activityDate": day,
                                                 "activityType": action, "currency": "USD",
                                                 "operationId": str(uuid4())}, 201)
        end = "2024-05-09"
        api("PUT", "/market-data/override", {"key": f"price:{asset}", "day": "2024-05-05", "value": "2"}, 204)
        version = rebuild(app.state.store, date.fromisoformat(end))["version"]
        stats = api("GET", "/dashboard/performance", version=version, start="2024-05-06",
                    end=end, accountId=account, includeXirr="true")
        assert [row["netWorth"] for row in stats["series"]] == ["2", "1", "1", "2"]
        assert stats["netFlows"] == stats["gain"] == "0"
        assert stats["mwr"] is None and stats["xirr"] is None
        assert "money_weighted_return_unavailable" in stats["notes"]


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

        start, end = "2024-05-01", "2024-05-08"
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
        api("PUT", "/market-data/override", {"key": "price:" + asset, "day": "2024-04-30", "value": "80"}, 204)
        version = rebuild(store, date.fromisoformat(end))["version"]
        common = [("version", version), ("start", start), ("end", end)]
        selected = [("accountId", sender), ("accountId", receiver)]
        pair = api("GET", "/dashboard/performance", params=common + selected + [("benchmark", asset)])
        assert [row["netWorth"] for row in pair["series"]][-3:] == ["100", "100", "100"]
        assert pair["gain"] == "0" and pair["twr"] == "0" and pair["benchmarkReturn"] == "0.375"
        subperiod = api("GET", "/dashboard/performance", params=[
            ("version", version), ("start", "2024-05-07"), ("end", end), *selected, ("benchmark", asset),
        ])
        assert subperiod["benchmarkReturn"] == "0.1"
        assert pair["series"][-1]["gain"] == "0"
        assert pair["xirr"] is None
        annualized = api("GET", "/dashboard/performance", params=common + selected + [("includeXirr", "true")])
        assert annualized["xirr"] == "0"
        india = api("GET", "/dashboard/performance", params=common + [("accountId", foreign)])
        assert india["netFlows"] == "1" and india["gain"] == "1" and india["twr"] == "1"
        assert india["monthlyIncome"] == [{"month": "2024-05", "value": "0"}]
        overview = api("GET", "/dashboard/overview", params=[("version", version)] + selected)
        assert overview["allocation"][0]["value"] == "100" and overview["indicativeValue"] == "100"
        assert overview["indicativeNetWorth"] is None
        whole = api("GET", "/dashboard/overview", params=[("version", version)])
        assert whole["publishedNetWorth"] == "102"
        assert whole["indicativeNetWorth"] == "102"
        assert whole["netWorthChange"] == "0"
        converted = api("GET", "/dashboard/performance", params=common + selected + [("currency", "INR")])
        assert converted["displayCurrency"] == "INR"
        assert converted["series"][-1]["netWorth"] == "5000"
        assert converted["gain"] == "-5000"
        converted_overview = api("GET", "/dashboard/overview", params=[("version", version), ("currency", "INR")])
        assert converted_overview["publishedNetWorth"] == "5100"
        assert converted_overview["indicativeNetWorth"] == "5100"
        assert converted_overview["publishedAccountValues"][receiver] == "5000"
        api("GET", "/dashboard/overview", params=[("version", version), ("currency", "EUR")], status=422)
        fx_key = "fx:USD-INR"
        api("DELETE", "/market-data/override", status=204, params={"key": fx_key, "day": end})
        api("PUT", "/market-data/override", {"key": fx_key, "day": end, "value": "75"}, 204)
        refreshed = api("GET", "/dashboard/overview", params=[("version", version), ("currency", "INR")])
        assert refreshed["publishedNetWorth"] == "5100"
        assert Decimal(refreshed["indicativeNetWorth"]).quantize(Decimal(".01")) == Decimal("7600.00")
        assert Decimal(refreshed["netWorthChange"]).quantize(Decimal(".01")) == Decimal("2500.00")
        assert api("GET", "/dashboard/performance", params=common + selected + [("currency", "INR")])["gain"] == "-5000"
        api("POST", "/activities", {
            "operationId": str(uuid4()), "accountId": receiver, "activityDate": end,
            "activityType": "DEPOSIT", "currency": "USD", "amount": "999",
        }, 201)
        quote_job = Job(store, "quoteRefresh")
        claim = quote_job.reserve()
        intraday_collection = store.workspace.collection("projections").document(version).collection("intradayDays")
        obsolete_day = (datetime.now(timezone.utc).date() - timedelta(days=3)).isoformat()
        intraday_collection.document(obsolete_day).set({"samples": {}})
        captured_at = datetime.now(timezone.utc)
        assert capture(store, quote_job, claim, now=captured_at)
        assert not capture(store, quote_job, claim, now=captured_at)
        assert not intraday_collection.document(obsolete_day).get().exists
        assert not capture(store, quote_job, claim, now=datetime.now(timezone.utc) - timedelta(minutes=5))
        quote_job.finish(claim, completed=1)
        samples = api("GET", "/dashboard/intraday", params=[("version", version), ("currency", "INR")])
        assert samples["version"] == version and len(samples["points"]) == 1
        assert Decimal(samples["points"][0]["gain"]).quantize(Decimal(".01")) == Decimal("2500.00")
        api("PUT", "/market-data/override", {"key": "price:" + asset, "day": end, "value": "120"}, 204)
        latest = rebuild(store, date.fromisoformat(end))["version"]
        assert latest != version
        again = api("GET", "/dashboard/performance", params=common + selected + [("benchmark", asset)])
        assert again["version"] == version and again["benchmarkReturn"] == "0.375"
        pinned = api("GET", "/dashboard/performance", params=common + selected + [("currency", "INR")])
        assert pinned["gain"] == "-5000"
        # Older versions without display-rate documents stay readable in their
        # base currency and explicitly mark converted values unavailable.
        store.workspace.collection("projections").document(version).collection("displayFxMonths").document("2024-05").delete()
        old = api("GET", "/dashboard/performance", params=common + selected + [("currency", "INR")])
        assert old["gain"] is None and old["series"][-1]["netWorth"] is None
        old_overview = api("GET", "/dashboard/overview", params=[("version", version), ("currency", "INR")])
        assert old_overview["publishedNetWorth"] is None
        assert api("GET", "/dashboard/performance", params=common + selected)["gain"] == "0"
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
        assert row["priceDay"] == end
        assert row["marketValue"] == "360" and row["unrealizedGain"] == "70"
        assert {account["id"] for account in row["accounts"]} == {sender, receiver}
        scoped = api("GET", "/dashboard/holdings", params={"version": published, "accountId": sender})
        assert scoped["items"][0]["quantity"] == "1"
        assert scoped["items"][0]["marketValue"] == "120"
        assert [account["id"] for account in scoped["items"][0]["accounts"]] == [sender]
        api("GET", "/dashboard/holdings", params={"version": published, "accountId": str(uuid4())}, status=404)
        carried_version = rebuild(store, date.fromisoformat(end) + timedelta(days=1))["version"]
        carried = api("GET", "/dashboard/holdings", params={"version": carried_version})
        assert carried["asOf"] != end and carried["items"][0]["priceDay"] == end
        assert api("GET", "/dashboard/holdings", params={"version": published})["items"][0]["priceDay"] == end
