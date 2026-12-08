"""Diagnostic reports: laboratory panels with their results."""

from tests.conftest import bundle, lab, patient


def report(rid: str, results: list[str], pid: str = "p1", **extra) -> dict:
    return {
        "resourceType": "DiagnosticReport",
        "id": rid,
        "status": "final",
        "category": [{"coding": [{"code": "LAB", "display": "Laboratory"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": "51990-0",
                             "display": "Basic metabolic panel - Blood"}]},
        "subject": {"reference": f"Patient/{pid}"},
        "effectiveDateTime": "2026-08-22T13:15:46+00:00",
        "performer": [{"display": "Labor Musterstadt"}],
        "result": [{"reference": f"Observation/{oid}"} for oid in results],
        **extra,
    }  # fmt: skip


def test_reports_list_results_in_report_order(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    pcr = {
        "resourceType": "Observation",
        "id": "o3",
        "status": "final",
        "code": {"coding": [{"code": "94500-6", "display": "SARS-CoV-2 RNA"}]},
        "valueCodeableConcept": {"text": "Not detected"},
    }
    in_error = {**lab("o4", "2951-2", "Sodium", 1, "2026-08-22"), "status": "entered-in-error"}
    route = fhir_mock.get("/DiagnosticReport").respond(
        json=bundle(
            report("r1", ["o2", "o1", "o3", "o4", "missing"]),
            lab("o1", "2339-0", "Glucose", 73.14, "2026-08-22"),
            lab("o2", "2160-0", "Creatinine", 0.9, "2026-08-22"),
            pcr,
            in_error,
        )
    )

    response = client.get("/patients/p1/reports")

    assert response.status_code == 200
    [r1] = response.json()
    assert r1["display"] == "Basic metabolic panel - Blood"
    assert r1["category"] == "LAB"
    assert r1["performer"] == "Labor Musterstadt"
    assert [r["observation_id"] for r in r1["results"]] == ["o2", "o1", "o3"]
    assert r1["results"][1] == {
        "observation_id": "o1",
        "code": {"system": "http://loinc.org", "code": "2339-0", "display": "Glucose"},
        "display": "Glucose",
        "value": 73.14,
        "value_text": None,
        "unit": "mg/dL",
    }
    assert r1["results"][2]["value_text"] == "Not detected"
    params = route.calls.last.request.url.params
    assert params["category"] == "LAB"
    assert params["_include"] == "DiagnosticReport:result"


def test_reports_of_unknown_patient_are_404(client, fhir_mock):
    fhir_mock.get("/Patient/nope").respond(404)
    fhir_mock.get("/DiagnosticReport").respond(json=bundle())
    assert client.get("/patients/nope/reports").status_code == 404


def test_single_report_with_results(client, fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(
        json=bundle(report("r1", ["o1"]), lab("o1", "2339-0", "Glucose", 73.14, "2026-08-22"))
    )
    response = client.get("/patients/p1/reports/r1")
    assert response.status_code == 200
    assert response.json()["results"][0]["value"] == 73.14


def test_report_of_another_patient_is_404(client, fhir_mock):
    fhir_mock.get("/DiagnosticReport").respond(json=bundle(report("r1", [], pid="p2")))
    assert client.get("/patients/p1/reports/r1").status_code == 404


def test_reports_need_a_login(anonymous_client):
    assert anonymous_client.get("/patients/p1/reports").status_code == 401
