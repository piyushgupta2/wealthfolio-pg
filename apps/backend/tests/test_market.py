import json
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.jobs import Job
from wealthfolio_api.ledger import LedgerError
from wealthfolio_api.main import create_app
from wealthfolio_api.market import MarketPoint, MarketStore
from wealthfolio_api.market_job import execute
from wealthfolio_api.market_migration import import_overrides
from wealthfolio_api.market_provider import equity_batch

UTC = timezone.utc
ORIGIN = "http://127.0.0.1:8000"
HEADERS = {"Origin": ORIGIN}
API = "/api/v1"


def test_market_refresh_history_and_manual_precedence(monkeypatch, tmp_path):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-market-" + uuid4().hex[:8])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        store = app.state.store
        market = MarketStore(store)
        job = Job(store, "quoteRefresh")
        asset = http.post(API + "/assets", headers=HEADERS, json={
            "symbol": "AAPL", "currency": "USD", "kind": "EQUITY", "venue": "XNAS",
        }).json()
        key = "price:" + asset["id"]
        day = date(2024, 5, 6)
        time = datetime(2024, 5, 6, 20, tzinfo=UTC)
        raw = {"key": key, "day": day.isoformat(), "observed_at": time.isoformat(), "value": "185.50"}
        fixture = tmp_path / "markets.json"
        fixture.write_text(json.dumps({"latest": [raw], "historical": [raw]}))
        args = SimpleNamespace(fixture=fixture, action="refresh")

        assert http.get(API + "/market-data/latest").json()["points"] == {}
        assert execute(store, args)["state"] == "complete"
        assert store.workspace.get().get("input_revision") == 1
        sync_url = API + "/market-data/sync"
        assert http.post(sync_url, json={}, headers=HEADERS).status_code == 202
        token = job.ref.get().get("token")
        assert http.post(sync_url, json={}, headers=HEADERS).status_code == 202
        assert job.ref.get().get("token") == token
        assert job.status()["state"] == "queued"
        assert execute(store, args)["state"] == "complete"
        assert store.workspace.get().get("input_revision") == 1

        override = API + "/market-data/override"
        params = {"key": key, "day": day.isoformat()}
        for _ in range(2):
            assert http.put(override, headers=HEADERS, json=params | {"value": "200"}).status_code == 204
        assert store.workspace.get().get("input_revision") == 2
        fixture.write_text(json.dumps({"latest": [raw | {"value": "189"}],
                                       "historical": [raw | {"value": "189"}]}))
        assert execute(store, args)["state"] == "complete"
        assert http.get(API + "/market-data/latest").json()["points"][key]["value"] == "200"
        history = API + "/market-data/history"
        bounds = {"key": key, "start": day.isoformat(), "end": day.isoformat()}
        assert http.get(history, params=bounds).json()[0]["source"] == "manual"
        assert http.delete(override, params=params, headers=HEADERS).status_code == 204
        assert http.get(history, params=bounds).json()[0]["value"] == "189"
        assert http.get(API + "/market-data/latest").json()["points"][key]["value"] == "189"

        source = tmp_path / "manual.sqlite"
        with sqlite3.connect(source) as conn:
            conn.executescript("""
                CREATE TABLE assets (id TEXT PRIMARY KEY, instrument_type TEXT, instrument_symbol TEXT, quote_ccy TEXT);
                CREATE TABLE quotes (id TEXT PRIMARY KEY, asset_id TEXT, day TEXT, close TEXT, currency TEXT, timestamp TEXT, source TEXT);
            """)
            conn.execute("INSERT INTO assets VALUES (?, 'EQUITY', 'AAPL', 'USD')", (asset["id"],))
            conn.execute("INSERT INTO quotes VALUES ('manual-1', ?, ?, '205.50', 'USD', ?, 'MANUAL')",
                         (asset["id"], day.isoformat(), time.isoformat()))
        assert import_overrides(store, source, "synthetic", None, dry_run=True)["committed"] == 0
        assert import_overrides(store, source, "synthetic", None)["committed"] == 1
        assert import_overrides(store, source, "synthetic", None)["committed"] == 0
        assert http.get(history, params=bounds).json()[0]["value"] == "205.5"

        claim = job.reserve()
        job.ref.update({"expires_at": datetime.now(UTC) - timedelta(seconds=1)})
        with pytest.raises(LedgerError, match="expired"):
            market.write(job, claim, [MarketPoint(key, "500", day, time, "fixture")], [])
        assert http.get(API + "/market-data/status").json()["state"] == "expired"


def test_twelve_data_batch_isolates_an_unavailable_symbol(monkeypatch):
    def read(_url, params, _headers):
        assert params["symbol"] == "AAPL,MSFT"
        return {
            "AAPL": {"mic_code": "XNAS", "currency": "USD", "timestamp": 1715025600, "close": "185.50"},
            "MSFT": {"status": "error", "code": 404},
        }

    monkeypatch.setattr("wealthfolio_api.market_provider.json_data", read)
    instruments = [(ticker, {"symbol": ticker, "venue": "XNAS", "currency": "USD"})
                   for ticker in ("AAPL", "MSFT")]
    points, failed = equity_batch("synthetic-key", instruments)
    assert [point.value for point in points] == ["185.5"]
    assert failed == 1


def test_yahoo_history_restores_pre_split_close_and_checks_venue(monkeypatch):
    from decimal import Decimal

    from wealthfolio_api.market_provider import yahoo_history

    before = int(datetime(2020, 8, 28, 13, 30, tzinfo=UTC).timestamp())
    split = int(datetime(2020, 8, 31, 13, 30, tzinfo=UTC).timestamp())

    def read(url, params, _headers):
        assert url.endswith("/AAPL")
        assert params["events"] == "splits"
        assert params["period2"] > split
        return {"chart": {"result": [{
            "meta": {"symbol": "AAPL", "currency": "USD", "exchangeName": "NMS"},
            "timestamp": [before, split],
            "indicators": {"quote": [{"close": [Decimal("124.8075"), Decimal("129.04")]}]},
            "events": {"splits": {"split": {"date": split, "numerator": 4, "denominator": 1}}},
        }]}}

    monkeypatch.setattr("wealthfolio_api.market_provider.json_data", read)
    asset = {"symbol": "AAPL", "venue": "XNAS", "currency": "USD"}
    rows = yahoo_history("price:apple", asset, date(2020, 8, 28), date(2020, 8, 28))
    assert [(point.day, point.value, point.source) for point in rows] == [
        (date(2020, 8, 28), "499.23", "yahoo-finance"),
    ]
    with pytest.raises(ValueError, match="venue"):
        yahoo_history("price:apple", asset | {"venue": "XNYS"}, date(2020, 8, 28), date(2020, 8, 28))


def test_default_yahoo_refresh_publishes_quote_on_emulator(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-yahoo-" + uuid4().hex[:8])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    for name in ("WEALTHFOLIO_EQUITY_PROVIDER", "WEALTHFOLIO_TWELVEDATA_KEY",
                 "WEALTHFOLIO_EQUITY_DAILY_CREDITS", "WEALTHFOLIO_EQUITY_RUN_CREDITS"):
        monkeypatch.delenv(name, raising=False)
    now = datetime.now(UTC)

    def read(url, params, _headers):
        assert url.endswith("/RELIANCE.NS")
        meta = {"symbol": "RELIANCE.NS", "currency": "INR", "exchangeName": "NSI",
                "regularMarketTime": int(now.timestamp()), "regularMarketPrice": "1234.50"}
        day = params.get("period1", int(now.timestamp()))
        return {"chart": {"result": [{
            "meta": meta, "timestamp": [day],
            "indicators": {"quote": [{"close": ["1234.50"]}]},
        }]}}

    logo_url = "https://s.yimg.com/lg/logos/INE002A01018/light/abcdef.png"
    calls = []

    def download(url, **options):
        calls.append(url)
        body = json.dumps({"quoteResponse": {"result": [{
            "symbol": "RELIANCE.NS", "exchange": "NSI", "currency": "INR", "companyLogoUrl": logo_url,
        }]}})
        return (
            '<script data-sveltekit-fetched data-url="https://query1.finance.yahoo.com/v7/finance/quote?symbols=RELIANCE.NS">'
            + json.dumps({"status": 200, "body": body}) + "</script>"
        ).encode()

    monkeypatch.setattr("wealthfolio_api.market_provider.download", download)
    monkeypatch.setattr("wealthfolio_api.market_provider.json_data", read)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        asset = http.post(API + "/assets", headers=HEADERS, json={
            "symbol": "RELIANCE", "currency": "INR", "kind": "EQUITY", "venue": "XNSE",
        }).json()
        assert http.post(API + "/market-data/sync", json={}, headers=HEADERS).status_code == 202
        assert execute(app.state.store, SimpleNamespace(fixture=None, action="refresh"))["state"] == "complete"
        point = http.get(API + "/market-data/latest").json()["points"]["price:" + asset["id"]]
        assert (point["value"], point["source"]) == ("1234.5", "yahoo-finance")
        stored = app.state.store.assets.document(asset["id"]).get().to_dict()
        assert stored["yahoo_quote"]["companyLogoUrl"] == logo_url
        assert http.post(API + "/market-data/sync", json={}, headers=HEADERS).status_code == 202
        assert execute(app.state.store, SimpleNamespace(fixture=None, action="refresh"))["state"] == "complete"
        assert calls == ["https://finance.yahoo.com/quote/RELIANCE.NS/"]


def test_default_mfapi_refresh_and_backfill_on_emulator(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wf-mfapi-" + uuid4().hex[:8])
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    monkeypatch.delenv("WEALTHFOLIO_NAV_PROVIDER", raising=False)
    calls = []

    def read(url, params=None, headers=None, limit=2_000_000):
        calls.append(url)
        if url.endswith("/125497/latest"):
            return json.dumps({"status": "SUCCESS", "meta": {"scheme_code": 125497}, "data": [
                {"nav": "892.45600", "date": "26-10-2024"},
                {"nav": "900.00", "date": "25-10-2024"},
            ]}).encode()
        if url.endswith("/222222/latest"):
            raise OSError("Simulated unavailable scheme")
        assert url == "https://api.mfapi.in/mf/125497"
        assert params is None
        return json.dumps({
            "status": "SUCCESS", "meta": {"scheme_code": 125497}, "data": [
                {"date": "04-10-2024", "nav": "34.0"},
                {"date": "03-10-2024", "nav": "30.20000"},
                {"date": "02-10-2024", "nav": None},
                {"date": "01-10-2024", "nav": "27.10000"},
            ],
        }).encode()

    monkeypatch.setattr("wealthfolio_api.market_provider.download", read)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        for scheme in ("125497", "222222"):
            instrument = http.post(API + "/assets", headers=HEADERS, json={
                "symbol": scheme, "currency": "INR", "kind": "MUTUAL_FUND",
            }).json()
            if scheme == "125497":
                key = "price:" + instrument["id"]
        assert http.post(API + "/market-data/sync", headers=HEADERS, json={}).status_code == 202
        result = execute(app.state.store, SimpleNamespace(fixture=None, action="refresh"))
        assert result["state"] == "partial" and result["sources"] == {"mfapi": 1}
        latest = http.get(API + "/market-data/latest").json()["points"]
        assert list(latest) == [key]
        assert (latest[key]["value"], latest[key]["source"], latest[key]["day"]) == (
            "892.456", "mfapi", "2024-10-26",
        )
        start, end = date(2024, 10, 1), date(2024, 10, 3)
        args = SimpleNamespace(fixture=None, action="backfill", key=key, start=start, end=end)
        assert execute(app.state.store, args)["state"] == "complete"
        history = http.get(API + "/market-data/history", params={
            "key": key, "start": start, "end": end,
        }).json()
        assert [(row["day"], row["value"], row["source"]) for row in history] == [
            ("2024-10-01", "27.1", "mfapi"), ("2024-10-03", "30.2", "mfapi"),
        ]
    assert calls == [
        "https://api.mfapi.in/mf/125497/latest",
        "https://api.mfapi.in/mf/222222/latest",
        "https://api.mfapi.in/mf/125497",
    ]
