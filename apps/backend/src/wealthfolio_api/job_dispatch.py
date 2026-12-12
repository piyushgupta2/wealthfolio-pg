import re

import google.auth
from google.auth.transport.requests import AuthorizedSession
from requests import RequestException

from .ledger import LedgerError


def dispatch(config, job, resource):
    if config.mode != "local" and not re.fullmatch(
        r"projects/[a-zA-Z0-9-]+/locations/[a-z0-9-]+/jobs/[a-z0-9-]+", resource
    ):
        raise LedgerError(503, "Background job dispatch is not configured.")
    token = job.reserve(queue=True)
    if token and config.mode != "local":
        try:
            credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            with AuthorizedSession(credentials) as session:
                response = session.post("https://run.googleapis.com/v2/" + resource + ":run", json={}, timeout=8)
                response.raise_for_status()
        except (google.auth.exceptions.GoogleAuthError, RequestException):
            job.finish(token, failed=1, dispatch_failed=True)
            raise LedgerError(503, "The background job could not be dispatched.") from None
