import json
from pathlib import Path
from time import time
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from google.auth import jwt
from google.auth.crypt.es256 import ES256Signer

from wealthfolio_api import auth
from wealthfolio_api.main import create_app
from wealthfolio_api.models import Settings

ORIGIN = "https://wealthfolio.example"
AUDIENCE = "/iap/audience"


def test_AC_OWNER_10_production_gate_covers_api_and_shell(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    signer = ES256Signer(key, key_id="example")
    pem = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    certs = SimpleNamespace(status=200, data=json.dumps({"example": pem.decode()}).encode())
    monkeypatch.setattr(auth, "fetch_iap_certs", lambda _url, **_kwargs: certs)
    config = auth.AccessConfig("production", "wealthfolio-test", ORIGIN, "owner", AUDIENCE)
    app = create_app(config=config, dist=Path("/nonexistent-wave1-dist"))
    store = Mock()
    app.state.store = store
    http = TestClient(app, base_url=ORIGIN)

    def assertion(subject="owner", audience=AUDIENCE, expired=False):
        now = int(time())
        token = jwt.encode(signer, {
            "sub": subject, "iss": auth.IAP_ISSUER, "aud": audience,
            "iat": now - 120, "exp": now - 60 if expired else now + 60,
        })
        return {auth.IAP_HEADER: token.decode()}

    assert http.get("/accounts").status_code == 401
    assert http.get("/api/v1/accounts").status_code == 401
    account_url = f"/api/v1/accounts/{uuid4()}"
    assert http.get(account_url).status_code == 401
    assert http.get(account_url, headers=assertion(subject="someone-else")).status_code == 403
    assert http.get("/api/v1/settings", headers=assertion(expired=True)).status_code == 401
    assert http.get("/api/v1/settings", headers=assertion(audience="/other/app")).status_code == 401
    assert http.get("/api/v1/accounts", headers=assertion(subject="someone-else")).status_code == 403
    assert http.put(
        "/api/v1/settings",
        json={"baseCurrency": "INR", "timezone": "Asia/Kolkata"},
        headers={**assertion(), "Origin": "https://untrusted.example"},
    ).status_code == 403
    assert store.mock_calls == []
    # An authorized request reaches routing and receives a normal resource 404.
    assert http.get("/assets/missing.js", headers=assertion()).status_code == 404
    store.get_settings.return_value = Settings(base_currency="INR", timezone="Asia/Kolkata")
    response = http.get("/api/v1/settings", headers=assertion())
    assert response.status_code == 200
    assert response.json() == {"baseCurrency": "INR", "timezone": "Asia/Kolkata"}
    store.get_settings.assert_called_once_with()


def test_emulator_is_required_locally_and_rejected_in_production(monkeypatch):
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", "demo-wealthfolio")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", "http://127.0.0.1:8000")
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "storage.example:8080")
    with pytest.raises(ValueError, match="emulator"):
        auth.AccessConfig.from_env()

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "127.0.0.1:8080")
    config = auth.AccessConfig.from_env()
    http = TestClient(create_app(config=config), base_url=config.origin)
    assert http.get("/api/v1/accounts").status_code == 403

    monkeypatch.setenv("WEALTHFOLIO_MODE", "production")
    with pytest.raises(ValueError, match="emulator"):
        auth.AccessConfig.from_env()
