"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    fhir_base_url: str
    fhir_timeout_s: float
    cors_origins: list[str]
    # Login (Keycloak): tokens must come from this issuer, be meant for this
    # audience and be signed with a key from the JWKS URL.
    oidc_issuer: str = "http://localhost:8081/realms/medai"
    oidc_audience: str = "medai-api"
    oidc_jwks_url: str = ""
    #: P1 report explainer module (internal API in the Docker network)
    p1_url: str = "http://127.0.0.1:8010"
    #: Generating with a local model can take minutes on the first request.
    p1_timeout_s: float = 660.0
    #: K1 ECG analysis module (internal API in the Docker network)
    k1_url: str = "http://127.0.0.1:8020"
    #: One analysis with occlusion takes a few seconds on a CPU.
    k1_timeout_s: float = 120.0

    @property
    def jwks_url(self) -> str:
        return self.oidc_jwks_url or f"{self.oidc_issuer}/protocol/openid-connect/certs"


def get_settings() -> Settings:
    return Settings(
        # 127.0.0.1, not "localhost": on Windows, httpx tries IPv6 (::1) first and
        # waits ~2 s per request for the refusal, since the port is bound to IPv4 only.
        fhir_base_url=os.environ.get("FHIR_BASE_URL", "http://127.0.0.1:8080/fhir").rstrip("/"),
        fhir_timeout_s=float(os.environ.get("FHIR_TIMEOUT_S", "30")),
        cors_origins=[
            origin.strip()
            for origin in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",")
            if origin.strip()
        ],
        oidc_issuer=os.environ.get("OIDC_ISSUER", "http://localhost:8081/realms/medai").rstrip("/"),
        oidc_audience=os.environ.get("OIDC_AUDIENCE", "medai-api"),
        # Inside docker compose the keys are fetched over the internal address
        # (http://keycloak:8080/...), while the issuer stays the browser address.
        oidc_jwks_url=os.environ.get("OIDC_JWKS_URL", ""),
        p1_url=os.environ.get("P1_URL", "http://127.0.0.1:8010").rstrip("/"),
        p1_timeout_s=float(os.environ.get("P1_TIMEOUT_S", "660")),
        k1_url=os.environ.get("K1_URL", "http://127.0.0.1:8020").rstrip("/"),
        k1_timeout_s=float(os.environ.get("K1_TIMEOUT_S", "120")),
    )
