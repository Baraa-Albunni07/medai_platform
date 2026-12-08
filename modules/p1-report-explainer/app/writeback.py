"""The explanation as FHIR resources, written in one transaction.

- DocumentReference: the explanation for the patient. docStatus
  "preliminary" until a doctor releases it (the platform backend does that).
  Two attachments: the plain text, and the sentences with the facts and FHIR
  resources they rely on (JSON), which the UI uses to show the evidence.
- Device: the language model that wrote it (name and exact build).
- Provenance: who and what produced it: the model as author, the doctor who
  asked for it as enterer, and the report, its results and the reference
  table as sources.

All three go to the FHIR server in one transaction: either all are stored or
none.
"""

from __future__ import annotations

import base64
import json
import re
import uuid
from datetime import UTC, datetime

from app.explain import Explanation
from app.facts import FLAG_TEXT, reference_table

CATEGORY = {
    "system": "urn:medai:document-category",
    "code": "patient-explanation",
    "display": "Befund-Erklärung für Patienten",
}
DOC_TYPE = {"system": "http://loinc.org", "code": "34895-3", "display": "Education note"}
PROVENANCE_ROLE = "http://terminology.hl7.org/CodeSystem/provenance-participant-type"
DATA_OPERATION = "http://terminology.hl7.org/CodeSystem/v3-DataOperation"
STRUCTURE_FORMAT = "application/vnd.medai.p1-explanation+json; version=1"


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def device_id(model_name: str) -> str:
    return "medai-p1-" + re.sub(r"[^A-Za-z0-9\-.]", "-", model_name)[:50]


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def structure(explanation: Explanation, language: str, requested_by: dict) -> dict:
    """The sentences with their evidence, as stored in the second attachment."""
    by_id = explanation.facts.by_id()
    return {
        "version": 1,
        "language": language,
        "report": explanation.facts.report,
        "model": {"name": explanation.model.name, "version": explanation.model.version},
        "reference_source": reference_table()["source"]["url"],
        "attempts": explanation.attempts,
        "requested_by": requested_by,
        "facts": [
            {
                "id": f.id,
                "source": f.source,
                "loinc": f.loinc,
                "name": f.name,
                "value": f.shown_value,
                "reference_range": f.range_text,
                "flag": f.flag,
                "flag_text": FLAG_TEXT[f.flag],
            }
            for f in explanation.facts.facts
        ],
        "sentences": [
            {
                "text": s.text,
                "facts": s.sources,
                "sources": [by_id[fid].source for fid in s.sources],
                "origin": s.origin,
            }
            for s in explanation.sentences
        ],
        "removed": [{"text": r.text, "problems": r.problems} for r in explanation.removed],
    }


def build_device(explanation: Explanation) -> dict:
    model = explanation.model
    return {
        "resourceType": "Device",
        "id": device_id(model.name),
        "status": "active",
        "deviceName": [
            {"name": f"{model.name} (MedAI P1 Befund-Erklärer)", "type": "user-friendly-name"}
        ],
        "type": {"text": "KI-Sprachmodell"},
        "version": [{"value": model.version or "unknown"}],
        "note": [{"text": "Forschungsprototyp, kein Medizinprodukt."}],
    }


def build_document(
    explanation: Explanation, title: str, language: str, requested_by: dict, now: datetime
) -> dict:
    text = "\n".join(s.text for s in explanation.sentences)
    data = json.dumps(structure(explanation, language, requested_by), ensure_ascii=False)
    device = explanation.model.name
    return {
        "resourceType": "DocumentReference",
        "status": "current",
        "docStatus": "preliminary",
        "type": {"coding": [DOC_TYPE], "text": "Befund-Erklärung für Patienten"},
        "category": [{"coding": [CATEGORY]}],
        "subject": {"reference": explanation.facts.patient},
        "date": iso(now),
        "author": [{"reference": f"Device/{device_id(device)}", "display": device}],
        "description": f"Erklärung für Patienten: {title}",
        "context": {"related": [{"reference": explanation.facts.report}]},
        "content": [
            {
                "attachment": {
                    "contentType": "text/plain; charset=utf-8",
                    "language": language,
                    "data": _b64(text),
                    "title": f"Erklärung: {title}",
                    "creation": iso(now),
                }
            },
            {
                "attachment": {
                    "contentType": STRUCTURE_FORMAT,
                    "language": language,
                    "data": _b64(data),
                    "title": "Sätze mit ihren Quellen",
                    "creation": iso(now),
                }
            },
        ],
    }


def build_provenance(
    explanation: Explanation, target: str, requested_by: dict, now: datetime
) -> dict:
    device = explanation.model
    sources = [explanation.facts.report, *(f.source for f in explanation.facts.facts)]
    reference_source = reference_table()["source"]
    return {
        "resourceType": "Provenance",
        "target": [{"reference": target}],
        "recorded": iso(now),
        "activity": {"coding": [{"system": DATA_OPERATION, "code": "CREATE"}],
                     "text": "KI-Erklärung für Patienten erstellt (vorläufig)"},
        "agent": [
            {
                "type": {"coding": [{"system": PROVENANCE_ROLE, "code": "author"}]},
                "who": {"reference": f"Device/{device_id(device.name)}",
                        "display": f"{device.name} {device.version}"},
            },
            {
                "type": {"coding": [{"system": PROVENANCE_ROLE, "code": "enterer"}]},
                "who": requested_by,
            },
        ],
        "entity": [
            *({"role": "source", "what": {"reference": ref}} for ref in sources),
            {
                "role": "source",
                "what": {
                    "identifier": {"system": "urn:ietf:rfc:3986", "value": reference_source["url"]},
                    "display": f"Referenzbereiche: {reference_source['title']}",
                },
            },
        ],
    }  # fmt: skip


def build_transaction(
    explanation: Explanation, title: str, language: str, requested_by: dict, now: datetime
) -> dict:
    """Device (create or update), DocumentReference and Provenance, atomically.
    The Provenance points at the new document through its temporary urn:uuid."""
    doc_url = f"urn:uuid:{uuid.uuid4()}"
    device = build_device(explanation)
    return {
        "resourceType": "Bundle",
        "type": "transaction",
        "entry": [
            {"resource": device, "request": {"method": "PUT", "url": f"Device/{device['id']}"}},
            {
                "fullUrl": doc_url,
                "resource": build_document(explanation, title, language, requested_by, now),
                "request": {"method": "POST", "url": "DocumentReference"},
            },
            {
                "resource": build_provenance(explanation, doc_url, requested_by, now),
                "request": {"method": "POST", "url": "Provenance"},
            },
        ],
    }
