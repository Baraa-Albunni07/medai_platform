"""The stored resources: preliminary document, model as Device, Provenance."""

import asyncio
import base64
import json
from datetime import UTC, datetime

from app.explain import explain
from app.llm import FakeModel
from app.translate import german
from app.writeback import CATEGORY, STRUCTURE_FORMAT, build_transaction
from tests.conftest import sample_facts

NOW = datetime(2026, 12, 8, 20, 0, tzinfo=UTC)
REQUESTER = {"reference": "Practitioner/medai-user-dr.demo", "display": "Mara Demo"}


def transaction() -> dict:
    explanation = asyncio.run(explain(FakeModel(), sample_facts(), "51990-0"))
    title = "Elektrolyte, Niere, Blutzucker"
    return build_transaction(explanation, german(explanation, title), title, REQUESTER, NOW)


def decode(attachment: dict) -> str:
    return base64.b64decode(attachment["data"]).decode("utf-8")


def test_transaction_writes_device_document_and_provenance():
    device, document, provenance = (e["resource"] for e in transaction()["entry"])
    assert device["resourceType"] == "Device" and device["id"] == "medai-p1-fake"
    assert document["resourceType"] == "DocumentReference"
    assert provenance["resourceType"] == "Provenance"


def test_document_is_preliminary_and_linked_to_the_report():
    entry = transaction()["entry"][1]
    document = entry["resource"]
    assert entry["request"] == {"method": "POST", "url": "DocumentReference"}
    assert document["docStatus"] == "preliminary"
    assert document["category"][0]["coding"][0] == CATEGORY
    assert document["subject"] == {"reference": "Patient/p1"}
    assert document["context"]["related"] == [{"reference": "DiagnosticReport/r1"}]
    assert document["author"][0]["reference"] == "Device/medai-p1-fake"


def test_document_carries_text_and_sentences_with_sources():
    text_part, structure_part = (
        c["attachment"] for c in transaction()["entry"][1]["resource"]["content"]
    )
    text = decode(text_part)
    assert text.startswith("Hier ist eine Erklärung")
    assert text.endswith("mit Ihrer Gesundheit beurteilen.")
    assert structure_part["contentType"] == STRUCTURE_FORMAT
    data = json.loads(decode(structure_part))
    potassium = next(s for s in data["sentences"] if s["facts"] == ["F2"])
    assert potassium["sources"] == ["Observation/o2"]
    assert data["facts"][1]["flag"] == "high"
    assert "oldid=" in data["reference_source"]
    assert data["requested_by"] == REQUESTER


def test_provenance_names_model_requester_and_sources():
    bundle = transaction()
    doc_url = bundle["entry"][1]["fullUrl"]
    provenance = bundle["entry"][2]["resource"]
    assert doc_url.startswith("urn:uuid:")
    assert provenance["target"] == [{"reference": doc_url}]
    roles = {a["type"]["coding"][0]["code"]: a["who"] for a in provenance["agent"]}
    assert roles["author"]["reference"] == "Device/medai-p1-fake"
    assert roles["enterer"] == REQUESTER
    sources = [e["what"].get("reference") for e in provenance["entity"]]
    assert sources[:2] == ["DiagnosticReport/r1", "Observation/o1"]
    assert "Referenzbereiche" in provenance["entity"][-1]["what"]["display"]
