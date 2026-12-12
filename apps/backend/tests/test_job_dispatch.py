import os
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from google.auth.exceptions import DefaultCredentialsError
from requests import HTTPError

from wealthfolio_api import auth, job_dispatch
from wealthfolio_api.jobs import Job
from wealthfolio_api.main import create_app

ORIGIN = "https://wealthfolio.example"
JOB_RESOURCE = "projects/example-project/locations/asia-south1/jobs/example-job"


@pytest.mark.parametrize(("trigger", "status", "name", "setting"), [
    ("market-data/sync", "market-data/status", "quoteRefresh", "WEALTHFOLIO_CLOUD_RUN_QUOTE_JOB"),
    ("portfolio/rebuild", "portfolio/status", "rebuild", "WEALTHFOLIO_CLOUD_RUN_REBUILD_JOB"),
])
def test_manual_cloud_dispatch(monkeypatch, trigger, status, name, setting):
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Run with a local Firestore emulator.")
    config = auth.AccessConfig("production", "demo-wf-dispatch-" + uuid4().hex[:8],
                               ORIGIN, "owner", "/iap/audience")
    verify_token = Mock(return_value={"iss": auth.IAP_ISSUER, "sub": "owner"})
    monkeypatch.setattr(auth.id_token, "verify_token", verify_token)
    credentials = object()
    default = Mock(side_effect=DefaultCredentialsError("private detail"))
    monkeypatch.setattr(job_dispatch.google.auth, "default", default)
    session_factory = MagicMock()
    monkeypatch.setattr(job_dispatch, "AuthorizedSession", session_factory)
    session = session_factory.return_value.__enter__.return_value
    session.post.return_value.raise_for_status.side_effect = HTTPError("private detail")

    app = create_app(config=config)
    headers = {auth.IAP_HEADER: "synthetic", "Origin": ORIGIN}
    trigger_url = "/api/v1/" + trigger
    status_url = "/api/v1/" + status

    with TestClient(app, base_url=ORIGIN) as http:
        job = Job(app.state.store, name)
        assert http.post(trigger_url, json={}).status_code == 401
        assert http.post(trigger_url, json={}, headers=headers | {"Origin": "https://other.example"}).status_code == 403
        monkeypatch.delenv(setting, raising=False)
        assert http.post(trigger_url, json={}, headers=headers).status_code == 503
        assert http.get(status_url, headers=headers).json()["state"] == "idle"
        default.assert_not_called()

        monkeypatch.setenv(setting, JOB_RESOURCE)
        response = http.post(trigger_url, json={}, headers=headers)
        assert response.status_code == 503
        assert response.json()["message"] == "The background job could not be dispatched."
        assert http.get(status_url, headers=headers).json()["state"] == "failed"
        session.post.assert_not_called()
        default.assert_called_once_with(scopes=["https://www.googleapis.com/auth/cloud-platform"])

        default.side_effect = None
        default.return_value = (credentials, None)
        response = http.post(trigger_url, json={}, headers=headers)
        assert response.status_code == 503
        assert response.json()["message"] == "The background job could not be dispatched."
        assert http.get(status_url, headers=headers).json()["state"] == "failed"
        session_factory.assert_called_once_with(credentials)

        session.post.reset_mock()
        session.post.return_value.raise_for_status.side_effect = None
        for _ in range(2):
            response = http.post(trigger_url, json={}, headers=headers)
            assert response.status_code == 202
            assert response.json() == {"statusUrl": status_url}
            assert http.get(status_url, headers=headers).json()["state"] == "queued"
        session.post.assert_called_once_with("https://run.googleapis.com/v2/" + JOB_RESOURCE + ":run",
                                             json={}, timeout=8)

        token = job.reserve()
        assert token
        assert http.post(trigger_url, json={}, headers=headers).status_code == 202
        assert session.post.call_count == 1
        job.finish(token, completed=1)
        assert http.get(status_url, headers=headers).json()["state"] == "complete"

        def lose_response_after_start(*_args, **_kwargs):
            assert job.reserve()
            raise HTTPError("private detail")

        session.post.side_effect = lose_response_after_start
        assert http.post(trigger_url, json={}, headers=headers).status_code == 503
        assert http.get(status_url, headers=headers).json()["state"] == "running"
