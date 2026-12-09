"""AI ECG analyses (K1): requested via the module, released or discarded by doctors."""

import base64
import json

import httpx
import respx

from tests.conftest import bearer, bundle, patient
from tests.test_ecgs import ecg, ecg_report

K1 = "http://127.0.0.1:8020"  # default K1_URL outside Docker
DOCTOR_REF = {"reference": "Practitioner/medai-user-dr.test", "display": "Dr. Test"}
STRUCTURE = {
    "version": 1,
    "ecg": "Observation/e1",
    "seconds": 10.0,
    "sampling_rate": 500,
    "model": {"name": "Ribeiro et al. 2020", "version": "119ab53b5511",
              "citation": "Nat Commun 11, 1760 (2020)",
              "weights": "https://doi.org/10.5281/zenodo.3765717", "license": "CC BY 4.0"},
    "requested_by": DOCTOR_REF,
    "findings": [
        {"code": "AF", "label": "Vorhofflimmern", "snomed": "164889003",
         "probability": 0.81, "threshold": 0.39, "positive": True},
        {"code": "SB", "label": "Sinusbradykardie", "snomed": "426177001",
         "probability": 0.01, "threshold": 0.278, "positive": False},
    ],
    "rhythm": {"heart_rate": 112.0, "rr_variation": 0.21, "beats": 18,
               "r_peaks": [0.3, 0.8], "rr_ms": [500.0]},
    "hints": [],
    "evidence": [{"code": "AF", "leads": [{"lead": "V1", "drop": 0.3}],
                  "segment_seconds": 1.0, "segments": [[0.1, 0.0]]}],
}  # fmt: skip


def analysis(rid="a1", pid="p1", status="preliminary", version="1", data=STRUCTURE) -> dict:
    return {
        "resourceType": "DiagnosticReport",
        "id": rid,
        "meta": {"versionId": version},
        "status": status,
        "category": [
            {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0074", "code": "EC"}]},
            {"coding": [{"system": "urn:medai:report-category", "code": "ai-ecg-analysis"}]},
        ],
        "subject": {"reference": f"Patient/{pid}"},
        "issued": "2026-12-09T10:00:00+00:00",
        "result": [{"reference": "Observation/f1"}, {"reference": "Observation/hr1"}],
        "conclusion": "KI-Analyse (vorläufig, ärztlich zu prüfen). Über der Schwelle: Vorhofflimmern.",
        "presentedForm": [
            {
                "contentType": "application/vnd.medai.k1-analysis+json; version=1",
                "data": base64.b64encode(json.dumps(data).encode()).decode(),
            }
        ],
    }


def finding(oid: str, status="preliminary") -> dict:
    return {
        "resourceType": "Observation",
        "id": oid,
        "meta": {"versionId": "1"},
        "status": status,
        "subject": {"reference": "Patient/p1"},
    }


def mock_recorder(fhir_mock):
    fhir_mock.put("/Practitioner/medai-user-dr.test").respond(
        json={"resourceType": "Practitioner", "id": "medai-user-dr.test"}
    )


def nurse(make_token):
    return bearer(make_token(roles=("pflege",), username="pflege.test", name="Jonas Test"))


def test_doctor_requests_an_analysis_via_the_module(client, fhir_mock):
    mock_recorder(fhir_mock)
    fhir_mock.get("/DiagnosticReport/a1").respond(json=analysis())
    with respx.mock(base_url=K1) as k1:
        call = k1.post("/v1/reports").respond(201, json={"report": "DiagnosticReport/a1"})
        response = client.post("/patients/p1/ecgs/e1/analyses")

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "a1" and body["ecg_id"] == "e1"
    assert body["status"] == "preliminary"
    assert body["model"] == "Ribeiro et al. 2020" and body["model_version"] == "119ab53b5511"
    assert body["requested_by"] == "Dr. Test"
    assert body["findings"][0] == STRUCTURE["findings"][0]
    assert body["rhythm"]["heart_rate"] == 112.0
    assert body["evidence"][0]["leads"] == [{"lead": "V1", "drop": 0.3}]
    assert json.loads(call.calls.last.request.content) == {
        "patient_id": "p1",
        "ecg_id": "e1",
        "requested_by": DOCTOR_REF,
    }


def test_module_errors_are_passed_on(client, fhir_mock):
    mock_recorder(fhir_mock)
    with respx.mock(base_url=K1) as k1:
        route = k1.post("/v1/reports")
        route.respond(404, json={"detail": "EKG nicht gefunden"})
        assert client.post("/patients/p1/ecgs/e1/analyses").status_code == 404
        route.respond(503, json={"detail": "EKG-Modell nicht verfügbar: fehlt"})
        response = client.post("/patients/p1/ecgs/e1/analyses")
        assert response.status_code == 503
        assert response.json()["detail"] == "EKG-Modell nicht verfügbar: fehlt"
        route.respond(500)
        assert client.post("/patients/p1/ecgs/e1/analyses").status_code == 502


def test_unreachable_module_is_503(client, fhir_mock):
    mock_recorder(fhir_mock)
    with respx.mock(base_url=K1) as k1:
        k1.post("/v1/reports").mock(side_effect=httpx.ConnectError("refused"))
        assert client.post("/patients/p1/ecgs/e1/analyses").status_code == 503


def test_nurse_may_not_request_release_or_discard(anonymous_client, fhir_mock, make_token):
    headers = nurse(make_token)
    for url in (
        "/patients/p1/ecgs/e1/analyses",
        "/patients/p1/ecg-analyses/a1/release",
        "/patients/p1/ecg-analyses/a1/discard",
    ):
        assert anonymous_client.post(url, headers=headers).status_code == 403


def test_list_shows_this_ecgs_analyses_and_hides_discarded_ones(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    other_ecg = {**STRUCTURE, "ecg": "Observation/e2"}
    route = fhir_mock.get("/DiagnosticReport").respond(
        json=bundle(
            analysis("a1"),
            analysis("a2", status="entered-in-error"),
            analysis("a3", data=other_ecg),
            ecg_report("r1", "e1"),  # the original report: not an AI analysis
        )
    )
    response = client.get("/patients/p1/ecgs/e1/analyses")
    assert response.status_code == 200
    assert [a["id"] for a in response.json()] == ["a1"]
    assert route.calls.last.request.url.params["category"] == (
        "urn:medai:report-category|ai-ecg-analysis"
    )


def test_release_makes_report_and_findings_final_with_provenance(client, fhir_mock):
    mock_recorder(fhir_mock)
    released = {**analysis(status="final", version="2"), "resultsInterpreter": [DOCTOR_REF]}
    fhir_mock.get("/DiagnosticReport/a1").mock(
        side_effect=[httpx.Response(200, json=analysis()), httpx.Response(200, json=released)]
    )
    fhir_mock.get("/Observation/f1").respond(json=finding("f1"))
    fhir_mock.get("/Observation/hr1").respond(json=finding("hr1"))
    transaction = fhir_mock.post("/").respond(json={"resourceType": "Bundle", "entry": []})

    response = client.post("/patients/p1/ecg-analyses/a1/release")

    assert response.status_code == 200
    assert response.json()["status"] == "final"
    assert response.json()["released_by"] == "Dr. Test"
    report, f1, hr1, provenance = json.loads(transaction.calls.last.request.content)["entry"]
    assert report["request"] == {"method": "PUT", "url": "DiagnosticReport/a1", "ifMatch": 'W/"1"'}
    assert report["resource"]["status"] == "final"
    assert report["resource"]["resultsInterpreter"] == [DOCTOR_REF]
    assert "meta" not in report["resource"]
    assert [f1["resource"]["status"], hr1["resource"]["status"]] == ["final", "final"]
    assert f1["request"]["ifMatch"] == 'W/"1"'
    assert provenance["resource"]["agent"][0]["type"]["coding"][0]["code"] == "verifier"
    assert [t["reference"] for t in provenance["resource"]["target"]] == [
        "DiagnosticReport/a1",
        "Observation/f1",
        "Observation/hr1",
    ]


def test_release_twice_is_409(client, fhir_mock):
    fhir_mock.get("/DiagnosticReport/a1").respond(json=analysis(status="final"))
    assert client.post("/patients/p1/ecg-analyses/a1/release").status_code == 409


def test_other_patients_or_original_reports_are_404(client, fhir_mock):
    fhir_mock.get("/DiagnosticReport/a1").respond(json=analysis(pid="p2"))
    assert client.post("/patients/p1/ecg-analyses/a1/release").status_code == 404
    assert client.post("/patients/p1/ecg-analyses/a1/discard").status_code == 404
    # the cardiologist's original report cannot be released or discarded here
    fhir_mock.get("/DiagnosticReport/r1").respond(json=ecg_report("r1", "e1"))
    assert client.post("/patients/p1/ecg-analyses/r1/discard").status_code == 404


def test_discard_marks_report_and_findings_entered_in_error(client, fhir_mock):
    mock_recorder(fhir_mock)
    fhir_mock.get("/DiagnosticReport/a1").respond(json=analysis(status="final"))
    fhir_mock.get("/Observation/f1").respond(json=finding("f1", "final"))
    fhir_mock.get("/Observation/hr1").respond(json=finding("hr1", "final"))
    transaction = fhir_mock.post("/").respond(json={"resourceType": "Bundle", "entry": []})
    response = client.post("/patients/p1/ecg-analyses/a1/discard")
    assert response.status_code == 204
    entries = json.loads(transaction.calls.last.request.content)["entry"]
    assert [e["resource"]["status"] for e in entries[:3]] == ["entered-in-error"] * 3
    assert entries[3]["resource"]["activity"]["text"] == "KI-EKG-Analyse verworfen"


def test_ecg_tab_does_not_show_an_ai_analysis_as_the_original_report(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    fhir_mock.get("/Observation").respond(json=bundle(ecg("e1")))
    ai = {**analysis("a1"), "result": [{"reference": "Observation/e1"}]}
    fhir_mock.get("/DiagnosticReport").respond(json=bundle(ai, ecg_report("r1", "e1")))
    [item] = client.get("/patients/p1/ecgs").json()
    assert item["report_id"] == "r1"
