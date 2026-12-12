import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.main import create_app

ORIGIN = "http://127.0.0.1:8000"
HEADERS = {"Origin": ORIGIN}


@pytest.fixture
def emulator_app(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Set FIRESTORE_EMULATOR_HOST to run the Firestore integration check.")
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", f"demo-wf-test-{uuid4().hex[:8]}")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", ORIGIN)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 51000)) as http:
        yield http, app.state.store.workspace


def test_workspace_writes_use_the_emulator_and_protect_dependents(emulator_app):
    http, workspace = emulator_app
    accounts_url = "/api/v1/accounts"
    settings_url = "/api/v1/settings"
    payload = {
        "id": str(uuid4()),
        "name": "Brokerage",
        "accountType": "SECURITIES",
        "currency": "USD",
        "trackingMode": "TRANSACTIONS",
    }
    account_url = f"{accounts_url}/{payload['id']}"
    assert http.get(accounts_url).json() == {"items": [], "nextCursor": None}
    assert http.get(settings_url).json() == {"baseCurrency": None, "timezone": None}
    missing = http.get(account_url)
    assert missing.status_code == 404
    assert missing.json()["code"] == "account_not_found"
    assert http.get(accounts_url + "/invalid").status_code == 422
    assert not workspace.get().exists

    created = http.post(accounts_url, json=payload, headers=HEADERS)
    assert created.status_code == 201, created.text
    assert http.get(account_url).json() == created.json()
    assert http.post(accounts_url, json=payload, headers=HEADERS).status_code == 200
    assert workspace.get().get("input_revision") == 1

    invalid = http.put(
        account_url, json={**{k: v for k, v in payload.items() if k != "id"}, "name": " "},
        headers=HEADERS,
    )
    assert "name" in invalid.json()["fieldErrors"]
    assert http.get(accounts_url).json()["items"] == [created.json()]

    assert http.put(
        account_url + "/archive", json={"isArchived": True}, headers=HEADERS,
    ).json()["isArchived"] is True
    assert http.get(accounts_url).json()["items"] == []
    assert http.get(account_url).json() == created.json() | {"isArchived": True}
    assert http.get(accounts_url + "?archived=true").json()["items"][0]["id"] == payload["id"]
    assert http.put(
        account_url + "/archive", json={"isArchived": False}, headers=HEADERS,
    ).json()["isArchived"] is False

    preferences = {"baseCurrency": "INR", "timezone": "Asia/Kolkata"}
    assert http.put(settings_url, json=preferences, headers=HEADERS).json() == preferences
    invalid = http.put(
        settings_url, json={"baseCurrency": "ZZZ", "timezone": "Not/A_Zone"}, headers=HEADERS,
    )
    assert invalid.status_code == 422
    assert set(invalid.json()["fieldErrors"]) == {"baseCurrency", "timezone"}
    assert http.get(settings_url).json() == preferences
    assert http.get(accounts_url).json()["items"][0]["currency"] == "USD"

    dependent = workspace.collection("activities").document("dependent")
    dependent.set({"account_id": payload["id"]})
    assert http.delete(account_url, headers=HEADERS).status_code == 422
    assert http.delete(account_url + "?confirmed=true", headers=HEADERS).status_code == 409
    assert dependent.get().exists
    assert http.get(accounts_url).json()["items"][0]["id"] == payload["id"]
    assert workspace.get().get("input_revision") == 4
    dependent.delete()
    assert http.delete(account_url + "?confirmed=true", headers=HEADERS).status_code == 204
    assert http.delete(account_url + "?confirmed=true", headers=HEADERS).status_code == 204
    assert not http.get(accounts_url).json()["items"]
    assert http.get(account_url).status_code == 404
    assert workspace.get().get("input_revision") == 5
