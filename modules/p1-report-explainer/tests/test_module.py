"""The module against a mocked FHIR server and Ollama (no Docker, no GPU)."""

import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import FakeModel, ModelUnavailableError, OllamaModel
from app.main import create_app

FHIR = "http://fhir.test/fhir"
OLLAMA = "http://ollama.test"


def settings(provider: str = "fake") -> Settings:
    return Settings(fhir_base_url=FHIR, provider=provider, ollama_url=OLLAMA, model="medgemma:4b")


def report_bundle(pid: str = "p1") -> dict:
    report = {
        "resourceType": "DiagnosticReport",
        "id": "r1",
        "status": "final",
        "code": {"text": "Basic metabolic panel - Blood"},
        "subject": {"reference": f"Patient/{pid}"},
        "effectiveDateTime": "2026-08-22T13:15:46+00:00",
        "result": [{"reference": "Observation/o1"}, {"reference": "Observation/o2"}],
    }
    glucose = {
        "resourceType": "Observation",
        "id": "o1",
        "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": "2339-0"}],
                 "text": "Glucose [Mass/volume] in Blood"},
        "valueQuantity": {"value": 73.14, "unit": "mg/dL"},
    }  # fmt: skip
    pcr = {
        "resourceType": "Observation",
        "id": "o2",
        "status": "final",
        "code": {"text": "SARS-CoV-2 RNA"},
        "valueCodeableConcept": {"text": "Not detected"},
    }
    return {"resourceType": "Bundle", "entry": [{"resource": r} for r in (report, glucose, pcr)]}


@pytest.fixture
def fhir_mock():
    with respx.mock(base_url=FHIR, assert_all_called=False) as mock:
        yield mock


def test_draft_reads_the_report_and_asks_the_model(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=report_bundle())
    model = FakeModel()
    with TestClient(create_app(settings(), model=model)) as client:
        response = client.post("/v1/drafts", json={"patient_id": "p1", "report_id": "r1"})

    assert response.status_code == 200
    body = response.json()
    assert body["report"] == "DiagnosticReport/r1"
    assert body["model"] == "fake"
    assert [f["source"] for f in body["facts"]] == ["Observation/o1", "Observation/o2"]
    assert body["facts"][0]["value"] == 73.14
    assert body["facts"][1]["value_text"] == "Not detected"
    _, prompt, _ = model.calls[0]
    assert "Glucose [Mass/volume] in Blood: 73.14 mg/dL" in prompt
    assert "SARS-CoV-2 RNA: Not detected" in prompt


def test_report_of_another_patient_is_404(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=report_bundle(pid="p2"))
    with TestClient(create_app(settings(), model=FakeModel())) as client:
        response = client.post("/v1/drafts", json={"patient_id": "p1", "report_id": "r1"})
    assert response.status_code == 404


def test_ids_are_validated():
    with TestClient(create_app(settings(), model=FakeModel())) as client:
        response = client.post("/v1/drafts", json={"patient_id": "../x", "report_id": "r1"})
    assert response.status_code == 422


def test_health_reports_model_status(fhir_mock):
    fhir_mock.get("/metadata").respond(json={"resourceType": "CapabilityStatement"})
    with respx.mock(base_url=OLLAMA) as ollama:
        ollama.get("/api/tags").respond(json={"models": []})
        with TestClient(create_app(settings("ollama"))) as client:
            body = client.get("/health").json()
    assert body["fhir"] == "up"
    assert body["model"]["status"] == "unavailable"
    assert "ollama-pull" in body["model"]["detail"]


def test_ollama_model_sends_deterministic_options_and_schema():
    async def scenario():
        with respx.mock(base_url=OLLAMA) as ollama:
            ollama.get("/api/tags").respond(
                json={"models": [{"name": "medgemma:4b", "digest": "abcdef1234567890"}]}
            )
            chat = ollama.post("/api/chat").respond(
                json={"message": {"role": "assistant", "content": '{"ok": true}'}}
            )
            async with httpx.AsyncClient() as http:
                model = OllamaModel(OLLAMA, "medgemma:4b", http, timeout_s=5)
                info = await model.info()
                answer = await model.generate("sys", "prompt", schema={"type": "object"})
            return info, answer, json.loads(chat.calls.last.request.content)

    import asyncio

    info, answer, sent = asyncio.run(scenario())
    assert info.version == "abcdef123456"
    assert answer == '{"ok": true}'
    assert sent["options"] == {"temperature": 0, "seed": 42}
    assert sent["format"] == {"type": "object"}
    assert sent["stream"] is False


def test_unreachable_model_is_503(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=report_bundle())

    class Down(FakeModel):
        async def info(self):
            raise ModelUnavailableError("down")

    with TestClient(create_app(settings(), model=Down())) as client:
        response = client.post("/v1/drafts", json={"patient_id": "p1", "report_id": "r1"})
    assert response.status_code == 503
