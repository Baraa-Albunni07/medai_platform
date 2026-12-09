"""Shared test data: a synthetic 12-lead ECG Observation as the import writes it."""

from __future__ import annotations

import numpy as np

LEADS = [
    ("131329", "I"),
    ("131330", "II"),
    ("131389", "III"),
    ("131390", "aVR"),
    ("131391", "aVL"),
    ("131392", "aVF"),
    ("131331", "V1"),
    ("131332", "V2"),
    ("131333", "V3"),
    ("131334", "V4"),
    ("131335", "V5"),
    ("131336", "V6"),
]


def lead_signal(index: int, n: int = 5000, rate: int = 500) -> np.ndarray:
    """Raw units (1000 per mV): lead k carries a k-dependent constant plus
    narrow spikes every 0.8 s, so leads can be told apart after resampling."""
    t = np.arange(n) / rate
    spikes = sum(np.exp(-(((t - s) / 0.01) ** 2)) for s in np.arange(0.4, n / rate, 0.8))
    return np.round(100 * index + 1000 * spikes).astype(int)


def ecg_observation(oid: str = "e1", pid: str = "p1", n: int = 5000, period: float = 2.0) -> dict:
    return {
        "resourceType": "Observation",
        "id": oid,
        "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": "11524-6"}]},
        "subject": {"reference": f"Patient/{pid}"},
        "component": [
            {
                "code": {
                    "coding": [{"system": "urn:oid:2.16.840.1.113883.6.24", "code": code}],
                    "text": name,
                },
                "valueSampledData": {
                    "origin": {"value": 0, "unit": "mV"},
                    "period": period,
                    "factor": 0.001,
                    "dimensions": 1,
                    "data": " ".join(str(v) for v in lead_signal(i, n, round(1000 / period))),
                },
            }
            for i, (code, name) in enumerate(LEADS)
        ],
    }
