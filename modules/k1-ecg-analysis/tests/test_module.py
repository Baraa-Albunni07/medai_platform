"""The module's API with a mocked FHIR server and the fake model."""

import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.model import FakeModel, Unavailable
from tests.conftest import ecg_observation

FHIR = "http://fhir.test/fhir"


@pytest.fixture
def fhir_mock():
    with respx.mock(base_url=FHIR, assert_all_called=False) as mock:
        mock.get("/metadata").respond(json={"resourceType": "CapabilityStatement"})
        yield mock


def client(model=None) -> TestClient:
    settings = Settings(fhir_base_url=FHIR, provider="fake", model_dir="/nowhere")
    return TestClient(create_app(settings, model or FakeModel()))


def test_analysis_returns_six_findings_with_thresholds(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(json=ecg_observation())
    with client() as c:
        response = c.post("/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1"})

    assert response.status_code == 200
    body = response.json()
    assert body["seconds"] == 10 and body["sampling_rate"] == 500
    assert [f["code"] for f in body["findings"]] == ["1dAVb", "RBBB", "LBBB", "SB", "AF", "ST"]
    assert body["findings"][4]["label"] == "Vorhofflimmern"
    for finding in body["findings"]:
        assert 0 <= finding["probability"] <= 1
        assert finding["positive"] == (finding["probability"] > finding["threshold"])
    assert body["model"]["name"] == "fake"


def test_analysis_reports_rhythm_hints_and_evidence(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(json=ecg_observation())
    with client() as c:
        body = c.post("/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1"}).json()

    # the synthetic ECG has a spike every 0.8 s: 75/min, perfectly regular
    assert body["rhythm"]["heart_rate"] == pytest.approx(75, abs=1)
    assert body["rhythm"]["beats"] == 12 == len(body["rhythm"]["r_peaks"])
    assert body["rhythm"]["rr_variation"] < 0.01
    # 75/min and no rate finding from the (fake) model: nothing to point out
    assert not any(f["positive"] for f in body["findings"])
    assert body["hints"] == []

    assert [e["code"] for e in body["evidence"]] == ["1dAVb", "RBBB", "LBBB", "SB", "AF", "ST"]
    sb = body["evidence"][3]
    assert [d["lead"] for d in sb["leads"]][:6] == ["I", "II", "III", "aVR", "aVL", "aVF"]
    # fake class SB reads the model's 4th channel, which is aVL
    strongest = max(sb["leads"], key=lambda d: d["drop"])
    assert strongest["lead"] == "aVL" and strongest["drop"] > 0
    assert sb["segment_seconds"] == 1.0
    assert len(sb["segments"]) == 12 and all(len(row) == 10 for row in sb["segments"])


def test_explain_false_skips_the_occlusion(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(json=ecg_observation())
    with client() as c:
        body = c.post(
            "/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1", "explain": False}
        ).json()
    assert body["evidence"] == []
    assert len(body["findings"]) == 6 and body["rhythm"]["heart_rate"] is not None


DOCTOR = {"reference": "Practitioner/d1", "display": "Dr. Demo"}


def stored(request: httpx.Request) -> httpx.Response:
    """Answers a transaction as HAPI does: one location per entry."""
    bundle = json.loads(request.content)
    locations = [
        f"{e['resource']['resourceType']}/{i}/_history/1" for i, e in enumerate(bundle["entry"])
    ]
    return httpx.Response(
        200,
        json={
            "resourceType": "Bundle",
            "type": "transaction-response",
            "entry": [{"response": {"location": loc, "status": "201"}} for loc in locations],
        },
    )


def test_report_is_stored_in_one_transaction(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(json=ecg_observation())
    route = fhir_mock.route(method="POST").mock(side_effect=stored)
    with client() as c:
        response = c.post(
            "/v1/reports", json={"patient_id": "p1", "ecg_id": "e1", "requested_by": DOCTOR}
        )

    assert response.status_code == 201
    body = response.json()
    assert body["report"] == "DiagnosticReport/8"
    assert body["observations"] == [f"Observation/{i}" for i in range(1, 8)]
    assert body["provenance"] == "Provenance/9"
    assert len(body["findings"]) == 6 and len(body["evidence"]) == 6
    assert route.call_count == 1
    sent = json.loads(route.calls[0].request.content)
    assert sent["entry"][8]["resource"]["status"] == "preliminary"


def test_report_needs_a_practitioner_as_requester(fhir_mock):
    with client() as c:
        response = c.post(
            "/v1/reports",
            json={
                "patient_id": "p1",
                "ecg_id": "e1",
                "requested_by": {"reference": "Patient/p1", "display": "x"},
            },
        )
    assert response.status_code == 422


def test_failed_transaction_is_a_bad_gateway(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(json=ecg_observation())
    fhir_mock.route(method="POST").respond(500)
    with client() as c:
        response = c.post(
            "/v1/reports", json={"patient_id": "p1", "ecg_id": "e1", "requested_by": DOCTOR}
        )
    assert response.status_code == 502


def test_ecg_of_another_patient_is_not_found(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(json=ecg_observation(pid="other"))
    with client() as c:
        response = c.post("/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1"})
    assert response.status_code == 404


def test_missing_ecg_is_not_found(fhir_mock):
    fhir_mock.get("/Observation/e1").respond(404)
    with client() as c:
        response = c.post("/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1"})
    assert response.status_code == 404


def test_broken_ecg_is_unprocessable(fhir_mock):
    obs = ecg_observation()
    obs["component"] = obs["component"][:6]
    fhir_mock.get("/Observation/e1").respond(json=obs)
    with client() as c:
        response = c.post("/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1"})
    assert response.status_code == 422
    assert "fehlen" in response.json()["detail"]


def test_without_model_files_the_service_reports_why(fhir_mock):
    with client(Unavailable("Modell fehlt")) as c:
        health = c.get("/health").json()
        response = c.post("/v1/analyses", json={"patient_id": "p1", "ecg_id": "e1"})
    assert health == {"fhir": "up", "model": {"status": "unavailable", "detail": "Modell fehlt"}}
    assert response.status_code == 503


def test_fhir_down_makes_health_fail(fhir_mock):
    fhir_mock.get("/metadata").mock(side_effect=httpx.ConnectError("down"))
    with client() as c:
        assert c.get("/health").status_code == 503


def test_ids_are_validated(fhir_mock):
    with client() as c:
        response = c.post("/v1/analyses", json={"patient_id": "p1/../x", "ecg_id": "e1"})
    assert response.status_code == 422


@respx.mock
def test_real_model_files_missing_gives_unavailable():
    from app.main import build_model

    model = build_model(Settings(fhir_base_url=FHIR, provider="onnx", model_dir="/nowhere"))
    assert isinstance(model, Unavailable)
    assert "k1-model" in model.reason


def test_validation_summary_is_served(fhir_mock, tmp_path, monkeypatch):
    import app.main

    summary = tmp_path / "summary.json"
    monkeypatch.setattr(app.main, "VALIDATION_SUMMARY", summary)
    assert client().get("/v1/validation").status_code == 404
    summary.write_text(json.dumps({"analysed": 3, "findings": {}}), encoding="utf-8")
    response = client().get("/v1/validation")
    assert response.status_code == 200
    assert response.json()["analysed"] == 3
