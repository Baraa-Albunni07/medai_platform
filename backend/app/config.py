"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    fhir_base_url: str
    fhir_timeout_s: float
    cors_origins: list[str]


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
    )
