import os
from dataclasses import dataclass
from functools import lru_cache
from time import monotonic
from ipaddress import ip_address
from urllib.parse import urlsplit

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from requests import Session
from starlette.requests import Request

IAP_HEADER = "x-goog-iap-jwt-assertion"
IAP_CERTS = "https://www.gstatic.com/iap/verify/public_key"
IAP_ISSUER = "https://cloud.google.com/iap"


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class AccessConfig:
    mode: str
    project: str
    origin: str
    owner_subject: str = ""
    iap_audience: str = ""

    @classmethod
    def from_env(cls) -> "AccessConfig":
        config = cls(
            mode=os.getenv("WEALTHFOLIO_MODE", "production"),
            project=os.getenv("WEALTHFOLIO_PROJECT", ""),
            origin=os.getenv("WEALTHFOLIO_ORIGIN", ""),
            owner_subject=os.getenv("WEALTHFOLIO_OWNER_SUBJECT", ""),
            iap_audience=os.getenv("WEALTHFOLIO_IAP_AUDIENCE", ""),
        )
        origin = urlsplit(config.origin)
        if (
            not config.project
            or not origin.hostname
            or origin.username is not None
            or config.origin != f"{origin.scheme}://{origin.netloc}"
        ):
            raise ValueError("Configure a project and an explicit application origin.")

        emulator = os.getenv("FIRESTORE_EMULATOR_HOST")
        if config.mode == "local":
            host, separator, port = (emulator or "").rpartition(":")
            if not (
                separator
                and is_loopback(host.strip("[]"))
                and port.isascii()
                and port.isdecimal()
                and len(port) <= 5
                and 0 < int(port) <= 65535
                and config.project.startswith("demo-")
            ):
                raise ValueError("Local access requires a loopback Firestore emulator and demo project.")
            if origin.scheme != "http" or not is_loopback(origin.hostname):
                raise ValueError("Local access requires a loopback HTTP origin.")
        elif config.mode == "production":
            if emulator is not None:
                raise ValueError("The Firestore emulator is disabled in production.")
            if origin.scheme != "https" or not config.owner_subject or not config.iap_audience:
                raise ValueError("Production requires HTTPS, an owner subject, and an IAP audience.")
        else:
            raise ValueError("WEALTHFOLIO_MODE must be local or production.")
        return config


@lru_cache(maxsize=1)
def cached_iap_certs(_minute: int):
    with Session() as session:
        response = GoogleRequest(session=session)(IAP_CERTS, timeout=3)
        if response.status != 200:
            raise GoogleAuthError("IAP signing keys are unavailable.")
        return response


def fetch_iap_certs(_url: str, **_kwargs):
    return cached_iap_certs(int(monotonic() // 60))


def authorize(request: Request, config: AccessConfig) -> int | None:
    if config.mode == "local":
        server = request.scope.get("server")
        if (
            not request.client or not is_loopback(request.client.host)
            or not server or not is_loopback(server[0])
            or request.headers.get("host") != urlsplit(config.origin).netloc
        ):
            return 403
        return None

    assertion = request.headers.get(IAP_HEADER)
    if not assertion:
        return 401
    try:
        claims = id_token.verify_token(
            assertion, fetch_iap_certs, audience=config.iap_audience, certs_url=IAP_CERTS
        )
    except (GoogleAuthError, ValueError):
        return 401
    if claims.get("iss") != IAP_ISSUER:
        return 401
    return None if claims.get("sub") == config.owner_subject else 403
