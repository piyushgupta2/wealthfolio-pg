import json
import os
import sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.imports import main
from wealthfolio_api.legacy_sqlite import file_hash
from wealthfolio_api.main import create_app

ORIGIN = "http://127.0.0.1:8000"
HEADERS = {"Origin": ORIGIN}
BASE = "/api/v1"
CSV_HEADER = "date,type,symbol,instrumentType,quantity,unit_price,currency,fee,amount,comment,fxRate,subtype\n"


@pytest.fixture
def ledger_app(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    project = "demo-wf-ledger-" + uuid4().hex[:8]
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", project)
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as client:
        yield client, app.state.store, project


def account(http, name):
    id = str(uuid4())
    response = http.post(BASE + "/accounts", headers=HEADERS, json={
        "id": id, "name": name, "accountType": "SECURITIES", "currency": "USD",
        "trackingMode": "TRANSACTIONS",
    })
    assert response.status_code == 201, response.text
    return id


def test_bundled_import_example_and_retry(ledger_app):
    http, _, _ = ledger_app
    dest = account(http, "Example account")
    assert http.put(BASE + "/settings", headers=HEADERS,
                    json={"baseCurrency": "INR", "timezone": "Asia/Kolkata"}).status_code == 200
    content = (Path(__file__).resolve().parents[3] / "apps/frontend/src/assets/sample-import.csv").read_text()
    body = {"accountId": dest, "content": content}
    preview = http.post(BASE + "/activities/import/preview", headers=HEADERS, json=body)
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert len(data["rows"]) == 2 and all(row["error"] is None for row in data["rows"])
    payload = body | {"digest": data["digest"]}
    result = http.post(BASE + "/activities/import", headers=HEADERS, json=payload)
    assert result.status_code == 200 and result.json()["committed"] == 2
    retry = http.post(BASE + "/activities/import", headers=HEADERS, json=payload)
    assert retry.status_code == 200 and retry.json()["skipped"] == 2


def test_ledger_crud_csv_replay_and_cursor(ledger_app):
    http, store, _ = ledger_app
    dest = account(http, "Brokerage")
    path = BASE + "/activities"
    listing = {"accountId": dest}
    assert http.put(BASE + "/settings", headers=HEADERS,
                    json={"baseCurrency": "USD", "timezone": "Asia/Kolkata"}).status_code == 200
    asset = http.post(BASE + "/assets", headers=HEADERS, json={
        "symbol": "AAPL", "kind": "EQUITY", "currency": "USD", "venue": "XNAS",
    }).json()
    trade = {
        "operationId": str(uuid4()), "accountId": dest, "activityDate": "2024-01-15",
        "activityType": "BUY", "assetId": asset["id"], "currency": "USD",
        "quantity": "1.00000000000000000000000000001", "unitPrice": "185.50", "fee": "0",
    }
    result = http.post(path, headers=HEADERS, json=trade)
    assert result.status_code == 201, result.text
    assert http.post(path, headers=HEADERS, json=trade).status_code == 200
    buy = http.get(path, params=listing | {"start": "2024-01-15", "end": "2024-01-15", "type": "BUY"}).json()["items"][0]
    assert buy["quantity"] == trade["quantity"] and buy["fee"] == "0" and buy["amount"] == "185.500000000000000000000000001855"

    version = buy["version"]
    update = {key: value for key, value in trade.items() if key != "operationId"}
    assert http.put(f"{path}/{buy['id']}", headers=HEADERS,
                    json=update | {"version": version, "notes": "Corrected"}).status_code == 200
    assert http.put(f"{path}/{buy['id']}", headers=HEADERS,
                    json=update | {"version": version, "notes": "Stale"}).status_code == 409
    assert http.delete(BASE + f"/accounts/{dest}?confirmed=true", headers=HEADERS).status_code == 409

    cash = "2024-04-01,DEPOSIT,,,,,USD,,5000,Same cash row,,\n"
    clean = {"accountId": dest, "content": CSV_HEADER + cash * 50}
    bad = clean | {"content": CSV_HEADER + cash + "2024-04-01,SPLIT,NVDA,EQUITY,,,USD,,3,,,\n"}
    preview_path, commit_path = path + "/import/preview", path + "/import"
    revision = store.workspace.get().get("input_revision")
    failed = http.post(preview_path, headers=HEADERS, json=bad).json()
    assert failed["rows"][1]["error"]
    assert http.post(commit_path, headers=HEADERS, json=bad | {"digest": failed["digest"]}).status_code == 422
    preview = http.post(preview_path, headers=HEADERS, json=clean).json()
    assert http.post(commit_path, headers=HEADERS, json=clean | {"digest": "0" * 64}).status_code == 409
    assert http.post(preview_path, headers=HEADERS,
                     json=clean | {"content": clean["content"] + cash}).status_code == 413
    assert store.workspace.get().get("input_revision") == revision
    capped = http.post(commit_path, headers=HEADERS, json=clean | {"digest": preview["digest"]})
    assert capped.status_code == 200, capped.text
    receipt = capped.json()
    assert receipt["committed"] == len(set(receipt["ids"])) == 50
    assert http.post(commit_path, headers=HEADERS,
                     json=clean | {"digest": preview["digest"]}).json()["skipped"] == 50
    assert store.workspace.get().get("input_revision") == revision + 1

    first = http.get(path, params=listing).json()
    assert len(first["items"]) == 50 and first["nextCursor"]
    second = http.get(path, params=listing | {"cursor": first["nextCursor"]}).json()
    assert [row["id"] for row in second["items"]] == [buy["id"]]
    assert http.get(path, params=listing | {"cursor": first["nextCursor"], "type": "BUY"}).status_code == 422

    deleted = receipt["ids"][0]
    assert http.delete(f"{path}/{deleted}?confirmed=true", headers=HEADERS).status_code == 204
    assert http.post(commit_path, headers=HEADERS,
                     json=clean | {"digest": preview["digest"]}).json()["skipped"] == 50
    assert not store.activities.document(deleted).get().exists
    assert http.put(BASE + f"/accounts/{dest}/archive", headers=HEADERS,
                    json={"isArchived": True}).status_code == 200
    assert not any(row["editable"] for row in http.get(path, params=listing).json()["items"])


def test_ledger_account_delete_race(ledger_app):
    http, store, _ = ledger_app
    dest = account(http, "Race account")
    assert http.put(BASE + "/settings", headers=HEADERS,
                    json={"baseCurrency": "USD", "timezone": "UTC"}).status_code == 200
    operation = str(uuid4())

    def write():
        return http.post(BASE + "/activities", headers=HEADERS, json={
            "operationId": operation, "accountId": dest, "activityDate": "2024-01-15",
            "activityType": "DEPOSIT", "currency": "USD", "amount": "12.50",
        }).status_code

    def delete():
        return http.delete(BASE + f"/accounts/{dest}?confirmed=true", headers=HEADERS).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        write_result, delete_result = pool.submit(write), pool.submit(delete)
        outcome = (write_result.result(), delete_result.result())
    assert outcome[0] in {201, 404, 503} and outcome[1] in {204, 409, 503}
    if store.activities.document(operation).get().exists:
        assert store.accounts.document(dest).get().exists
    # The emulator can time out both contenders. Serial retries must still converge.
    if 503 in outcome:
        assert (write(), delete()) in {(201, 409), (200, 409), (404, 204)}


def synthetic_snapshot(path):
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE accounts (id TEXT PRIMARY KEY, name TEXT, account_type TEXT,
                currency TEXT, tracking_mode TEXT, is_archived INTEGER);
            CREATE TABLE assets (id TEXT PRIMARY KEY, kind TEXT, display_code TEXT, quote_ccy TEXT);
            CREATE TABLE activities (id TEXT PRIMARY KEY, account_id TEXT, asset_id TEXT,
                activity_type TEXT, activity_type_override TEXT, status TEXT, activity_date TEXT,
                settlement_date TEXT, currency TEXT, created_at TEXT, updated_at TEXT,
                quantity TEXT, unit_price TEXT, amount TEXT, fee TEXT, tax TEXT, fx_rate TEXT,
                source_group_id TEXT, source_system TEXT, source_record_id TEXT, notes TEXT, metadata TEXT);
            CREATE TABLE quotes (id TEXT PRIMARY KEY, source TEXT);
            INSERT INTO quotes VALUES ('1', 'MANUAL');
            INSERT INTO accounts VALUES ('legacy-active', 'Source account', 'SECURITIES', 'USD', 'TRANSACTIONS', 0),
                ('legacy-archived', 'Archived source', 'SECURITIES', 'USD', 'TRANSACTIONS', 1);
            INSERT INTO assets VALUES ('source-stock', 'EQUITY', 'AAPL', 'USD');
        """)
        date = "2024-05-04T12:20:00Z"
        data = [
            ("a", "legacy-active", "source-stock", "BUY", None, "POSTED", date, None, "USD",
             date, date, "1.000000000000000000001", "10", None, "0.00", None, None,
             None, None, None, None, None),
            ("b", "legacy-active", "source-stock", "BUY", None, "POSTED", date, None, "USD",
             date, date, "1.000000000000000000001", "10", None, "0.00", None, None,
             None, None, None, None, None),
            ("c", "legacy-active", None, "WITHDRAWAL", "TRANSFER_OUT", "POSTED", date, None, "USD",
             date, date, None, None, "5", None, None, None, "pair", None, None, None, '{"external":false}'),
            ("d", "legacy-archived", None, "TRANSFER_IN", None, "POSTED", date, None, "USD",
             date, date, None, None, "5", None, None, None, "pair", None, None, None, '{"external":false}'),
        ]
        conn.executemany("INSERT INTO activities VALUES (" + ",".join("?" for _ in data[0]) + ")", data)


def test_sqlite_inventory_resume_and_reconcile(ledger_app, tmp_path, capsys):
    _, store, project = ledger_app
    source = tmp_path / "source.db"
    progress = tmp_path / "progress.json"
    synthetic_snapshot(source)
    fingerprint = file_hash(source)
    options = ["--source", str(source), "--project", project, "--workspace-id", "synthetic"]
    assert main(["sqlite", "inventory", *options]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["records"]["activities"] == 4 and report["deferred"]["manual_quotes"] == 1
    assert not list(store.activities.limit(1).stream())
    apply = ["sqlite", "apply", *options, "--checkpoint", str(progress)]
    assert main(apply + ["--write-limit", "8"]) == 0
    assert json.loads(capsys.readouterr().out)["complete"] is False
    assert store.activities.document("a").get().exists
    assert not store.activities.document("b").get().exists
    assert main(apply) == 0
    assert json.loads(capsys.readouterr().out)["complete"] is True
    progress.unlink()
    assert main(apply) == 0
    assert json.loads(capsys.readouterr().out)["writes"] == 0
    assert main(["sqlite", "reconcile", *options]) == 0
    assert json.loads(capsys.readouterr().out)["matched"] is True
    link = store.activities.document("c").get().to_dict()
    assert link["activity_type"] == "WITHDRAWAL" and link["effective_type"] == "TRANSFER_OUT"
    assert link["source_group_id"] == "pair" and not link["editable"]
    assert file_hash(source) == fingerprint
