"""The whole module against a mocked FHIR server and a fake or mocked model."""

import asyncio
import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.explain import CLOSING, ExplanationRejectedError, explain
from app.llm import FakeModel, ModelUnavailableError, OllamaModel
from app.main import create_app
from tests.conftest import bundle, sample_facts

FHIR = "http://fhir.test/fhir"
OLLAMA = "http://ollama.test"

GOOD = {
    "sentences": [
        {
            "text": "Ihr Kalium liegt mit 5,6 mmol/L oberhalb des Referenzbereichs.",
            "sources": ["F2"],
        },
        {"text": "Blutzucker und Kreatinin liegen im Referenzbereich.", "sources": ["F1", "F3"]},
    ]
}


REQUEST = {
    "patient_id": "p1",
    "report_id": "r1",
    "requested_by": {"reference": "Practitioner/medai-user-dr.demo", "display": "Mara Demo"},
}
TRANSACTION_RESPONSE = {
    "resourceType": "Bundle",
    "type": "transaction-response",
    "entry": [
        {"response": {"location": "Device/medai-p1-fake/_history/1"}},
        {"response": {"location": "DocumentReference/d1/_history/1"}},
        {"response": {"location": "Provenance/pv1/_history/1"}},
    ],
}


def settings(provider: str = "fake") -> Settings:
    return Settings(fhir_base_url=FHIR, provider=provider, ollama_url=OLLAMA, model="medgemma:4b")


class Scripted(FakeModel):
    """Returns the given answers in turn (one per attempt)."""

    def __init__(self, *answers: dict | str):
        super().__init__()
        self.answers = list(answers)

    async def generate(self, system, prompt, schema=None):
        self.calls.append((system, prompt, schema))
        answer = self.answers.pop(0)
        return answer if isinstance(answer, str) else json.dumps(answer)


@pytest.fixture
def fhir_mock():
    with respx.mock(base_url=FHIR, assert_all_called=False) as mock:
        mock.get("/Patient/p1").respond(
            json={"resourceType": "Patient", "id": "p1", "gender": "female"}
        )
        yield mock


# --- explain(): the checked pipeline ------------------------------------------


def run(model) -> object:
    return asyncio.run(explain(model, sample_facts(), "51990-0"))


def test_valid_answer_gets_opening_and_closing_from_code():
    model = Scripted(GOOD)
    result = run(model)
    texts = [s.text for s in result.sentences]
    assert (
        texts[0]
        == "Hier ist eine Erklärung Ihres Laborbefunds „Elektrolyte, Niere, Blutzucker“ vom 22.08.2026 in einfacher Sprache."
    )
    assert texts[-1] == CLOSING
    assert [s.origin for s in result.sentences] == ["system", "model", "model", "system"]
    assert result.attempts == 1 and result.removed == []
    _, prompt, schema = model.calls[0]
    assert (
        "F2: Kalium | Wert 5,6 mmol/L | Referenzbereich 3,5–5,1 mmol/L | Bewertung: oberhalb des Referenzbereichs"
        in prompt
    )
    assert "Bewertung: keine Bewertung möglich" in prompt  # eGFR
    assert schema["required"] == ["sentences"]


def test_failed_first_attempt_is_retried_with_the_problems():
    bad = {"sentences": [{"text": "Ihr Kalium ist normal.", "sources": ["F2"]}]}
    model = Scripted(bad, GOOD)
    result = run(model)
    assert result.attempts == 2
    _, retry, _ = model.calls[1]
    assert "Deine letzte Antwort verletzte diese Regeln" in retry
    assert "nennt einen Wert normal" in retry


def test_bad_sentences_are_removed_and_reported():
    answer = {
        "sentences": [
            *GOOD["sentences"],
            {"text": "Das deutet auf eine Nierenerkrankung hin.", "sources": ["F2"]},
        ]
    }
    result = run(Scripted(answer, answer))
    assert [s.text for s in result.sentences if s.origin == "model"] == [
        s["text"] for s in GOOD["sentences"]
    ]
    assert result.removed[0].text == "Das deutet auf eine Nierenerkrankung hin."
    assert any("Diagnose" in p for p in result.removed[0].problems)


def test_unexplained_abnormal_value_rejects_the_explanation():
    only_normal = {
        "sentences": [{"text": "Ihr Blutzucker liegt im Referenzbereich.", "sources": ["F1"]}]
    }
    with pytest.raises(ExplanationRejectedError) as err:
        run(Scripted(only_normal, only_normal))
    assert any("F2 (Kalium)" in p for p in err.value.problems)


def test_invalid_json_twice_is_rejected():
    with pytest.raises(ExplanationRejectedError):
        run(Scripted("kein json", "{}"))


# --- HTTP API ------------------------------------------------------------------


def test_explanation_endpoint(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=bundle())
    transaction = fhir_mock.post("/").respond(json=TRANSACTION_RESPONSE)
    with TestClient(create_app(settings(), model=Scripted(GOOD))) as client:
        response = client.post("/v1/explanations", json=REQUEST)
    assert response.status_code == 200
    body = response.json()
    assert body["report"] == "DiagnosticReport/r1"
    assert body["model"] == "fake"
    assert "oldid=" in body["reference_source"]
    assert body["facts"][1] == {
        "id": "F2", "source": "Observation/o2", "loinc": "6298-4", "name": "Kalium",
        "value": "5,6 mmol/L", "reference_range": "3,5–5,1 mmol/L", "flag": "high",
        "flag_text": "oberhalb des Referenzbereichs",
    }  # fmt: skip
    assert body["sentences"][1]["facts"] == ["F2"]
    assert body["sentences"][1]["sources"] == ["Observation/o2"]
    assert (body["document"], body["provenance"]) == ("DocumentReference/d1", "Provenance/pv1")
    sent = json.loads(transaction.calls.last.request.content)
    assert [e["request"]["method"] for e in sent["entry"]] == ["PUT", "POST", "POST"]


def test_requester_must_be_a_practitioner(fhir_mock):
    bad = {**REQUEST, "requested_by": {"reference": "Patient/p1", "display": "x"}}
    with TestClient(create_app(settings(), model=Scripted(GOOD))) as client:
        assert client.post("/v1/explanations", json=bad).status_code == 422


def test_fake_model_produces_a_valid_explanation_from_the_facts():
    """The CI runs the whole pipeline with the fake model: it must pass the checks."""
    result = run(FakeModel())
    texts = [s.text for s in result.sentences if s.origin == "model"]
    assert texts == [
        "Blutzucker (Glukose) liegt im Referenzbereich.",
        "Kalium liegt oberhalb des Referenzbereichs.",
        "Kreatinin liegt im Referenzbereich.",
        "Für Nierenfiltrationsrate (eGFR) gibt es hier keine Bewertung.",
    ]
    assert result.removed == []


def test_rejected_explanation_is_422_with_problems(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=bundle())
    bad = {"sentences": [{"text": "Sie haben Diabetes.", "sources": ["F1"]}]}
    with TestClient(create_app(settings(), model=Scripted(bad, bad))) as client:
        response = client.post("/v1/explanations", json=REQUEST)
    assert response.status_code == 422
    assert response.json()["problems"]


def test_report_of_another_patient_is_404(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=bundle(pid="p2"))
    with TestClient(create_app(settings(), model=Scripted(GOOD))) as client:
        response = client.post("/v1/explanations", json=REQUEST)
    assert response.status_code == 404


def test_ids_are_validated():
    with TestClient(create_app(settings(), model=FakeModel())) as client:
        response = client.post("/v1/explanations", json={**REQUEST, "patient_id": "../x"})
    assert response.status_code == 422


def test_unreachable_model_is_503(fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=bundle())

    class Down(FakeModel):
        async def info(self):
            raise ModelUnavailableError("down")

    with TestClient(create_app(settings(), model=Down())) as client:
        response = client.post("/v1/explanations", json=REQUEST)
    assert response.status_code == 503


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

    info, answer, sent = asyncio.run(scenario())
    assert info.version == "abcdef123456"
    assert answer == '{"ok": true}'
    assert sent["options"] == {"temperature": 0, "seed": 42}
    assert sent["format"] == {"type": "object"}
    assert sent["stream"] is False
