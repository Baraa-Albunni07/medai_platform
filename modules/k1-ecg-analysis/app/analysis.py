"""One ECG through the whole pipeline: model, measured rhythm, cross-check,
and (optionally) the occlusion analysis. Pure: no FHIR, no HTTP."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.model import LABEL_TEXT, Model
from app.occlusion import Occlusion, occlude
from app.rhythm import Rhythm, cross_check, measure_rhythm
from app.signal import Ecg, model_input


@dataclass(frozen=True)
class Finding:
    code: str
    label: str
    probability: float
    threshold: float
    positive: bool  # probability > threshold, as in the authors' evaluation


@dataclass(frozen=True)
class Analysis:
    findings: list[Finding]
    rhythm: Rhythm
    hints: list[str]
    occlusion: Occlusion | None
    leads: list[str]  # lead order of the occlusion arrays (the model's)


def analyse_ecg(model: Model, ecg: Ecg, explain: bool = True) -> Analysis:
    info = model.info
    x = model_input(ecg, info.leads, info.sampling_rate, info.length)
    occlusion = occlude(model, x, ecg.seconds) if explain else None
    probabilities = occlusion.base if occlusion is not None else model.predict(x[None])[0]
    findings = [
        Finding(
            code=code,
            label=LABEL_TEXT[code],
            probability=round(float(p), 4),
            threshold=threshold,
            positive=bool(p > threshold),
        )
        for code, p, threshold in zip(
            info.labels, np.asarray(probabilities), info.thresholds, strict=True
        )
    ]
    rhythm = measure_rhythm(ecg)
    hints = cross_check(rhythm, {f.code: f.positive for f in findings})
    return Analysis(findings, rhythm, hints, occlusion, list(info.leads))


# Display order of the leads (the model's input order differs: aVL, aVF, aVR)
DISPLAY_LEADS = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def rhythm_dict(rhythm: Rhythm) -> dict:
    return {
        "heart_rate": rhythm.heart_rate,
        "rr_variation": rhythm.rr_variation,
        "beats": len(rhythm.r_peaks),
        "r_peaks": rhythm.r_peaks,
        "rr_ms": rhythm.rr_ms,
    }


def evidence_dicts(result: Analysis) -> list[dict]:
    """Per finding: drop per lead and per lead and segment, in display order."""
    occ = result.occlusion
    if occ is None:
        return []
    index = [result.leads.index(name) for name in DISPLAY_LEADS]
    return [
        {
            "code": finding.code,
            "leads": [
                {"lead": name, "drop": round(float(occ.leads[i, k]), 4)}
                for name, i in zip(DISPLAY_LEADS, index, strict=True)
            ],
            "segment_seconds": occ.segment_seconds,
            "segments": [[round(float(v), 4) for v in occ.segments[i, :, k]] for i in index],
        }
        for k, finding in enumerate(result.findings)
    ]
