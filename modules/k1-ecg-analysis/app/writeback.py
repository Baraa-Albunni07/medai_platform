"""The analysis as FHIR resources, written in one transaction.

- Device: the model build (name, ONNX checksum prefix as version).
- Observation per finding (six): the model's probability, the authors'
  threshold and positive / negative, coded in SNOMED CT; derived from the ECG.
- Observation "heart rate" (LOINC 8867-4): measured by code from the R peaks,
  not by the model, with the RR variation; derived from the ECG.
- DiagnosticReport: status "preliminary" until a doctor releases it (the
  platform backend does that); a German conclusion with the positive findings,
  the measured rate and the hints, and a JSON attachment with everything the
  UI shows (probabilities, rhythm, hints, occlusion evidence).
- Provenance: the model as author, the doctor who asked as enterer, the ECG
  and the model weights as sources.

Everything is stored or nothing. The report's `result` lists only these
Observations, never the ECG itself: the ECG's original report (PTB-XL) is the
one that points at the recording.
"""

from __future__ import annotations

import base64
import json
import re
import uuid
from datetime import UTC, datetime

from app.analysis import Analysis, evidence_dicts, rhythm_dict
from app.model import ModelInfo

SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
FINDING_SYSTEM = "urn:medai:k1:finding"  # the model's own labels, plus "threshold"
OBSERVATION_CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
INTERPRETATION = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"
DATA_ABSENT = "http://terminology.hl7.org/CodeSystem/data-absent-reason"
PROVENANCE_ROLE = "http://terminology.hl7.org/CodeSystem/provenance-participant-type"
DATA_OPERATION = "http://terminology.hl7.org/CodeSystem/v3-DataOperation"
EC = {
    "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
    "code": "EC",
    "display": "Electrocardiac (e.g., EKG, EEC, Holter)",
}
REPORT_CATEGORY = {
    "system": "urn:medai:report-category",
    "code": "ai-ecg-analysis",
    "display": "KI-EKG-Analyse",
}
STRUCTURE_FORMAT = "application/vnd.medai.k1-analysis+json; version=1"

# SNOMED CT codes as mapped by the PhysioNet/CinC Challenge 2021
# (github.com/physionetchallenges/evaluation-2021, dx_mapping_scored.csv)
SNOMED_CODES = {
    "1dAVb": "270492004",
    "RBBB": "59118001",
    "LBBB": "164909002",
    "SB": "426177001",
    "AF": "164889003",
    "ST": "427084000",
}
CAUTION = "KI-Ergebnis, vorläufig: ärztlich zu prüfen. Forschungsprototyp, kein Medizinprodukt."
RATE_METHOD = "R-Zacken-Erkennung (Signalverarbeitung, kein KI-Modell)"


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def device_id(info: ModelInfo) -> str:
    return "medai-k1-" + re.sub(r"[^A-Za-z0-9\-.]", "-", info.version)[:50]


def _percent(value: float, digits: int = 0) -> str:
    return f"{value * 100:.{digits}f}".replace(".", ",") + " %"


def structure(
    result: Analysis, info: ModelInfo, ecg_ref: str, seconds: float, rate: float, requested_by: dict
) -> dict:
    """Everything the UI shows, as stored in the JSON attachment."""
    return {
        "version": 1,
        "ecg": ecg_ref,
        "seconds": round(seconds, 2),
        "sampling_rate": rate,
        "model": {
            "name": info.name,
            "version": info.version,
            "citation": info.citation,
            "weights": info.weights,
            "license": info.license,
        },
        "requested_by": requested_by,
        "findings": [{**vars(f), "snomed": SNOMED_CODES[f.code]} for f in result.findings],
        "rhythm": rhythm_dict(result.rhythm),
        "hints": result.hints,
        "evidence": evidence_dicts(result),
    }


def conclusion(result: Analysis) -> str:
    positive = [f for f in result.findings if f.positive]
    lines = ["KI-Analyse (vorläufig, ärztlich zu prüfen)."]
    if positive:
        # with the threshold: "11 %" reads as low unless one sees it is above 5 %
        found = ", ".join(
            f"{f.label} ({_percent(f.probability)}, Schwelle {_percent(f.threshold, 1)})"
            for f in positive
        )
        lines.append(f"Über der Schwelle: {found}.")
    else:
        lines.append("Keiner der sechs Befunde liegt über seiner Schwelle.")
    rate = result.rhythm.heart_rate
    if rate is not None:
        lines.append(f"Gemessene Herzfrequenz {rate:.0f}/min (Code, nicht KI).")
    lines.extend(f"Hinweis: {hint}" for hint in result.hints)
    return " ".join(lines)


def build_device(info: ModelInfo) -> dict:
    device = {
        "resourceType": "Device",
        "id": device_id(info),
        "status": "active",
        "deviceName": [
            {"name": f"{info.name} (MedAI K1 EKG-Analyse)", "type": "user-friendly-name"}
        ],
        "type": {"text": "KI-Modell (neuronales Netz)"},
        "version": [{"value": info.version}],
        "note": [{"text": "Forschungsprototyp, kein Medizinprodukt."}],
    }
    if info.weights:
        device["url"] = info.weights
    return device


def _base(subject: str, ecg_ref: str, effective: str | None, now: datetime) -> dict:
    base = {
        "resourceType": "Observation",
        "status": "preliminary",
        "subject": {"reference": subject},
        "issued": iso(now),
        "derivedFrom": [{"reference": ecg_ref}],
    }
    if effective:
        base["effectiveDateTime"] = effective
    return base


def build_finding(finding, info: ModelInfo, base: dict) -> dict:
    return {
        **base,
        "category": [{"coding": [{"system": OBSERVATION_CATEGORY, "code": "procedure"}]}],
        "code": {
            "coding": [
                {"system": SNOMED, "code": SNOMED_CODES[finding.code]},
                {"system": FINDING_SYSTEM, "code": finding.code},
            ],
            "text": finding.label,
        },
        "valueQuantity": {
            "value": finding.probability,
            "unit": "Wahrscheinlichkeit",
            "system": UCUM,
            "code": "1",
        },
        "interpretation": [
            {
                "coding": [
                    {"system": INTERPRETATION, "code": "POS" if finding.positive else "NEG"}
                ],
                "text": "über der Schwelle" if finding.positive else "unter der Schwelle",
            }
        ],
        "component": [
            {
                "code": {
                    "coding": [{"system": FINDING_SYSTEM, "code": "threshold"}],
                    "text": "Schwelle der Modellautoren",
                },
                "valueQuantity": {"value": finding.threshold, "system": UCUM, "code": "1"},
            }
        ],
        "method": {"text": f"{info.name}, Version {info.version}"},
        "device": {"reference": f"Device/{device_id(info)}", "display": info.name},
        "note": [{"text": CAUTION}],
    }


def build_heart_rate(result: Analysis, base: dict) -> dict:
    rhythm = result.rhythm
    observation = {
        **base,
        "category": [{"coding": [{"system": OBSERVATION_CATEGORY, "code": "procedure"}]}],
        "code": {
            "coding": [{"system": LOINC, "code": "8867-4", "display": "Heart rate"}],
            "text": "Herzfrequenz aus dem EKG",
        },
        "method": {"text": RATE_METHOD},
    }
    if rhythm.heart_rate is None:
        observation["dataAbsentReason"] = {
            "coding": [{"system": DATA_ABSENT, "code": "error"}],
            "text": "nicht messbar",
        }
        return observation
    observation["valueQuantity"] = {
        "value": rhythm.heart_rate,
        "unit": "/min",
        "system": UCUM,
        "code": "/min",
    }
    if rhythm.rr_variation is not None:
        observation["component"] = [
            {
                "code": {
                    "coding": [{"system": FINDING_SYSTEM, "code": "rr-variation"}],
                    "text": "RR-Variation (Standardabweichung / Mittelwert)",
                },
                "valueQuantity": {"value": rhythm.rr_variation, "system": UCUM, "code": "1"},
            }
        ]
    return observation


def build_report(
    result: Analysis,
    data: dict,
    subject: str,
    effective: str | None,
    result_refs: list[str],
    now: datetime,
) -> dict:
    payload = base64.b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8"))
    report = {
        "resourceType": "DiagnosticReport",
        "status": "preliminary",
        "category": [{"coding": [EC]}, {"coding": [REPORT_CATEGORY]}],
        "code": {
            "coding": [{"system": LOINC, "code": "11524-6", "display": "EKG study"}],
            "text": "KI-EKG-Analyse",
        },
        "subject": {"reference": subject},
        "issued": iso(now),
        "result": [{"reference": ref} for ref in result_refs],
        "conclusion": conclusion(result),
        "conclusionCode": [
            {"coding": [{"system": SNOMED, "code": SNOMED_CODES[f.code]}], "text": f.label}
            for f in result.findings
            if f.positive
        ],
        "presentedForm": [
            {
                "contentType": STRUCTURE_FORMAT,
                "data": payload.decode("ascii"),
                "title": "Wahrscheinlichkeiten, Rhythmus, Hinweise und Evidenz",
                "creation": iso(now),
            }
        ],
    }
    if effective:
        report["effectiveDateTime"] = effective
    return report


def build_provenance(
    info: ModelInfo, targets: list[str], ecg_ref: str, requested_by: dict, now: datetime
) -> dict:
    entity = [{"role": "source", "what": {"reference": ecg_ref}}]
    if info.weights:
        entity.append(
            {
                "role": "source",
                "what": {
                    "identifier": {"system": "urn:ietf:rfc:3986", "value": info.weights},
                    "display": f"Modellgewichte: {info.citation or info.name}",
                },
            }
        )
    return {
        "resourceType": "Provenance",
        "target": [{"reference": t} for t in targets],
        "recorded": iso(now),
        "activity": {
            "coding": [{"system": DATA_OPERATION, "code": "CREATE"}],
            "text": "KI-EKG-Analyse erstellt (vorläufig)",
        },
        "agent": [
            {
                "type": {"coding": [{"system": PROVENANCE_ROLE, "code": "author"}]},
                "who": {
                    "reference": f"Device/{device_id(info)}",
                    "display": f"{info.name} {info.version}",
                },
            },
            {
                "type": {"coding": [{"system": PROVENANCE_ROLE, "code": "enterer"}]},
                "who": requested_by,
            },
        ],
        "entity": entity,
    }


def build_transaction(
    result: Analysis,
    info: ModelInfo,
    ecg: dict,
    seconds: float,
    rate: float,
    requested_by: dict,
    now: datetime,
) -> dict:
    """Device (create or update), 7 Observations, DiagnosticReport and
    Provenance; new resources refer to each other by temporary urn:uuid.
    Entry order: Device, findings (model order), heart rate, report, Provenance."""
    ecg_ref = f"Observation/{ecg['id']}"
    subject = ecg["subject"]["reference"]
    effective = ecg.get("effectiveDateTime")
    base = _base(subject, ecg_ref, effective, now)
    observations = [build_finding(f, info, base) for f in result.findings]
    observations.append(build_heart_rate(result, base))
    obs_urls = [f"urn:uuid:{uuid.uuid4()}" for _ in observations]
    report_url = f"urn:uuid:{uuid.uuid4()}"
    data = structure(result, info, ecg_ref, seconds, rate, requested_by)
    device = build_device(info)
    return {
        "resourceType": "Bundle",
        "type": "transaction",
        "entry": [
            {"resource": device, "request": {"method": "PUT", "url": f"Device/{device['id']}"}},
            *(
                {
                    "fullUrl": url,
                    "resource": obs,
                    "request": {"method": "POST", "url": "Observation"},
                }
                for url, obs in zip(obs_urls, observations, strict=True)
            ),
            {
                "fullUrl": report_url,
                "resource": build_report(result, data, subject, effective, obs_urls, now),
                "request": {"method": "POST", "url": "DiagnosticReport"},
            },
            {
                "resource": build_provenance(
                    info, [report_url, *obs_urls], ecg_ref, requested_by, now
                ),
                "request": {"method": "POST", "url": "Provenance"},
            },
        ],
    }
