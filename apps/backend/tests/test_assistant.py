import asyncio
from datetime import date
import os
import sys
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from wealthfolio_api import assistant_routes
from wealthfolio_api.auth import AccessConfig
from wealthfolio_api.main import create_app
from wealthfolio_api.assistant_summary import Summary
from wealthfolio_api.portfolio.rebuild import rebuild


def test_assistant_preview_and_opt_in_mcp_scope(monkeypatch):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    project = "demo-wf-assistant-" + uuid4().hex[:7]
    origin = "http://127.0.0.1:8000"
    monkeypatch.setenv("WEALTHFOLIO_PROJECT", project)
    monkeypatch.setenv("WEALTHFOLIO_MODE", "local")
    monkeypatch.setenv("WEALTHFOLIO_ORIGIN", origin)
    monkeypatch.delenv("WEALTHFOLIO_GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("WEALTHFOLIO_GEMINI_MODEL", raising=False)
    app = create_app(config=AccessConfig.from_env())
    with TestClient(app, base_url=origin, client=("127.0.0.1", 51000)) as http:
        def api(method, path, body=None, status=200):
            result = http.request(method, "/api/v1" + path, headers={"Origin": origin}, json=body)
            assert result.status_code == status, result.text
            return result.json()

        account = str(uuid4())
        api("PUT", "/settings", {"baseCurrency": "USD", "timezone": "UTC"})
        api("POST", "/accounts", {"id": account, "name": "Private account", "accountType": "CASH",
                                  "currency": "USD", "trackingMode": "TRANSACTIONS"}, 201)
        api("POST", "/activities", {"operationId": str(uuid4()), "accountId": account,
                                    "activityDate": "2024-05-06", "activityType": "DEPOSIT",
                                    "currency": "USD", "amount": "1000", "notes": "Private note"}, 201)
        rebuild(app.state.store, date(2024, 5, 6))
        preview_path = "/assistant/preview?topic=account_value"
        local = api("GET", preview_path)
        assert "1000 USD" in local["localAnswer"] and local["model"] is None
        assert local["facts"] == {"as_of": "2024-05-06", "currency": "USD", "account_value": "1000"}

        monkeypatch.setenv("WEALTHFOLIO_GEMINI_API_KEY", "test-only-key")
        monkeypatch.setenv("WEALTHFOLIO_GEMINI_MODEL", "gemini-test")
        calls = []

        def model(key, name, current):
            calls.append((key, name, current.facts))
            return "Synthetic response"

        monkeypatch.setattr(assistant_routes, "generate", model)
        preview = api("GET", preview_path)
        body = {key: preview[key] for key in ("topic", "version", "fingerprint")}
        api("POST", "/assistant/explain", body, 422)
        api("POST", "/assistant/explain", body | {"approved": True, "topic": "net_worth"}, 409)
        assert not calls
        answer = api("POST", "/assistant/explain", body | {"approved": True})
        assert answer["text"] == "Synthetic response"
        assert calls == [("test-only-key", "gemini-test", local["facts"])]

        # The optional SDK runs a real stdio child when installed.
        try:
            from mcp import Client, StdioServerParameters
        except ImportError:
            return

        async def probe():
            server = StdioServerParameters(
                command=sys.executable,
                args=["-m", "wealthfolio_api.mcp_server", "--project", project, "--scope", "portfolio:summary"],
                env={"FIRESTORE_EMULATOR_HOST": os.environ["FIRESTORE_EMULATOR_HOST"]},
            )
            async with Client(server, read_timeout_seconds=10) as client:
                tools = (await client.list_tools()).tools
                assert [tool.name for tool in tools] == ["get_portfolio_summary"]
                assert tools[0].annotations.read_only_hint is True
                allowed = await client.call_tool("get_portfolio_summary", {})
                assert Summary.model_validate(allowed.structured_content).net_worth == "1000"
                assert "Private account" not in str(allowed.structured_content)
                denied = await client.call_tool("get_health_summary", {})
                assert denied.is_error

        asyncio.run(probe())
