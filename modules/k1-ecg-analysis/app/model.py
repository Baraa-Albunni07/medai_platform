"""The ECG classifier behind a small interface, so tests and CI can use a fake.

OnnxModel runs the model of Ribeiro et al. (2020), converted by convert/ and
described by model.json next to it (labels, thresholds, input format).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np

LABELS = ["1dAVb", "RBBB", "LBBB", "SB", "AF", "ST"]
# German names for the record
LABEL_TEXT = {
    "1dAVb": "AV-Block I°",
    "RBBB": "Rechtsschenkelblock",
    "LBBB": "Linksschenkelblock",
    "SB": "Sinusbradykardie",
    "AF": "Vorhofflimmern",
    "ST": "Sinustachykardie",
}


class ModelUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class ModelInfo:
    name: str
    version: str  # first 12 hex digits of the ONNX file's SHA-256
    labels: list[str]
    thresholds: list[float]
    leads: list[str]
    sampling_rate: int
    length: int
    citation: str = ""
    weights: str = ""
    license: str = ""
    extra: dict = field(default_factory=dict)


class Model(Protocol):
    info: ModelInfo

    def predict(self, batch: np.ndarray) -> np.ndarray:
        """(n, length, 12) float32 -> (n, 6) probabilities."""
        ...


class OnnxModel:
    def __init__(self, model_dir: str):
        directory = Path(model_dir)
        meta_path, onnx_path = directory / "model.json", directory / "ribeiro2020.onnx"
        if not meta_path.exists() or not onnx_path.exists():
            raise ModelUnavailableError(
                f"Modell fehlt in {directory}: einmalig "
                "'docker compose --profile tools run --rm k1-model' ausführen"
            )
        import onnxruntime as ort  # imported here: tests with the fake need no runtime

        # opt out of usage events (ORT may still log that it keeps no device ID)
        ort.disable_telemetry_events()
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta["labels"] != LABELS:
            raise ModelUnavailableError(f"unerwartete Klassen {meta['labels']}")
        self._session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name
        self.info = ModelInfo(
            name=meta["name"],
            version=meta["onnx_sha256"][:12],
            labels=meta["labels"],
            thresholds=[float(t) for t in meta["thresholds"]],
            leads=meta["input"]["leads"],
            sampling_rate=int(meta["input"]["sampling_rate_hz"]),
            length=int(meta["input"]["shape"][1]),
            citation=meta.get("citation", ""),
            weights=meta.get("weights", ""),
            license=meta.get("license", ""),
            extra={
                "training_data": meta.get("training_data"),
                "onnx_sha256": meta["onnx_sha256"],
                "max_abs_difference_authors_test_set": meta.get(
                    "max_abs_difference_authors_test_set"
                ),
            },
        )

    def predict(self, batch: np.ndarray) -> np.ndarray:
        return self._session.run(None, {self._input: batch.astype(np.float32)})[0]


class FakeModel:
    """Deterministic stand-in for tests and CI (no model download): the
    probability of each class follows a simple, documented rule on the input,
    so tests can check the plumbing, not medicine."""

    def __init__(self) -> None:
        self.info = ModelInfo(
            name="fake",
            version="fake",
            labels=LABELS,
            thresholds=[0.5] * 6,
            leads=["I", "II", "III", "aVL", "aVF", "aVR", "V1", "V2", "V3", "V4", "V5", "V6"],
            sampling_rate=400,
            length=4096,
        )

    def predict(self, batch: np.ndarray) -> np.ndarray:
        # class k: mean absolute amplitude of lead k, squashed to 0..1
        amplitude = np.abs(batch[:, :, :6]).mean(axis=1)
        return (amplitude / (1 + amplitude)).astype(np.float32)


class Unavailable:
    """Placeholder while the model files are missing; every use reports why."""

    def __init__(self, reason: str):
        self.reason = reason

    @property
    def info(self) -> ModelInfo:
        raise ModelUnavailableError(self.reason)

    def predict(self, batch: np.ndarray) -> np.ndarray:
        raise ModelUnavailableError(self.reason)
