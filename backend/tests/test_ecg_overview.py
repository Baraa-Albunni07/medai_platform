"""K1 overview page: recent analyses of all patients, module status, validation."""

import httpx
import respx

from tests.conftest import bundle, patient
from tests.test_ecg_analyses import K1, analysis

SUMMARY = {
    "run": {"date": "2026-12-09", "dataset": "PTB-XL 1.0.3", "folds": [9, 10]},
    "analysed": 4398,
    "findings": {
        "AF": {
            "label": "Vorhofflimmern", "threshold": 0.39, "positives": 300,
            "sensitivity": {"value": 0.9, "ci95": [0.86, 0.93]},
            "specificity": {"value": 0.99, "ci95": [0.98, 0.99]},
            "ppv": {"value": 0.8, "ci95": [0.76, 0.84]},
            "f1": {"value": 0.85, "ci95": [0.82, 0.88]},
            "auroc": {"value": None, "ci95": [None, None]},
            "paper": {"f1": 0.87},
        }
    },
}  # fmt: skip
HEALTH = {
    "fhir": "up",
    "model": {"status": "ready", "name": "Ribeiro et al. 2020", "version": "119ab53b5511"},
}


def test_recent_analyses_of_all_patients(client, fhir_mock):
    route = fhir_mock.get("/DiagnosticReport").respond(
        json=bundle(analysis("a1"), analysis("a2", status="entered-in-error"), patient("p1"))
    )
    response = client.get("/ecg-analysis/analyses")
    assert response.status_code == 200
    [item] = response.json()
    assert item["id"] == "a1" and item["ecg_id"] == "e1"
    assert item["patient"]["id"] == "p1"
    params = route.calls.last.request.url.params
    assert params["_include"] == "DiagnosticReport:subject"
    assert params["category"] == "urn:medai:report-category|ai-ecg-analysis"


def test_status_with_validation(client):
    with respx.mock(base_url=K1) as k1:
        k1.get("/health").respond(json=HEALTH)
        k1.get("/v1/validation").respond(json=SUMMARY)
        body = client.get("/ecg-analysis/status").json()
    assert body["status"] == "ready" and body["model_version"] == "119ab53b5511"
    validation = body["validation"]
    assert validation["analysed"] == 4398 and validation["folds"] == [9, 10]
    [af] = validation["findings"]
    assert af["code"] == "AF" and af["label"] == "Vorhofflimmern"
    assert af["sensitivity"] == {"value": 0.9, "low": 0.86, "high": 0.93}
    assert af["auroc"] == {"value": None, "low": None, "high": None}
    assert af["f1_paper"] == 0.87


def test_status_without_model_or_validation(client):
    with respx.mock(base_url=K1) as k1:
        k1.get("/health").respond(
            json={"fhir": "up", "model": {"status": "unavailable", "detail": "Modell fehlt"}}
        )
        k1.get("/v1/validation").respond(404, json={"detail": "Keine Validierung vorhanden"})
        body = client.get("/ecg-analysis/status").json()
    assert body == {
        "status": "model-unavailable", "model": None, "model_version": None,
        "detail": "Modell fehlt", "validation": None,
    }  # fmt: skip


def test_status_module_unreachable(client):
    with respx.mock(base_url=K1) as k1:
        k1.get("/health").mock(side_effect=httpx.ConnectError("refused"))
        assert client.get("/ecg-analysis/status").json()["status"] == "unreachable"


def test_overview_needs_a_login(anonymous_client):
    assert anonymous_client.get("/ecg-analysis/analyses").status_code == 401
    assert anonymous_client.get("/ecg-analysis/status").status_code == 401
