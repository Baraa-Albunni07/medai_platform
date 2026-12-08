"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

Provider = Literal["ollama", "fake"]


@dataclass(frozen=True)
class Settings:
    fhir_base_url: str
    #: "ollama": a local model served by Ollama (MedGemma); "fake": a
    #: deterministic stand-in for tests and CI, which have no GPU.
    provider: Provider
    ollama_url: str
    model: str
    #: The first request after a while loads the model into the GPU, which can
    #: take several minutes on a laptop with little free memory.
    model_timeout_s: float = 600.0


def get_settings() -> Settings:
    provider = os.environ.get("P1_PROVIDER", "ollama")
    if provider not in ("ollama", "fake"):
        raise ValueError(f"P1_PROVIDER must be 'ollama' or 'fake', not {provider!r}")
    return Settings(
        fhir_base_url=os.environ.get("FHIR_BASE_URL", "http://127.0.0.1:8080/fhir").rstrip("/"),
        provider=provider,  # type: ignore[arg-type]
        ollama_url=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
        model=os.environ.get("P1_MODEL", "medgemma:4b"),
        model_timeout_s=float(os.environ.get("P1_MODEL_TIMEOUT_S", "600")),
    )
