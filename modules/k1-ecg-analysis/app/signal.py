"""From a FHIR ECG Observation to the model's input.

The ECG is stored as an Observation with one component per lead, each with
the raw samples as SampledData (value in mV = origin + sample * factor).

The model of Ribeiro et al. expects 4096 samples at 400 Hz per lead, values
in mV, zero-padded on both sides, leads in the order I, II, III, aVL, aVF,
aVR, V1-V6 (checked against the authors' own predictions, see convert/).
No filtering: the model was trained on unfiltered tracings with baseline
offsets, and PTB-XL recordings are given to it the same way.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

import numpy as np
from scipy.signal import resample_poly

from app.fhir import Resource

ECG_CODE = ("http://loinc.org", "11524-6")
# MDC codes (ISO/IEEE 11073-10101) of the 12 leads; the component text is
# used when the code is missing.
MDC_LEADS = {
    "131329": "I",
    "131330": "II",
    "131389": "III",
    "131390": "aVR",
    "131391": "aVL",
    "131392": "aVF",
    "131331": "V1",
    "131332": "V2",
    "131333": "V3",
    "131334": "V4",
    "131335": "V5",
    "131336": "V6",
}
LEAD_NAMES = set(MDC_LEADS.values())


class EcgDataError(ValueError):
    """The Observation is not a readable 12-lead ECG."""


@dataclass(frozen=True)
class Ecg:
    leads: dict[str, np.ndarray]  # lead name -> samples in mV
    rate: float  # Hz

    @property
    def seconds(self) -> float:
        return len(next(iter(self.leads.values()))) / self.rate


def is_ecg(observation: Resource) -> bool:
    return any(
        (c.get("system"), c.get("code")) == ECG_CODE
        for c in (observation.get("code") or {}).get("coding") or []
    )


def _lead_name(component: Resource) -> str | None:
    concept = component.get("code") or {}
    for coding in concept.get("coding") or []:
        if coding.get("code") in MDC_LEADS:
            return MDC_LEADS[coding["code"]]
    text = (concept.get("text") or "").strip()
    for name in LEAD_NAMES:
        if text.lower() == name.lower():
            return name
    return None


def read_ecg(observation: Resource) -> Ecg:
    """The 12 leads in mV with their sampling rate; EcgDataError if the
    Observation is no 12-lead ECG or the leads do not fit together."""
    if not is_ecg(observation):
        raise EcgDataError("Observation ist kein EKG (LOINC 11524-6)")
    leads: dict[str, np.ndarray] = {}
    periods = set()
    for component in observation.get("component") or []:
        sampled = component.get("valueSampledData")
        name = _lead_name(component)
        if not sampled or name is None:
            continue
        if int(sampled.get("dimensions", 1)) != 1:
            raise EcgDataError(f"Ableitung {name}: mehr als eine Dimension")
        try:
            raw = np.array([float(v) for v in str(sampled["data"]).split()], dtype=np.float64)
            period_ms = float(sampled["period"])
        except (KeyError, ValueError) as err:  # "E", "L", "U" markers or missing fields
            raise EcgDataError(f"Ableitung {name}: Messwerte nicht lesbar") from err
        origin = float((sampled.get("origin") or {}).get("value") or 0)
        factor = float(sampled.get("factor") or 1)
        leads[name] = origin + raw * factor
        periods.add(period_ms)
    missing = LEAD_NAMES - set(leads)
    if missing:
        raise EcgDataError(f"Ableitungen fehlen: {', '.join(sorted(missing))}")
    if len(periods) != 1:
        raise EcgDataError("Ableitungen mit verschiedener Abtastrate")
    lengths = {len(v) for v in leads.values()}
    if len(lengths) != 1:
        raise EcgDataError("Ableitungen verschieden lang")
    return Ecg(leads=leads, rate=1000 / periods.pop())


def model_input(ecg: Ecg, order: list[str], rate: int = 400, length: int = 4096) -> np.ndarray:
    """(length, 12) float32: resampled to `rate`, zero-padded on both sides
    (or cut in the middle if longer), leads in `order`."""
    ratio = Fraction(rate) / Fraction(ecg.rate).limit_denominator(1000)
    channels = []
    for name in order:
        signal = ecg.leads[name]
        if ratio != 1:
            signal = resample_poly(signal, ratio.numerator, ratio.denominator)
        channels.append(signal)
    stacked = np.stack(channels, axis=1)
    n = stacked.shape[0]
    if n >= length:
        start = (n - length) // 2
        return stacked[start : start + length].astype(np.float32)
    before = (length - n) // 2
    padded = np.zeros((length, len(order)), dtype=np.float32)
    padded[before : before + n] = stacked
    return padded
