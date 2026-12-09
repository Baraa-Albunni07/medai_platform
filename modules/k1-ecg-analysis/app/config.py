"""Runtime configuration, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

Provider = Literal["onnx", "fake"]


@dataclass(frozen=True)
class Settings:
    fhir_base_url: str
    #: "onnx": the converted model of Ribeiro et al. (ONNX Runtime, CPU);
    #: "fake": a deterministic stand-in for tests and CI.
    provider: Provider
    #: Directory with ribeiro2020.onnx and model.json (written by convert/)
    model_dir: str


def get_settings() -> Settings:
    provider = os.environ.get("K1_PROVIDER", "onnx")
    if provider not in ("onnx", "fake"):
        raise ValueError(f"K1_PROVIDER must be 'onnx' or 'fake', not {provider!r}")
    return Settings(
        fhir_base_url=os.environ.get("FHIR_BASE_URL", "http://127.0.0.1:8080/fhir").rstrip("/"),
        provider=provider,  # type: ignore[arg-type]
        model_dir=os.environ.get("K1_MODEL_DIR", "/models"),
    )
